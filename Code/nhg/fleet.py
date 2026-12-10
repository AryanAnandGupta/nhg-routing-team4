"""M2: a mixed fleet of vans and straight trucks.

The idea in plain words:
  * Some orders must go on a straight truck (tight dock). Which ones is decided
    by st_orders(): "order" follows the 'ST required?' flag order by order
    (the default, and the only reading every order can live with), "store"
    puts every order of a flagged store on a straight truck, except orders
    too big for one (those are listed as exceptions).
  * A route's truck follows from what is on it: a route with at least one
    straight-truck order is a straight-truck route, every other route is a van.
    So unflagged orders CAN ride on a straight truck (that is how the solver
    assigns truck types to orders), and nothing else in the search changes.
  * A van is never worse than a straight truck for one route (more room,
    faster unloading), so a route with no flagged order always takes a van.
    Swapping such a route onto a straight truck changes no miles; it only
    matters for the lease bill, see fleet_options().
"""
from __future__ import annotations

import copy
from dataclasses import replace

from .config import DAYS, RULES, STRAIGHT_TRUCK, VAN, Plan, Route, Rules, Vehicle
from .data import Instance
from .report import _peak
from .rules import check_route, quick_check


def st_orders(inst: Instance, rule: str = "order", truck: Vehicle = STRAIGHT_TRUCK) -> tuple[set[int], list[int]]:
    """Order ids that must go on a straight truck, and the exceptions.

    rule "order": the flag, order by order. No exceptions.
    rule "store": every order of a store that has any flag. Orders bigger than
    the straight truck cannot follow that rule; they stay on a van and are
    returned as exceptions.
    """
    flagged = {o.id for o in inst.orders.values() if o.needs_small_truck}
    if rule == "order":
        return flagged, []
    if rule != "store":
        raise ValueError(f"unknown rule {rule!r}")
    stores = {inst.orders[i].zip for i in flagged}
    at_stores = {o.id for o in inst.orders.values() if o.zip in stores}
    too_big = sorted(i for i in at_stores if inst.orders[i].cube > truck.capacity_ft3)
    return at_stores - set(too_big), too_big


def with_st_rule(inst: Instance, rule: str = "order") -> tuple[Instance, list[int]]:
    """A copy of inst whose needs_small_truck follows the chosen rule."""
    must, exceptions = st_orders(inst, rule)
    new = copy.copy(inst)
    new.orders = {i: replace(o, needs_small_truck=i in must) for i, o in inst.orders.items()}
    return new, exceptions


class MixedEvaluator:
    """Same interface as evaluator.Evaluator, but the truck depends on the route.

    rules_by_truck lets the straight truck have its own rules, e.g. no sleeper
    cab: {"straight_truck": replace(RULES, rest_on_way_home=False)}.
    """

    MAX_REMEMBERED = 500_000

    def __init__(self, inst: Instance, van: Vehicle = VAN, truck: Vehicle = STRAIGHT_TRUCK,
                 rules: Rules = RULES, rules_by_truck: dict | None = None):
        self.inst, self.van, self.truck, self.rules = inst, van, truck, rules
        self.rules_by_truck = rules_by_truck or {}
        self._memory = {}

    def vehicle_for(self, route: Route) -> Vehicle:
        """Straight truck if any order on the route needs one, else van."""
        orders = self.inst.orders
        return self.truck if any(orders[o].needs_small_truck for o in route) else self.van

    def rules_for(self, vehicle: Vehicle) -> Rules:
        return self.rules_by_truck.get(vehicle.name, self.rules)

    def legal_and_miles(self, route: Route) -> tuple[bool, float]:
        key = tuple(route)
        if key not in self._memory:
            if len(self._memory) > self.MAX_REMEMBERED:
                self._memory.clear()
            v = self.vehicle_for(route)
            self._memory[key] = quick_check(self.inst, route, v, self.rules_for(v))
        return self._memory[key]

    def is_legal(self, route: Route) -> bool:
        return self.legal_and_miles(route)[0]

    def miles(self, route: Route) -> float:
        return self.legal_and_miles(route)[1]

    def total_miles(self, routes: list[Route]) -> float:
        return sum(self.miles(r) for r in routes)


