"""Build docs/index.html, the results dashboard, from saved results only.

    python tools/build_dashboard.py      # rebuild from docs/verification.json + Code/results

reproduce.py calls build() at the end of every run, so the dashboard always shows the last run.
Nothing here is typed in by hand: every number comes from docs/verification.json (written by
reproduce.py) or from the result files the solvers wrote (Code/results, Code/m3/logs).
The page is one self-contained file (no internet needed), light and dark, phone-friendly.
"""
from __future__ import annotations

import csv
import json
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
DAY_NAMES = dict(zip(DAYS, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]))
FALLBACK_REPO = "https://github.com/AryanAnandGupta/nhg-routing-team4"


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


def load(root: Path) -> dict:
    code = root / "Code"
    v = json.loads((root / "docs" / "verification.json").read_text("utf-8"))
    m1 = _csv(code / "results" / "benchmark.csv")
    m2 = {r["run"]: r for r in _csv(code / "results" / "m2" / "benchmark_m2.csv")}
    m3 = {d: json.loads((code / "m3" / "logs" / f"routes_{d}.json").read_text("utf-8")) for d in DAYS}
    return {"v": v, "m1": m1, "m2": m2, "m3": m3, "repo": _repo_url(root)}


# ---------------------------------------------------------------- small helpers

def n0(x) -> str:
    return f"{float(x):,.0f}"


def pct(x, digits=1) -> str:
    return f"{float(x):.{digits}%}"


def link(repo: str, path: str, text: str, tree=False) -> str:
    kind = "tree" if tree else "blob"
    return f'<a href="{repo}/{kind}/main/{escape(path)}">{text}</a>'


def stat(label: str, value: str, sub: str = "", icon: str = "") -> str:
    ic = f'<span class="ic" aria-hidden="true">{icon}</span>' if icon else ""
    sb = f'<span class="sub">{sub}</span>' if sub else ""
    return f'<div class="stat">{ic}<div><span class="lbl">{label}</span><span class="val">{value}</span>{sb}</div></div>'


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
    "road": '<svg viewBox="0 0 24 24"><path d="M5 21 9 3M19 21 15 3M12 4v3M12 10v3M12 16v3"/></svg>',
    "down": '<svg viewBox="0 0 24 24"><path d="M12 4v15M6 13l6 6 6-6"/></svg>',
    "truck": '<svg viewBox="0 0 24 24"><path d="M2 6h11v10H2zM13 9h4l4 4v3h-8"/><circle cx="6" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/></svg>',
    "floor": '<svg viewBox="0 0 24 24"><path d="M3 19h18M6 15l4-5 3 3 5-7"/></svg>',
    "check": '<svg viewBox="0 0 24 24"><path d="m4 12 5 5L20 6"/></svg>',
}


# ---------------------------------------------------------------- sections

