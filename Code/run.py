"""One command that reproduces every number we report.

    python run.py                      # whole week, vans, every step of the ladder (about 1.5 min)
    python run.py --days Mon Tue       # only some days
    python run.py --route-worth 0      # never accept extra miles to drop a route
    python run.py --rounds 0           # skip step 7
    python run.py --no-rest-home --unload plus --out results/sensitivity/both_strict

Writes results/ (see "Outputs" and "Column guide" in README.md) and prints the table.
"""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

from nhg import DAYS, RULES, VEHICLES, __version__, check_plan, check_route, load
from nhg.exact import best_order
from nhg.report import (plan_stats, write_checker_list, write_iteration_logs, write_plan,
                        write_results, write_schedules)
from nhg.solve import ladder

HERE = Path(__file__).resolve().parent


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="NHG weekly routing (M1: vans)")
    p.add_argument("--data", default=str(HERE.parent / "Data"),
                   help="folder with deliveries.xlsx and distances.xlsx")
    p.add_argument("--days", nargs="+", default=list(DAYS), choices=DAYS)
    p.add_argument("--truck", default="van", choices=sorted(VEHICLES))
    p.add_argument("--speed", type=float, default=RULES.speed_mph)
    p.add_argument("--route-worth", type=float, default=50,
                   help="extra miles we accept to remove one whole route (default 50)")
    p.add_argument("--no-rest-home", action="store_true",
                   help="stricter reading: every route must be home within 11 h driving / 14 h duty")
    p.add_argument("--unload", default=RULES.unload_rule, choices=["max", "plus"],
                   help="max = whichever is bigger (case + checker); plus = 30 min + rate x cube")
    p.add_argument("--rounds", type=int, default=1000,
                   help="step 7: ruin-and-recreate rounds per seed per day (0 = skip step 7)")
    p.add_argument("--seeds", type=int, default=5, help="step 7: fixed seeds per day; the best is kept")
    p.add_argument("--out", default=str(HERE / "results"), help="folder for the output files")
    return p.parse_args(argv)


def print_table(steps, stats, best_i, gap_miles, out) -> None:
    """The benchmark table on screen (the same numbers as benchmark.csv)."""
    w = max(len(s.method) for s in steps)
    print(f"Step  {'Method':{w}}  Routes   Miles  Change  Vans at once  Overnight  Avg fill  Run time (s)")
    previous = None
    for s, st in zip(steps, stats):
        diff = None if previous is None else st["miles"] - previous
        change = "" if diff is None else (f"{diff:+,}" if diff else "0")
        print(f"{s.number:4d}  {s.method:{w}}  {st['routes']:6d}  {st['miles']:6,}  {change:>6}  "
              f"{st['vans_at_once']:12d}  {st['overnight_routes']:9d}  {st['avg_fill']:8.0%}  {s.seconds:12.2f}")
        previous = st["miles"]
    b = stats[best_i]
    tight = ", ".join(f"{name} {n}" for name, n in sorted(b["tightest"].items(), key=lambda kv: -kv[1]))
    print(f"\nBest: step {steps[best_i].number} ({steps[best_i].method}): {b['routes']} routes, "
          f"{b['miles']:,} miles, {b['vans_at_once']} vans at once ({b['sleeper_cabs_at_once']} sleeper cabs), "
          f"{b['overnight_routes']} overnight routes. Tightest rule (routes): {tight}")
    print(f"A perfect stop order inside each best route would save at most {gap_miles:.0f} miles in total.")
    print(f"Files written to {out}")


def main(argv=None) -> None:
    a = parse_args(argv)
    inst = load(a.data)
    vehicle = VEHICLES[a.truck]
    rules = replace(RULES, speed_mph=a.speed, rest_on_way_home=not a.no_rest_home, unload_rule=a.unload)
    out = Path(a.out)
    (out / "plans").mkdir(parents=True, exist_ok=True)

    print(f"NHG routing engine v{__version__}")
    print(f"{len(inst.orders)} orders, days {' '.join(a.days)}, truck {vehicle.name}\n")
    steps = ladder(inst, a.days, vehicle, rules, a.route_worth, a.rounds, a.seeds)

    # Check every step's plan with the full rule check before writing anything about it.
    all_days = a.days == list(DAYS)   # a partial week leaves the other days' orders out on purpose
    stats = []
    for s in steps:
        problems = check_plan(inst, s.plan, vehicle, rules, require_all_orders=all_days)
        if problems:
            sys.exit(f"Step {s.number} ({s.method}) produced an invalid plan: {problems[:3]}")
        stats.append(plan_stats(inst, s.plan, vehicle, rules))
        # every attempt gets the same outputs as the final plan: routes, driver schedules, checker list
        write_plan(inst, s.plan, out / "plans" / f"{s.number}_plan.csv", vehicle, rules)
        write_schedules(inst, s.plan, out / "plans" / f"{s.number}_driver_schedules.csv", vehicle, rules)
        write_checker_list(s.plan, out / "plans" / f"{s.number}_checker_paste.txt")

    write_results(steps, stats, out, vehicle, rules, a.route_worth)
    write_iteration_logs(steps, out)

    # Best plan = fewest miles (ties: fewest routes, then the earlier step).
    best_i = min(range(len(steps)), key=lambda i: (stats[i]["miles"], stats[i]["routes"]))
    best = steps[best_i].plan
    write_plan(inst, best, out / "best_plan.csv", vehicle, rules)
    write_schedules(inst, best, out / "best_driver_schedules.csv", vehicle, rules)
    write_checker_list(best, out / "best_checker_paste.txt")

    # Ground truth: how much could a perfect stop order save on each best route?
    gap_miles = sum(check_route(inst, r, vehicle, rules).miles - best_order(inst, r)[0]
                    for d in best for r in best[d])
    print_table(steps, stats, best_i, gap_miles, out)


if __name__ == "__main__":
    main()
