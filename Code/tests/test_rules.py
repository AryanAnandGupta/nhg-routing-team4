"""Does our rule check agree with the case article and with Solution_Check.xlsm?

1. The unloading rule: max(30 min, 0.03 min/ft3 x cube).
2. The case article's worked example route (its times and totals).
3. The checker ships with an example solution (sheet ExampleSolution) and the
   results its macro computed for it (sheet SolutionCheck, route summary table).
   We check every one of those routes ourselves and compare, route by route.
4. The driver schedule agrees with the route check (times, miles, the rest row).

    python tests/test_rules.py      (or: python -m pytest tests)
"""
import os
from pathlib import Path
import sys
import warnings

import openpyxl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from nhg import VAN, check_route, driver_schedule, load, unload_hours  # noqa: E402

# The checker is course material, so it is not in the public repo. Optional:
# set NHG_CHECKER to its path, or place it at <repo>/Checker/Solution_Check.xlsm.
_CANDIDATES = ([Path(os.environ["NHG_CHECKER"])] if os.environ.get("NHG_CHECKER") else []) + [
               HERE.parent.parent / "Checker" / "Solution_Check.xlsm"]
CHECKER = next((p for p in _CANDIDATES if p.exists()), _CANDIDATES[0])

# A Monday route from our best plan whose driver rests 10 h on the drive home.
OVERNIGHT_ROUTE = [207, 237, 120, 76, 40, 223, 58, 152, 80, 45, 155, 180, 217, 67]


def _checker_example():
    """The checker's own example routes and the summary its macro computed for them."""
    warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
    wb = openpyxl.load_workbook(CHECKER, data_only=True, read_only=True)
    ids = [r[0] for r in wb["ExampleSolution"].iter_rows(min_row=5, min_col=3, max_col=3, values_only=True)
           if isinstance(r[0], int)]
    routes, current = [], []
    for o in ids:                  # 0 separates routes
        if o == 0:
            if current:
                routes.append(current)
            current = []
        else:
            current.append(o)
    summary = list(wb["SolutionCheck"].iter_rows(min_row=5, max_row=4 + len(routes),
                                                  min_col=27, max_col=41, values_only=True))
    wb.close()
    return routes, summary   # summary cols: AA capacity, AB drive, AC duty, AD id, ..., AN miles, AO cube


def test_unload_rule():
    assert abs(unload_hours(100, VAN) - 0.5) < 1e-9                 # small order: 30-minute minimum
    assert abs(unload_hours(3153, VAN) - 3153 * 0.03 / 60) < 1e-9   # big order: rate x cube (94.6 min)


def test_case_article_example():
    """Table 3 of the case article (Milburn et al. 2017, p. 84): a Monday route it works out by hand.
    It leaves the DC at 7:36, finishes its last store at 4:49:30 PM, with 6.3 h driving,
    10.3 h on duty and 1,245 ft3. (The article prints "back at 5:45 PM", but that contradicts
    its own totals: 7:36 + 10.3 h on duty = 5:54 PM, and Marlborough -> DC is 43 mi = 64.5 min.)"""
    inst = load()
    r = check_route(inst, [255, 209, 244, 67, 217, 180, 20, 201])
    assert r.ok
    assert abs(r.leave_dc_h - (7 + 36 / 60)) < 1e-9
    assert abs(r.last_store_done_h - (16 + 49.5 / 60)) < 1e-9
    # The article's totals include the drive home (no rest on this route).
    assert round(r.driving_incl_drive_home_h, 1) == 6.3 and round(r.duty_incl_drive_home_h, 1) == 10.3
    assert r.load_ft3 == 1245
    assert abs(r.back_at_dc_h - (r.leave_dc_h + r.duty_incl_drive_home_h)) < 1e-9   # back at 17:54
    print("OK: case article's example route reproduced (7:36 out, 4:49:30 last store, 6.3 h drive, 10.3 h duty)")


def test_matches_checker_example():
    inst = load()
    routes, summary = _checker_example()
    assert len(routes) == len(summary) > 0
    for route, row in zip(routes, summary):
        ours = check_route(inst, route)
        assert ours.ok, f"{row[3]}: we say {ours.problems}, the checker says feasible"
        assert ours.miles == row[13], f"{row[3]}: miles {ours.miles} vs checker {row[13]}"
        assert round(ours.load_ft3) == round(row[14]), f"{row[3]}: cube {ours.load_ft3} vs checker {row[14]}"
        # the checker's route summary: AG dispatch time, AH drive h, AI unload h, AJ on-duty h, AK break h
        leave = row[6].hour + row[6].minute / 60 + row[6].second / 3600
        assert abs(ours.leave_dc_h - leave) < 1 / 3600 + 1e-9, f"{row[3]}: leaves {ours.leave_dc_h} vs {leave}"
        assert abs(ours.driving_incl_drive_home_h - row[7]) < 1e-6, f"{row[3]}: drive h"
        assert abs(ours.unload_h - row[8]) < 1e-6, f"{row[3]}: unload h"
        assert abs(ours.duty_incl_drive_home_h - row[9]) < 1e-6, f"{row[3]}: on-duty h"
        assert (10 if ours.rest_on_way_home else 0) == row[10], f"{row[3]}: break h"
    print(f"OK: {len(routes)} example routes, {sum(r[13] for r in summary):,} miles; miles, cube, leave time, "
          f"drive, unload, on-duty and break hours all match the checker")


def test_driver_schedule():
    """The stop-by-stop schedule must tell the same story as the route check."""
    inst = load()
    for route, rests in (([255, 209, 244, 67, 217, 180, 20, 201], False), (OVERNIGHT_ROUTE, True)):
        check = check_route(inst, route)
        rows = driver_schedule(inst, route)
        assert check.ok and check.rest_on_way_home == rests
        assert abs(sum(r["leg_miles"] for r in rows) - check.miles) < 1e-6      # legs add up to the route
        assert abs(rows[0]["depart_h"] - check.leave_dc_h) < 1e-9
        assert abs(rows[1]["arrive_h"] - 8.0) < 1e-9                             # first store at 8:00
        last_store = rows[len(route)]
        assert abs(last_store["depart_h"] - check.last_store_done_h) < 1e-6
        assert abs(last_store["duty_so_far_h"] - check.duty_at_last_store_h) < 1e-6
        assert abs(last_store["driving_so_far_h"] - check.driving_at_last_store_h) < 1e-6
        assert abs(rows[-1]["arrive_h"] - check.back_at_dc_h) < 1e-9
        rest_rows = [r for r in rows if r["event"] == "rest"]
        assert len(rest_rows) == (1 if rests else 0)
        for r in rest_rows:   # the rest starts when a limit is reached and lasts 10 h
            assert abs(r["depart_h"] - r["arrive_h"] - 10.0) < 1e-9
            assert r["driving_so_far_h"] <= 11 + 1e-9 and r["duty_so_far_h"] <= 14 + 1e-9
            assert abs(r["driving_so_far_h"] - 11) < 1e-9 or abs(r["duty_so_far_h"] - 14) < 1e-9
    print("OK: driver schedules match the route check (incl. the 10 h rest on the drive home)")


if __name__ == "__main__":
    test_unload_rule()
    test_case_article_example()
    test_driver_schedule()
    if not CHECKER.exists():
        print("SKIPPED checker comparison: Solution_Check.xlsm not found (optional; set NHG_CHECKER "
              "or place it at Checker/Solution_Check.xlsm)")
    else:
        try:
            test_matches_checker_example()
        except PermissionError:
            print("SKIPPED checker comparison: Solution_Check.xlsm is open in Excel (close it and rerun)")