def overview(d: dict) -> str:
    v, m2, m3, repo = d["v"], d["m2"], d["m3"], d["repo"]
    best, base = m2["B_band10_seed2"], m2["M2_0_fixed_days"]
    m1_best = d["m1"][-1]
    floor = sum(m3[x]["floor"] for x in DAYS)
    nums = v["numbers"]
    checked = [r for r in nums if r["match"] != "-"]
    ok = [r for r in checked if r["match"] == "yes"]
    skipped = len(nums) - len(checked)
    saved = int(base["miles"]) - int(best["miles"])
    built = datetime.fromisoformat(v["built"])
    when = f"{built:%b} {built.day}, {built:%Y}"

    cards = "".join([
        stat("Recommended plan", f'{n0(best["miles"])}<small> mi/week</small>',
             f'{best["routes"]} routes · flexible days, mixed fleet', ICONS["road"]),
        stat("Saved vs today's days", f'−{saved:,}<small> mi/week</small>',
             f'from {n0(base["miles"])} ({saved / int(base["miles"]):.1%} less)', ICONS["down"]),
        stat("Fleet out at once", f'{best["vans_at_once"]} vans + {best["straight_trucks_at_once"]} trucks',
             f'{pct(best["avg_fill"])} average fill', ICONS["truck"]),
        stat("Proven floor, fixed days", f'{floor:,.1f}<small> mi</small>',
             f'M1 plan is {(int(m1_best["miles"]) - floor) / floor:.1%} above it', ICONS["floor"]),
        stat("Numbers reproduced", f'{len(ok)} / {len(checked)}',
             f'fresh run, {when}' + (f' · {skipped} skipped' if skipped else ''), ICONS["check"]),
    ])
    all_ok = len(ok) == len(checked) and not v.get("problems")
    pill = (f'<span class="pill good">{ICONS["check"]} All {len(checked)} reported numbers reproduced</span>'
            if all_ok else f'<span class="pill bad">✗ {len(checked) - len(ok)} number(s) differ: see below</span>')

    m3_week = sum(v.get("extra", {}).get("m3_plan_by_day", {}).values())
    journey = "".join([
        f'<a class="ms" href="#m1" data-goto="m1"><span class="ms-k">M1 · Fixed days, vans only</span>'
        f'<span class="ms-v">{n0(m1_best["miles"])} mi</span><span class="ms-s">7 methods, from {n0(d["m1"][0]["miles"])}</span></a>',
        f'<a class="ms" href="#m2" data-goto="m2"><span class="ms-k">M2 · Flexible days, mixed fleet</span>'
        f'<span class="ms-v hi">{n0(best["miles"])} mi</span><span class="ms-s">recommended · −{saved:,} vs fixed days</span></a>',
        f'<a class="ms" href="#m3" data-goto="m3"><span class="ms-k">M3 · How close to the best</span>'
        f'<span class="ms-v fl">{floor:,.1f} mi</span><span class="ms-s">proven floor'
        + (f' · plan {m3_week:,}' if m3_week else '') + '</span></a>',
    ])

    groups = {"tests": "Tests", "m1": "M1 · fixed days, vans only", "m2": "M2 · flexible days, mixed fleet",
              "m3": "M3 · lower bound"}
    trs, last = [], None
    for r in nums:
        if r["milestone"] != last:
            last = r["milestone"]
            trs.append(f'<tr class="grp"><th colspan="4" scope="colgroup">{groups.get(last, last)}</th></tr>')
        badge = {"yes": f'<span class="badge good">{ICONS["check"]}<span class="bt">Match</span></span>',
                 "NO": '<span class="badge bad">✗<span class="bt"> Differs</span></span>'}.get(r["match"], '<span class="badge skip">–<span class="bt"> Skipped</span></span>')
        trs.append(f'<tr><td>{escape(r["number"])}</td><td class="num">{escape(r["expected"])}</td>'
                   f'<td class="num">{escape(r["got"])}</td><td>{badge}</td></tr>')

    return f'''
<section class="hero">
  <div class="hero-top">
    <div><p class="eyebrow">Results dashboard · rebuilt by <code>python reproduce.py</code></p>
    <h1>Fewer miles, every rule kept</h1>
    <p class="lede">Northeastern Home Goods ships 261 orders a week from Wilmington, MA to 123 New England stores.
    Every number below comes from a fresh run of our code on the case data, and every plan is re-checked by
    checkers that share no code with the engine.</p></div>
  </div>
  <div class="pills">{pill}<span class="meta">Built {when} · commit <code>{escape(v.get("commit") or "n/a")}</code> ·
  Python {escape(v["python"])} on {escape(v["platform"])} · {v["seconds"]} s{" · quick run" if v.get("quick") else ""}</span></div>
  <div class="stats">{cards}</div>
</section>

<h2>The journey</h2>
<div class="journey">{journey}</div>

<h2 id="verify">Reported vs fresh run</h2>
<p class="muted">Each number in our report next to what the code produced on this run. {link(repo, "reproduce.py", "reproduce.py")} exits with an error if any differ.</p>
<div class="tbl"><table class="verify"><thead><tr><th scope="col">Number</th><th scope="col" class="num">In our report</th>
<th scope="col" class="num">Fresh run</th><th scope="col"><span class="sr">Result</span></th></tr></thead>
<tbody>{"".join(trs)}</tbody></table></div>

<h2>Read more</h2>
<div class="links">
  {link(repo, "reports/NHG_Team4_Final_Report.pdf", "<b>Final report</b><span>the whole story, 12 pages</span>")}
  {link(repo, "reports/NHG_Team4_Pitch_Deck.pdf", "<b>Pitch deck</b><span>the 15-minute version</span>")}
  {link(repo, "RUNBOOK.md", "<b>Runbook</b><span>running it every week at NHG</span>")}
  {link(repo, "docs/AI_USAGE.md", "<b>AI use log</b><span>what AI did and how we checked it</span>")}
</div>'''


