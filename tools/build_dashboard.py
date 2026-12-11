"""Build docs/index.html, the results dashboard, from saved results only.

    python tools/build_dashboard.py      # rebuild from docs/verification.json + Code/results

reproduce.py calls build() at the end of every run, so the dashboard always shows the last run.
Nothing here is typed in by hand: every number comes from docs/verification.json (written by
reproduce.py) or from the result files the solvers wrote (Code/results, Code/m3/logs).

The route map in the header is drawn from the recommended M2 plan and the store locations in
Data/deliveries.xlsx. The data is not public, so the drawn shapes (screen points only, the same
map the README banner shows) are kept in docs/route_map.json and reused when the data is absent.
The page is one self-contained file (no internet needed), light and dark, phone-friendly.
"""
from __future__ import annotations

import csv
import json
import math
import re
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path


def mn(text: str) -> str:
    """Typeset minus signs: '-997' -> '−997'."""
    return re.sub(r"(?<![\w.])-(?=\d)", "−", str(text))

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
DAY_NAMES = dict(zip(DAYS, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]))
FALLBACK_REPO = "https://github.com/AryanAnandGupta/nhg-routing-team4"
DEPOT = "01887"          # Wilmington, MA
MAP_W, MAP_H = 560, 520


# ---------------------------------------------------------------- data

def _csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _repo_url(root: Path) -> str:
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True,
                             text=True, check=True).stdout.strip()
        url = url.removesuffix(".git")
        if url.startswith("git@github.com:"):
            url = "https://github.com/" + url.split(":", 1)[1]
        return url if url.startswith("https://github.com/") else FALLBACK_REPO
    except (OSError, subprocess.CalledProcessError):
        return FALLBACK_REPO


