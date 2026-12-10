"""Ground truth (brief, Appendix A.2): the best possible stop order for one route.

Stops at the same zip are kept together (the miles between them are 0), so a
route with 18 stops in 6 zips only needs the best order of 6 places. This uses
dynamic programming (Held-Karp), which looks at every order without listing
them one by one.

The answer ignores the time rules, so it is a LOWER LIMIT: no legal order of
these stops can be shorter. If it equals our route's miles, our order is the best.
"""
from __future__ import annotations

from .config import DEPOT, Route
from .data import Instance


def best_order(inst: Instance, route: Route) -> tuple[float, Route]:
    """Returns (fewest possible miles, the stop order that achieves them)."""
    stops_at = {}                                  # zip -> the route's orders at that zip
    for o in route:
        stops_at.setdefault(inst.orders[o].zip, []).append(o)
    places = list(stops_at)
    stand_in = [stops_at[z][0] for z in places]   # one order id stands in for each zip
    n = len(places)

    # cost[(set of places visited, last place)] = (miles so far, place before it)
    # A set of places is stored as bits: bit i is 1 if place i was visited.
    cost = {(1 << i, i): (inst.miles(DEPOT, stand_in[i]), None) for i in range(n)}
    for visited in range(1, 1 << n):
        for last in range(n):
            if (visited, last) not in cost:
                continue
            so_far = cost[(visited, last)][0]
            for nxt in range(n):
                if visited & (1 << nxt):
                    continue
                key = (visited | (1 << nxt), nxt)
                miles = so_far + inst.miles(stand_in[last], stand_in[nxt])
                if key not in cost or miles < cost[key][0]:
                    cost[key] = (miles, last)

    everyone = (1 << n) - 1
    best_miles, last = min((cost[(everyone, l)][0] + inst.miles(stand_in[l], DEPOT), l) for l in range(n))
    # Walk back from the last place to recover the order.
    order, visited = [], everyone
    while last is not None:
        order.append(last)
        before = cost[(visited, last)][1]
        visited ^= 1 << last
        last = before
    order.reverse()
    return best_miles, [o for i in order for o in stops_at[places[i]]]