def tab_m1(d: dict) -> str:
    m1, repo = d["m1"], d["repo"]
    best = m1[-1]
    vmax = max(int(r["miles"]) for r in m1) * 1.02
    items = []
    for r in m1:
        ch = r["miles_change_vs_previous_step"]
        items.append({
            "label": f'<b>{r["step"]}</b> {escape(r["method"])}',
            "value": int(r["miles"]), "cls": "hi" if r is best else "",
            "tip": f'{r["method"]}: {int(r["miles"]):,} mi, {r["routes"]} routes, {float(r["runtime_s"]):.1f} s'
                   + (f', {int(ch):+,} vs previous step' if ch else '') + f'. {r["what_it_does"]}',
        })
    run_s = sum(float(r["runtime_s"]) for r in m1)
    rows = "".join(
        f'<tr><td class="num">{r["step"]}</td><td>{escape(r["method"])}</td><td>{escape(r["starts_from"])}</td>'
        f'<td class="num">{n0(r["miles"])}</td><td class="num">{r["routes"]}</td><td class="num">{r["vans_at_once"]}</td>'
        f'<td class="num">{r["avg_fill_pct"]}%</td><td class="num">{float(r["runtime_s"]):.2f}</td>'
        f'<td class="wrap">{escape(r["what_it_does"])}</td></tr>' for r in m1)
    return f'''
<h2>M1 · Seven methods, each starting from the last</h2>
<p class="muted">Vans only, each store on its usual day. Weekly road miles from <code>distances.xlsx</code>; the blue bar is the plan we kept.</p>
<div class="stats small">
  {stat("Weekly miles", n0(best["miles"]), f'−{int(m1[0]["miles"]) - int(best["miles"]):,} vs step 1')}
  {stat("Routes", best["routes"])}
  {stat("Vans out at once", best["vans_at_once"], f'{best["sleeper_cabs_at_once"]} with sleeper cabs')}
  {stat("Overnight routes", best["overnight_routes"])}
  {stat("Average fill", best["avg_fill_pct"] + "%")}
  {stat("All 7 methods", f"{run_s:.0f} s", "total run time")}
</div>
<div class="card">{bars(items, vmax, note="Bars start at zero. Hover or tap a bar for routes, run time and what the step does.")}</div>
<details><summary>Every method in a table</summary><div class="tbl"><table>
<thead><tr><th class="num">Step</th><th>Method</th><th>Starts from</th><th class="num">Miles</th><th class="num">Routes</th>
<th class="num">Vans</th><th class="num">Fill</th><th class="num">Seconds</th><th>What it does</th></tr></thead>
<tbody>{rows}</tbody></table></div></details>
<p class="files">Files: {link(repo, "Code/results/best_plan.csv", "routes")} · {link(repo, "Code/results/best_driver_schedules.csv", "driver schedules")} ·
{link(repo, "Code/results/benchmark.csv", "benchmark")} · {link(repo, "reports/M1_Progress_Report_Team4.pdf", "M1 report")}</p>'''