def check_plan_mixed(ev: MixedEvaluator, plan: Plan, require_all_orders: bool = True) -> list[str]:
    """Full check of a mixed-fleet week. Returns a list of problems (empty = valid)."""
    inst = ev.inst
    problems, served = [], []
    for day, routes in plan.items():
        for n, route in enumerate(routes, 1):
            if not route:
                problems.append(f"{day} route {n}: empty")
                continue
            wrong_day = [o for o in route if inst.orders[o].day != day]
            if wrong_day:
                problems.append(f"{day} route {n}: orders from another day {wrong_day}")
            v = ev.vehicle_for(route)
            needs_st = [o for o in route if inst.orders[o].needs_small_truck]
            if needs_st and v.name != ev.truck.name:
                problems.append(f"{day} route {n}: straight-truck orders on a van {needs_st}")
            result = check_route(inst, route, v, ev.rules_for(v))
            if not result.ok:
                problems.append(f"{day} route {n} ({v.name}): breaks {result.problems}")
            served += route
    missing = set(inst.orders) - set(served)
    if missing and require_all_orders:
        problems.append(f"orders not delivered: {sorted(missing)}")
    if len(served) != len(set(served)):
        problems.append(f"{len(served) - len(set(served))} orders delivered twice")
    return problems


def route_rows(ev: MixedEvaluator, plan: Plan, truck_of: dict | None = None) -> list[tuple]:
    """(day, route, vehicle, RouteCheck) for every route.
    truck_of: optional {(day, route index): Vehicle} to override the default truck."""
    rows = []
    for day in plan:
        for k, r in enumerate(plan[day]):
            v = (truck_of or {}).get((day, k)) or ev.vehicle_for(r)
            rows.append((day, r, v, check_route(ev.inst, r, v, ev.rules_for(v))))
    return rows


def plan_stats_mixed(ev: MixedEvaluator, plan: Plan, truck_of: dict | None = None) -> dict:
    """Week totals of a mixed-fleet plan: miles, trucks of each type needed at once, fill."""
    rows = route_rows(ev, plan, truck_of)
    day_index = {d: i for i, d in enumerate(DAYS)}

    def out(day, c):
        return (day_index[day] * 24 + c.leave_dc_h, day_index[day] * 24 + c.back_at_dc_h)

    stats = {"routes": len(rows), "miles": sum(c.miles for *_, c in rows),
             "routes_by_day": {d: len(plan[d]) for d in plan},
             "miles_by_day": {d: sum(c.miles for day, _, _, c in rows if day == d) for d in plan},
             "cube_by_day": {d: sum(c.load_ft3 for day, _, _, c in rows if day == d) for d in plan},
             "overnight_routes": sum(c.rest_on_way_home for *_, c in rows),
             "all_legal": all(c.ok for *_, c in rows)}
    total_load = total_room = 0.0
    tightest = {}
    for name in (ev.van.name, ev.truck.name):
        mine = [(d, c) for d, _, v, c in rows if v.name == name]
        stats[f"{name}_routes"] = len(mine)
        stats[f"{name}_at_once"] = _peak([out(d, c) for d, c in mine])
        stats[f"{name}_sleepers_at_once"] = _peak([out(d, c) for d, c in mine if c.rest_on_way_home])
        load = sum(c.load_ft3 for _, c in mine)
        cap = (ev.van if name == ev.van.name else ev.truck).capacity_ft3
        stats[f"{name}_fill"] = load / (cap * len(mine)) if mine else 0.0
        total_load += load
        total_room += cap * len(mine)
    for *_, c in rows:
        tightest[c.tightest_rule] = tightest.get(c.tightest_rule, 0) + 1
    stats["avg_fill"] = total_load / total_room if total_room else 0.0
    stats["trucks_at_once"] = stats[f"{ev.van.name}_at_once"] + stats[f"{ev.truck.name}_at_once"]
    stats["tightest"] = tightest
    return stats


def fleet_options(ev: MixedEvaluator, plan: Plan) -> list[dict]:
    """Ways to put the SAME routes (same miles) on trucks, for the lease decision.

    "as solved": straight trucks only where an order needs one.
    "downsize": also every van route that would still be legal on a straight
    truck (fewer vans, more straight trucks). Lease prices decide which is cheaper.
    """
    downsize = {}
    for day in plan:
        for k, r in enumerate(plan[day]):
            if ev.vehicle_for(r).name == ev.van.name:
                ok, _ = quick_check(ev.inst, r, ev.truck, ev.rules_for(ev.truck))
                if ok:
                    downsize[(day, k)] = ev.truck
    out = []
    for label, truck_of in (("as solved", None), ("downsize where it fits", downsize)):
        s = plan_stats_mixed(ev, plan, truck_of)
        out.append({"option": label, "vans": s[f"{ev.van.name}_at_once"],
                    "straight_trucks": s[f"{ev.truck.name}_at_once"],
                    "van_routes": s[f"{ev.van.name}_routes"], "st_routes": s[f"{ev.truck.name}_routes"],
                    "miles": s["miles"], "avg_fill": s["avg_fill"]})
    return out
