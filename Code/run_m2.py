"""M2: mixed fleet + flexible delivery days. One command reproduces every M2 number.

    python run_m2.py                 # every run, then the report (about 12 min on one core)
    python run_m2.py --list          # names of the runs
    python run_m2.py --only A_band10 # one run (saved to results/m2/runs/<name>.json)
    python run_m2.py --report        # rebuild results/m2/ from the saved runs only

Runs are saved one by one, so a long session can be split. Every saved plan is
checked again with the full rules before any number about it is written.
Settings (all passed in, nothing hard-coded in the methods):
  straight-truck rule "order" (the flag per order) or "store" (sensitivity),
  balance band (+/- share of the week's average cube per day), seeds, rounds,
  route_worth = 50 miles (same trade-off as M1), move penalty for Method B.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
from time import perf_counter

from nhg import DAYS, VAN, __version__, check_plan, load
from nhg.days import apply_days, blocks, check_assignment, day_cube, home_assignment
from nhg.fleet import MixedEvaluator, check_plan_mixed, with_st_rule
from nhg.flex import balance_only, integrated, route_week, two_stage
from nhg.report import plan_stats
from nhg.rules import quick_check
from nhg.report_m2 import (fleet_rows, results_markdown, run_row, write_checker_m2, write_day_plan_csv,
                           write_plan_csv, write_schedules_csv, _write)
from nhg.solve import ladder

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "m2"
RUNS = OUT / "runs"
RECOMMENDED = "B_band10_seed2"   # best of B's 3 seeds (same rule as M1 step 7)
WORTH = 50

# name: (method, settings, what changed)
RUN_LIST = {
    "M1_vans_only": ("M1 ladder, vans only", {}, "M1 plan rebuilt for reference: no straight trucks, data days"),
    "M2_0_fixed_days": ("M1 ladder + mixed fleet", {"rule": "order"},
                        "straight trucks where an order needs one; data days"),
    "M2_0_store_rule": ("M1 ladder + mixed fleet", {"rule": "store"},
                        "sensitivity: every order of a flagged store on a straight truck"),
    "A_band10": ("A: day MIP + ladder (two-stage)", {"band": 0.10},
                 "MIP moves <=4 blocks per round, real re-route decides; full ladder at the end"),
    "A_band05": ("A: day MIP + ladder (two-stage)", {"band": 0.05}, "same as A_band10, tighter balance"),
    "A_band15": ("A: day MIP + ladder (two-stage)", {"band": 0.15}, "same as A_band10, looser balance"),
    "A_noband": ("A: day MIP + ladder (two-stage)", {"band": None}, "same as A_band10, no balance rule"),
    "B_band10_seed0": ("B: integrated annealing (days + routes)", {"band": 0.10, "seed": 0},
                       "day moves/swaps inside the M1 annealing, 20,000 rounds; ladder polish"),
    "B_band10_seed1": ("B: integrated annealing (days + routes)", {"band": 0.10, "seed": 1}, "seed 1"),
    "B_band10_seed2": ("B: integrated annealing (days + routes)", {"band": 0.10, "seed": 2}, "seed 2"),
}

# Change 2 (team, Dec 8): Method B band sweep, 3 seeds per band, best seed kept per band.
BANDS = {"none": None, "20": 0.20, "15": 0.15, "10": 0.10, "05": 0.05, "02": 0.02}
SEEDS = (0, 1, 2)
for tag, band in BANDS.items():
    for seed in SEEDS:
        name = f"B_band{tag}_seed{seed}"
        if name not in RUN_LIST:
            RUN_LIST[name] = ("B: integrated annealing (days + routes)", {"band": band, "seed": seed},
                              f"band sweep: {'no band' if band is None else f'+/-{band:.0%}'}, seed {seed}")
# Change 3: disruption trade-off at the chosen band, moved-block penalty 0 (= the band runs) 5 10 20 50.
PENALTY_BAND = "10"
PENALTIES = (5, 10, 20, 50)
for pen in PENALTIES:
    for seed in SEEDS:
        RUN_LIST[f"B_band{PENALTY_BAND}_pen{pen}_seed{seed}"] = (
            "B: integrated annealing (days + routes)",
            {"band": BANDS[PENALTY_BAND], "seed": seed, "penalty": pen},
            f"disruption trade-off: {pen} miles charged per block off its data day, seed {seed}")
GROUPS = {"base": [k for k in RUN_LIST if not k.startswith("B_")],
          "band": [k for k in RUN_LIST if k.startswith("B_band") and "_pen" not in k],
          "penalty": [k for k in RUN_LIST if "_pen" in k]}


def _save(name: str, data: dict) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


def _load(name: str) -> dict:
    d = json.loads((RUNS / f"{name}.json").read_text(encoding="utf-8"))
    d["assign"] = {int(k): v for k, v in d["assign"].items()}
    return d


def solve_one(name: str, raw) -> None:
    method, cfg, note = RUN_LIST[name]
    t0 = perf_counter()
    inst, exceptions = with_st_rule(raw, cfg.get("rule", "order"))
    bl = blocks(inst)
    info, log = {"st_rule_exceptions": exceptions}, []
    if name == "M1_vans_only":
        plan = ladder(raw)[-1].plan
        assign = home_assignment(bl)
    elif name.startswith("M2_0"):
        plan, _, _ = route_week(inst, {}, WORTH, 1000, 5)
        assign = home_assignment(bl)
    else:
        base = _load("M2_0_fixed_days")["plan"]
        band = cfg["band"]
        if name.startswith("A_"):
            assign, plan, _, more = two_stage(inst, bl, band, base, log=log)
        else:
            a0, _ = balance_only(inst, bl, band, base)
            p0, _, _ = route_week(apply_days(inst, bl, a0), {}, WORTH, 0, 0)
            rlog = []
            assign, plan, _, more = integrated(inst, bl, band, a0, p0, rounds=20000, seed=cfg["seed"],
                                               move_penalty=cfg.get("penalty", 0.0), log=rlog)
            log = [r for r in rlog if r["round"] % 250 == 0]     # convergence every 250 rounds
        info.update(more)
    _save(name, {"name": name, "method": method, "cfg": cfg, "note": note, "plan": plan,
                 "assign": assign, "seconds": perf_counter() - t0, "info": info, "log": log})
    print(f"{name}: saved ({perf_counter() - t0:.0f} s)")


def report(raw) -> None:
    rows, fleet, extra = [], [], []
    m1 = None
    for name in RUN_LIST:
        if not (RUNS / f"{name}.json").exists():
            print(f"(skipping {name}: not run yet)")
            continue
        d = _load(name)
        rule = d["cfg"].get("rule", "order")
        inst, _ = with_st_rule(raw, rule)
        bl = blocks(inst)
        band = d["cfg"].get("band", None)
        if name.startswith("A_") or name.startswith("B_"):
            problems = check_assignment(bl, d["assign"], band)
            if problems:
                sys.exit(f"{name}: bad day assignment {problems[:3]}")
        day_inst = apply_days(inst, bl, d["assign"])
        if name == "M1_vans_only":
            problems = check_plan(raw, d["plan"], VAN)
            if problems:
                sys.exit(f"{name}: invalid {problems[:3]}")
            s = plan_stats(raw, d["plan"])
            m1 = {"miles": round(s["miles"]), "routes": s["routes"], "vans": s["vans_at_once"],
                  "fill": s["avg_fill"]}
            st_wrong = sum(raw.orders[o].needs_small_truck for r in d["plan"].values() for x in r for o in x)
            extra.append(f"- M1 (vans only) puts {st_wrong} straight-truck orders on vans, so it is not a "
                         f"valid plan once tight docks are enforced; it is the reference point only.")
            cube = day_cube(bl, d["assign"])
            mean = sum(cube.values()) / len(DAYS)
            rows.append({"run": name, "method": d["method"], "balance_band": "data days",
                         "routes": s["routes"], "miles": m1["miles"], "vans_at_once": s["vans_at_once"],
                         "straight_trucks_at_once": 0, "trucks_at_once": s["vans_at_once"],
                         "avg_fill": round(s["avg_fill"], 4), "stores_with_changed_days": 0,
                         "blocks_moved": 0, "stores_with_swapped_days": 0,
                         "max_day_cube_vs_avg": round(max(cube.values()) / mean - 1, 4),
                         "min_day_cube_vs_avg": round(min(cube.values()) / mean - 1, 4),
                         "run_time_s": round(d["seconds"], 1), "what_changed": d["note"]})
            continue
        ev = MixedEvaluator(day_inst)
        problems = check_plan_mixed(ev, d["plan"])
        if problems:
            sys.exit(f"{name}: invalid plan {problems[:3]}")
        row = run_row(name, d["method"], ev, d["plan"], bl, d["assign"], band, d["seconds"], d["note"])
        if name.startswith("M2_0"):
            row["balance_band"] = "data days"
        rows.append(row)
        fleet += fleet_rows(name, ev, d["plan"])
        folder = OUT / "plans"
        write_plan_csv(ev, d["plan"], folder / f"{name}_plan.csv")
        write_checker_m2(ev, d["plan"], folder / f"{name}_check_input.txt")
        if d["log"]:
            _write(OUT / "logs" / f"{name}_log.csv", d["log"])
        if d["info"].get("st_rule_exceptions"):
            extra.append(f"- {name}: orders {d['info']['st_rule_exceptions']} are bigger than a straight "
                         f"truck, so the store rule cannot hold for them; they stay on vans.")
        if name == RECOMMENDED:
            write_plan_csv(ev, d["plan"], OUT / "best_plan.csv")
            write_schedules_csv(ev, d["plan"], OUT / "best_driver_schedules.csv")
            write_day_plan_csv(raw, bl, d["assign"], OUT / "best_delivery_days.csv")
            write_checker_m2(ev, d["plan"], OUT / "best_check_input.txt")
            st_over = sum(1 for dd in d["plan"] for r in d["plan"][dd]
                          if ev.vehicle_for(r).name == ev.truck.name
                          and not quick_check(day_inst, r, ev.truck, replace(ev.rules, rest_on_way_home=False))[0])
            extra.append(f"- {name}: {st_over} straight-truck routes need the 10 h rest on the way home "
                         f"(0 means the plan does not depend on straight trucks having sleeper cabs).")
    _write(OUT / "benchmark_m2.csv", rows)
    sweep_tables(rows, extra)
    _write(OUT / "fleet_options.csv", fleet)
    if m1 and any(r["run"] == RECOMMENDED for r in rows):
        results_markdown(rows, RECOMMENDED, m1, OUT / "RESULTS_M2.md", extra)
    print(f"{'Run':18} {'Routes':>6} {'Miles':>6} {'Vans':>4} {'STs':>4} {'Fill':>6} {'Moved':>5}  Band")
    for r in rows:
        print(f"{r['run']:18} {r['routes']:6d} {r['miles']:6,} {r['vans_at_once']:4d} "
              f"{r['straight_trucks_at_once']:4d} {r['avg_fill']:6.1%} {r['stores_with_changed_days']:5d}  "
              f"{r['balance_band']}")
    for line in extra:
        print(line)
    print(f"Files written to {OUT}")


def _best(group: list[dict]) -> dict:
    """Best seed = fewest miles, then fewest routes (same rule as M1 step 7)."""
    return min(group, key=lambda r: (r["miles"], r["routes"]))


def sweep_tables(rows: list[dict], extra: list[str]) -> None:
    """band_sweep.csv (change 2) and disruption_tradeoff.csv (change 3): best seed per setting."""
    by_name = {r["run"]: r for r in rows}

    def summary(names, **label):
        got = [by_name[n] for n in names if n in by_name]
        if not got:
            return None
        b = _best(got)
        return {**label, "seeds_run": len(got), "best_run": b["run"], "miles": b["miles"], "routes": b["routes"],
                "vans_at_once": b["vans_at_once"], "straight_trucks_at_once": b["straight_trucks_at_once"],
                "trucks_at_once": b["trucks_at_once"], "avg_fill": b["avg_fill"],
                "stores_moved": b["stores_with_changed_days"], "blocks_moved": b["blocks_moved"],
                "max_day_cube_vs_avg": b["max_day_cube_vs_avg"], "min_day_cube_vs_avg": b["min_day_cube_vs_avg"],
                "miles_all_seeds": " / ".join(str(r["miles"]) for r in got),
                "routes_all_seeds": " / ".join(str(r["routes"]) for r in got)}

    band_rows = []
    for tag, band in BANDS.items():
        r = summary([f"B_band{tag}_seed{s}" for s in SEEDS],
                    band="none" if band is None else f"+/-{band:.0%}")
        if r:
            band_rows.append(r)
    _write(OUT / "band_sweep.csv", band_rows)
    pen_rows = []
    for pen in (0,) + PENALTIES:
        names = [f"B_band{PENALTY_BAND}_seed{s}" if pen == 0 else f"B_band{PENALTY_BAND}_pen{pen}_seed{s}"
                 for s in SEEDS]
        r = summary(names, band=f"+/-{BANDS[PENALTY_BAND]:.0%}", move_penalty_miles=pen)
        if r:
            pen_rows.append(r)
    if pen_rows:
        base = pen_rows[0]
        for r in pen_rows:
            saved = base["stores_moved"] - r["stores_moved"]
            r["extra_miles_vs_penalty_0"] = r["miles"] - base["miles"]
            r["extra_miles_per_store_kept"] = (round((r["miles"] - base["miles"]) / saved, 1) if saved > 0 else "")
    _write(OUT / "disruption_tradeoff.csv", pen_rows)
    for title, table, key in (("Band sweep (Method B, best of seeds)", band_rows, "band"),
                              ("Disruption trade-off (Method B, best of seeds)", pen_rows, "move_penalty_miles")):
        if table:
            extra += ["", f"## {title}", "", f"| {key} | Miles | Routes | Vans + STs | Stores moved | Seeds (miles) |",
                      "|---|---|---|---|---|---|"]
            extra += [f"| {r[key]} | {r['miles']:,} | {r['routes']} | {r['vans_at_once']} + "
                      f"{r['straight_trucks_at_once']} | {r['stores_moved']} | {r['miles_all_seeds']} |" for r in table]


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=f"NHG M2 (v{__version__})")
    p.add_argument("--data", default=str(HERE.parent / "Data"))
    p.add_argument("--only", nargs="+", choices=list(RUN_LIST))
    p.add_argument("--report", action="store_true", help="only rebuild the report from saved runs")
    p.add_argument("--group", choices=list(GROUPS), help="run one group: base, band (sweep) or penalty")
    p.add_argument("--missing", action="store_true", help="only runs not saved yet")
    p.add_argument("--list", action="store_true")
    a = p.parse_args(argv)
    if a.list:
        for k, (m, _, n) in RUN_LIST.items():
            print(f"{k:18} {m}: {n}")
        return
    raw = load(a.data)
    if not a.report:
        names = a.only or (GROUPS[a.group] if a.group else list(RUN_LIST))
        if a.missing:
            names = [n for n in names if not (RUNS / f"{n}.json").exists()]
        for name in names:
            solve_one(name, raw)
    report(raw)


if __name__ == "__main__":
    main()