def tab_m2(d: dict) -> str:
    m2, repo = d["m2"], d["repo"]
    picks = [("M2_0_fixed_days", "Fixed days, mixed fleet", "the fair baseline: today's delivery days"),
             ("A_band10", "Method A · two-stage", "choose days with a MIP, then route each day"),
             ("B_band10_seed2", "Method B · integrated", "search days and routes together (recommended)")]
    vmax = max(int(m2[k]["miles"]) for k, _, _ in picks) * 1.02
    items = [{"label": f"<b>{escape(lbl)}</b>", "value": int(m2[k]["miles"]), "cls": "hi" if k == "B_band10_seed2" else "",
              "tip": f'{lbl}: {int(m2[k]["miles"]):,} mi, {m2[k]["routes"]} routes, {m2[k]["vans_at_once"]} vans + '
                     f'{m2[k]["straight_trucks_at_once"]} straight trucks, {pct(m2[k]["avg_fill"])} fill, '
                     f'{m2[k]["stores_with_changed_days"]} stores on new days. {what}.'}
             for k, lbl, what in picks]
    best, base = m2["B_band10_seed2"], m2["M2_0_fixed_days"]
    day_max = max(int(best[f"miles_{x}"]) for x in DAYS) * 1.05
    day_items = [{"label": f"<b>{DAY_NAMES[x]}</b>", "value": int(best[f"miles_{x}"]), "cls": "hi",
                  "tip": f'{DAY_NAMES[x]}: {int(best[f"miles_{x}"]):,} mi in {best[f"routes_{x}"]} routes, '
                         f'{int(float(best[f"cube_{x}"])):,} ft³ delivered'} for x in DAYS]
    rows = "".join(
        f'<tr{" class=hl" if k == "B_band10_seed2" else ""}><td><code>{escape(k)}</code></td><td>{escape(r["method"])}</td>'
        f'<td>{escape(r["balance_band"])}</td><td class="num">{n0(r["miles"])}</td><td class="num">{r["routes"]}</td>'
        f'<td class="num">{r["vans_at_once"]} + {r["straight_trucks_at_once"]}</td><td class="num">{r["stores_with_changed_days"]}</td>'
        f'<td class="num">{float(r["run_time_s"]):.0f}</td></tr>' for k, r in m2.items())
    return f'''
<h2>M2 · Straight trucks and flexible days</h2>
<p class="muted">Tight-dock stores need the 1,400 ft³ straight truck, and stores may move to other days if they keep their
weekly visits and each day's load stays within ±10% of the average.</p>
<div class="stats small">
  {stat("Weekly miles", n0(best["miles"]), f'−{int(base["miles"]) - int(best["miles"]):,} vs fixed days')}
  {stat("Routes", best["routes"])}
  {stat("Out at once", f'{best["vans_at_once"]} vans + {best["straight_trucks_at_once"]} trucks')}
  {stat("Stores on new days", best["stores_with_changed_days"])}
  {stat("Average fill", pct(best["avg_fill"]))}
  {stat("Busiest vs quietest day", f'{float(best["max_day_cube_vs_avg"]):+.1%} / {float(best["min_day_cube_vs_avg"]):+.1%}', "load vs the daily average")}
</div>
<div class="grid2">
  <div class="card"><h3>Three ways to plan the same week</h3>{bars(items, vmax, note="Bars start at zero. Each bar is a full week with straight trucks where needed.")}</div>
  <div class="card"><h3>The recommended plan, day by day</h3>{bars(day_items, day_max)}</div>
</div>
<details><summary>All {len(m2)} runs (balance bands, seeds, move penalties)</summary><div class="tbl"><table>
<thead><tr><th>Run</th><th>Method</th><th>Balance band</th><th class="num">Miles</th><th class="num">Routes</th>
<th class="num">Vans + trucks</th><th class="num">Stores moved</th><th class="num">Seconds</th></tr></thead>
<tbody>{rows}</tbody></table></div></details>
<p class="files">Files: {link(repo, "Code/results/m2/best_plan.csv", "routes")} · {link(repo, "Code/results/m2/best_delivery_days.csv", "new delivery days")} ·
{link(repo, "Code/results/m2/best_driver_schedules.csv", "driver schedules")} · {link(repo, "reports/NHG_Team4_M2_Decision_Memo.pdf", "M2 memo")}</p>'''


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
        row = lambda cls, name, val: (
            f'<div class="bar-row {cls}" tabindex="0" data-tip="{DAY_NAMES[x]}, {name}: {val:,} mi · floor {f:,.1f} mi · '
            f'{(val - f) / f:.1%} above the floor"><span class="bar-lbl">{name}</span><span class="track">'
            f'<span class="fill" style="width:{100 * val / vmax:.2f}%"></span>{fl}</span>'
            f'<span class="bar-val">{val:,}<small> mi</small></span></div>')
        groups.append(f'<div class="day"><h4>{DAY_NAMES[x]} <span>floor {f:,.1f}</span></h4>{row("", "M1 plan", a)}'
                      + (row("hi", "M3 plan", b) if b else "") + '</div>')
    m3w = sum(plan.values())
    gap_share = max(DAYS, key=lambda x: m3[x]["plan_miles"] - m3[x]["floor"])
    return f'''
<h2>M3 · How close are we to the best possible plan?</h2>
<p class="muted">Column generation prices new routes against each day's plan until no cheaper route exists, which proves no
legal fixed-day plan can be shorter than the floor. It applies to the M1 rules (fixed days, vans).</p>
<div class="stats small">
  {stat("Proven floor", f"{floor:,.1f} mi", "sum of five day floors")}
  {stat("M1 plan", f"{m1w:,} mi", f"{(m1w - floor) / floor:.1%} above the floor")}
  {stat("M3 plan", f"{m3w:,} mi" if m3w else "not run", f"{(m3w - floor) / floor:.1%} above the floor" if m3w else "")}
  {stat("Biggest gap", DAY_NAMES[gap_share], f"{m3[gap_share]['plan_miles'] - m3[gap_share]['floor']:,.0f} mi above its floor")}
</div>
<div class="card"><div class="legend"><span><i class="sw gray"></i>M1 plan</span><span><i class="sw blue"></i>M3 plan</span>
<span><i class="sw orange"></i>Proven floor</span></div>
<div class="days">{"".join(groups)}</div>
<p class="axis-note">Bars start at zero. The orange line is the floor: no legal plan for that day can be left of it.</p></div>
<p class="files">Files: {link(repo, "Code/m3/results/cg_m1_plan.csv", "M3 routes")} · {link(repo, "Code/m3/README.md", "how M3 works")} ·
{link(repo, "reports/NHG_Team4_M3_Insight_Memo.pdf", "M3 memo")}</p>'''


