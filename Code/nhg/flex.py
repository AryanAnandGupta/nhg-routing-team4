"""M2: the two flex-day methods we compare.

Method A, two stages (day assignment, then routing), with feedback:
  1. If the data's days are outside the balance band, the integer program in
     days.py moves as few blocks as it can to get every day inside the band.
  2. Each round: estimate the miles change of every possible block move from
     the current routes, let the program pick the best `step` moves (at most),
     re-route the week with ladder steps 1-6 (about 1 s) and keep the new days
     only if the real cost (miles + route_worth x routes) went down. Blocks in
     a rejected round are frozen for a few rounds so the program tries others.
  3. The best days get the full ladder (step 7 included).
  Why few moves per round: the estimate assumes each block drops into today's
  routes for free. Many blocks moving at once all count on the same spare room,
  so a big move looks good on paper and loses on the road (see the memo).

Method B, one search over days and routes together:
  simulated annealing over the whole week. Each round either moves one block
  to another day (or swaps two blocks between days, when a single move would
  break the balance band) and inserts its orders at their cheapest legal spots,
  or does the M1 ruin-and-recreate inside one day. Same cost and temperatures
  as M1. Ends with the full ladder polish (steps 6 and 7) on its final days,
  so A and B finish with the same tools.

Both keep every store's visits per week and the balance band at every step.
"""
from __future__ import annotations

import math
import random
from time import perf_counter

from .config import DAYS
from .data import Instance
from .days import (Block, apply_days, assign_days_mip, band_limits, block_costs, check_assignment,
                   day_cube, home_assignment, moves_from_home)
from .fleet import MixedEvaluator, check_plan_mixed, plan_stats_mixed
from .improve import three_opt
from .search import _insert, _recreate, _ruin
from .solve import deep, escape, ladder


def route_week(inst: Instance, evaluator_kwargs: dict, route_worth: float, rounds: int, seeds: int):
    """Route a fixed-day week. Returns (plan, cost, evaluator)."""
    ev = MixedEvaluator(inst, **evaluator_kwargs)
    plan = ladder(inst, evaluator=ev, route_worth_miles=route_worth, rounds=rounds, seeds=seeds)[-1].plan
    problems = check_plan_mixed(ev, plan)
    if problems:
        raise RuntimeError(f"invalid plan: {problems[:3]}")
    cost = sum(ev.total_miles(r) for r in plan.values()) + route_worth * sum(len(r) for r in plan.values())
    return plan, cost, ev


def balance_only(inst: Instance, bl: list[Block], band: float | None, plan) -> tuple[dict, int]:
    """Fewest block moves that bring every day inside the band (estimate from `plan`).
    Returns (assignment, moves). Shared start of Methods A and B."""
    assign = home_assignment(bl)
    if not check_assignment(bl, assign, band):
        return assign, 0
    cost = block_costs(inst, bl, assign, plan)
    for m in range(1, len(bl) + 1):
        new = assign_days_mip(bl, cost, band, max_moves=m, current=assign)
        if new is not None:
            return new, m
    raise RuntimeError("no assignment fits the band")


