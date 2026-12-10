"""M2 outputs: benchmark table, plans, driver schedules, new delivery days, fleet options.

Every number here is recomputed from the saved plan with the full rule check
(fleet.check_plan_mixed + rules.check_route); nothing is copied from the search.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .config import DAYS
from .days import Block, check_assignment, day_cube, moves_from_home
from .fleet import MixedEvaluator, fleet_options, plan_stats_mixed, route_rows
from .report import clock, day_label, round_half_up
from .rules import driver_schedule


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        if not rows:
            f.write("")
            return
        fields = list(dict.fromkeys(k for r in rows for k in r))   # every column, first-seen order
        w = csv.DictWriter(f, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(rows)


def run_row(name: str, method: str, ev: MixedEvaluator, plan, bl: list[Block], assign: dict,
            band, seconds: float, note: str) -> dict:
    """One benchmark row (all from the plan itself)."""
    s = plan_stats_mixed(ev, plan)
    cube = day_cube(bl, assign)
    mean = sum(cube.values()) / len(DAYS)
    mv = moves_from_home(bl, assign)
    v, t = ev.van.name, ev.truck.name
    return {
        "run": name, "method": method, "seed": "", "move_penalty_miles": "",
        "balance_band": "none" if band is None else f"+/-{band:.0%}",
        "routes": s["routes"], "miles": int(round_half_up(s["miles"])),
        "vans_at_once": s[f"{v}_at_once"], "straight_trucks_at_once": s[f"{t}_at_once"],
        "trucks_at_once": s["trucks_at_once"],
        "van_routes": s[f"{v}_routes"], "straight_truck_routes": s[f"{t}_routes"],
        "van_sleepers_at_once": s[f"{v}_sleepers_at_once"],
        "straight_truck_sleepers_at_once": s[f"{t}_sleepers_at_once"],
        "overnight_routes": s["overnight_routes"],
        "avg_fill": round(s["avg_fill"], 4), "van_fill": round(s[f"{v}_fill"], 4),
        "straight_truck_fill": round(s[f"{t}_fill"], 4),
        "cost_miles_plus_50_per_route": int(round_half_up(s["miles"] + 50 * s["routes"])),
        "stores_with_changed_days": mv["stores_changed"], "blocks_moved": mv["blocks_moved"],
        "stores_with_swapped_days": mv["stores_with_swapped_days"],
        "max_day_cube_vs_avg": round(max(cube.values()) / mean - 1, 4),
        "min_day_cube_vs_avg": round(min(cube.values()) / mean - 1, 4),
        **{f"miles_{d}": int(round_half_up(s["miles_by_day"][d])) for d in DAYS},
        **{f"cube_{d}": int(round_half_up(cube[d])) for d in DAYS},
        **{f"routes_{d}": s["routes_by_day"][d] for d in DAYS},
        "run_time_s": round(seconds, 1), "what_changed": note,
    }


def write_plan_csv(ev: MixedEvaluator, plan, path: Path) -> None:
    rows = []
    for n, (day, r, veh, c) in enumerate(route_rows(ev, plan), 1):
        rows.append({"route": f"R{n:02d}", "day": day, "vehicle": veh.name,
                     "order_ids": " ".join(map(str, r)), "stops": c.stops,
                     "st_required_orders": sum(ev.inst.orders[o].needs_small_truck for o in r),
                     "miles": round(c.miles, 1), "load_ft3": round(c.load_ft3), "fill": round(c.fill, 4),
                     "leave_dc": clock(c.leave_dc_h), "last_store_done": clock(c.last_store_done_h),
                     "back_at_dc": clock(c.back_at_dc_h), "back_day": day_label(c.back_at_dc_h),
                     "driving_at_last_store_h": round(c.driving_at_last_store_h, 2),
                     "duty_at_last_store_h": round(c.duty_at_last_store_h, 2),
                     "rest_on_way_home": "yes" if c.rest_on_way_home else "no",
                     "tightest_rule": c.tightest_rule, "legal": "yes" if c.ok else "NO"})
    _write(path, rows)


def write_schedules_csv(ev: MixedEvaluator, plan, path: Path) -> None:
    rows = []
    for n, (day, r, veh, _c) in enumerate(route_rows(ev, plan), 1):
        for row in driver_schedule(ev.inst, r, veh, ev.rules_for(veh)):
            rows.append({"route": f"R{n:02d}", "day": day, "vehicle": veh.name, "event": row["event"],
                         "stop_no": row["stop_no"], "order_id": row["order_id"], "city": row["city"],
                         "arrive": clock(row["arrive_h"]) if row["arrive_h"] is not None else "",
                         "depart": clock(row["depart_h"]) if row["depart_h"] is not None else "",
                         "leg_miles": round(row["leg_miles"], 1) if row["leg_miles"] != "" else "",
                         "driving_so_far_h": round(row["driving_so_far_h"], 2),
                         "duty_so_far_h": round(row["duty_so_far_h"], 2)})
    _write(path, rows)


def write_day_plan_csv(inst_home, bl: list[Block], assign: dict, path: Path) -> None:
    """One row per store: its delivery days before and after."""
    by_store = {}
    for k, b in enumerate(bl):
        e = by_store.setdefault(b.store, {"old": [], "new": [], "cube": 0.0})
        e["old"].append(b.home_day)
        e["new"].append(assign[k])
        e["cube"] += b.cube
    rows = []
    for z in sorted(by_store):
        e = by_store[z]
        old = sorted(e["old"], key=DAYS.index)
        new = sorted(e["new"], key=DAYS.index)
        rows.append({"store_zip": z, "city": inst_home.locations[z]["city"],
                     "visits_per_week": len(old), "old_days": "-".join(old), "new_days": "-".join(new),
                     "changed": "yes" if old != new else "no", "weekly_cube_ft3": round(e["cube"])})
    _write(path, rows)


def write_checker_m2(ev: MixedEvaluator, plan, path: Path) -> None:
    """Input for tests/independent_check_m2.py: day, truck, order ids, one route per line."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for day, r, veh, _ in route_rows(ev, plan):
            f.write(f"{day},{veh.name},{' '.join(map(str, r))}\n")