def tab_reproduce(d: dict) -> str:
    v, repo = d["v"], d["repo"]
    names = {"tests": "Tests", "m1": "M1", "m2": "M2", "m3": "M3"}
    ran = f'<span class="badge good">{ICONS["check"]}ran</span>'
    failed = '<span class="badge bad">✗ failed</span>'
    rows = "".join(
        f'<tr><td><code>{escape(s["step"].split(" (")[0])}</code></td><td>{names.get(s["milestone"], s["milestone"])}</td>'
        f'<td class="num">{s["seconds"]:.1f}</td><td>{ran if s["ok"] else failed}</td></tr>'
        for s in v["steps"])
    return f'''
<h2>Reproduce it yourself</h2>
<p class="muted">The two course data files are not public. Put <code>deliveries.xlsx</code> and <code>distances.xlsx</code> in
{link(repo, "Data/README.md", "<code>Data/</code>")}, then:</p>
<div class="cmd"><pre><code>pip install -r Code/requirements.txt
python reproduce.py            # about 2-4 min · --quick for 30 s</code></pre>
<button type="button" class="copy" data-copy="pip install -r Code/requirements.txt&#10;python reproduce.py">Copy</button></div>
<p class="muted">Python 3.11 or newer. On a Mac, type <code>python3</code> and <code>pip3</code>. It re-solves, re-checks, compares
every number, rebuilds this page and opens it.</p>
<h3>The last run, step by step</h3>
<div class="tbl"><table><thead><tr><th>Step</th><th>Part</th><th class="num">Seconds</th><th><span class="sr">Result</span></th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="files">Longer runs (all 37 M2 runs, about 45 min; one full M3 day, 5 to 14 min): {link(repo, "Code/README.md", "Code/README.md")} ·
{link(repo, "Code/m3/README.md", "Code/m3/README.md")}</p>'''


# ---------------------------------------------------------------- page

