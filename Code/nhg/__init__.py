"""NHG routing engine (IE 7200, Team 4).

Builds NHG's weekly delivery routes from the Wilmington DC with as few road
miles as possible, while every route passes the rules of Solution_Check.xlsm.

    from nhg import load, VAN, RULES
    from nhg.solve import ladder
    inst = load()                         # reads ../Data
    steps = ladder(inst, days=("Mon",))   # any days, vehicle and rules

Modules, in the order the data flows:
    config     trucks, rules, days, depot (all settings live here)
    data       reads deliveries.xlsx and distances.xlsx
    rules      checks a route the way the checker's macro does; driver schedule
    evaluator  remembers route checks so the search runs fast
    build      steps 1-3: greedy, savings
    improve    steps 4-6: empty routes, relocate, 2-opt, 3-opt, cross-route moves
    search     step 7: ruin and recreate with simulated annealing
    solve      runs the seven steps (the method ladder) and keeps their logs
    exact      best possible stop order of one route (ground truth)
    report     writes the CSV and Markdown outputs
"""
__version__ = "0.3.0"   # code base v0.3: M1 + M2 + M3

from .config import DAYS, DEPOT, DEPOT_ZIP, RULES, SMALL_TRUCK, STRAIGHT_TRUCK, VAN, VEHICLES, Rules, Vehicle
from .data import load
from .rules import check_plan, check_route, driver_schedule, unload_hours

__all__ = ["__version__", "DAYS", "DEPOT", "DEPOT_ZIP", "RULES", "SMALL_TRUCK", "STRAIGHT_TRUCK", "VAN", "VEHICLES", "Rules", "Vehicle",
           "load", "check_plan", "check_route", "driver_schedule", "unload_hours"]
