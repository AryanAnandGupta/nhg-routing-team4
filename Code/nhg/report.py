"""Turn plans into numbers and files.

    benchmark.csv, RESULTS.md     one row per step of the ladder
    best_plan.csv, plans/*.csv    one row per route
    best_driver_schedules.csv     one row per stop of every route
    iterations/*.csv              the logs of steps 4-7 (every move, every annealing round)
    best_checker_paste.txt        order ids to paste into Solution_Check.xlsm

Every column is defined in README.md ("Column guide"). Clock times are written
as HH:MM; a separate column or note says whether a time is on the next day.
CSV text is kept to plain ASCII so Excel opens it cleanly.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from .config import DAYS, RULES, VAN, Plan, Route, Rules, Vehicle
from .data import Instance
from .rules import check_route, driver_schedule

PLAN_COLUMNS = [
    "route", "day", "stops", "miles", "load_ft3", "fill_pct",
    "leave_dc", "first_store_arrival", "last_store_done", "back_at_dc", "back_day",
    "store_hours_used", "duty_at_last_store_h", "driving_at_last_store_h",
    "rest_on_way_home", "duty_incl_drive_home_h", "tightest_rule", "order_ids", "stops_in_order",
]
SCHEDULE_COLUMNS = [
    "route", "day", "stop_no", "order_id", "city", "arrive", "unload_min", "depart",
    "leg_miles", "driving_so_far_h", "duty_so_far_h", "note",
]
BENCHMARK_COLUMNS = [
    "step", "method", "starts_from", "routes", *[f"routes_{d.lower()}" for d in DAYS],
    "miles", "miles_change_vs_previous_step", "vans_at_once", "sleeper_cabs_at_once",
    "overnight_routes", "avg_fill_pct", "runtime_s", "what_it_does",
]
MOVES_COLUMNS = ["step", "day", "move_type", "miles_change"]
CONVERGENCE_COLUMNS = ["day", "seed", "round", "temperature_miles", "current_cost", "best_cost", "accepted"]
SEEDS_COLUMNS = ["day", "seed", "cost_after_annealing", "miles_after_polish", "routes_after_polish",
                 "cost_after_polish", "kept"]


# ---------- small formatting helpers ----------

def round_half_up(x: float, digits: int = 0) -> float:
    """Round halves up (12.85 -> 12.9, 17:52:30 -> 17:53). Python's round() sends halves
    to the even number and float error can tip them either way, so times and hours would
    round differently in different files."""
    scale = 10 ** digits
    return math.floor(x * scale + 0.5 + 1e-9) / scale


def _minutes(h: float) -> int:
    """Clock hours -> whole minutes, halves rounded up."""
    return int(round_half_up(h * 60))


def clock(h: float | None) -> str:
    """Clock time as HH:MM: 10.5 -> '10:30', 30.5 -> '06:30' (day_label says which day)."""
    if h is None:
        return ""
    minutes = _minutes(h) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def day_label(h: float) -> str:
    """'same day' or 'next day' for a clock time counted from midnight of the delivery day."""
    days_later = _minutes(h) // (24 * 60)
    if days_later == 0:
        return "same day"
    if days_later == 1:
        return "next day"
    return f"{days_later} days later" if days_later > 1 else "day before"


def _num(x, digits: int = 2):
    """Round a number for a CSV cell; whole numbers are written without '.0'."""
    if x is None or x == "":
        return ""
    x = round_half_up(x, digits)
    return int(x) if float(x).is_integer() else x


def _yes_no(flag: bool) -> str:
    return "yes" if flag else "no"


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _numbered_routes(plan: Plan) -> list[tuple[str, str, Route]]:
    """(route label, day, route) for every route, numbered R01, R02, ... in plan order."""
    pairs = [(day, route) for day in plan for route in plan[day]]
    return [(f"R{n:02d}", day, route) for n, (day, route) in enumerate(pairs, 1)]


# ---------- plan-level numbers ----------

def _peak(intervals: list[tuple[float, float]]) -> int:
    """Most intervals open at the same moment. A return counts before a start at
    the same moment, so a truck that comes back can go out again right away."""
    events = sorted([(start, 1) for start, _ in intervals] + [(end, -1) for _, end in intervals],
                    key=lambda e: (e[0], e[1]))
    now = peak = 0
    for _, change in events:
        now += change
        peak = max(peak, now)
    return peak


def plan_stats(inst: Instance, plan: Plan, vehicle: Vehicle = VAN, rules: Rules = RULES) -> dict:
    """Week totals of one plan: routes, miles, fleet needed, fill and tightest rules."""
    checks = [(day, check_route(inst, r, vehicle, rules)) for day in plan for r in plan[day]]
    day_index = {d: i for i, d in enumerate(DAYS)}
    # Time each route is out, in hours from Monday 0:00 (so routes on different days never overlap
    # unless one comes back the next morning).
    out_times = [(day_index[d] * 24 + c.leave_dc_h, day_index[d] * 24 + c.back_at_dc_h) for d, c in checks]
    overnight_times = [t for t, (_, c) in zip(out_times, checks) if c.rest_on_way_home]
    total_load = sum(c.load_ft3 for _, c in checks)
    tightest = {}
    for _, c in checks:
        tightest[c.tightest_rule] = tightest.get(c.tightest_rule, 0) + 1
    return {
        "routes": len(checks),
        "miles": sum(c.miles for _, c in checks),
        "routes_by_day": {d: len(plan[d]) for d in plan},
        "miles_by_day": {d: sum(c.miles for day, c in checks if day == d) for d in plan},
        "vans_at_once": _peak(out_times),
        "sleeper_cabs_at_once": _peak(overnight_times),
        "overnight_routes": sum(c.rest_on_way_home for _, c in checks),
        "avg_fill": total_load / (vehicle.capacity_ft3 * len(checks)),
        "tightest": tightest,
        "all_legal": all(c.ok for _, c in checks),
    }


# ---------- one row per route ----------

def write_plan(inst: Instance, plan: Plan, path: str | Path,
               vehicle: Vehicle = VAN, rules: Rules = RULES) -> None:
    """One row per route: times, the three limits at the last store, load and stop list."""
    rows = []
    for label, day, route in _numbered_routes(plan):
        c = check_route(inst, route, vehicle, rules)
        rows.append({
            "route": label,
            "day": day,
            "stops": c.stops,
            "miles": _num(c.miles),
            "load_ft3": round(c.load_ft3),
            "fill_pct": round(c.fill * 100),
            "leave_dc": clock(c.leave_dc_h),
            "first_store_arrival": clock(c.first_store_h),
            "last_store_done": clock(c.last_store_done_h),
            "back_at_dc": clock(c.back_at_dc_h),
            "back_day": day_label(c.back_at_dc_h),
            "store_hours_used": _num(c.store_hours_used),
            "duty_at_last_store_h": _num(c.duty_at_last_store_h),
            "driving_at_last_store_h": _num(c.driving_at_last_store_h),
            "rest_on_way_home": _yes_no(c.rest_on_way_home),
            "duty_incl_drive_home_h": _num(c.duty_incl_drive_home_h),
            "tightest_rule": c.tightest_rule,
            "order_ids": " ".join(map(str, route)),
            "stops_in_order": " > ".join(inst.city(o) for o in route),
        })
    _write_csv(Path(path), PLAN_COLUMNS, rows)


# ---------- one row per stop ----------

def _schedule_note(row: dict, is_last_store: bool, rested: bool) -> str:
    event = row["event"]
    if event == "leave DC":
        return "leave DC"
    if event == "rest":
        return f"10 h rest on the drive home (sleeper cab); ends {day_label(row['depart_h'])}"
    if event == "back at DC":
        note = f"back at DC, {day_label(row['arrive_h'])}"
        return note + "; driving and duty count from 0 after the rest" if rested else note
    return "last store: the 11 h / 14 h limits apply up to here" if is_last_store else ""


def write_schedules(inst: Instance, plan: Plan, path: str | Path,
                    vehicle: Vehicle = VAN, rules: Rules = RULES) -> None:
    """Driver schedules: every stop of every route with its times, plus any rest."""
    rows = []
    for label, day, route in _numbered_routes(plan):
        timeline = driver_schedule(inst, route, vehicle, rules)
        rested = any(r["event"] == "rest" for r in timeline)
        for r in timeline:
            is_last_store = r["event"] == "store" and r["stop_no"] == len(route)
            rows.append({
                "route": label,
                "day": day,
                "stop_no": r["stop_no"],
                "order_id": r["order_id"],
                "city": r["city"],
                "arrive": clock(r["arrive_h"]),
                "unload_min": _num(r["unload_min"], 1),
                "depart": clock(r["depart_h"]),
                "leg_miles": _num(r["leg_miles"], 1),
                "driving_so_far_h": _num(r["driving_so_far_h"]),
                "duty_so_far_h": _num(r["duty_so_far_h"]),
                "note": _schedule_note(r, is_last_store, rested),
            })
    _write_csv(Path(path), SCHEDULE_COLUMNS, rows)


# ---------- one row per step ----------

def _benchmark_rows(steps: list, stats: list[dict]) -> list[dict]:
    rows = []
    previous_miles = None
    for step, st in zip(steps, stats):
        row = {"step": step.number, "method": step.method, "starts_from": step.starts_from,
               "routes": st["routes"]}
        for d in DAYS:
            row[f"routes_{d.lower()}"] = st["routes_by_day"].get(d, "")
        row.update({
            "miles": _num(st["miles"]),
            "miles_change_vs_previous_step": "" if previous_miles is None else _num(st["miles"] - previous_miles),
            "vans_at_once": st["vans_at_once"],
            "sleeper_cabs_at_once": st["sleeper_cabs_at_once"],
            "overnight_routes": st["overnight_routes"],
            "avg_fill_pct": round(st["avg_fill"] * 100, 1),
            "runtime_s": round(step.seconds, 2),
            "what_it_does": step.what_it_does + (f" ({step.detail})" if step.detail else ""),
        })
        rows.append(row)
        previous_miles = st["miles"]
    return rows


def _settings_text(vehicle: Vehicle, rules: Rules, route_worth_miles: float, days: list[str]) -> str:
    if rules.unload_rule == "plus":
        unload = f"{vehicle.min_unload_min:g} min + {vehicle.unload_min_per_ft3:g} min/ft³ × load"
    else:
        unload = f"max({vehicle.min_unload_min:g} min, {vehicle.unload_min_per_ft3:g} min/ft³ × load)"
    rest = ("10 h rest on the drive home allowed" if rules.rest_on_way_home
            else "no rest allowed: every route home within 11 h driving / 14 h duty")
    return (f"{vehicle.name}, {vehicle.capacity_ft3:,g} ft³ · {rules.speed_mph:g} mph · unloading = {unload} · "
            f"{rest} · one route is worth {route_worth_miles:g} miles (steps 4–7) · days {' '.join(days)}")


def _fmt_change(x) -> str:
    """+47 / -179 / 0 (blank for the first step)."""
    if x == "":
        return ""
    return f"{x:+,}" if x else "0"


def _results_markdown(steps: list, stats: list[dict], rows: list[dict], vehicle: Vehicle,
                      rules: Rules, route_worth_miles: float) -> str:
    days = [d for d in DAYS if d in steps[0].plan]
    best_i = min(range(len(steps)), key=lambda i: (stats[i]["miles"], stats[i]["routes"]))
    best, bst = steps[best_i], stats[best_i]
    tight = ", ".join(f"{name} on {n} routes" for name, n in
                      sorted(bst["tightest"].items(), key=lambda kv: -kv[1]))
    lines = [
        "# Results",
        "",
        "Written by `python run.py`. Do not edit by hand: re-run the command instead.",
        "",
        f"**Settings:** {_settings_text(vehicle, rules, route_worth_miles, days)}",
        "",
        f"**Best plan:** step {best.number}, {best.method}: **{bst['miles']:,} miles, {bst['routes']} routes**. "
        f"At most {bst['vans_at_once']} vans are out at the same time ({bst['sleeper_cabs_at_once']} of them "
        f"with a sleeper cab). {bst['overnight_routes']} routes rest 10 h on the drive home. "
        f"Tightest rule: {tight}. Files: `best_plan.csv`, `best_driver_schedules.csv`, `best_checker_paste.txt`.",
        "",
        "## Method ladder",
        "",
        "| Step | Method | Starts from | Routes | " + " | ".join(days) +
        " | Miles | Change vs previous step | Vans at once | Sleeper cabs at once | Overnight routes | "
        "Avg fill | Run time (s) |",
        "|---:|---|---|---:|" + "---:|" * len(days) + "---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        per_day = " | ".join(str(row[f"routes_{d.lower()}"]) for d in days)
        lines.append(f"| {row['step']} | {row['method']} | {row['starts_from']} | {row['routes']} | {per_day} | "
                     f"{row['miles']:,} | {_fmt_change(row['miles_change_vs_previous_step'])} | "
                     f"{row['vans_at_once']} | {row['sleeper_cabs_at_once']} | {row['overnight_routes']} | "
                     f"{row['avg_fill_pct']:.1f}% | {row['runtime_s']:.2f} |")

    lines += ["", "## Miles per day", "",
              "| Step | Method | " + " | ".join(days) + " | Week |",
              "|---:|---|" + "---:|" * len(days) + "---:|"]
    for step, st in zip(steps, stats):
        per_day = " | ".join(f"{st['miles_by_day'][d]:,}" for d in days)
        lines.append(f"| {step.number} | {step.method} | {per_day} | {st['miles']:,} |")

    lines += ["", "## What each step does", "", "| Step | Starts from | What it does |", "|---:|---|---|"]
    for row in rows:
        lines.append(f"| {row['step']} | {row['starts_from']} | {row['what_it_does']} |")

    lines += ["", *_iteration_summary(steps, stats, route_worth_miles, days)]
    lines += ["", *_legend(vehicle, rules)]
    return "\n".join(lines) + "\n"


def _iteration_summary(steps: list, stats: list[dict], route_worth_miles: float, days: list[str]) -> list[str]:
    """Short tables that sum up the iteration logs in iterations/."""
    lines = ["## Iteration logs (`iterations/`)", ""]
    moves = [m for s in steps for m in s.log.moves]
    if moves:
        lines += ["**Steps 4–6: every accepted move** (`moves_steps4to6.csv`). A negative miles change "
                  "saves miles. An \"empty route\" move can add a few miles, because it removes a whole route.",
                  "", "| Step | Move type | Moves accepted | Miles change |", "|---:|---|---:|---:|"]
        groups = {}
        for m in moves:
            key = (m["step"], m["move_type"])
            count, total = groups.get(key, (0, 0))
            groups[key] = (count + 1, total + m["miles_change"])
        step_totals = {}
        for (step_no, move_type), (count, total) in groups.items():
            lines.append(f"| {step_no} | {move_type} | {count} | {_num(total, 1):+,} |")
            step_totals[step_no] = step_totals.get(step_no, 0) + total
        by_number = {s.number: st for s, st in zip(steps, stats)}
        check = ", ".join(f"step {n}: {_num(t, 1):+,} mi (plan went from {by_number[n - 1]['miles']:,} to "
                          f"{by_number[n]['miles']:,})" for n, t in step_totals.items())
        lines += ["", f"The moves add up to each step's change in miles: {check}.", ""]

    rounds = [r for s in steps for r in s.log.rounds]
    seeds = [r for s in steps for r in s.log.seeds]
    if rounds:
        step6 = next(st for s, st in zip(steps, stats) if s.number == 6)
        lines += [f"**Step 7: every annealing round** (`step7_convergence.csv`). Cost = miles + "
                  f"{route_worth_miles:g} × routes, so removing one route is worth {route_worth_miles:g} miles. "
                  "`current_cost` is the plan the search is on after the round; `best_cost` is the best seen "
                  "so far with that seed. `step7_seeds.csv` has one row per seed; after polishing with "
                  "step 6's moves, the cheapest seed is kept.",
                  "", "| Day | Start cost (step 6 plan) | Best cost after annealing | Rounds accepted | "
                  "Seed kept | Miles (kept) | Routes (kept) | Cost (kept) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for d in days:
            day_rounds = [r for r in rounds if r["day"] == d]
            day_seeds = [r for r in seeds if r["day"] == d]
            kept = next(r for r in day_seeds if r["kept"])
            start = step6["miles_by_day"][d] + route_worth_miles * step6["routes_by_day"][d]
            accepted = sum(r["accepted"] for r in day_rounds)
            lines.append(f"| {d} | {_num(start):,} | {_num(min(r['cost_after_annealing'] for r in day_seeds)):,} | "
                         f"{accepted:,} of {len(day_rounds):,} | {kept['seed']} | {_num(kept['miles_after_polish']):,} | "
                         f"{kept['routes_after_polish']} | {_num(kept['cost_after_polish']):,} |")
    return lines


def _legend(vehicle: Vehicle, rules: Rules) -> list[str]:
    rest_line = ("- **Drive home:** no limit. If 11 h driving / 14 h duty would be passed, the driver takes a "
                 "10 h rest on the way (sleeper cab) and is back the next day."
                 if rules.rest_on_way_home else
                 "- **Drive home (strict reading used here):** the 11 h / 14 h limits also cover the drive home, "
                 "so no route rests.")
    return [
        "## Legend",
        "",
        "Columns of the method ladder (also in `benchmark.csv`):",
        "",
        "- **Step / Method / Starts from:** steps 1–3 build a plan from scratch; steps 4–7 improve the plan "
        "of the step before.",
        "- **Routes:** truck routes in the week (one truck, one driver, one day each). Mon–Fri: routes per day.",
        "- **Miles:** road miles for the week (from `distances.xlsx`), DC to DC.",
        "- **Change vs previous step:** this step's miles minus the row above (negative = fewer miles).",
        "- **Vans at once:** the most routes out at the same moment in the week, i.e. the vans needed. "
        "A van that comes back can leave again right away.",
        "- **Sleeper cabs at once:** the same count, for routes that rest overnight on the drive home only.",
        "- **Overnight routes:** routes whose driver rests 10 h on the drive home and is back the next day.",
        f"- **Avg fill:** total load ÷ ({vehicle.capacity_ft3:,g} ft³ × routes).",
        "- **Run time (s):** seconds the step took on our laptop. It changes a little from run to run; "
        "every other number is the same on every run.",
        "",
        "Limits every route passes (checked by our code, `tests/independent_check.py` and `Solution_Check.xlsm`):",
        "",
        f"- **Van space:** load ≤ {vehicle.capacity_ft3:,g} ft³.",
        f"- **Store hours:** the first store is reached at {rules.open_hour:g}:00 and every store is finished by "
        f"{rules.close_hour:g}:00, so store hours used ≤ {rules.store_window_h:g} h.",
        f"- **Driver, up to the last store:** driving ≤ {rules.max_drive_h:g} h and duty ≤ {rules.max_duty_h:g} h "
        "(duty = drive out + driving between stores + unloading).",
        rest_line,
        "- **Days:** orders from different days never share a route.",
        "",
        "The full column guide for every output file is in `README.md`.",
    ]


def write_results(steps: list, stats: list[dict], out_dir: str | Path, vehicle: Vehicle = VAN,
                  rules: Rules = RULES, route_worth_miles: float = 50) -> None:
    """benchmark.csv + RESULTS.md: one row per step of the ladder, plus summaries."""
    out_dir = Path(out_dir)
    rows = _benchmark_rows(steps, stats)
    _write_csv(out_dir / "benchmark.csv", BENCHMARK_COLUMNS, rows)
    (out_dir / "RESULTS.md").write_text(
        _results_markdown(steps, stats, rows, vehicle, rules, route_worth_miles), encoding="utf-8")


# ---------- iteration logs ----------

def write_iteration_logs(steps: list, out_dir: str | Path) -> None:
    """iterations/: every accepted move of steps 4-6, every round and every seed of step 7."""
    folder = Path(out_dir) / "iterations"
    folder.mkdir(parents=True, exist_ok=True)
    moves = [{"step": m["step"], "day": m["day"], "move_type": m["move_type"],
              "miles_change": _num(m["miles_change"])}
             for s in steps for m in s.log.moves]
    _write_csv(folder / "moves_steps4to6.csv", MOVES_COLUMNS, moves)
    rounds = [{"day": r["day"], "seed": r["seed"], "round": r["round"],
               "temperature_miles": _num(r["temperature_miles"], 3),
               "current_cost": _num(r["current_cost"]), "best_cost": _num(r["best_cost"]),
               "accepted": _yes_no(r["accepted"])}
              for s in steps for r in s.log.rounds]
    _write_csv(folder / "step7_convergence.csv", CONVERGENCE_COLUMNS, rounds)
    seeds = [{"day": r["day"], "seed": r["seed"],
              "cost_after_annealing": _num(r["cost_after_annealing"]),
              "miles_after_polish": _num(r["miles_after_polish"]),
              "routes_after_polish": r["routes_after_polish"],
              "cost_after_polish": _num(r["cost_after_polish"]),
              "kept": _yes_no(r["kept"])}
             for s in steps for r in s.log.seeds]
    _write_csv(folder / "step7_seeds.csv", SEEDS_COLUMNS, seeds)


# ---------- checker paste list ----------

def checker_ids(plan: Plan) -> list[int]:
    """Order ids in the checker's format: 0, route 1..., 0, route 2..., 0."""
    ids = [0]
    for day in plan:
        for route in plan[day]:
            ids += route + [0]
    return ids


def write_checker_list(plan: Plan, path: str | Path) -> None:
    """One id per line, ready to paste into column B of the checker's SolutionCheck sheet."""
    Path(path).write_text("\n".join(map(str, checker_ids(plan))) + "\n", encoding="utf-8")