CSS = """
:root{color-scheme:light;--bg:#f6f7f9;--surface:#fff;--ink:#1b2430;--ink2:#5a636d;--line:#e4e3df;--axis:#c9c8c2;
--track:#efeeea;--gray:#b9b8b2;--blue:#2a78d6;--orange:#eb6834;--good:#006c10;--good-bg:#e5f5e7;--bad:#b42318;--bad-bg:#fdecea;
--hero1:#0f2d52;--hero2:#1d5aa6;--shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0d1117;--surface:#161b22;--ink:#e6edf3;--ink2:#9198a1;
--line:#30363d;--axis:#484f58;--track:#21262d;--gray:#545d68;--blue:#4493f8;--orange:#f0784a;--good:#53c556;--good-bg:#12301a;
--bad:#ff7b72;--bad-bg:#3a1513;--hero1:#0b2140;--hero2:#16467f;--shadow:none}}
*{box-sizing:border-box}html{scroll-padding-top:4rem}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-text-size-adjust:100%}
a{color:var(--blue)}code{font:.88em ui-monospace,SFMono-Regular,Consolas,monospace}
header{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.bar{max-width:1120px;margin:auto;padding:.7rem 1.25rem 0;display:flex;flex-wrap:wrap;align-items:baseline;gap:.25rem 1rem}
.brand{font-weight:700}.brand span{color:var(--ink2);font-weight:400;font-size:.85rem;margin-left:.5rem}
.gh{margin-left:auto;font-size:.85rem}
nav{max-width:1120px;margin:auto;padding:0 1.25rem;display:flex;gap:.25rem;overflow-x:auto;scrollbar-width:none}
nav button{font:inherit;font-size:.92rem;background:none;border:0;border-bottom:2px solid transparent;color:var(--ink2);
padding:.55rem .7rem;cursor:pointer;white-space:nowrap}
nav button[aria-selected=true]{color:var(--ink);border-color:var(--blue);font-weight:600}
nav button:focus-visible,.bar-row:focus-visible,.ms:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
main{max-width:1120px;margin:auto;padding:1.25rem 1.25rem 3rem}
.js [role=tabpanel][hidden]{display:none}
h1{font-size:clamp(1.6rem,4vw,2.3rem);line-height:1.15;margin:.2rem 0 .5rem;letter-spacing:-.01em}
h2{font-size:1.2rem;margin:2rem 0 .4rem}h3{font-size:.98rem;margin:0 0 .8rem}
.muted{color:var(--ink2);margin:.2rem 0 1rem;max-width:72ch}
.hero{background:linear-gradient(135deg,var(--hero1),var(--hero2));color:#fff;border-radius:16px;padding:1.6rem;margin-top:.4rem}
.hero code{color:#fff}.eyebrow{margin:0;font-size:.8rem;opacity:.8;letter-spacing:.02em}
.lede{margin:0;max-width:68ch;opacity:.9}
.pills{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem;margin:1rem 0 1.1rem}
.meta{font-size:.8rem;opacity:.8}
.pill{display:inline-flex;align-items:center;gap:.35rem;font-weight:600;font-size:.82rem;padding:.25rem .7rem;border-radius:99px}
.pill svg{width:14px;height:14px}.pill.good{background:#e5f5e7;color:#0b5c17}.pill.bad{background:#fdecea;color:#8a1c12}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:.75rem}
.stat{display:flex;gap:.7rem;align-items:flex-start;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);border-radius:12px;padding:.85rem}
.stat>div{display:flex;flex-direction:column;min-width:0}
.ic{flex:none;width:34px;height:34px;border-radius:9px;background:rgba(255,255,255,.16);display:grid;place-items:center}
.ic svg,.badge svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.lbl{font-size:.78rem;opacity:.85}.val{font-size:1.45rem;font-weight:700;line-height:1.2;margin:.1rem 0}
.val small{font-size:.75rem;font-weight:500;opacity:.8}.sub{font-size:.78rem;opacity:.8}
.stats.small{margin:0 0 1rem;grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}.stats.small .stat{background:var(--surface);border-color:var(--line);box-shadow:var(--shadow)}
.stats.small .lbl,.stats.small .sub{color:var(--ink2);opacity:1}.stats.small .val{font-size:1.25rem}
.journey{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:.75rem}
.ms{display:flex;flex-direction:column;gap:.15rem;text-decoration:none;color:inherit;background:var(--surface);border:1px solid var(--line);
border-radius:12px;padding:1rem;box-shadow:var(--shadow);transition:border-color .15s,transform .15s}
.ms:hover{border-color:var(--blue);transform:translateY(-1px)}
.ms-k{font-size:.82rem;color:var(--ink2)}.ms-v{font-size:1.6rem;font-weight:700}.ms-v.hi{color:var(--blue)}.ms-v.fl{color:var(--orange)}
.ms-s{font-size:.82rem;color:var(--ink2)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:1.1rem;box-shadow:var(--shadow);min-width:0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:.75rem}
.bars{display:flex;flex-direction:column;gap:.45rem}
.bar-row{display:grid;grid-template-columns:minmax(0,15rem) 1fr 6.2rem;align-items:center;gap:.75rem;border-radius:6px;padding:.1rem .2rem;cursor:default}
.bar-row:hover{background:var(--track)}
.grid2 .bar-row{grid-template-columns:minmax(0,10.5rem) 1fr 5.6rem}
.bar-lbl{font-size:.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bar-lbl b{color:var(--ink2);font-weight:600;margin-right:.3rem}
.track{position:relative;height:18px;border-left:1px solid var(--axis)}
.fill{position:absolute;left:0;top:0;bottom:0;background:var(--gray);border-radius:0 4px 4px 0}
.hi .fill{background:var(--blue)}
.bar-val{font-size:.86rem;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}.bar-val small{color:var(--ink2);font-weight:400}
.floor{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:var(--orange);border-radius:1px}
.axis-note{font-size:.78rem;color:var(--ink2);margin:.8rem 0 0}
.days{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr));gap:1rem 2rem}
.day h4{margin:0 0 .3rem;font-size:.9rem}.day h4 span{font-weight:400;color:var(--orange);font-size:.82rem;margin-left:.4rem}
.day .bar-row{grid-template-columns:4.6rem 1fr 5.6rem}
.legend{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;font-size:.82rem;color:var(--ink2);margin-bottom:1rem}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:.4rem;vertical-align:-1px}
.sw.gray{background:var(--gray)}.sw.blue{background:var(--blue)}.sw.orange{background:var(--orange);width:3px;height:14px;border-radius:1px}
.tbl{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%;font-size:.86rem}
th,td{padding:.55rem .8rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
thead th{font-size:.76rem;color:var(--ink2);font-weight:600;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.wrap{min-width:16rem;color:var(--ink2)}tr.hl td{background:color-mix(in srgb,var(--blue) 10%,transparent)}
tr.grp th{background:var(--track);font-size:.78rem;color:var(--ink2);padding:.35rem .8rem}
.verify td:last-child{width:1%;white-space:nowrap}
.badge{display:inline-flex;align-items:center;gap:.25rem;font-size:.76rem;font-weight:600;padding:.15rem .55rem;border-radius:99px}
.badge svg{width:13px;height:13px}.badge.good{background:var(--good-bg);color:var(--good)}.badge.bad{background:var(--bad-bg);color:var(--bad)}
.badge.skip{background:var(--track);color:var(--ink2)}
details{margin:1rem 0}summary{cursor:pointer;color:var(--blue);font-weight:600;font-size:.9rem;margin-bottom:.6rem}
.files{font-size:.86rem;color:var(--ink2)}
.links{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:.75rem}
.links a{display:flex;flex-direction:column;text-decoration:none;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:.85rem 1rem;box-shadow:var(--shadow)}
.links a:hover{border-color:var(--blue)}.links b{color:var(--ink)}.links span{font-size:.82rem;color:var(--ink2)}
.cmd{position:relative;background:#0d1117;color:#e6edf3;border-radius:12px;border:1px solid var(--line)}
.cmd pre{margin:0;padding:1rem 1.1rem;overflow-x:auto}.cmd code{font-size:.85rem}
.copy{position:absolute;top:.6rem;right:.6rem;font:inherit;font-size:.78rem;background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:.2rem .6rem;cursor:pointer}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
#tip{position:fixed;z-index:10;max-width:320px;pointer-events:none;background:var(--ink);color:var(--bg);font-size:.8rem;line-height:1.4;
padding:.5rem .65rem;border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.25);opacity:0;transition:opacity .1s}
#tip.on{opacity:1}
footer{max-width:1120px;margin:auto;padding:0 1.25rem 2rem;font-size:.78rem;color:var(--ink2)}
@media (max-width:640px){
  .bar{padding:.6rem 1rem 0}.brand span{display:block;margin:0}nav,main{padding-left:1rem;padding-right:1rem}
  .hero{padding:1.2rem;border-radius:12px}.stats{grid-template-columns:1fr 1fr}.stats .stat{flex-direction:column;gap:.4rem;padding:.7rem}
  .val{font-size:1.2rem}
  .verify .bt{display:none}.verify th,.verify td{padding:.5rem .55rem}.verify .badge{padding:.2rem .35rem}
  .bar-row{grid-template-columns:1fr auto;gap:.15rem .6rem}.bar-lbl{grid-column:1/-1;white-space:normal}
  .bar-row .track{grid-column:1}.grid2 .bar-row{grid-template-columns:1fr auto}
  .day .bar-row{grid-template-columns:3.9rem 1fr auto}.day .bar-lbl{grid-column:auto;font-size:.8rem}.day .bar-row .track{grid-column:auto}
}
@media (max-width:380px){.stats{grid-template-columns:1fr}}
@media print{header nav,#tip,.copy{display:none}.js [role=tabpanel][hidden]{display:block}}
"""

