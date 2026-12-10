"""Step 7: ruin and recreate with simulated annealing.

Small moves got stuck: after step 6 every single small change makes the plan
worse. This step escapes that dead end. Each round it tears out a group of
nearby stops (sometimes a whole short route too) and puts them back one by one
at their cheapest legal spot. It sometimes keeps a slightly worse plan on
purpose (simulated annealing): often at the start, almost never at the end.

A plan's cost here = miles + route_worth_miles x number of routes. That is the
same trade-off step 4 uses, so the search won't add a truck to save a few miles.

A fixed random seed and a fixed number of rounds give the same answer on every
run. The random numbers are drawn in a fixed order; logging draws none.
"""
from __future__ import annotations

import math
import random

from .config import DEPOT, Route
from .evaluator import Evaluator


def plan_cost(ev: Evaluator, routes: list[Route], route_worth_miles: float) -> float:
    """Cost the annealing minimises: miles + route_worth_miles x number of routes."""
    return ev.total_miles(routes) + route_worth_miles * len(routes)


def _ruin(ev: Evaluator, routes: list[Route], rng: random.Random,
          max_remove: int) -> tuple[list[Route], list[int]]:
    """Remove a random stop and its nearest neighbours; 1 time in 4 also a whole
    short route. Returns (the routes that are left, the removed stops)."""
    inst = ev.inst
    stops = [o for r in routes for o in r]
    removed = set()
    # Random draws, in this order: route coin flip (only if there are 2+ routes),
    # which short route, which centre stop, how many neighbours.
    if len(routes) > 1 and rng.random() < 0.25:
        short_routes = [r for r in routes if len(r) <= max_remove]
        if short_routes:
            removed.update(rng.choice(short_routes))
    centre = rng.choice(stops)
    how_many = rng.randint(3, max_remove)
    removed.update(sorted(stops, key=lambda o: inst.miles(centre, o))[:how_many])
    kept = [[o for o in r if o not in removed] for r in routes]
    return [r for r in kept if r], sorted(removed)


def _insert(ev: Evaluator, routes: list[Route], stop: int, rng: random.Random, skip_chance: float) -> None:
    """Put one stop at its cheapest legal spot (changes `routes` in place).
    Now and then a spot is skipped on purpose, for variety. If the stop fits
    nowhere, it gets a new route of its own."""
    inst = ev.inst
    spots = []   # (extra miles, route number, position)
    for k, route in enumerate(routes):
        seq = [DEPOT] + route + [DEPOT]
        for pos in range(len(route) + 1):
            before, after = seq[pos], seq[pos + 1]
            extra = inst.miles(before, stop) + inst.miles(stop, after) - inst.miles(before, after)
            spots.append((extra, k, pos))
    spots.sort()
    for _extra, k, pos in spots:            # cheapest first; stop at the first legal one
        if rng.random() < skip_chance:
            continue
        candidate = routes[k][:pos] + [stop] + routes[k][pos:]
        if ev.is_legal(candidate):
            routes[k] = candidate
            return
    routes.append([stop])


def _recreate(ev: Evaluator, routes: list[Route], removed: list[int], rng: random.Random,
              skip_chance: float) -> list[Route]:
    """Put the removed stops back, in a random, biggest-first or farthest-first order."""
    inst = ev.inst
    order = rng.randrange(3)
    if order == 0:
        rng.shuffle(removed)
    elif order == 1:
        removed.sort(key=lambda o: -inst.orders[o].cube)
    else:
        removed.sort(key=lambda o: -inst.miles(DEPOT, o))
    for stop in removed:
        _insert(ev, routes, stop, rng, skip_chance)
    return routes


def ruin_recreate(ev: Evaluator, routes: list[Route], rounds: int = 3000, route_worth_miles: float = 50,
                  seed: int = 0, temp_start: float = 10.0, temp_end: float = 0.5, max_remove: int = 12,
                  blink: float = 0.02, log: list | None = None) -> list[Route]:
    """Run the annealing from `routes` and return the best routes found.

    Temperatures are in miles: at temperature T a plan that is d miles worse is
    kept with chance exp(-d / T). T falls evenly (on a log scale) from
    temp_start to temp_end. `blink` is the chance of skipping a spot when
    putting a stop back. If `log` is a list, one row per round is added to it.
    """
    rng = random.Random(seed)
    current = [list(r) for r in routes]
    current_cost = plan_cost(ev, current, route_worth_miles)
    best, best_cost = current, current_cost
    for i in range(rounds):
        temp = temp_start * (temp_end / temp_start) ** (i / max(1, rounds - 1))
        candidate, removed = _ruin(ev, current, rng, max_remove)
        candidate = _recreate(ev, candidate, removed, rng, blink)
        candidate_cost = plan_cost(ev, candidate, route_worth_miles)
        # A better plan is always kept; only a worse one draws a random number.
        accepted = (candidate_cost < current_cost - 1e-9 or
                    rng.random() < math.exp(-(candidate_cost - current_cost) / temp))
        if accepted:
            current, current_cost = candidate, candidate_cost
            if candidate_cost < best_cost - 1e-9:
                best, best_cost = [list(r) for r in candidate], candidate_cost
        if log is not None:
            log.append({"seed": seed, "round": i + 1, "temperature_miles": temp,
                        "current_cost": current_cost, "best_cost": best_cost, "accepted": accepted})
    return best
