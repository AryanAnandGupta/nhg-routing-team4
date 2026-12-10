"""Steps 4-6: improve a day's routes with small moves.

Every move keeps all routes legal. Moves between routes are only taken when
they save more than half a mile, and moves inside a route only when they save
miles, so each loop always ends.

Most loops take the FIRST improving move they find, then start scanning again
from the top. The scan order decides which move is found first, so it is part
of the method: changing a loop order would change the results.

Each function takes an optional `log` list. When given, every accepted move is
added to it as {"move_type": ..., "miles_change": ...}. The log is only
written, never read, so it cannot change a decision.
"""
from __future__ import annotations

from .config import Route
from .evaluator import Evaluator

MIN_GAIN = 0.5   # a move between routes must save more than this many miles


def _record(log: list | None, move_type: str, miles_change: float) -> None:
    """Add one accepted move to the log (if we are logging)."""
    if log is not None:
        log.append({"move_type": move_type, "miles_change": miles_change})


# ---------- step 4: empty whole routes ----------

def drop_routes(ev: Evaluator, routes: list[Route], route_worth_miles: float,
                log: list | None = None) -> list[Route]:
    """Remove whole routes while that costs at most `route_worth_miles` extra miles.

    `route_worth_miles` is how many extra miles we accept to save one truck-day
    (the crews-vs-miles trade-off). Each round removes the route that is
    cheapest to empty (ties: the first route in the list).
    """
    routes = [list(r) for r in routes]
    while True:
        options = []
        for idx in range(len(routes)):
            result = _try_empty(ev, routes, idx)
            if result is not None and result[0] <= route_worth_miles:
                options.append((result[0], idx, result[1]))
        if not options:
            return routes
        extra_miles, _idx, routes = min(options, key=lambda t: (t[0], t[1]))
        _record(log, "empty route", extra_miles)


def _try_empty(ev: Evaluator, routes: list[Route], idx: int) -> tuple[float, list[Route]] | None:
    """Put every stop of routes[idx] into the other routes, each at its cheapest
    legal spot (biggest orders first, since they are the hardest to fit).
    Returns (extra miles, the other routes after the moves), or None if a stop
    fits nowhere."""
    others = [list(r) for k, r in enumerate(routes) if k != idx]
    added = 0
    for stop in sorted(routes[idx], key=lambda o: -ev.inst.orders[o].cube):
        best = None   # (extra miles, which route, new route)
        for k, route in enumerate(others):
            base = ev.miles(route)
            for pos in range(len(route) + 1):
                candidate = route[:pos] + [stop] + route[pos:]
                ok, miles = ev.legal_and_miles(candidate)
                if ok and (best is None or miles - base < best[0]):
                    best = (miles - base, k, candidate)
        if best is None:
            return None
        added += best[0]
        others[best[1]] = best[2]
    return added - ev.miles(routes[idx]), others


# ---------- steps 5 and 6: inside one route ----------

def two_opt(ev: Evaluator, route: Route, log: list | None = None) -> Route:
    """Reverse a piece of the route whenever that saves miles (cuts the route in 2 places).
    Keeps scanning after each improvement and repeats until a full pass finds none."""
    best, best_miles = list(route), ev.miles(route)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                ok, miles = ev.legal_and_miles(candidate)
                if ok and miles < best_miles:
                    _record(log, "2-opt", miles - best_miles)
                    best, best_miles, improved = candidate, miles, True
    return best


def three_opt(ev: Evaluator, route: Route, log: list | None = None) -> Route:
    """Cut the route in 3 places (pieces A|B|C|D) and try the 7 other ways to
    reconnect B and C: reversed, swapped, or both. Take the first that saves
    miles, then start again, until none does."""
    best, best_miles = list(route), ev.miles(route)
    while True:
        found = _first_three_opt(ev, best, best_miles)
        if found is None:
            return best
        candidate, miles = found
        _record(log, "3-opt", miles - best_miles)
        best, best_miles = candidate, miles


def _first_three_opt(ev: Evaluator, route: Route, route_miles: float) -> tuple[Route, float] | None:
    """The first legal 3-opt reconnection that is shorter, as (route, miles), or None."""
    n = len(route)
    for i in range(n):
        for j in range(i + 1, n + 1):
            for k in range(j + 1, n + 1):
                for candidate in _reconnections(route, i, j, k):
                    ok, miles = ev.legal_and_miles(candidate)
                    if ok and miles < route_miles:
                        return candidate, miles
    return None


def _reconnections(route: Route, i: int, j: int, k: int) -> tuple[Route, ...]:
    """The 7 new orders of A|B|C|D (cut at i, j, k), in a fixed order."""
    A, B, C, D = route[:i], route[i:j], route[j:k], route[k:]
    return (A + B[::-1] + C + D,
            A + B + C[::-1] + D,
            A + C + B + D,
            A + C[::-1] + B + D,
            A + C + B[::-1] + D,
            A + C[::-1] + B[::-1] + D,
            A + B[::-1] + C[::-1] + D)


# ---------- step 5: move one stop between routes ----------

def relocate(ev: Evaluator, routes: list[Route], log: list | None = None) -> list[Route]:
    """Move one stop to another route whenever that saves miles. Repeat until no move does."""
    routes = [list(r) for r in routes]
    while True:
        move = _first_relocate(ev, routes)
        if move is not None:
            a, b, new_a, new_b, miles_change = move
            routes[a], routes[b] = new_a, new_b
            _record(log, "relocate", miles_change)
        routes = [r for r in routes if r]      # drop a route that lost its last stop
        if move is None:
            return routes