JS = """
document.documentElement.classList.add('js');
const tabs=[...document.querySelectorAll('nav [role=tab]')],panels=[...document.querySelectorAll('[role=tabpanel]')];
function show(id,push){if(!panels.some(p=>p.id==='p-'+id))id='overview';
 tabs.forEach(t=>t.setAttribute('aria-selected',t.dataset.tab===id));panels.forEach(p=>p.hidden=p.id!=='p-'+id);
 if(push)history.replaceState(null,'','#'+id);window.scrollTo(0,0);}
tabs.forEach(t=>t.addEventListener('click',()=>show(t.dataset.tab,true)));
document.querySelectorAll('[data-goto]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();show(a.dataset.goto,true)}));
document.querySelector('nav').addEventListener('keydown',e=>{const i=tabs.findIndex(t=>t.getAttribute('aria-selected')==='true');
 const k={ArrowRight:1,ArrowLeft:-1}[e.key];if(k){const n=tabs[(i+k+tabs.length)%tabs.length];show(n.dataset.tab,true);n.focus();}});
show(location.hash.slice(1)||'overview',false);
const tip=document.getElementById('tip');
function place(el,x,y){tip.textContent=el.dataset.tip;tip.classList.add('on');const r=tip.getBoundingClientRect();
 tip.style.left=Math.max(8,Math.min(innerWidth-r.width-8,x-r.width/2))+'px';tip.style.top=(y-r.height-12<8?y+18:y-r.height-12)+'px';}
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('pointermove',e=>place(el,e.clientX,e.clientY));
 el.addEventListener('pointerleave',()=>tip.classList.remove('on'));
 el.addEventListener('focus',()=>{const r=el.getBoundingClientRect();place(el,r.left+r.width/2,r.top)});
 el.addEventListener('blur',()=>tip.classList.remove('on'));});
document.querySelectorAll('.copy').forEach(b=>b.addEventListener('click',()=>{navigator.clipboard.writeText(b.dataset.copy)
 .then(()=>{b.textContent='Copied';setTimeout(()=>b.textContent='Copy',1500)})}));
"""


