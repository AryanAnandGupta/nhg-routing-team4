"""Check routes against the rules, the same way Solution_Check.xlsm does.

The idea in plain words:
  * The truck leaves the DC just in time to reach its first store at 8:00,
    so a driver never waits.
  * From 8:00 the clock moves by driving between stores and unloading.
  * Every store must be finished by 18:00. Up to the LAST store the driver may
    not pass 11 h driving or 14 h on duty (duty = the drive out + store time).
    The checker's macro would put a 10 h rest before a store that breaks one of
    these. That pushes the delivery to the next day, and its day check fails.
    So in a valid route every store is served on its own day, with no rest.
  * On the drive home there is no limit. If 11 h / 14 h would be passed, the
    driver rests 10 h on the way (sleeper cab) and gets home the next day.
    Rules(rest_on_way_home=False) turns this off for the stricter reading.
Time only moves forward, so checking the totals at the last store is enough.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from .config import DEPOT, RULES, VAN, Plan, Route, Rules, Vehicle
from .data import Instance

EPS = 1e-9   # allow for tiny rounding errors when comparing hours

# Readable names of the four limits. They appear in problem lists and in the
# tightest_rule column of the output files.
SPACE = "van space"
TRUCK_SPACE = "truck space"   # the same space limit, on a straight truck (M2)
CLOSE = "18:00 close"
DUTY = "duty 14 h"
DRIVING = "driving 11 h"


def space_name(vehicle: Vehicle) -> str:
    """Name of the space limit for this vehicle: "van space" or "truck space"."""
    return SPACE if vehicle.name == VAN.name else TRUCK_SPACE


def unload_hours(cube: float, vehicle: Vehicle = VAN, rules: Rules = RULES) -> float:
    """Unloading time of one order, in hours.

    Default ("max"): whichever is bigger, the 30-minute minimum or rate x cube.
    "plus" (stricter reading): 30 minutes + rate x cube.
    """
    if rules.unload_rule == "plus":
        return (vehicle.min_unload_min + vehicle.unload_min_per_ft3 * cube) / 60.0
    return max(vehicle.min_unload_min, vehicle.unload_min_per_ft3 * cube) / 60.0


class _Totals(NamedTuple):
    """Raw totals of one route, before any rule is applied."""
    cube: float          # ft3 on the truck
    first_leg_h: float   # driving from the DC to the first store
    store_h: float       # hours from 8:00 until the last store is done (driving between stores + unloading)
    between_h: float     # driving between stores only
    unload_h: float      # unloading only
    back_h: float        # driving from the last store back to the DC
    miles: float         # whole route, DC to DC


def _measure(inst: Instance, route: Route, vehicle: Vehicle, rules: Rules) -> _Totals:
    """Follow one route from the DC and back, adding up miles, hours and cube."""
    speed = rules.speed_mph
    first_leg_h = inst.miles(DEPOT, route[0]) / speed
    miles = inst.miles(DEPOT, route[0])
    store_h = 0.0
    between_h = 0.0
    unload_h = 0.0
    cube = 0.0
    prev = route[0]
    for k, stop in enumerate(route):
        if k:                                   # drive here from the previous store
            leg = inst.miles(prev, stop)
            miles += leg
            store_h += leg / speed
            between_h += leg / speed
        order_cube = inst.orders[stop].cube
        unload = unload_hours(order_cube, vehicle, rules)
        store_h += unload
        unload_h += unload
        cube += order_cube
        prev = stop
    back_miles = inst.miles(prev, DEPOT)
    miles += back_miles
    return _Totals(cube, first_leg_h, store_h, between_h, unload_h, back_miles / speed, miles)


def _broken_rules(t: _Totals, vehicle: Vehicle, rules: Rules) -> list[str]:
    """Names of the limits this route breaks (an empty list = legal)."""
    broken = []
    if t.cube > vehicle.capacity_ft3 + EPS:
        broken.append(space_name(vehicle))
    if t.store_h > rules.store_window_h + EPS:
        broken.append(CLOSE)
    if t.first_leg_h + t.between_h > rules.max_drive_h + EPS:
        broken.append(DRIVING)
    if t.first_leg_h + t.store_h > rules.max_duty_h + EPS:
        broken.append(DUTY)
    if not rules.rest_on_way_home:            # stricter reading: limits also cover the drive home
        if t.first_leg_h + t.between_h + t.back_h > rules.max_drive_h + EPS:
            broken.append(DRIVING + " incl. drive home")
        if t.first_leg_h + t.store_h + t.back_h > rules.max_duty_h + EPS:
            broken.append(DUTY + " incl. drive home")
    return broken


def quick_check(inst: Instance, route: Route, vehicle: Vehicle = VAN,
                rules: Rules = RULES) -> tuple[bool, float]:
    """Fast check used inside the search loops: (is it legal?, miles).
    An empty route is legal and costs 0 miles."""
    if not route:
        return True, 0
    totals = _measure(inst, route, vehicle, rules)
    return not _broken_rules(totals, vehicle, rules), totals.miles


@dataclass
class RouteCheck:
    """Everything a report needs to know about one route.

    Clock times are hours after midnight of the delivery day
    (10.5 = 10:30; 30.5 = 6:30 the next morning).
    """
    ok: bool
    problems: list[str]
    stops: int
    miles: float
    load_ft3: float
    fill: float                       # share of the truck used (0-1)
    leave_dc_h: float                 # clock time the truck leaves the DC
    first_store_h: float              # clock time at the first store (always 8:00)
    last_store_done_h: float          # clock time the last store is finished (limit 18:00)
    back_at_dc_h: float               # clock time back at the DC (over 24 = next day)
    rest_on_way_home: bool            # does the driver rest 10 h on the drive home?
    store_hours_used: float           # 8:00 -> last store done (limit 10 h)
    duty_at_last_store_h: float       # drive out + store time (limit 14 h)
    driving_at_last_store_h: float    # drive out + driving between stores (limit 11 h)
    drive_home_h: float               # last store -> DC
    unload_h: float                   # total unloading time
    duty_incl_drive_home_h: float     # information only: duty if the driver drove straight home
    driving_incl_drive_home_h: float  # information only: all driving on the route
    tightest_rule: str                # the limit with the least room left
    room_left: dict = field(default_factory=dict)   # unused share of each limit (0-1)


def check_route(inst: Instance, route: Route, vehicle: Vehicle = VAN,
                rules: Rules = RULES) -> RouteCheck:
    """Full check of one (non-empty) route, with everything a report needs."""
    days = {inst.orders[o].day for o in route}
    t = _measure(inst, route, vehicle, rules)
    problems = _broken_rules(t, vehicle, rules)
    if len(days) > 1:
        problems.append("mixed days")
    window_h = rules.store_window_h
    driving_at_last = t.first_leg_h + t.between_h
    duty_at_last = t.first_leg_h + t.store_h
    # The macro adds a 10 h rest before the drive home if that drive would pass 11 h or 14 h.
    rests = (driving_at_last + t.back_h > rules.max_drive_h + EPS or
             duty_at_last + t.back_h > rules.max_duty_h + EPS)
    # Share of each limit still unused. The order matters only for ties (first one wins).
    room_left = {
        space_name(vehicle): (vehicle.capacity_ft3 - t.cube) / vehicle.capacity_ft3,
        CLOSE: (window_h - t.store_h) / window_h,
        DUTY: (rules.max_duty_h - duty_at_last) / rules.max_duty_h,
        DRIVING: (rules.max_drive_h - driving_at_last) / rules.max_drive_h,
    }
    return RouteCheck(
        ok=not problems,
        problems=problems,
        stops=len(route),
        miles=t.miles,
        load_ft3=t.cube,
        fill=t.cube / vehicle.capacity_ft3,
        leave_dc_h=rules.open_hour - t.first_leg_h,
        first_store_h=rules.open_hour,
        last_store_done_h=rules.open_hour + t.store_h,
        back_at_dc_h=rules.open_hour + t.store_h + t.back_h + (rules.rest_h if rests else 0.0),
        rest_on_way_home=rests,
        store_hours_used=t.store_h,
        duty_at_last_store_h=duty_at_last,
        driving_at_last_store_h=driving_at_last,
        drive_home_h=t.back_h,
        unload_h=t.unload_h,
        duty_incl_drive_home_h=duty_at_last + t.back_h,
        driving_incl_drive_home_h=driving_at_last + t.back_h,
        tightest_rule=min(room_left, key=room_left.get),
        room_left=room_left,
    )


def check_plan(inst: Instance, plan: Plan, vehicle: Vehicle = VAN, rules: Rules = RULES,
               require_all_orders: bool = True) -> list[str]:
    """Check a whole week. Returns a list of problems (empty = valid).

    require_all_orders=False skips the "every order delivered" check, for runs
    that only cover some of the days.
    """
    problems = []
    served = []
    for day, routes in plan.items():
        for n, route in enumerate(routes, 1):
            if not route:
                problems.append(f"{day} route {n}: empty")
                continue
            wrong_day = [o for o in route if inst.orders[o].day != day]
            if wrong_day:
                problems.append(f"{day} route {n}: orders from another day {wrong_day}")
            result = check_route(inst, route, vehicle, rules)
            if not result.ok:
                problems.append(f"{day} route {n}: breaks {result.problems}")
            served += route
    missing = set(inst.orders) - set(served)
    repeats = len(served) - len(set(served))
    if missing and require_all_orders:
        problems.append(f"orders not delivered: {sorted(missing)}")
    if repeats:
        problems.append(f"{repeats} orders delivered twice")
    return problems


def driver_schedule(inst: Instance, route: Route, vehicle: Vehicle = VAN,
                    rules: Rules = RULES) -> list[dict]:
    """Stop-by-stop timeline of one route, as a list of rows (dicts).

    event is "leave DC", "store", "rest" or "back at DC". Clock times are hours
    after midnight of the delivery day. A route that rests on the way home gets
    a "rest" row: the driver drives home until the 11 h or 14 h limit is reached,
    rests 10 h, then drives the rest of the way (the checker's macro handles a
    limit reached before a store the same way). The checker only adds 10 h to
    the arrival time, so the arrival at the DC is the same either way.
    After a 10 h rest the driving and duty counters start again from 0.
    """
    speed = rules.speed_mph
    check = check_route(inst, route, vehicle, rules)
    rows = [dict(event="leave DC", stop_no=0, order_id=DEPOT, city=inst.city(DEPOT),
                 arrive_h=None, unload_min=0, depart_h=check.leave_dc_h, leg_miles=0,
                 driving_so_far_h=0.0, duty_so_far_h=0.0)]
    clock, driving, duty, prev = check.leave_dc_h, 0.0, 0.0, DEPOT
    for stop_no, order_id in enumerate(route, 1):
        leg = inst.miles(prev, order_id)
        clock += leg / speed
        driving += leg / speed
        duty += leg / speed
        unload = unload_hours(inst.orders[order_id].cube, vehicle, rules)
        rows.append(dict(event="store", stop_no=stop_no, order_id=order_id, city=inst.city(order_id),
                         arrive_h=clock, unload_min=unload * 60, depart_h=clock + unload, leg_miles=leg,
                         driving_so_far_h=driving, duty_so_far_h=duty + unload))
        clock += unload
        duty += unload
        prev = order_id

    home_leg = inst.miles(prev, DEPOT)
    home_leg_h = home_leg / speed
    if check.rest_on_way_home:
        before_rest_h = min(rules.max_drive_h - driving, rules.max_duty_h - duty)
        before_rest_h = max(0.0, min(before_rest_h, home_leg_h))   # stay within the last leg
        rows.append(dict(event="rest", stop_no="", order_id="", city="on the road home",
                         arrive_h=clock + before_rest_h, unload_min="",
                         depart_h=clock + before_rest_h + rules.rest_h, leg_miles=before_rest_h * speed,
                         driving_so_far_h=driving + before_rest_h, duty_so_far_h=duty + before_rest_h))
        driving = duty = 0.0                     # counters restart after the 10 h rest
        home_leg_h -= before_rest_h
        home_leg -= before_rest_h * speed
    rows.append(dict(event="back at DC", stop_no=len(route) + 1, order_id=DEPOT, city=inst.city(DEPOT),
                     arrive_h=check.back_at_dc_h, unload_min=0, depart_h=None, leg_miles=home_leg,
                     driving_so_far_h=driving + home_leg_h, duty_so_far_h=duty + home_leg_h))
    return rows