def route_map(root: Path) -> dict | None:
    """Screen points of the recommended plan's routes. Drawn from the data if present, else cached."""
    cache = root / "docs" / "route_map.json"
    data = root / "Data" / "deliveries.xlsx"
    if data.exists():
        import warnings
        import openpyxl
        warnings.filterwarnings("ignore", module="openpyxl")
        wb = openpyxl.load_workbook(data, read_only=True, data_only=True)
        loc = {str(r[0]).zfill(5): (float(r[1]), float(r[2]))
               for r in list(wb["LocationTable"].iter_rows(values_only=True))[1:] if r[0]}
        zip_of = {int(r[0]): str(r[2]).zfill(5)
                  for r in list(wb["OrderTable"].iter_rows(values_only=True))[1:] if r[0] not in (None, 0)}
        wb.close()
        stores = sorted(set(zip_of.values()))
        k = math.cos(math.radians(42.5))                       # longitude squeeze at New England's latitude
        xs = [loc[z][0] * k for z in stores + [DEPOT]]
        ys = [loc[z][1] for z in stores + [DEPOT]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = 14
        s = min((MAP_W - 2 * pad) / (x1 - x0), (MAP_H - 2 * pad) / (y1 - y0))
        ox, oy = (MAP_W - s * (x1 - x0)) / 2, (MAP_H - s * (y1 - y0)) / 2

        def P(z):
            return round(ox + (loc[z][0] * k - x0) * s, 1), round(MAP_H - oy - (loc[z][1] - y0) * s, 1)

        routes = []
        for r in _csv(root / "Code" / "results" / "m2" / "best_plan.csv"):
            zs = [DEPOT] + [zip_of[int(i)] for i in r["order_ids"].split()] + [DEPOT]
            routes.append({"v": "st" if r["vehicle"] != "van" else "van",
                           "pts": " ".join(f"{x},{y}" for x, y in map(P, zs))})
        m = {"w": MAP_W, "h": MAP_H, "routes": routes, "stores": [P(z) for z in stores], "depot": P(DEPOT)}
        cache.write_text(json.dumps(m, separators=(",", ":")), encoding="utf-8", newline="\n")
        return m
    return json.loads(cache.read_text("utf-8")) if cache.exists() else None


def load(root: Path) -> dict:
    code = root / "Code"
    v = json.loads((root / "docs" / "verification.json").read_text("utf-8"))
    m1 = _csv(code / "results" / "benchmark.csv")
    m2 = {r["run"]: r for r in _csv(code / "results" / "m2" / "benchmark_m2.csv")}
    m3 = {d: json.loads((code / "m3" / "logs" / f"routes_{d}.json").read_text("utf-8")) for d in DAYS}
    return {"v": v, "m1": m1, "m2": m2, "m3": m3, "repo": _repo_url(root), "map": route_map(root)}


# ---------------------------------------------------------------- small helpers

def n0(x) -> str:
    return f"{float(x):,.0f}"


def pct(x, digits=1) -> str:
    return f"{float(x):.{digits}%}"


def link(repo: str, path: str, text: str, cls="") -> str:
    c = f' class="{cls}"' if cls else ""
    return f'<a{c} href="{repo}/blob/main/{escape(path)}">{text}</a>'


def head(eyebrow: str, title: str, lede: str = "") -> str:
    p = f'<p class="lede2">{lede}</p>' if lede else ""
    return f'<div class="sh"><span class="eyebrow">{eyebrow}</span><h2>{title}</h2>{p}</div>'


def strip(items: list[tuple[str, str, str]]) -> str:
    """A row of figures with hairline dividers: (label, value, sub)."""
    cells = "".join(f'<div class="fig"><span class="fig-l">{l}</span><span class="fig-v">{v}</span>'
                    + (f'<span class="fig-s">{s}</span>' if s else "") + '</div>' for l, v, s in items)
    return f'<div class="strip">{cells}</div>'


def bars(items: list[dict], vmax: float, unit="mi", note="") -> str:
    """Horizontal bars from zero. items: label, value, tip, cls ('' gray, 'hi' blue)."""
    out = ['<div class="bars" role="list">']
    for it in items:
        w = 100 * it["value"] / vmax
        out.append(
            f'<div class="bar-row {it.get("cls", "")}" role="listitem" tabindex="0" data-tip="{escape(it["tip"])}">'
            f'<span class="bar-lbl">{it["label"]}</span>'
            f'<span class="track"><span class="fill" style="width:{w:.2f}%"></span></span>'
            f'<span class="bar-val">{n0(it["value"])}<small> {unit}</small></span></div>')
    out.append("</div>")
    if note:
        out.append(f'<p class="axis-note">{note}</p>')
    return "".join(out)


ICONS = {
    "check": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m4 12 5 5L20 6"/></svg>',
    "arrow": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    "doc": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6"/></svg>',
    "deck": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4h18v12H3zM12 16v4M8 20h8"/></svg>',
    "book": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 21V5"/></svg>',
    "spark": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/></svg>',
    "gh": '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" stroke="none" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.06-.49.06-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8"/></svg>',
}


def map_svg(m: dict | None) -> str:
    if not m:
        return ""
    lines = []
    ordered = sorted(m["routes"], key=lambda r: r["v"] != "van")          # vans below, trucks on top
    for i, r in enumerate(ordered):
        lines.append(f'<polyline class="rt {r["v"]}" style="--i:{i}" pathLength="1" points="{r["pts"]}"/>')
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="2.1"/>' for x, y in m["stores"])
    dx, dy = m["depot"]
    n_st = sum(r["v"] == "st" for r in m["routes"])
    return f'''<figure class="map">
<svg viewBox="0 0 {m["w"]} {m["h"]}" role="img" aria-label="Map of the recommended plan: {len(m["routes"])} routes from the Wilmington DC, {n_st} of them straight trucks.">
<defs><radialGradient id="glow"><stop offset="0" stop-color="#4493f8" stop-opacity=".45"/><stop offset="1" stop-color="#4493f8" stop-opacity="0"/></radialGradient>
<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<g class="routes">{"".join(lines)}</g><g class="stores">{dots}</g>
<circle class="halo" cx="{dx}" cy="{dy}" r="34" fill="url(#glow)"/><circle class="pulse" cx="{dx}" cy="{dy}" r="7"/>
<rect class="depot" x="{dx - 6}" y="{dy - 6}" width="12" height="12" rx="3"/>
<text class="dc" x="{dx + 14}" y="{dy + 4}">Wilmington DC</text></svg>
<figcaption><span><i class="k van"></i>van route</span><span><i class="k st"></i>straight-truck route</span><span><i class="k dot"></i>store</span></figcaption>
</figure>'''


# ---------------------------------------------------------------- sections

def hero(d: dict) -> str:
    v, m2, m3 = d["v"], d["m2"], d["m3"]
    best, base = m2["B_band10_seed2"], m2["M2_0_fixed_days"]
    floor = sum(m3[x]["floor"] for x in DAYS)
    nums = v["numbers"]
    checked = [r for r in nums if r["match"] != "-"]
    ok = [r for r in checked if r["match"] == "yes"]
    skipped = len(nums) - len(checked)
    saved = int(base["miles"]) - int(best["miles"])
    built = datetime.fromisoformat(v["built"])
    when = f"{built:%b} {built.day}, {built:%Y}"
    all_ok = len(ok) == len(checked) and not v.get("problems")
    badge = (f'<span class="verified">{ICONS["check"]}{len(ok)} of {len(checked)} reported numbers reproduced'
             f'{f" · {skipped} skipped" if skipped else ""}</span>' if all_ok
             else f'<span class="verified bad">✗ {len(checked) - len(ok)} reported number(s) differ</span>')
    figs = "".join(f'<div class="hfig"><span class="hv{c}" data-count>{val}</span><span class="hl">{lab}</span></div>' for val, lab, c in [
        (n0(best["miles"]), "miles a week, recommended plan", " blue"),
        (f"−{saved:,}", f"miles a week vs today's days ({saved / int(base['miles']):.1%})", ""),
        (f'{best["vans_at_once"]} + {best["straight_trucks_at_once"]}', "vans + straight trucks out at once", ""),
        (f"{floor:,.1f}", "proven floor, fixed-day week", " orange"),
    ])
    return f'''
<section class="hero">
  <div class="hero-in">
    <div class="hero-text">
      <span class="kicker">Team 4 · IE 7200 Supply Chain Engineering</span>
      <h1>Fewer miles.<br><span>Every rule kept.</span></h1>
      <p class="hero-lede">Weekly truck routes for Northeastern Home Goods: 261 orders from one warehouse in Wilmington, MA
      to 123 stores across New England. Every figure here comes from a fresh run of our code, and every plan is replayed
      by checkers that share no code with the engine.</p>
      <div class="hero-meta">{badge}<span class="built">Checked {when} at <code>{escape(v.get("commit") or "n/a")}</code> ·
      Python {escape(v["python"])} · {v["seconds"]} s</span></div>
    </div>
    {map_svg(d["map"])}
  </div>
  <div class="hfigs">{figs}</div>
</section>'''


def overview(d: dict) -> str:
    v, m1, m2, m3, repo = d["v"], d["m1"], d["m2"], d["m3"], d["repo"]
    best, base = m2["B_band10_seed2"], m2["M2_0_fixed_days"]
    m1_first, m1_best = int(m1[0]["miles"]), int(m1[-1]["miles"])
    floor = sum(m3[x]["floor"] for x in DAYS)
    m3_week = sum(v.get("extra", {}).get("m3_plan_by_day", {}).values())
    nums = v["numbers"]
    checked = [r for r in nums if r["match"] != "-"]
    ok = [r for r in checked if r["match"] == "yes"]

    steps = [
        ("m1", "Milestone 1", "Fixed days, vans only", f"{m1_best:,}", "miles a week",
         f"−{m1_first - m1_best:,} vs our first plan", f"7 methods, each starting from the last"),
        ("m2", "Milestone 2", "Flexible days, mixed fleet", n0(best["miles"]), "miles a week",
         f"−{int(base['miles']) - int(best['miles']):,} vs today's days", f'{best["stores_with_changed_days"]} stores on new days, {pct(best["avg_fill"])} full'),
        ("m3", "Milestone 3", "How close to the best", f"{floor:,.1f}", "proven floor",
         f"M1 is {(m1_best - floor) / floor:.1%} above it", (f"a better Tuesday brings the week to {m3_week:,}" if m3_week else "")),
    ]
    journey = "".join(
        f'<a class="step s-{i}" href="#{i}" data-goto="{i}"><span class="step-n">{n}</span><span class="step-t">{t}</span>'
        f'<span class="step-v">{val}<small> {unit}</small></span><span class="chip">{chip}</span>'
        f'<span class="step-s">{sub}</span><span class="step-go">See {n.split()[1] and "M" + n.split()[1]} {ICONS["arrow"]}</span></a>'
        for i, n, t, val, unit, chip, sub in steps)

    groups = {"tests": "Tests", "m1": "Milestone 1 · fixed days, vans only", "m2": "Milestone 2 · flexible days, mixed fleet",
              "m3": "Milestone 3 · lower bound"}
    trs, last = [], None
    for r in nums:
        if r["milestone"] != last:
            last = r["milestone"]
            trs.append(f'<tr class="grp"><th colspan="4" scope="colgroup">{groups.get(last, last)}</th></tr>')
        badge = {"yes": f'<span class="badge good">{ICONS["check"]}<span class="bt">Match</span></span>',
                 "NO": '<span class="badge bad">✗<span class="bt"> Differs</span></span>'}.get(
            r["match"], '<span class="badge skip">–<span class="bt"> Skipped</span></span>')
        trs.append(f'<tr><td>{escape(r["number"])}</td><td class="num">{mn(escape(r["expected"]))}</td>'
                   f'<td class="num">{mn(escape(r["got"]))}</td><td>{badge}</td></tr>')
    frac = len(ok) / len(checked) if checked else 0
    ring = (f'<svg class="ring" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52" class="ring-bg"/>'
            f'<circle cx="60" cy="60" r="52" class="ring-fg" pathLength="1" style="--p:{frac:.4f}"/></svg>')

    return hero(d) + f'''
{head("The journey", "Three milestones, one engine", "Each milestone builds on the last, with the same rule check underneath. Click one to open it.")}
<div class="journey">{journey}</div>

{head("Audit", "Reported vs fresh run", f"Each number in our report next to what the code produced on this run. {link(repo, 'reproduce.py', '<code>reproduce.py</code>')} exits with an error if any differ.")}
<div class="audit">
  <div class="audit-sum">
    <div class="ring-wrap">{ring}<div class="ring-t"><b>{len(ok)}</b><span>of {len(checked)}</span></div></div>
    <p><b>{"Every reported number reproduced." if len(ok) == len(checked) else "Some numbers differ."}</b>
    Tests, three plans replayed by an independent checker, and a full re-solve of M1, M2 and M3.</p>
  </div>
  <div class="tbl"><table class="verify"><thead><tr><th scope="col">Number</th><th scope="col" class="num">In our report</th>
  <th scope="col" class="num">Fresh run</th><th scope="col"><span class="sr">Result</span></th></tr></thead>
  <tbody>{"".join(trs)}</tbody></table></div>
</div>

{head("Read more", "The full story")}
<div class="links">
  {link(repo, "reports/NHG_Team4_Final_Report.pdf", f'<span class="li">{ICONS["doc"]}</span><b>Final report</b><span>The whole story in 12 pages</span>', "lk")}
  {link(repo, "reports/NHG_Team4_Pitch_Deck.pdf", f'<span class="li">{ICONS["deck"]}</span><b>Pitch deck</b><span>The 15-minute version</span>', "lk")}
  {link(repo, "RUNBOOK.md", f'<span class="li">{ICONS["book"]}</span><b>Runbook</b><span>Running it every week at NHG</span>', "lk")}
  {link(repo, "docs/AI_USAGE.md", f'<span class="li">{ICONS["spark"]}</span><b>AI use log</b><span>What AI did and how we checked it</span>', "lk")}
</div>'''


def tab_m1(d: dict) -> str:
    m1, repo = d["m1"], d["repo"]
    best = m1[-1]
    vmax = max(int(r["miles"]) for r in m1) * 1.02
    items = []
    for r in m1:
        ch = r["miles_change_vs_previous_step"]
        items.append({
            "label": f'<b>{r["step"]}</b>{escape(r["method"])}',
            "value": int(r["miles"]), "cls": "hi" if r is best else "",
            "tip": f'{r["method"]}: {int(r["miles"]):,} mi, {r["routes"]} routes, {float(r["runtime_s"]):.1f} s'
                   + (f', {int(ch):+,} vs previous step' if ch else '') + f'. {r["what_it_does"]}',
        })
    run_s = sum(float(r["runtime_s"]) for r in m1)
    rows = "".join(
        f'<tr{" class=best" if r is best else ""}><td class="num">{r["step"]}</td><td>{escape(r["method"])}</td><td>{escape(r["starts_from"])}</td>'
        f'<td class="num">{n0(r["miles"])}</td><td class="num">{r["routes"]}</td><td class="num">{r["vans_at_once"]}</td>'
        f'<td class="num">{r["avg_fill_pct"]}%</td><td class="num">{float(r["runtime_s"]):.2f}</td>'
        f'<td class="desc">{escape(r["what_it_does"])}</td></tr>' for r in m1)
    return f'''
{head("Milestone 1", "Seven methods, each starting from the last",
      "Vans only, each store on its usual day. Weekly road miles from <code>distances.xlsx</code>; the blue bar is the plan we kept.")}
{strip([("Weekly miles", n0(best["miles"]), f'−{int(m1[0]["miles"]) - int(best["miles"]):,} vs step 1'),
        ("Routes", best["routes"], ""),
        ("Vans out at once", best["vans_at_once"], f'{best["sleeper_cabs_at_once"]} with sleeper cabs'),
        ("Overnight routes", best["overnight_routes"], ""),
        ("Average fill", best["avg_fill_pct"] + "%", ""),
        ("All 7 methods", f"{run_s:.0f} s", "total run time")])}
<div class="card">{bars(items, vmax, note="Bars start at zero. Hover or tap a bar for routes, run time and what the step does.")}</div>
<details><summary>Every method in a table</summary><div class="tbl"><table>
<thead><tr><th class="num">Step</th><th>Method</th><th>Starts from</th><th class="num">Miles</th><th class="num">Routes</th>
<th class="num">Vans</th><th class="num">Fill</th><th class="num">Seconds</th><th>What it does</th></tr></thead>
<tbody>{rows}</tbody></table></div></details>
<p class="files">Files {link(repo, "Code/results/best_plan.csv", "routes")} {link(repo, "Code/results/best_driver_schedules.csv", "driver schedules")}
{link(repo, "Code/results/benchmark.csv", "benchmark")} {link(repo, "reports/M1_Progress_Report_Team4.pdf", "M1 report")}</p>'''


def tab_m2(d: dict) -> str:
    m2, repo = d["m2"], d["repo"]
    picks = [("M2_0_fixed_days", "Fixed days, mixed fleet", "the fair baseline: today's delivery days"),
             ("A_band10", "Method A · two-stage", "choose days with a MIP, then route each day"),
             ("B_band10_seed2", "Method B · integrated", "search days and routes together (recommended)")]
    vmax = max(int(m2[k]["miles"]) for k, _, _ in picks) * 1.02
    items = [{"label": escape(lbl), "value": int(m2[k]["miles"]), "cls": "hi" if k == "B_band10_seed2" else "",
              "tip": f'{lbl}: {int(m2[k]["miles"]):,} mi, {m2[k]["routes"]} routes, {m2[k]["vans_at_once"]} vans + '
                     f'{m2[k]["straight_trucks_at_once"]} straight trucks, {pct(m2[k]["avg_fill"])} fill, '
                     f'{m2[k]["stores_with_changed_days"]} stores on new days. {what}.'}
             for k, lbl, what in picks]
    best, base = m2["B_band10_seed2"], m2["M2_0_fixed_days"]
    day_max = max(int(best[f"miles_{x}"]) for x in DAYS) * 1.05
    day_items = [{"label": DAY_NAMES[x], "value": int(best[f"miles_{x}"]), "cls": "hi",
                  "tip": f'{DAY_NAMES[x]}: {int(best[f"miles_{x}"]):,} mi in {best[f"routes_{x}"]} routes, '
                         f'{int(float(best[f"cube_{x}"])):,} ft³ delivered'} for x in DAYS]
    rows = "".join(
        f'<tr{" class=best" if k == "B_band10_seed2" else ""}><td><code>{escape(k)}</code></td><td>{escape(r["method"])}</td>'
        f'<td>{escape(r["balance_band"])}</td><td class="num">{n0(r["miles"])}</td><td class="num">{r["routes"]}</td>'
        f'<td class="num">{r["vans_at_once"]} + {r["straight_trucks_at_once"]}</td><td class="num">{r["stores_with_changed_days"]}</td>'
        f'<td class="num">{float(r["run_time_s"]):.0f}</td></tr>' for k, r in m2.items())
    return f'''
{head("Milestone 2", "Straight trucks and flexible days",
      "Tight-dock stores need the 1,400 ft³ straight truck, and stores may move to other days if they keep their weekly visits and each day's load stays within ±10% of the average.")}
{strip([("Weekly miles", n0(best["miles"]), f'−{int(base["miles"]) - int(best["miles"]):,} vs fixed days'),
        ("Routes", best["routes"], ""),
        ("Out at once", f'{best["vans_at_once"]} + {best["straight_trucks_at_once"]}', "vans + straight trucks"),
        ("Stores on new days", best["stores_with_changed_days"], ""),
        ("Average fill", pct(best["avg_fill"]), ""),
        ("Busiest day", mn(f'{float(best["max_day_cube_vs_avg"]):+.1%}'),
         mn(f'load vs average; quietest {float(best["min_day_cube_vs_avg"]):+.1%}'))])}
<div class="grid2">
  <div class="card"><h3>Three ways to plan the same week</h3>{bars(items, vmax, note="Bars start at zero. Each bar is a full week with straight trucks where needed.")}</div>
  <div class="card"><h3>The recommended plan, day by day</h3>{bars(day_items, day_max)}</div>
</div>
<details><summary>All {len(m2)} runs: balance bands, seeds, move penalties</summary><div class="tbl"><table>
<thead><tr><th>Run</th><th>Method</th><th>Balance band</th><th class="num">Miles</th><th class="num">Routes</th>
<th class="num">Vans + trucks</th><th class="num">Stores moved</th><th class="num">Seconds</th></tr></thead>
<tbody>{rows}</tbody></table></div></details>
<p class="files">Files {link(repo, "Code/results/m2/best_plan.csv", "routes")} {link(repo, "Code/results/m2/best_delivery_days.csv", "new delivery days")}
{link(repo, "Code/results/m2/best_driver_schedules.csv", "driver schedules")} {link(repo, "reports/NHG_Team4_M2_Decision_Memo.pdf", "M2 memo")}</p>'''


def tab_m3(d: dict) -> str:
    m3, v, repo = d["m3"], d["v"], d["repo"]
    plan = v.get("extra", {}).get("m3_plan_by_day", {})
    floor = sum(m3[x]["floor"] for x in DAYS)
    m1w = sum(m3[x]["plan_miles"] for x in DAYS)
    vmax = max(max(m3[x]["plan_miles"] for x in DAYS), max(plan.values(), default=0)) * 1.04
    groups = []
    for x in DAYS:
        f, a, b = m3[x]["floor"], m3[x]["plan_miles"], plan.get(x)
        fl = f'<span class="floor" style="left:{100 * f / vmax:.2f}%" aria-hidden="true"></span>'

        def row(cls, name, val):
            return (f'<div class="bar-row {cls}" tabindex="0" data-tip="{DAY_NAMES[x]}, {name}: {val:,} mi · floor {f:,.1f} mi · '
                    f'{(val - f) / f:.1%} above the floor"><span class="bar-lbl">{name}</span><span class="track">'
                    f'<span class="fill" style="width:{100 * val / vmax:.2f}%"></span>{fl}</span>'
                    f'<span class="bar-val">{val:,}<small> mi</small></span></div>')
        groups.append(f'<div class="day"><h4>{DAY_NAMES[x]} <span>floor {f:,.1f}</span></h4>{row("", "M1 plan", a)}'
                      + (row("hi", "M3 plan", b) if b else "") + '</div>')
    m3w = sum(plan.values())
    worst = max(DAYS, key=lambda x: m3[x]["plan_miles"] - m3[x]["floor"])
    return f'''
{head("Milestone 3", "How close are we to the best possible plan?",
      "Column generation prices new routes against each day's plan until no cheaper route exists. That proves no legal fixed-day plan can be shorter than the floor. It applies to the M1 rules: fixed days, vans only.")}
{strip([("Proven floor", f"{floor:,.1f}", "miles, sum of five day floors"),
        ("M1 plan", f"{m1w:,}", f"{(m1w - floor) / floor:.1%} above the floor"),
        ("M3 plan", f"{m3w:,}" if m3w else "not run", f"{(m3w - floor) / floor:.1%} above the floor" if m3w else ""),
        ("Biggest gap", DAY_NAMES[worst], f"{m3[worst]['plan_miles'] - m3[worst]['floor']:,.0f} mi above its floor")])}
<div class="card"><div class="legend"><span><i class="sw gray"></i>M1 plan</span><span><i class="sw blue"></i>M3 plan</span>
<span><i class="sw orange"></i>Proven floor</span></div>
<div class="days">{"".join(groups)}</div>
<p class="axis-note">Bars start at zero. The orange line is the floor: no legal plan for that day can be left of it.</p></div>
<p class="files">Files {link(repo, "Code/m3/results/cg_m1_plan.csv", "M3 routes")} {link(repo, "Code/m3/README.md", "how M3 works")}
{link(repo, "reports/NHG_Team4_M3_Insight_Memo.pdf", "M3 memo")}</p>'''


def tab_reproduce(d: dict) -> str:
    v, repo = d["v"], d["repo"]
    names = {"tests": "Tests", "m1": "M1", "m2": "M2", "m3": "M3"}
    ran = f'<span class="badge good">{ICONS["check"]}<span class="bt">ran</span></span>'
    failed = '<span class="badge bad">✗<span class="bt"> failed</span></span>'
    total = sum(s["seconds"] for s in v["steps"]) or 1
    rows = "".join(
        f'<tr><td><code>{escape(s["step"].split(" (")[0])}</code></td><td>{names.get(s["milestone"], s["milestone"])}</td>'
        f'<td class="tbar"><span style="width:{100 * s["seconds"] / total:.1f}%"></span></td>'
        f'<td class="num">{s["seconds"]:.1f} s</td><td>{ran if s["ok"] else failed}</td></tr>'
        for s in v["steps"])
    return f'''
{head("Reproduce", "Run it yourself",
      f'The two course data files are not public. Put <code>deliveries.xlsx</code> and <code>distances.xlsx</code> in {link(repo, "Data/README.md", "<code>Data/</code>")}, then:')}
<div class="cmd"><div class="cmd-bar"><i></i><i></i><i></i><span>terminal</span></div><pre><code><span class="pr">$</span> pip install -r Code/requirements.txt
<span class="pr">$</span> python reproduce.py   <span class="cm"># about 2-5 min · --quick for 30 s</span></code></pre>
<button type="button" class="copy" data-copy="pip install -r Code/requirements.txt&#10;python reproduce.py">Copy</button></div>
<p class="note">Python 3.11 or newer. On a Mac, type <code>python3</code> and <code>pip3</code>. It re-solves, re-checks, compares
every number, rebuilds this page and opens it. <code>--quick</code> only prints its table.</p>
<div class="card flush"><h3 class="pad">The last run, step by step</h3><div class="tbl bare"><table class="steps"><thead><tr><th>Step</th><th>Part</th>
<th class="tbar-h"><span class="sr">Share of run time</span></th><th class="num">Time</th><th><span class="sr">Result</span></th></tr></thead>
<tbody>{rows}</tbody></table></div></div>
<p class="files">Longer runs (all 37 M2 runs, about 45 min; one full M3 day, 5 to 14 min) {link(repo, "Code/README.md", "Code/README.md")}
{link(repo, "Code/m3/README.md", "Code/m3/README.md")}</p>'''


# ---------------------------------------------------------------- page

CSS = r"""
:root{color-scheme:light;
--bg:#f6f7f9;--surface:#fff;--ink:#0f1720;--ink2:#5b6672;--ink3:#8a949e;--line:#e6e8ec;--line2:#eef0f3;
--track:#eef0f3;--gray:#b9bec6;--blue:#2a78d6;--blue2:#5aa2f0;--orange:#e8622c;
--good:#0f7a2a;--good-bg:#e6f6ea;--bad:#b42318;--bad-bg:#fdecea;
--shadow:0 1px 1px rgba(15,23,32,.04),0 2px 6px rgba(15,23,32,.05),0 12px 32px -12px rgba(15,23,32,.12);
--r:18px}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
--bg:#0a0d12;--surface:#11161d;--ink:#e8edf3;--ink2:#9aa4af;--ink3:#6c7682;--line:#222a34;--line2:#1a2129;
--track:#1b222b;--gray:#4a5462;--blue:#4493f8;--blue2:#79b4ff;--orange:#f0783f;
--good:#5bd17a;--good-bg:#0f2a19;--bad:#ff7b72;--bad-bg:#3a1513;
--shadow:0 1px 0 rgba(255,255,255,.03) inset,0 12px 32px -16px rgba(0,0,0,.6)}}
*{box-sizing:border-box}html{scroll-padding-top:5rem}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 "Inter var","Inter",system-ui,-apple-system,"Segoe UI",sans-serif;font-feature-settings:"cv11","ss01";
-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}
a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}
code{font:.86em ui-monospace,"SF Mono","Cascadia Code",Consolas,monospace}
.wrap{max-width:1160px;margin:auto;padding:0 1.5rem}

/* header */
header{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--bg) 78%,transparent);
backdrop-filter:saturate(1.6) blur(14px);-webkit-backdrop-filter:saturate(1.6) blur(14px);border-bottom:1px solid var(--line)}
.hd{display:flex;align-items:center;gap:1.25rem;height:60px}
.brand{display:flex;align-items:center;gap:.6rem;font-weight:650;letter-spacing:-.01em;white-space:nowrap}
.logo{width:26px;height:26px;border-radius:8px;background:linear-gradient(135deg,#1d4f91,#4493f8);display:grid;place-items:center;
box-shadow:0 2px 8px -2px rgba(42,120,214,.6)}
.logo svg{width:15px;height:15px;stroke:#fff;fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
nav{display:flex;gap:.15rem;padding:.25rem;background:var(--track);border-radius:12px;overflow-x:auto;scrollbar-width:none}
nav::-webkit-scrollbar{display:none}
nav button{font:inherit;font-size:.86rem;font-weight:500;background:none;border:0;color:var(--ink2);padding:.38rem .8rem;
border-radius:9px;cursor:pointer;white-space:nowrap;transition:color .15s,background .15s}
nav button:hover{color:var(--ink)}
nav button[aria-selected=true]{background:var(--surface);color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.08),0 0 0 1px var(--line)}
.gh{margin-left:auto;display:inline-flex;align-items:center;gap:.45rem;font-size:.84rem;font-weight:500;color:var(--ink2);
border:1px solid var(--line);border-radius:10px;padding:.38rem .75rem;white-space:nowrap}
.gh:hover{color:var(--ink);text-decoration:none;border-color:var(--ink3)}.gh svg{width:15px;height:15px}
:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:6px}

/* hero: always dark, like the README banner */
.hero{position:relative;margin:1.5rem 0 0;border-radius:28px;overflow:hidden;color:#e8edf3;isolation:isolate;
background:radial-gradient(900px 480px at 82% 30%,rgba(68,147,248,.22),transparent 60%),
radial-gradient(600px 400px at 0% 100%,rgba(240,120,63,.10),transparent 60%),linear-gradient(180deg,#0d131c,#080b10);
box-shadow:0 30px 60px -30px rgba(8,12,20,.55),0 0 0 1px rgba(255,255,255,.06) inset}
.hero::before{content:"";position:absolute;inset:0;z-index:-1;opacity:.5;
background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);
background-size:44px 44px;mask-image:radial-gradient(ellipse at 70% 40%,#000 20%,transparent 75%)}
.hero-in{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:1rem;align-items:center;padding:3.2rem 3.2rem 1rem}
.kicker{display:inline-block;font-size:.72rem;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:#8fb8f0;
padding:.3rem .7rem;border:1px solid rgba(143,184,240,.25);border-radius:99px;background:rgba(68,147,248,.08)}
.hero h1{font-size:clamp(2.3rem,5.2vw,4rem);line-height:1.02;letter-spacing:-.035em;font-weight:700;margin:1.1rem 0 1.1rem}
.hero h1 span{background:linear-gradient(90deg,#79b4ff,#4493f8 45%,#a6c8ff);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero-lede{color:#a7b1bd;max-width:52ch;margin:0;font-size:1.02rem}
.hero-meta{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem 1rem;margin-top:1.6rem}
.verified{display:inline-flex;align-items:center;gap:.45rem;font-size:.84rem;font-weight:600;color:#7ee29b;
background:rgba(46,160,67,.14);border:1px solid rgba(126,226,155,.25);padding:.35rem .8rem;border-radius:99px}
.verified svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.verified.bad{color:#ffa198;background:rgba(248,81,73,.14);border-color:rgba(255,161,152,.3)}
.built{font-size:.78rem;color:#7d8794}.built code{color:#a7b1bd}
.map{margin:0;position:relative}.map svg{width:100%;height:auto;display:block;max-height:440px}
.rt{fill:none;stroke-linejoin:round;stroke-linecap:round;stroke-dasharray:1;stroke-dashoffset:0}
.rt.van{stroke:#7d8aa0;stroke-opacity:.5;stroke-width:1.2}
.rt.st{stroke:#4493f8;stroke-opacity:.95;stroke-width:1.7;filter:url(#soft)}
.stores circle{fill:#dbe4ee;fill-opacity:.75}
.depot{fill:#fff;stroke:#0b1017;stroke-width:2.5}
.pulse{fill:none;stroke:#79b4ff;stroke-width:1.5;transform-origin:center;transform-box:fill-box}
.dc{font-size:12.5px;font-weight:600;fill:#e8edf3;paint-order:stroke;stroke:#0b1017;stroke-width:4px}
.map figcaption{display:flex;flex-wrap:wrap;justify-content:center;gap:.3rem 1.2rem;font-size:.74rem;color:#7d8794;margin-top:.3rem}
.k{display:inline-block;width:16px;height:2px;border-radius:2px;vertical-align:middle;margin-right:.4rem}
.k.van{background:#7d8aa0}.k.st{background:#4493f8;box-shadow:0 0 6px #4493f8}.k.dot{width:5px;height:5px;border-radius:50%;background:#dbe4ee}
.hfigs{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid rgba(255,255,255,.08);background:rgba(255,255,255,.02)}
.hfig{padding:1.5rem 1.6rem 1.6rem;border-left:1px solid rgba(255,255,255,.08)}.hfig:first-child{border-left:0}
.hv{display:block;font-size:clamp(1.6rem,3vw,2.3rem);font-weight:700;letter-spacing:-.03em;line-height:1.1;font-variant-numeric:tabular-nums}
.hv.blue{color:#79b4ff}.hv.orange{color:#ff9a66}
.hl{display:block;font-size:.8rem;color:#8b95a1;margin-top:.35rem;line-height:1.4}
@media (prefers-reduced-motion:no-preference){
 .anim .rt{stroke-dashoffset:1;animation:draw 1.6s cubic-bezier(.6,0,.2,1) forwards;animation-delay:calc(var(--i) * 28ms)}
 .anim .stores circle{opacity:0;animation:fade .6s .5s forwards}
 .pulse{animation:pulse 2.6s ease-out infinite}
 @keyframes draw{to{stroke-dashoffset:0}}@keyframes fade{to{opacity:1}}
 @keyframes pulse{0%{transform:scale(1);opacity:.9}100%{transform:scale(4.2);opacity:0}}
 .js [role=tabpanel]:not([hidden]) .fill{animation:grow .9s cubic-bezier(.2,.7,.2,1) both}
 @keyframes grow{from{transform:scaleX(0)}}
 .js [role=tabpanel]:not([hidden])>*{animation:rise .5s cubic-bezier(.2,.7,.2,1) both}
 @keyframes rise{from{opacity:0;transform:translateY(6px)}}
}

main{padding-bottom:4rem}
.js [role=tabpanel][hidden]{display:none}
.sh{margin:3.4rem 0 1.2rem;max-width:760px}
.eyebrow{display:block;font-size:.72rem;font-weight:650;letter-spacing:.14em;text-transform:uppercase;color:var(--blue)}
h2{font-size:clamp(1.45rem,2.6vw,1.9rem);letter-spacing:-.025em;line-height:1.2;margin:.35rem 0 .5rem;font-weight:700}
h3{font-size:.95rem;font-weight:650;letter-spacing:-.01em;margin:0 0 1.1rem}
.lede2{color:var(--ink2);margin:0;font-size:1rem}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:1.5rem;box-shadow:var(--shadow);min-width:0}
.card.flush{padding:0}.pad{padding:1.3rem 1.5rem 0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:1rem}

/* figure strip */
.strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));background:var(--surface);border:1px solid var(--line);
border-radius:var(--r);box-shadow:var(--shadow);margin-bottom:1rem;overflow:hidden}
.fig{padding:1.1rem 1.3rem;border-left:1px solid var(--line2);display:flex;flex-direction:column;min-width:0}
.fig:first-child{border-left:0}
.fig-l{font-size:.74rem;color:var(--ink2);font-weight:500}
.fig-v{font-size:1.55rem;font-weight:700;letter-spacing:-.025em;line-height:1.25;margin:.15rem 0 .1rem;font-variant-numeric:tabular-nums;white-space:nowrap}
.fig-s{font-size:.74rem;color:var(--ink3)}

/* journey */
.journey{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;position:relative}
.step{position:relative;display:flex;flex-direction:column;color:inherit;background:var(--surface);border:1px solid var(--line);
border-radius:var(--r);padding:1.4rem 1.5rem 1.3rem;box-shadow:var(--shadow);transition:transform .2s,box-shadow .2s,border-color .2s;overflow:hidden}
.step::before{content:"";position:absolute;inset:0 0 auto;height:3px;background:var(--c)}
.step:hover{text-decoration:none;transform:translateY(-3px);border-color:color-mix(in srgb,var(--c) 45%,var(--line));
box-shadow:var(--shadow),0 18px 40px -18px color-mix(in srgb,var(--c) 45%,transparent)}
.s-m1{--c:var(--gray)}.s-m2{--c:var(--blue)}.s-m3{--c:var(--orange)}
.step:not(:last-child)::after{content:"";position:absolute;right:-.85rem;top:50%;width:.7rem;height:.7rem;z-index:2;
border-top:2px solid var(--ink3);border-right:2px solid var(--ink3);transform:translateY(-50%) rotate(45deg);opacity:0}
.step-n{font-size:.72rem;font-weight:650;letter-spacing:.12em;text-transform:uppercase;color:var(--ink3)}
.step-t{font-weight:600;margin:.15rem 0 .9rem}
.step-v{font-size:2.3rem;font-weight:700;letter-spacing:-.035em;line-height:1;font-variant-numeric:tabular-nums}
.s-m2 .step-v{color:var(--blue)}.s-m3 .step-v{color:var(--orange)}
.step-v small{font-size:.8rem;font-weight:500;color:var(--ink2);letter-spacing:0}
.chip{align-self:flex-start;margin:.8rem 0 .5rem;font-size:.76rem;font-weight:600;padding:.2rem .6rem;border-radius:99px;
background:color-mix(in srgb,var(--c) 14%,transparent);color:color-mix(in srgb,var(--c) 70%,var(--ink))}
.s-m1 .chip{color:var(--ink2)}
.step-s{font-size:.84rem;color:var(--ink2);flex:1}
.step-go{display:inline-flex;align-items:center;gap:.3rem;margin-top:1rem;font-size:.82rem;font-weight:600;color:var(--blue)}
.step-go svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round;transition:transform .2s}
.step:hover .step-go svg{transform:translateX(3px)}

/* audit */
.audit{display:grid;grid-template-columns:260px 1fr;gap:1rem;align-items:start}
.audit-sum{position:sticky;top:5.5rem;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:1.6rem;box-shadow:var(--shadow);text-align:center}
.audit-sum p{font-size:.86rem;color:var(--ink2);margin:1rem 0 0}.audit-sum p b{display:block;color:var(--ink);margin-bottom:.2rem}
.ring-wrap{position:relative;width:150px;margin:auto}.ring{width:150px;height:150px;transform:rotate(-90deg)}
.ring circle{fill:none;stroke-width:9}.ring-bg{stroke:var(--track)}
.ring-fg{stroke:var(--good);stroke-linecap:round;stroke-dasharray:1;stroke-dashoffset:calc(1 - var(--p))}
.ring-t{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.ring-t b{font-size:2.4rem;letter-spacing:-.04em;line-height:1}.ring-t span{font-size:.78rem;color:var(--ink2)}
@media (prefers-reduced-motion:no-preference){.js [role=tabpanel]:not([hidden]) .ring-fg{animation:ring 1.2s .2s cubic-bezier(.2,.7,.2,1) both}
@keyframes ring{from{stroke-dashoffset:1}}}

/* bars */
.bars{display:flex;flex-direction:column;gap:.35rem}
.bar-row{display:grid;grid-template-columns:minmax(0,15rem) 1fr 5.8rem;align-items:center;gap:1rem;border-radius:10px;padding:.35rem .5rem;cursor:default;transition:background .15s}
.bar-row:hover,.bar-row:focus-visible{background:var(--track)}
.bar-lbl{font-size:.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar-lbl b{display:inline-grid;place-items:center;width:1.35rem;height:1.35rem;border-radius:6px;background:var(--track);color:var(--ink2);font-size:.72rem;margin-right:.55rem}
.hi .bar-lbl{font-weight:600}.hi .bar-lbl b{background:var(--blue);color:#fff}
.track{position:relative;height:12px;border-radius:99px;background:var(--line2)}
.fill{position:absolute;left:0;top:0;bottom:0;background:var(--gray);border-radius:99px;transform-origin:left}
.hi .fill{background:linear-gradient(90deg,var(--blue),var(--blue2));box-shadow:0 2px 10px -2px color-mix(in srgb,var(--blue) 60%,transparent)}
.bar-val{font-size:.88rem;text-align:right;font-variant-numeric:tabular-nums;font-weight:650;white-space:nowrap}.bar-val small{color:var(--ink3);font-weight:500}
.floor{position:absolute;top:-5px;bottom:-5px;width:2px;margin-left:-1px;background:var(--orange);border-radius:2px;box-shadow:0 0 0 2px var(--surface)}
.axis-note{font-size:.76rem;color:var(--ink3);margin:1rem .5rem 0}
.days{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:1.4rem 2.5rem}
.day h4{margin:0 .5rem .35rem;font-size:.88rem;font-weight:650}.day h4 span{font-weight:500;color:var(--orange);font-size:.78rem;margin-left:.45rem}
.day .bar-row{grid-template-columns:4.8rem 1fr 5.4rem}
.legend{display:flex;flex-wrap:wrap;gap:.4rem 1.4rem;font-size:.8rem;color:var(--ink2);margin:0 .5rem 1.3rem}
.sw{display:inline-block;width:12px;height:12px;border-radius:4px;margin-right:.45rem;vertical-align:-1px}
.sw.gray{background:var(--gray)}.sw.blue{background:var(--blue)}.sw.orange{background:var(--orange);width:3px;height:15px;border-radius:2px}

/* tables */
.tbl{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);box-shadow:var(--shadow)}
.tbl.bare{border:0;box-shadow:none;background:none;border-radius:0}
table{border-collapse:collapse;width:100%;font-size:.86rem}
th,td{padding:.7rem 1rem;border-bottom:1px solid var(--line2);text-align:left;vertical-align:middle}
thead th{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink3);font-weight:600;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}tbody tr:not(.grp):hover td{background:color-mix(in srgb,var(--track) 55%,transparent)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.desc{min-width:16rem;color:var(--ink2)}tr.best td{background:color-mix(in srgb,var(--blue) 8%,transparent)}
tr.grp th{background:var(--bg);font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink2);padding:.5rem 1rem}
.verify td:last-child{width:1%;white-space:nowrap}
.badge{display:inline-flex;align-items:center;gap:.3rem;font-size:.74rem;font-weight:650;padding:.2rem .6rem;border-radius:99px}
.badge svg{width:13px;height:13px;fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.badge.good{background:var(--good-bg);color:var(--good)}.badge.bad{background:var(--bad-bg);color:var(--bad)}.badge.skip{background:var(--track);color:var(--ink2)}
.tbar{width:34%}.tbar span{display:block;height:6px;border-radius:99px;background:linear-gradient(90deg,var(--blue),var(--blue2));min-width:3px}
details{margin:1.2rem 0}
summary{cursor:pointer;font-weight:600;font-size:.88rem;color:var(--ink);list-style:none;display:inline-flex;align-items:center;gap:.5rem;
padding:.55rem .9rem;border:1px solid var(--line);border-radius:10px;background:var(--surface)}
summary::-webkit-details-marker{display:none}
summary::before{content:"";width:7px;height:7px;border-right:2px solid var(--ink3);border-bottom:2px solid var(--ink3);transform:rotate(-45deg);transition:transform .2s}
details[open] summary{margin-bottom:.8rem}details[open] summary::before{transform:rotate(45deg)}
.files{font-size:.84rem;color:var(--ink3);display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .5rem;margin-top:1.2rem}
.files a{font-weight:500;padding:.2rem .6rem;border:1px solid var(--line);border-radius:99px;background:var(--surface);font-size:.8rem}
.files a:hover{text-decoration:none;border-color:var(--blue)}

/* links */
.links{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem;margin-bottom:3.5rem}
.lk{display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:1.3rem;
box-shadow:var(--shadow);transition:transform .2s,border-color .2s}
.lk:hover{text-decoration:none;transform:translateY(-2px);border-color:var(--blue)}
.li{width:36px;height:36px;border-radius:10px;display:grid;place-items:center;margin-bottom:.9rem;
background:color-mix(in srgb,var(--blue) 12%,transparent);color:var(--blue)}
.li svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.lk b{color:var(--ink);font-weight:650}.lk span:last-child{font-size:.84rem;color:var(--ink2)}

/* terminal */
.cmd{position:relative;background:#0b1017;color:#e6edf3;border-radius:var(--r);border:1px solid #1e2631;overflow:hidden;
box-shadow:0 20px 40px -24px rgba(0,0,0,.5)}
.cmd-bar{display:flex;align-items:center;gap:.4rem;padding:.65rem .9rem;border-bottom:1px solid #1e2631;background:#0f151d}
.cmd-bar i{width:10px;height:10px;border-radius:50%;background:#2a3340}.cmd-bar span{margin-left:.5rem;font-size:.74rem;color:#6c7682}
.cmd pre{margin:0;padding:1.1rem 1.2rem;overflow-x:auto}.cmd code{font-size:.86rem;line-height:1.8}
.pr{color:#4493f8;user-select:none}.cm{color:#6c7682}
.copy{position:absolute;top:.5rem;right:.6rem;font:inherit;font-size:.74rem;font-weight:600;background:#1b232d;color:#e6edf3;
border:1px solid #2a3340;border-radius:8px;padding:.25rem .7rem;cursor:pointer}.copy:hover{background:#243040}
.note{font-size:.86rem;color:var(--ink2);margin:.9rem 0 1.5rem}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
#tip{position:fixed;z-index:30;max-width:320px;pointer-events:none;background:#0b1017;color:#e8edf3;font-size:.8rem;line-height:1.45;
padding:.6rem .75rem;border-radius:10px;border:1px solid #232c37;box-shadow:0 12px 28px -8px rgba(0,0,0,.45);opacity:0;transform:translateY(4px);transition:opacity .12s,transform .12s}
#tip.on{opacity:1;transform:none}
footer{border-top:1px solid var(--line);padding:1.6rem 0 2.4rem;font-size:.78rem;color:var(--ink3)}
footer .wrap{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.5rem}

@media (max-width:900px){
  .hero-in{grid-template-columns:1fr;padding:2.2rem 1.6rem .5rem}.map svg{max-height:340px}
  .hfigs{grid-template-columns:1fr 1fr}.hfig:nth-child(3){border-left:0}.hfig:nth-child(n+3){border-top:1px solid rgba(255,255,255,.08)}
  .journey{grid-template-columns:1fr}.audit{grid-template-columns:1fr}.audit-sum{position:static;display:flex;align-items:center;gap:1.2rem;text-align:left}
  .audit-sum p{margin:0}.ring-wrap,.ring{width:96px;height:96px}.ring-wrap{margin:0;flex:none}.ring-t b{font-size:1.6rem}
}
@media (max-width:640px){
  .wrap{padding:0 1rem}.hd{height:auto;flex-wrap:wrap;gap:.6rem;padding:.7rem 0}.brand{order:1}.gh{order:2}
  nav{order:3;width:100%;-webkit-mask-image:linear-gradient(90deg,#000 80%,transparent);mask-image:linear-gradient(90deg,#000 80%,transparent)}
  nav.end{-webkit-mask-image:none;mask-image:none}.gh span{display:none}
  .steps .bt{display:none}.steps td:nth-child(2),.steps th:nth-child(2){display:none}.steps code{font-size:.78rem;word-break:break-all}
  .hero{border-radius:20px;margin-top:1rem}.hero-in{padding:1.8rem 1.2rem .4rem}.hero-lede{font-size:.95rem}
  .hfig{padding:1.1rem 1.1rem 1.2rem}
  .sh{margin-top:2.6rem}.card{padding:1.1rem}
  .fig{padding:.9rem 1rem}.fig-v{font-size:1.3rem}.strip{grid-template-columns:1fr 1fr}.fig:nth-child(odd){border-left:0}
  .fig:nth-child(n+3){border-top:1px solid var(--line2)}
  .bar-row{grid-template-columns:1fr auto;gap:.3rem .8rem}.bar-lbl{grid-column:1/-1;white-space:normal}
  .bar-row .track{grid-column:1}.grid2 .bar-row{grid-template-columns:1fr auto}
  .day .bar-row{grid-template-columns:4rem 1fr auto}.day .bar-lbl{grid-column:auto;font-size:.8rem}.day .bar-row .track{grid-column:auto}
  .verify .bt{display:none}.verify th,.verify td{padding:.6rem .6rem}.verify .badge{padding:.25rem .35rem}
  th,td{padding:.6rem .7rem}.tbar{display:none}.tbar-h{display:none}
}
@media print{header nav,#tip,.copy{display:none}.js [role=tabpanel][hidden]{display:block}}
"""

JS = r"""
document.documentElement.classList.add('js');
const tabs=[...document.querySelectorAll('nav [role=tab]')],panels=[...document.querySelectorAll('[role=tabpanel]')];
function show(id,push){if(!panels.some(p=>p.id==='p-'+id))id='overview';
 tabs.forEach(t=>{const on=t.dataset.tab===id;t.setAttribute('aria-selected',on);t.tabIndex=on?0:-1;});
 panels.forEach(p=>p.hidden=p.id!=='p-'+id);
 const sel=tabs.find(t=>t.dataset.tab===id),nv=sel.parentElement;
 nv.scrollTo({left:Math.max(0,sel.offsetLeft-nv.offsetLeft-nv.clientWidth/2+sel.offsetWidth/2)});
 if(push)history.replaceState(null,'','#'+id);
 if(push)window.scrollTo({top:0});}
tabs.forEach(t=>t.addEventListener('click',()=>show(t.dataset.tab,true)));
document.querySelectorAll('[data-goto]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();show(a.dataset.goto,true)}));
document.querySelector('nav').addEventListener('keydown',e=>{const i=tabs.findIndex(t=>t.getAttribute('aria-selected')==='true');
 const k={ArrowRight:1,ArrowLeft:-1}[e.key];if(k){const n=tabs[(i+k+tabs.length)%tabs.length];show(n.dataset.tab,true);n.focus();}});
show(location.hash.slice(1)||'overview',false);
addEventListener('hashchange',()=>show(location.hash.slice(1)||'overview',false));
{const nv=document.querySelector('nav'),f=()=>nv.classList.toggle('end',nv.scrollLeft+nv.clientWidth>=nv.scrollWidth-4);nv.addEventListener('scroll',f,{passive:true});addEventListener('resize',f);f();}
document.querySelector('.map')?.classList.add('anim');
const tip=document.getElementById('tip');
function place(el,x,y){tip.textContent=el.dataset.tip;tip.classList.add('on');const r=tip.getBoundingClientRect();
 tip.style.left=Math.max(8,Math.min(innerWidth-r.width-8,x-r.width/2))+'px';tip.style.top=(y-r.height-14<8?y+20:y-r.height-14)+'px';}
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('pointermove',e=>place(el,e.clientX,e.clientY));
 el.addEventListener('pointerleave',()=>tip.classList.remove('on'));
 el.addEventListener('focus',()=>{const r=el.getBoundingClientRect();place(el,r.left+r.width/2,r.top)});
 el.addEventListener('blur',()=>tip.classList.remove('on'));});
document.querySelectorAll('.copy').forEach(b=>b.addEventListener('click',()=>{navigator.clipboard.writeText(b.dataset.copy)
 .then(()=>{b.textContent='Copied';setTimeout(()=>b.textContent='Copy',1500)})}));
if(!matchMedia('(prefers-reduced-motion: reduce)').matches){
 document.querySelectorAll('[data-count]').forEach(el=>{const txt=el.textContent,m=txt.match(/[\d,]+(\.\d+)?/);if(!m)return;
  const end=parseFloat(m[0].replace(/,/g,'')),dec=(m[1]||'').length-1>0?m[1].length-1:0,t0=performance.now(),D=1100;
  const fmt=v=>txt.replace(m[0],v.toLocaleString('en-US',{minimumFractionDigits:dec,maximumFractionDigits:dec}));
  let done=false;setTimeout(()=>{done=true;el.textContent=txt},D+400);
  (function f(t){if(done)return;const k=Math.min(1,(t-t0)/D),e=1-Math.pow(1-k,3);el.textContent=k<1?fmt(end*e):txt;if(k<1)requestAnimationFrame(f)})(t0);});}
"""


def build(root: Path | str = Path(__file__).resolve().parents[1]) -> Path:
    root = Path(root)
    d = load(root)
    tabs = [("overview", "Overview", overview), ("m1", "M1 · Fixed days", tab_m1), ("m2", "M2 · Flexible days", tab_m2),
            ("m3", "M3 · Floor", tab_m3), ("reproduce", "Reproduce", tab_reproduce)]
    nav = "".join(f'<button role="tab" type="button" data-tab="{i}" aria-controls="p-{i}" aria-selected="{str(i == "overview").lower()}">{t}</button>'
                  for i, t, _ in tabs)
    panels = "".join(f'<section role="tabpanel" id="p-{i}" aria-label="{t}">{fn(d)}</section>' for i, t, fn in tabs)
    logo = '<span class="logo" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M3 17l5-6 4 3 4-7 5 6"/></svg></span>'
    page = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NHG Team 4 · Results dashboard</title>
<meta name="description" content="NHG weekly truck routing: every reported number, re-run and re-checked.">
<meta name="theme-color" content="#0a0d12">
<style>{CSS}</style></head><body>
<header><div class="wrap hd"><span class="brand">{logo}NHG weekly truck routing</span>
<nav role="tablist" aria-label="Sections">{nav}</nav>
<a class="gh" href="{d["repo"]}">{ICONS["gh"]}<span>View code</span></a></div></header>
<main class="wrap">{panels}</main>
<footer><div class="wrap"><span>Team 4 · Aryan Gupta, Mehek Khan, Rigat Teka · IE 7200, Fall 2026</span>
<span>Built by <code>reproduce.py</code>. Every result comes from the code; none is typed in by hand.</span></div></footer>
<div id="tip" role="tooltip"></div>
<script>{JS}</script></body></html>'''
    out = root / "docs" / "index.html"
    out.write_text(page, encoding="utf-8", newline="\n")
    return out


if __name__ == "__main__":
    print(build())