def _first_relocate(ev: Evaluator, routes: list[Route]):
    """The first single-stop move that saves more than MIN_GAIN miles.
    Returns (from route, to route, new from-route, new to-route, miles change) or None."""
    for a in range(len(routes)):
        for idx in range(len(routes[a])):
            stop = routes[a][idx]
            rest = routes[a][:idx] + routes[a][idx + 1:]
            if not ev.is_legal(rest):
                continue
            saved = ev.miles(routes[a]) - ev.miles(rest)
            for b in range(len(routes)):
                if b == a:
                    continue
                base = ev.miles(routes[b])
                for pos in range(len(routes[b]) + 1):
                    candidate = routes[b][:pos] + [stop] + routes[b][pos:]
                    ok, miles = ev.legal_and_miles(candidate)
                    if ok and miles - base < saved - MIN_GAIN:
                        return a, b, rest, candidate, (miles - base) - saved
    return None


# ---------- step 6: moves between routes ----------

def _or_opt_move(ev: Evaluator, routes: list[Route]):
    """Move 1-3 stops in a row to another route (either direction).
    Returns (new routes, miles saved) for the first move found, or None."""
    for a in range(len(routes)):
        for length in (1, 2, 3):
            for i in range(len(routes[a]) - length + 1):
                piece = routes[a][i:i + length]
                rest = routes[a][:i] + routes[a][i + length:]
                if not ev.is_legal(rest):
                    continue
                saved = ev.miles(routes[a]) - ev.miles(rest)
                for b in range(len(routes)):
                    if b == a:
                        continue
                    base = ev.miles(routes[b])
                    for pos in range(len(routes[b]) + 1):
                        for oriented in (piece, piece[::-1]):
                            candidate = routes[b][:pos] + oriented + routes[b][pos:]
                            ok, miles = ev.legal_and_miles(candidate)
                            if ok and miles - base < saved - MIN_GAIN:
                                new_routes = list(routes)
                                new_routes[a], new_routes[b] = rest, candidate
                                return new_routes, saved - (miles - base)
    return None


def _swap_move(ev: Evaluator, routes: list[Route]):
    """Swap one stop of route a with one stop of route b.
    Returns (new routes, miles saved) for the first move found, or None."""
    for a in range(len(routes)):
        for b in range(a + 1, len(routes)):
            base = ev.miles(routes[a]) + ev.miles(routes[b])
            for i in range(len(routes[a])):
                for j in range(len(routes[b])):
                    new_a = routes[a][:i] + [routes[b][j]] + routes[a][i + 1:]
                    new_b = routes[b][:j] + [routes[a][i]] + routes[b][j + 1:]
                    gain = base - ev.miles(new_a) - ev.miles(new_b)
                    if gain > MIN_GAIN and ev.is_legal(new_a) and ev.is_legal(new_b):
                        new_routes = list(routes)
                        new_routes[a], new_routes[b] = new_a, new_b
                        return new_routes, gain
    return None


def _tail_move(ev: Evaluator, routes: list[Route]):
    """Swap the endings of two routes (2-opt*), straight or reversed.
    Returns (new routes, miles saved) for the first move found, or None."""
    for a in range(len(routes)):
        for b in range(a + 1, len(routes)):
            A, B = routes[a], routes[b]
            base = ev.miles(A) + ev.miles(B)
            for i in range(len(A) + 1):
                for j in range(len(B) + 1):
                    for new_a, new_b in ((A[:i] + B[j:], B[:j] + A[i:]),
                                         (A[:i] + B[:j][::-1], A[i:][::-1] + B[j:])):
                        gain = base - ev.miles(new_a) - ev.miles(new_b)
                        if gain > MIN_GAIN and ev.is_legal(new_a) and ev.is_legal(new_b):
                            new_routes = list(routes)
                            new_routes[a], new_routes[b] = new_a, new_b
                            return new_routes, gain
    return None


# Tried in this order: the cheapest kind of move to search comes first.
CROSS_ROUTE_MOVES = (("move 1-3 stops", _or_opt_move),
                     ("swap stops", _swap_move),
                     ("swap endings", _tail_move))


def cross_route(ev: Evaluator, routes: list[Route],
                log: list | None = None) -> tuple[list[Route], dict[str, float]]:
    """Keep applying the first move that saves miles, trying the cheapest kind
    of move first (move 1-3 stops, then swap stops, then swap endings), until
    none of them saves miles.
    Returns (routes, miles saved by each kind of move)."""
    routes = [list(r) for r in routes]
    saved = {name: 0.0 for name, _ in CROSS_ROUTE_MOVES}
    while True:
        found = _first_cross_route_move(ev, routes)
        if found is None:
            return routes, saved
        name, new_routes, gain = found
        routes = [r for r in new_routes if r]
        saved[name] += gain
        _record(log, name, -gain)


def _first_cross_route_move(ev: Evaluator, routes: list[Route]):
    """(move name, new routes, miles saved) for the first kind of move that finds one, or None."""
    for name, find_move in CROSS_ROUTE_MOVES:
        result = find_move(ev, routes)
        if result is not None:
            new_routes, gain = result
            return name, new_routes, gain
    return None
