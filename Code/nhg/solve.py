"""The method ladder: seven steps, each timed and its plan kept, so we can show the journey.

Steps 1-3 build a plan from scratch. Steps 4-7 each start from the step before.
Orders from different days never share a route, so every step works one day
at a time.

While they work, steps 4-6 log every accepted move and step 7 logs every
annealing round and every seed. The logs are only written, never read by the
methods, so they cannot change a result.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Callable

from .build import greedy, savings
from .config import DAYS, RULES, VAN, Plan, Route, Rules, Vehicle
from .data import Instance
from .evaluator import Evaluator
from .improve import cross_route, drop_routes, relocate, three_opt, two_opt
from .search import plan_cost, ruin_recreate


@dataclass
class StepLog:
    """What a step records while it works. Each entry is a dict (one CSV row)."""
    moves: list = field(default_factory=list)    # steps 4-6: one per accepted move
    rounds: list = field(default_factory=list)   # step 7: one per annealing round
    seeds: list = field(default_factory=list)    # step 7: one per seed (which one was kept)


@dataclass
class Step:
    """One step of the ladder: what it is, the plan it made and how long it took."""
    number: int
    method: str           # short name, e.g. "Savings (Clarke-Wright)"
    starts_from: str      # "scratch" or "step 3", ...
    what_it_does: str     # one plain sentence
    plan: Plan            # {day: [route, ...]}
    seconds: float
    detail: str = ""      # miles saved by each kind of move (step 6)
    log: StepLog = field(default_factory=StepLog)

    @property
    def name(self) -> str:
        """e.g. "3 Savings (Clarke-Wright)"."""
        return f"{self.number} {self.method}"


# ---------- the work inside steps 5, 6 and 7 ----------

def polish(ev: Evaluator, routes: list[Route], route_worth_miles: float,
           log: list | None = None) -> list[Route]:
    """Step 5: move single stops + 2-opt, then try to empty routes again.
    Repeat until neither the number of routes nor the miles change."""
    while True:
        before = (len(routes), ev.total_miles(routes))
        routes = [two_opt(ev, r, log) for r in relocate(ev, routes, log)]
        routes = drop_routes(ev, routes, route_worth_miles, log)
        if (len(routes), ev.total_miles(routes)) == before:
            return routes


def deep(ev: Evaluator, routes: list[Route],
         log: list | None = None) -> tuple[list[Route], dict[str, float]]:
    """Step 6: 3-opt inside routes + moves between routes. Repeat until a full
    pass saves less than half a mile. Returns (routes, miles saved per move kind)."""
    saved = {}
    while True:
        before = ev.total_miles(routes)
        routes = [three_opt(ev, r, log) for r in routes]
        routes, saved_now = cross_route(ev, routes, log)
        routes = [three_opt(ev, r, log) for r in routes]
        for kind, miles in saved_now.items():
            saved[kind] = saved.get(kind, 0) + miles
        if ev.total_miles(routes) >= before - 0.5:
            return routes, saved


def escape(ev: Evaluator, routes: list[Route], route_worth_miles: float, rounds: int, seeds: int,
           day_number: int, round_log: list | None = None, seed_log: list | None = None) -> list[Route]:
    """Step 7: ruin and recreate from several fixed seeds, polish each result
    with step 6's moves, and keep the cheapest (ties: the earlier seed).

    Seeds are 1000 x day number + 0, 1, 2, ... so every day has its own fixed seeds.
    """
    best, best_cost, kept_seed = None, None, None
    seed_rows = []
    for s in range(seeds):
        seed = 1000 * day_number + s
        annealed = ruin_recreate(ev, routes, rounds=rounds, route_worth_miles=route_worth_miles,
                                 seed=seed, log=round_log)
        polished, _ = deep(ev, annealed)
        cost = ev.total_miles(polished) + route_worth_miles * len(polished)
        seed_rows.append({"seed": seed,
                          "cost_after_annealing": plan_cost(ev, annealed, route_worth_miles),
                          "miles_after_polish": ev.total_miles(polished),
                          "routes_after_polish": len(polished),
                          "cost_after_polish": cost})
        if best is None or cost < best_cost:
            best, best_cost = polished, cost
            kept_seed = seed
    if seed_log is not None:
        for row in seed_rows:
            row["kept"] = row["seed"] == kept_seed
        seed_log.extend(seed_rows)
    return best


# ---------- the ladder ----------

def ladder(inst: Instance, days: tuple[str, ...] | list[str] = DAYS, vehicle: Vehicle = VAN,
           rules: Rules = RULES, route_worth_miles: float = 50, rounds: int = 1000,
           seeds: int = 5, evaluator=None) -> list[Step]:
    """Run every step of the ladder on the given days. Returns a list of Step.

    route_worth_miles: extra miles we accept to save one route (steps 4-7).
    rounds, seeds: step 7 settings per day (rounds=0 or seeds=0 skips step 7).
    evaluator: M2 passes a fleet.MixedEvaluator here (truck chosen per route);
    None = one truck type for every route, as in M1.
    """
    ev = evaluator if evaluator is not None else Evaluator(inst, vehicle, rules)
    orders = {d: inst.orders_on(d) for d in days}
    steps = []

    def run_step(number: int, method: str, starts_from: str, what_it_does: str,
                 solve_day: Callable[[str, StepLog], object]) -> Plan:
        """Run solve_day(day, log) for every day, time it, and keep the plan."""
        start_time = perf_counter()
        plan, saved_by_move, log = {}, {}, StepLog()
        for day in days:
            day_log = StepLog()
            result = solve_day(day, day_log)
            if isinstance(result, tuple):          # step 6 also reports miles saved per move kind
                result, saved = result
                for kind, miles in saved.items():
                    saved_by_move[kind] = saved_by_move.get(kind, 0) + miles
            plan[day] = result
            for mine, total in ((day_log.moves, log.moves), (day_log.rounds, log.rounds),
                                (day_log.seeds, log.seeds)):
                total.extend({"step": number, "day": day, **row} for row in mine)
        seconds = perf_counter() - start_time
        detail = ", ".join(f"{kind} -{miles:.0f} mi" for kind, miles in saved_by_move.items())
        steps.append(Step(number, method, starts_from, what_it_does, plan, seconds, detail, log))
        return plan

    run_step(1, "Greedy, nearest first", "scratch",
             "start each route at the closest open order, then add the closest order that still fits",
             lambda d, log: greedy(ev, orders[d], "nearest"))
    run_step(2, "Greedy, farthest first", "scratch",
             "start each route at the farthest open order, then add the closest order that still fits",
             lambda d, log: greedy(ev, orders[d], "farthest"))
    plan3 = run_step(3, "Savings (Clarke-Wright)", "scratch",
                     "one round trip per order, then join routes in order of miles saved",
                     lambda d, log: savings(ev, orders[d]))
    plan4 = run_step(4, "Empty small routes", "step 3",
                     f"move all stops of a route into other routes if that costs at most "
                     f"{route_worth_miles:g} extra miles",
                     lambda d, log: drop_routes(ev, plan3[d], route_worth_miles, log.moves))
    plan5 = run_step(5, "Move stops + 2-opt", "step 4",
                     "move single stops between routes, fix each route's order (2-opt), "
                     "empty routes again, repeat",
                     lambda d, log: polish(ev, plan4[d], route_worth_miles, log.moves))
    plan6 = run_step(6, "3-opt + cross-route moves", "step 5",
                     "3-opt inside routes; move 1-3 stops, swap stops and swap route endings "
                     "between routes",
                     lambda d, log: deep(ev, plan5[d], log.moves))
    if rounds and seeds:
        run_step(7, "Ruin & recreate (annealing)", "step 6",
                 f"tear out nearby stops and put them back, {rounds} rounds x {seeds} seeds per day, "
                 f"polish, keep the best",
                 lambda d, log: escape(ev, plan6[d], route_worth_miles, rounds, seeds, DAYS.index(d),
                                       log.rounds, log.seeds))
    return steps
