"""Reproduce every headline number that runs fast (about 4 minutes), then print one table.

    python reproduce.py            # everything below (about 4 min)
    python reproduce.py --quick    # skip the three 1-2 min solver runs (about 30 s)

Needs the two data files in Data/ (see Data/README.md) and `pip install -r Code/requirements.txt`.
Runs on Windows, macOS and Linux. New output goes to out/ (git-ignored). One exception:
`run_m2.py --report` rebuilds Code/results/m2/ from the saved runs, with the same content.

Slow runs are not in this script (see README.md, "Slow runs").
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CODE = ROOT / "Code"
OUT = ROOT / "out"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]

rows = []          # (number, expected, got, match)
problems = []


def run(args, label):
    """Run a script from Code/ and return its printed output (stdout + stderr)."""
    t0 = time.perf_counter()
    print(f"  running {label} ...", end="", flush=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, *args], cwd=CODE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    print(f" {time.perf_counter() - t0:.0f} s{'' if p.returncode == 0 else f'  (exit code {p.returncode})'}")
    if p.returncode != 0:
        problems.append(f"{label}: exit code {p.returncode}\n{p.stdout[-800:]}{p.stderr[-800:]}")
    return p.stdout + p.stderr, p.returncode


def add(number, expected, got):
    match = "-" if str(got).startswith("skipped") else ("yes" if str(expected) == str(got) else "NO")
    rows.append((number, str(expected), str(got), match))


def find(pattern, text, default="not found"):
    m = re.search(pattern, text)
    return m.groups() if m else (default,) * re.compile(pattern).groups


def main():
    quick = "--quick" in sys.argv[1:]
    for f in ("deliveries.xlsx", "distances.xlsx"):
        if not (ROOT / "Data" / f).exists():
            sys.exit(f"Missing Data/{f}. See Data/README.md: the two course data files go in Data/.")
    OUT.mkdir(exist_ok=True)
    print("Reproducing the headline numbers" + (" (quick: solver runs skipped)" if quick else "") + "\n")

    # 1. Tests
    text, rc = run(["tests/test_rules.py"], "tests/test_rules.py")
    add("Rule check matches the case article's worked route", "pass",
        "pass" if rc == 0 and "case article's example route reproduced" in text else "fail")
    text, rc = run(["tests/test_m2.py"], "tests/test_m2.py")
    add("M2 unit tests (fleet, flex days)", "pass", "pass" if rc == 0 and "all M2 tests pass" in text else "fail")

    # 2. M1: independent check of the saved plan, then a full re-solve
    text, rc = run(["tests/independent_check.py"], "tests/independent_check.py")
    r, m = find(r"(\d+) routes, ([\d,]+) miles", text)
    add("M1 plan, independent checker: miles", "6,711", m)
    m1_miles = int(m.replace(",", "")) if m.replace(",", "").isdigit() else float("nan")
    add("M1 plan, independent checker: routes", "27", r)
    add("M1 plan, independent checker: all rules hold", "yes", "yes" if rc == 0 and "all rules hold" in text else "no")
    if quick:
        add("M1 re-solved from scratch (run.py): miles / routes", "6,711 / 27", "skipped (--quick)")
    else:
        text, rc = run(["run.py", "--out", str(OUT / "m1")], "run.py (M1 ladder, ~1.5 min)")
        r, m = find(r"Best: .*?(\d+) routes, ([\d,]+) miles", text)
        add("M1 re-solved from scratch (run.py): miles / routes", "6,711 / 27", f"{m} / {r}")

    # 3. M2: table from the saved runs, then an independent replay of the recommended plan
    text, rc = run(["run_m2.py", "--report"], "run_m2.py --report (~10 s)")
    bench = {row["run"]: row for row in csv.DictReader(open(CODE / "results/m2/benchmark_m2.csv", encoding="utf-8"))}
    best, base = bench.get("B_band10_seed2", {}), bench.get("M2_0_fixed_days", {})
    add("M2 fair baseline (fixed days, mixed fleet): miles", "7,258", f"{int(base.get('miles', 0)):,}")
    add("M2 recommended plan: miles", "6,261", f"{int(best.get('miles', 0)):,}")
    add("M2 recommended plan: routes", "30", best.get("routes", "?"))
    add("M2 recommended plan: vans + straight trucks at once", "5 + 3",
        f"{best.get('vans_at_once', '?')} + {best.get('straight_trucks_at_once', '?')}")
    add("M2 saving vs fair baseline: miles", "-997",
        f"{int(best.get('miles', 0)) - int(base.get('miles', 0)):,}")
    text, rc = run(["tests/independent_check_m2.py"], "tests/independent_check_m2.py")
    r, m, s = find(r"(\d+) routes, ([\d,]+) miles, \d+ orders, (\d+) stores on new days", text)
    add("M2 plan, independent checker: miles / routes", "6,261 / 30", f"{m} / {r}")
    add("M2 plan, independent checker: stores moved", "87", s)
    add("M2 plan, independent checker: all rules hold", "yes", "yes" if rc == 0 and "ALL RULES PASS" in text else "no")

    # 4. M3: the floor (from the saved route logs), the 15-order check and the 6,548-mile plan
    floor = sum(json.load(open(CODE / f"m3/logs/routes_{d}.json", encoding="utf-8"))["floor"] for d in DAYS)
    add("M3 lower bound for the M1 week (sum of 5 day floors)", "6,225.2", f"{floor:,.1f}")
    add("M1 gap above the bound", "7.8%", f"{(m1_miles - floor) / floor:.1%}")
    if quick:
        add("M3 15-order check: scout floor = exact floor", "907.0", "skipped (--quick)")
        add("M3 plan from scout routes: miles", "6,548", "skipped (--quick)")
        add("M3 plan gap above the bound", "5.2%", "skipped (--quick)")
    else:
        text, rc = run(["m3/ng_scout.py", ".", "Mon", "3,4"], "m3/ng_scout.py Mon 3,4 (~1 min)")
        add("M3 15-order check: scout floor = exact floor", "907.0", find(r"FLOOR\s+([\d.]+)", text)[0])
        text, rc = run(["m3/plan_from_routes.py", ".", "m3/logs", str(OUT / "m3_plan.csv"), "120"],
                       "m3/plan_from_routes.py (~1 min)")
        (m3,) = find(r"WEEK: best plan from scout routes (\d+) miles", text)
        add("M3 plan from scout routes: miles", "6,548", f"{int(m3):,}" if m3.isdigit() else m3)
        add("M3 plan gap above the bound", "5.2%", f"{(int(m3) - floor) / floor:.1%}" if m3.isdigit() else m3)

    # 5. The table
    w = [max(len(r[i]) for r in rows + [("Number", "Expected", "Got", "Match")]) for i in range(4)]
    line = "+-" + "-+-".join("-" * x for x in w) + "-+"
    print("\n" + line)
    print("| " + " | ".join(h.ljust(x) for h, x in zip(("Number", "Expected", "Got", "Match"), w)) + " |")
    print(line)
    for r in rows:
        print("| " + " | ".join(v.ljust(x) for v, x in zip(r, w)) + " |")
    print(line)
    checked = [r for r in rows if not r[2].startswith("skipped")]
    bad = [r for r in checked if r[3] != "yes"]
    print(f"\n{len(checked) - len(bad)} of {len(checked)} checked numbers match"
          + (f"; {len(rows) - len(checked)} skipped" if len(rows) > len(checked) else "") + ".")
    for p in problems:
        print("\n" + p)
    sys.exit(1 if bad or problems else 0)


if __name__ == "__main__":
    main()
