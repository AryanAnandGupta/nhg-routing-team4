"""Steps 1-3: build a first plan for one day from scratch.

Each function takes the order ids of ONE day and returns a list of routes.
A route is a list of order ids in visiting order (the DC is implied at both ends).
Every route these functions return passes all the rules.
"""
from __future__ import annotations

from .config import DEPOT, Route
from .evaluator import Evaluator


# ---------- steps 1 and 2: greedy ----------

def greedy(ev: Evaluator, order_ids: list[int], start_with: str = "nearest") -> list[Route]:
    """Start each route at the nearest (or farthest) open order, then keep adding
    whichever open order is closest to the last stop, as long as the route stays
    legal. When nothing more fits, start a new route.

    start_with: "nearest" (step 1) or "farthest" (step 2).
    """
    inst = ev.inst
    open_orders = sorted(order_ids)
    routes = []
    while open_orders:
        pick = min if start_with == "nearest" else max
        start = pick(open_orders, key=lambda o: inst.miles(DEPOT, o))
        route = [start]
        open_orders.remove(start)
        while True:
            nxt = _closest_that_fits(ev, route, open_orders)
            if nxt is None:
                break                 # nothing else fits on this truck
            route.append(nxt)
            open_orders.remove(nxt)
        routes.append(route)
    return routes


def _closest_that_fits(ev: Evaluator, route: Route, open_orders: list[int]) -> int | None:
    """The open order closest to the route's last stop that keeps the route legal."""
    last = route[-1]
    for candidate in sorted(open_orders, key=lambda o: ev.inst.miles(last, o)):
        if ev.is_legal(route + [candidate]):
            return candidate
    return None


# ---------- step 3: savings (Clarke-Wright) ----------

def savings(ev: Evaluator, order_ids: list[int]) -> list[Route]:
    """Clarke-Wright savings.

    Start with every order on its own round trip from the DC. Joining the route
    that ends at i with the route that starts at j saves
        s(i, j) = d(DC, i) + d(DC, j) - d(i, j)  miles.
    Go through the pairs from the biggest saving down, and join two routes
    whenever i and j are at their ends and the joined route is still legal.
    """
    route_of = {o: o for o in order_ids}     # which route each order is on (keyed by a route id)
    routes = {o: [o] for o in order_ids}

    for saving, i, j in _savings_list(ev, order_ids):
        if saving <= 0:
            break                             # the rest of the list saves nothing
        ri, rj = route_of[i], route_of[j]
        if ri == rj:
            continue                          # already on the same route
        joined = _join(ev, routes[ri], routes[rj], i, j)
        if joined is None:
            continue
        del routes[rj]
        routes[ri] = joined
        for o in joined:
            route_of[o] = ri

    return [_cheaper_direction(ev, r) for r in routes.values()]


def _savings_list(ev: Evaluator, order_ids: list[int]) -> list[tuple[float, int, int]]:
    """Every pair (saving, i, j) with i < j, biggest saving first."""
    inst = ev.inst
    pairs = []
    for i in order_ids:
        for j in order_ids:
            if i < j:
                saving = inst.miles(DEPOT, i) + inst.miles(DEPOT, j) - inst.miles(i, j)
                pairs.append((saving, i, j))
    pairs.sort(reverse=True)
    return pairs


def _join(ev: Evaluator, a: Route, b: Route, i: int, j: int) -> Route | None:
    """Join route a (ending at i) to route b (starting at j).
    Returns the cheaper legal direction, or None if i or j is not at an end
    of its route or the joined route breaks a rule."""
    if i not in (a[0], a[-1]) or j not in (b[0], b[-1]):
        return None                          # i or j is in the middle of its route
    a = a if a[-1] == i else a[::-1]         # make a end with i
    b = b if b[0] == j else b[::-1]          # make b start with j
    best, best_miles = None, None
    for joined in (a + b, (a + b)[::-1]):    # the direction matters for the clock
        ok, miles = ev.legal_and_miles(joined)
        if ok and (best is None or miles < best_miles):
            best, best_miles = joined, miles
    return best


def _cheaper_direction(ev: Evaluator, route: Route) -> Route:
    """Drive the route forwards or backwards, whichever is legal and shorter."""
    forward_ok, forward_miles = ev.legal_and_miles(route)
    backward_ok, backward_miles = ev.legal_and_miles(route[::-1])
    if forward_ok and (not backward_ok or forward_miles <= backward_miles):
        return route
    return route[::-1]
