"""A second, independent check of an M2 plan. It shares NO code with nhg/.

The Excel checker (Solution_Check.xlsm) only knows vans and the data's days,
so it cannot judge an M2 plan. This script replays every route minute by
minute from the raw Excel files and the case/brief wording:
  * 40 mph = 1.5 min per mile; first store reached at 8:00 (480 min),
    every store finished by 18:00 (1080 min)
  * van: 3,200 ft3, unloading max(30, 0.03 x cube) min
    straight truck: 1,400 ft3, unloading max(30, 0.043 x cube) min
  * at most 11 h driving and 14 h duty up to the last store; a 10 h rest is
    only allowed on the drive home
  * every order exactly once; an order flagged 'ST required?' = Yes rides a
    straight truck; one day per route
  * flex days: every store keeps its number of delivery days per week, and
    every day's cube is within +/- band of the week's average

    python tests/independent_check_m2.py [check_input.txt] [--band 0.10]
    (default: results/m2/best_check_input.txt; input lines are "day,truck,id id id")
"""
import argparse
from pathlib import Path
import warnings

import openpyxl

HERE = Path(__file__).resolve().parent
DATA = HERE.parent.parent / "Data"
DEPOT = "01887"
TRUCKS = {"van": (3200, 0.03), "straight_truck": (1400, 0.043), "small_truck": (1400, 0.043)}  # small_truck = old name
WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri"]


def z5(v):
    return str(v).strip().zfill(5)


def main(argv=None):
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", nargs="?", default=str(HERE.parent / "results" / "m2" / "best_check_input.txt"))
    ap.add_argument("--band", type=float, default=0.10, help="balance band; negative = no balance check")
    a = ap.parse_args(argv)

    wb = openpyxl.load_workbook(DATA / "deliveries.xlsx", data_only=True, read_only=True)
    orders = {}
    for row in wb["OrderTable"].iter_rows(min_row=3, values_only=True):
        if row[0] is not None:
            orders[int(row[0])] = (z5(row[2]), float(row[3]), row[4], str(row[5]).strip().lower() == "yes")
    wb = openpyxl.load_workbook(DATA / "distances.xlsx", data_only=True, read_only=True)
    grid = list(wb.active.iter_rows(values_only=True))
    top = [z5(c) for c in grid[0][2:]]
    dist = {}
    for row in grid[2:]:
        if row[0] is not None:
            for zb, m in zip(top, row[2:]):
                dist[(z5(row[0]), zb)] = m

    errors, served, total_miles, n_routes = [], [], 0.0, 0
    day_cube = {d: 0.0 for d in WEEK}
    new_days, old_days = {}, {}
    for oid, (z, cube, day, st) in orders.items():
        old_days.setdefault(z, set()).add(day)
    for line in Path(a.plan).read_text().splitlines():
        if not line.strip():
            continue
        day, truck, ids = line.split(",")
        ids = [int(x) for x in ids.split()]
        n_routes += 1
        cap, rate = TRUCKS[truck]
        tag = f"{day} {truck} route {ids[:3]}..."
        load = sum(orders[i][1] for i in ids)
        if load > cap + 1e-6:
            errors.append(f"{tag}: load {load} > {cap}")
        for i in ids:
            if orders[i][3] and truck not in ("straight_truck", "small_truck"):
                errors.append(f"{tag}: order {i} needs a straight truck")
            new_days.setdefault(orders[i][0], set()).add(day)
            day_cube[day] += orders[i][1]
        # replay in minutes
        drive = duty = 0.0
        here = DEPOT
        first = dist[(DEPOT, orders[ids[0]][0])] * 1.5
        clock = 480 - first
        for k, i in enumerate(ids):
            leg = dist[(here, orders[i][0])] * 1.5
            clock += leg
            drive += leg
            duty += leg
            if clock < 480 - 1e-6:
                errors.append(f"{tag}: order {i} reached before 8:00")
            unload = max(30.0, rate * orders[i][1])
            clock += unload
            duty += unload
            if clock > 1080 + 1e-6:
                errors.append(f"{tag}: order {i} finished after 18:00")
            if drive > 660 + 1e-6 or duty > 840 + 1e-6:
                errors.append(f"{tag}: 11 h / 14 h passed before order {i}")
            total_miles += dist[(here, orders[i][0])]
            here = orders[i][0]
        total_miles += dist[(here, DEPOT)]
        served += ids
    missing = set(orders) - set(served)
    if missing:
        errors.append(f"orders not delivered: {sorted(missing)}")
    if len(served) != len(set(served)):
        errors.append("some orders delivered twice")
    for z, days in old_days.items():
        if len(new_days.get(z, ())) != len(days):
            errors.append(f"store {z}: {len(new_days.get(z, ()))} delivery days, needs {len(days)}")
    mean = sum(day_cube.values()) / 5
    if a.band >= 0:
        for d, c in day_cube.items():
            if abs(c / mean - 1) > a.band + 1e-9:
                errors.append(f"{d}: cube {c:.0f} is {c / mean - 1:+.1%} vs the average (band {a.band:.0%})")
    changed = sum(1 for z in old_days if new_days.get(z) != old_days[z])
    print(f"{n_routes} routes, {total_miles:,.0f} miles, {len(set(served))} orders, "
          f"{changed} stores on new days, day cube vs average: "
          + ", ".join(f"{d} {c / mean - 1:+.1%}" for d, c in day_cube.items()))
    print("ALL RULES PASS" if not errors else f"{len(errors)} PROBLEMS:\n" + "\n".join(errors[:20]))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