def fleet_rows(name: str, ev: MixedEvaluator, plan) -> list[dict]:
    return [{"run": name, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items()}}
            for o in fleet_options(ev, plan)]


def results_markdown(rows: list[dict], best: str, m1: dict, path: Path, extra: list[str]) -> None:
    b = next(r for r in rows if r["run"] == best)
    lines = ["# NHG M2 results (generated by run_m2.py; do not edit by hand)", "",
             f"Recommended plan: **{best}**. {b['routes']} routes, {b['miles']:,} miles, "
             f"{b['vans_at_once']} vans + {b['straight_trucks_at_once']} straight trucks at once, "
             f"average fill {b['avg_fill']:.1%}, {b['stores_with_changed_days']} stores on new days.", "",
             f"Change vs M1 (vans only, {m1['miles']:,} miles, {m1['routes']} routes, {m1['vans']} vans, "
             f"fill {m1['fill']:.1%}): miles {b['miles'] - m1['miles']:+,}, routes {b['routes'] - m1['routes']:+}, "
             f"trucks {b['trucks_at_once'] - m1['vans']:+}, fill {100 * (b['avg_fill'] - m1['fill']):+.1f} points.",
             "", "| Run | Method | Band | Routes | Miles | Vans | STs | Fill | Stores moved | Max/min day cube vs avg | Run time (s) |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['run']} | {r['method']} | {r['balance_band']} | {r['routes']} | {r['miles']:,} | "
                     f"{r['vans_at_once']} | {r['straight_trucks_at_once']} | {r['avg_fill']:.1%} | "
                     f"{r['stores_with_changed_days']} | {r['max_day_cube_vs_avg']:+.1%} / {r['min_day_cube_vs_avg']:+.1%} | "
                     f"{r['run_time_s']} |")
    lines += [""] + extra
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
