"""A second, independent check of a plan. It shares NO code with nhg/.

It reads the raw Excel files itself and replays every route minute by minute,
straight from the case article's wording:
  * 40 mph = 1.5 minutes per mile; unloading = max(30, 0.03 x cube) minutes
  * the truck reaches its first store at 8:00 (480 min); every store must be
    reached at or after 8:00 and finished by 18:00 (1080 min) on its own day
  * the driver may not pass 11 h driving or 14 h on duty before the last store
    (a rest before a store would move that delivery to the next day)
  * on the way home a 10 h rest is taken if 11 h / 14 h would be passed
  * 3,200 ft3 per van; every one of the 261 orders exactly once; one day per route

    python tests/independent_check.py [paste list]   (default: results/best_checker_paste.txt)
"""
from pathlib import Path
import sys
import warnings

import openpyxl

HERE = Path(__file__).resolve().parent
DATA = HERE.parent.parent / "Data"
DEPOT = "01887"


def z5(v):
    return str(v).strip().zfill(5)


def main(paste=None):
    warnings.filterwarnings("ignore")
    paste = Path(paste or HERE.parent / "results" / "best_checker_paste.txt")
    wb = openpyxl.load_workbook(DATA / "deliveries.xlsx", data_only=True, read_only=True)
    orders = {}
    for row in wb["OrderTable"].iter_rows(min_row=3, values_only=True):
        if row[0] is not None:
            orders[int(row[0])] = (z5(row[2]), float(row[3]), row[4])   # zip, cube, day
    wb = openpyxl.load_workbook(DATA / "distances.xlsx", data_only=True, read_only=True)
    grid = list(wb.active.iter_rows(values_only=True))
    top = [z5(c) for c in grid[0][2:]]
    road = {(z5(r[0]), top[k]): r[2 + k] for r in grid[2:] if r[0] is not None for k in range(len(top))}

    if not paste.exists():
        print(f"No plan found at {paste}. Run `python run.py` first (it writes that file).")
        return 1
    ids = [int(x) for x in paste.read_text().split()]
    routes, cur = [], []
    for o in ids[1:]:
        if o == 0:
            routes.append(cur)
            cur = []
        else:
            cur.append(o)

    errors, total_miles, rests = [], 0, 0
    for n, r in enumerate(routes, 1):
        days = {orders[o][2] for o in r}
        if len(days) != 1:
            errors.append(f"route {n}: mixes days {days}")
        cube = sum(orders[o][1] for o in r)
        if cube > 3200:
            errors.append(f"route {n}: {cube} ft3 > 3200")
        stops = [DEPOT] + [orders[o][0] for o in r] + [DEPOT]
        legs = [road[(stops[k], stops[k + 1])] for k in range(len(stops) - 1)]
        total_miles += sum(legs)
        clock = 480 - legs[0] * 1.5          # leave the DC so we arrive at 8:00
        drive = duty = 0.0
        for k, o in enumerate(r):
            drive += legs[k] * 1.5
            duty += legs[k] * 1.5
            clock += legs[k] * 1.5
            if clock < 480 - 1e-6:
                errors.append(f"route {n}: reaches order {o} before 8:00")
            unload = max(30.0, 0.03 * orders[o][1])
            clock += unload
            duty += unload
            if clock > 1080 + 1e-6:
                errors.append(f"route {n}: order {o} finished after 18:00")
            if drive > 660 + 1e-6 or duty > 840 + 1e-6:
                errors.append(f"route {n}: driver over 11 h / 14 h at order {o}")
        drive += legs[-1] * 1.5
        duty += legs[-1] * 1.5
        if drive > 660 + 1e-6 or duty > 840 + 1e-6:
            rests += 1                        # allowed: 10 h rest on the way home

    served = sorted(o for r in routes for o in r)
    if served != sorted(orders):
        errors.append(f"orders missing {sorted(set(orders) - set(served))} or repeated")
    print(f"Independent check: {len(routes)} routes, {total_miles:,} miles, {rests} rest on the way home")
    print("  all rules hold" if not errors else "  PROBLEMS:\n  " + "\n  ".join(errors[:20]))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