def two_stage(inst: Instance, bl: list[Block], band: float | None, start_plan, *, step: int = 4,
              rounds_limit: int = 30, patience: int = 10, tabu: int = 3, route_worth: float = 50,
              final_rounds: int = 1000, final_seeds: int = 5, evaluator_kwargs: dict | None = None,
              log: list | None = None):
    """Method A. Returns (assignment, final plan, evaluator, info)."""
    kw = evaluator_kwargs or {}
    t0 = perf_counter()
    assign, m = balance_only(inst, bl, band, start_plan)
    info = {"moves_to_balance": m}
    cur_inst = apply_days(inst, bl, assign)
    plan, cur_cost, _ = route_week(cur_inst, kw, route_worth, 0, 0)
    if log is not None:
        log.append({"round": 0, "tried_moves": info.get("moves_to_balance", 0), "real_cost": cur_cost,
                    "accepted": True, **moves_from_home(bl, assign)})
    tried = {tuple(sorted(assign.items()))}
    # 2. feedback rounds
    frozen_until = {}
    misses = 0
    for rnd in range(1, rounds_limit + 1):
        cost = block_costs(cur_inst, bl, assign, plan)
        frozen = {b for b, until in frozen_until.items() if until >= rnd}
        new = assign_days_mip(bl, cost, band, max_moves=step, current=assign, frozen=frozen)
        if new is None or new == assign or tuple(sorted(new.items())) in tried:
            break      # nothing new left to try
        tried.add(tuple(sorted(new.items())))
        moved = [b for b in new if new[b] != assign[b]]
        estimate = sum(cost[b, DAYS.index(new[b])] for b in moved)
        new_inst = apply_days(inst, bl, new)
        new_plan, new_cost, _ = route_week(new_inst, kw, route_worth, 0, 0)
        accepted = new_cost < cur_cost - 1e-9
        if log is not None:
            log.append({"round": rnd, "tried_moves": len(moved), "estimate": estimate,
                        "real_change": new_cost - cur_cost, "real_cost": new_cost, "accepted": accepted,
                        **moves_from_home(bl, new)})
        if accepted:
            assign, plan, cur_inst, cur_cost = new, new_plan, new_inst, new_cost
            misses = 0
        else:
            for b in moved:
                frozen_until[b] = rnd + tabu
            misses += 1
            if misses >= patience:
                break
    # 3. full ladder on the best days
    final_plan, final_cost, ev = route_week(cur_inst, kw, route_worth, final_rounds, final_seeds)
    info.update(seconds=perf_counter() - t0, rounds_run=rnd, **moves_from_home(bl, assign))
    return assign, final_plan, ev, info