def build(root: Path | str = Path(__file__).resolve().parents[1]) -> Path:
    root = Path(root)
    d = load(root)
    tabs = [("overview", "Overview", overview), ("m1", "M1 · Fixed days", tab_m1), ("m2", "M2 · Flexible days", tab_m2),
            ("m3", "M3 · Floor", tab_m3), ("reproduce", "Reproduce", tab_reproduce)]
    nav = "".join(f'<button role="tab" type="button" data-tab="{i}" aria-controls="p-{i}" aria-selected="{str(i == "overview").lower()}">{t}</button>'
                  for i, t, _ in tabs)
    panels = "".join(f'<section role="tabpanel" id="p-{i}" aria-label="{t}">{fn(d)}</section>' for i, t, fn in tabs)
    page = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NHG Team 4 · Results dashboard</title>
<meta name="description" content="NHG weekly truck routing: every reported number, re-run and re-checked.">
<style>{CSS}</style></head><body>
<header><div class="bar"><span class="brand">NHG weekly truck routing<span>Team 4 · IE 7200 Supply Chain Engineering</span></span>
<a class="gh" href="{d["repo"]}">Code on GitHub →</a></div><nav role="tablist" aria-label="Sections">{nav}</nav></header>
<main>{panels}</main>
<footer>Built by <code>reproduce.py</code> from the saved results and the last run. Every result on this page comes from the code; none is typed in by hand.</footer>
<div id="tip" role="tooltip"></div>
<script>{JS}</script></body></html>'''
    out = root / "docs" / "index.html"
    out.write_text(page, encoding="utf-8", newline="\n")
    return out


if __name__ == "__main__":
    print(build())
