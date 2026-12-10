"""Run a plan through the real Solution_Check.xlsm (Windows + Excel only).

    python check_excel.py                                  # checks results/best_checker_paste.txt
    python check_excel.py results/best_checker_paste.txt   # or any paste list
    python check_excel.py --save results/Solution_Check_filled_best_plan.xlsm   # keep the filled copy
    python check_excel.py --all                            # every step's plan -> results/checker_all_steps.csv

It works on a temporary COPY of the checker, so the original is never changed.
Needs pywin32 (pip install pywin32).

Note: the checker's macro adds up totals from whichever sheet is active, so
this script activates the SolutionCheck sheet before pressing "the button".
"""
import argparse
import csv
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
# Where the checker lives. It is course material, so it is not in the public repo:
# set NHG_CHECKER to its path, or place it at <repo>/Checker/Solution_Check.xlsm.
_CANDIDATES = ([Path(os.environ["NHG_CHECKER"])] if os.environ.get("NHG_CHECKER") else []) + [
               HERE.parent / "Checker" / "Solution_Check.xlsm",
               HERE.parent / "NHG_Team4_Solution_Check.xlsm"]     # the submission zip: column B is cleared before pasting
DEFAULT_CHECKER = next((p for p in _CANDIDATES if p.exists()), _CANDIDATES[0])

# Cells the macro fills in on the SolutionCheck sheet.
TOTAL_MILES_CELL, ROUTES_CELL = "Z13", "Z14"
VERDICT_ROWS = range(18, 24)          # column Y = verdict, column Z = check name
VERDICT_COL, NAME_COL = 25, 26


def run_checker(ids: list[int], checker: str | Path = DEFAULT_CHECKER, save_as: str | Path | None = None) -> dict:
    """Paste the ids into a copy of the checker, press its button and read the verdict.

    Returns {"total_distance", "routes", "checks": {check name: "Feasible"/...}}.
    save_as: optional path to keep the filled-in copy (e.g. for a submission).
    """
    import win32com.client
    tmp = Path(tempfile.mkdtemp()) / "check_copy.xlsm"
    shutil.copy(checker, tmp)
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    try:
        wb = xl.Workbooks.Open(str(tmp))
        ws = wb.Worksheets("SolutionCheck")
        ws.Activate()
        ws.Range("B2:B10000").ClearContents()
        for i, order_id in enumerate(ids):
            ws.Cells(i + 2, 2).Value = order_id          # column B, from row 2
        xl.Run("Button1_Click")
        result = {
            "total_distance": ws.Range(TOTAL_MILES_CELL).Value,
            "routes": ws.Range(ROUTES_CELL).Value,
            "checks": {ws.Cells(r, NAME_COL).Value: ws.Cells(r, VERDICT_COL).Value for r in VERDICT_ROWS},
        }
        if save_as:
            wb.SaveCopyAs(str(Path(save_as).resolve()))
        wb.Close(SaveChanges=False)
        return result
    finally:
        xl.Quit()


def check_all_steps(checker: str | Path, results: Path = HERE / "results") -> bool:
    """Run every step's plan (results/plans/<n>_checker_paste.txt) through the checker and
    write results/checker_all_steps.csv. Returns True if every check of every step is Feasible."""
    rows = []
    for paste in sorted((results / "plans").glob("*_checker_paste.txt"), key=lambda p: int(p.stem.split("_")[0])):
        step = int(paste.stem.split("_")[0])
        res = run_checker([int(x) for x in paste.read_text().split()], checker)
        ok = all(v == "Feasible" for v in res["checks"].values())
        rows.append({"step": step, "checker_miles": int(res["total_distance"]), "checker_routes": int(res["routes"]),
                     "all_six_checks_feasible": "yes" if ok else "NO"})
        print(f"step {step}: {res['total_distance']:,.0f} miles, {res['routes']:.0f} routes, "
              f"{'all six checks Feasible' if ok else 'NOT all Feasible'}")
    with open(results / "checker_all_steps.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return all(r["all_six_checks_feasible"] == "yes" for r in rows)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Run a paste list through a copy of Solution_Check.xlsm")
    p.add_argument("paste_list", nargs="?", default=str(HERE / "results" / "best_checker_paste.txt"))
    p.add_argument("--checker", default=str(DEFAULT_CHECKER))
    p.add_argument("--save", default=None, help="keep the filled-in checker at this path")
    p.add_argument("--all", action="store_true", help="check every step's plan; writes results/checker_all_steps.csv")
    a = p.parse_args(argv)
    if not Path(a.checker).exists():
        print(f"SKIPPED: Solution_Check.xlsm not found ({a.checker}).\n"
              "It is course material and not in this repo. Set NHG_CHECKER or use --checker PATH.")
        sys.exit(2)
    if a.all:
        sys.exit(0 if check_all_steps(a.checker) else 1)
    ids = [int(x) for x in Path(a.paste_list).read_text().split()]
    res = run_checker(ids, a.checker, a.save)
    print(f"Checker: {res['total_distance']:,.0f} miles, {res['routes']:.0f} routes")
    for name, verdict in res["checks"].items():
        print(f"  {verdict:10s} {name}")
    sys.exit(0 if all(v == "Feasible" for v in res["checks"].values()) else 1)


if __name__ == "__main__":
    main()