def integrated(inst: Instance, bl: list[Block], band: float | None, start_assign: dict, start_plan, *,
               rounds: int = 6000, seed: int = 0, p_day: float = 0.5, route_worth: float = 50,
               temp_start: float = 10.0, temp_end: float = 0.5, max_remove: int = 12, blink: float = 0.02,
               polish_rounds: int = 1000, polish_seeds: int = 5, evaluator_kwargs: dict | None = None,
               move_penalty: float = 0.0, log: list | None = None):
    """Method B. start_assign/start_plan must already be inside the band.
    move_penalty: miles charged for every block that is off its home day, so the
    search only changes a store's schedule when that saves more than this.
    Returns (assignment, final plan, evaluator, info)."""
    kw = evaluator_kwargs or {}
    t0 = perf_counter()
    rng = random.Random(seed)
    ev = MixedEvaluator(inst, **kw)          # legality never depends on the day
    lo, hi = band_limits(bl, band)
    assign = dict(start_assign)
    plan = {d: [list(r) for r in start_plan[d]] for d in DAYS}
    cube = day_cube(bl, assign)
    days_of_store = {}
    for k, b in enumerate(bl):
        days_of_store.setdefault(b.store, set()).add(assign[k])

    def day_cost(routes):
        return ev.total_miles(routes) + route_worth * len(routes)

    # three_opt always gives the same answer for the same route, so remembering
    # it changes no result; it only skips repeat work (most routes of the two
    # touched days are unchanged by a day move).
    opt_memory = {}

    def opt(route):
        key = tuple(route)
        if key not in opt_memory:
            if len(opt_memory) > 200_000:
                opt_memory.clear()
            opt_memory[key] = three_opt(ev, route)
        return list(opt_memory[key])

    cost = {d: day_cost(plan[d]) for d in DAYS}
    off_home = sum(assign[k] != b.home_day for k, b in enumerate(bl))
    best = (sum(cost.values()) + move_penalty * off_home, dict(assign),
            {d: [list(r) for r in plan[d]] for d in DAYS})
    current = best[0]
    tried = moved = 0
    for i in range(rounds):
        temp = temp_start * (temp_end / temp_start) ** (i / max(1, rounds - 1))
        if rng.random() < p_day:
            # ---- move (or swap) blocks between days ----
            b = rng.randrange(len(bl))
            src = assign[b]
            free = [d for d in DAYS if d not in days_of_store[bl[b].store]]
            if not free:
                continue
            dst = rng.choice(free)
            swap = None
            if not (cube[src] - bl[b].cube >= lo - 1e-6 and cube[dst] + bl[b].cube <= hi + 1e-6):
                # partner from dst whose store is free on src and keeps both days inside the band
                options = [k for k, blk in enumerate(bl) if assign[k] == dst and k != b
                           and src not in days_of_store[blk.store] and blk.store != bl[b].store
                           and lo - 1e-6 <= cube[src] - bl[b].cube + blk.cube <= hi + 1e-6
                           and lo - 1e-6 <= cube[dst] + bl[b].cube - blk.cube <= hi + 1e-6]
                if not options:
                    continue
                swap = rng.choice(options)
            tried += 1
            out = set(bl[b].orders) | (set(bl[swap].orders) if swap is not None else set())
            new_src = [[o for o in r if o not in out] for r in plan[src]]
            new_dst = [[o for o in r if o not in out] for r in plan[dst]]
            new_src = [r for r in new_src if r]
            new_dst = [r for r in new_dst if r]
            for o in sorted(bl[b].orders, key=lambda o: -inst.orders[o].cube):
                _insert(ev, new_dst, o, rng, blink)
            if swap is not None:
                for o in sorted(bl[swap].orders, key=lambda o: -inst.orders[o].cube):
                    _insert(ev, new_src, o, rng, blink)
            new_src = [opt(r) for r in new_src]
            new_dst = [opt(r) for r in new_dst]
            cand = {src: day_cost(new_src), dst: day_cost(new_dst)}
            delta = cand[src] + cand[dst] - cost[src] - cost[dst]
            for k, to in ((b, dst),) + (((swap, src),) if swap is not None else ()):
                delta += move_penalty * ((to != bl[k].home_day) - (assign[k] != bl[k].home_day))
            ok = delta < -1e-9 or rng.random() < math.exp(-delta / temp)
            if ok:
                moved += 1
                plan[src], plan[dst] = new_src, new_dst
                cost.update(cand)
                for k, frm, to in ((b, src, dst),) + (((swap, dst, src),) if swap is not None else ()):
                    off_home += (to != bl[k].home_day) - (frm != bl[k].home_day)
                    assign[k] = to
                    days_of_store[bl[k].store].discard(frm)
                    days_of_store[bl[k].store].add(to)
                    cube[frm] -= bl[k].cube
                    cube[to] += bl[k].cube
            kind = "swap" if swap is not None else "move"
        else:
            # ---- M1 ruin and recreate inside one day ----
            d = rng.choice(DAYS)
            cand_routes, removed = _ruin(ev, plan[d], rng, max_remove)
            cand_routes = _recreate(ev, cand_routes, removed, rng, blink)
            new_cost = day_cost(cand_routes)
            delta = new_cost - cost[d]
            ok = delta < -1e-9 or rng.random() < math.exp(-delta / temp)
            if ok:
                plan[d], cost[d] = cand_routes, new_cost
            kind = "ruin"
        current = sum(cost.values()) + move_penalty * off_home
        if current < best[0] - 1e-9:
            best = (current, dict(assign), {d: [list(r) for r in plan[d]] for d in DAYS})
        if log is not None:
            log.append({"seed": seed, "round": i + 1, "kind": kind, "accepted": ok,
                        "temperature_miles": temp, "current_cost": current, "best_cost": best[0]})
    _, assign, plan = best
    assert not check_assignment(bl, assign, band)
    # same finish as Method A: full polish of each day on the final days
    fin_inst = apply_days(inst, bl, assign)
    ev = MixedEvaluator(fin_inst, **kw)
    final = {}
    for d in DAYS:
        routes, _ = deep(ev, plan[d])
        if polish_rounds and polish_seeds:
            routes = escape(ev, routes, route_worth, polish_rounds, polish_seeds, DAYS.index(d))
        final[d] = routes
    problems = check_plan_mixed(ev, final)
    if problems:
        raise RuntimeError(f"invalid plan: {problems[:3]}")
    info = {"seconds": perf_counter() - t0, "day_moves_tried": tried, "day_moves_kept": moved,
            **moves_from_home(bl, assign)}
    return assign, final, ev, info
