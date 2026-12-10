# NHG weekly truck routing (IE 7200, Team 4)

[![code-health](https://github.com/AryanAnandGupta/nhg-routing-team4/actions/workflows/ci.yml/badge.svg)](https://github.com/AryanAnandGupta/nhg-routing-team4/actions/workflows/ci.yml)

NHG ships 261 orders a week from one depot in Wilmington, MA to 123 stores. We plan the weekly truck routes with as few road miles as possible, and every route keeps the truck-space, store-hours and driver-hours rules.

IE 7200 Supply Chain Engineering, Northeastern University, Fall 2026.

**Start here: [the final report](reports/NHG_Team4_Final_Report.pdf)** (12 pages). It tells the whole story: every method we tried and what it saved, the recommended plan, how close it is to the best possible, weak spots, next steps and AI use. Nothing needs to be run to review the work; every result is already in this repository.

## Results

| Milestone | Plan | Result |
|---|---|---|
| M1: fixed days, vans only | **6,711 miles, 27 routes** | Down from 8,561 miles for the simplest plan (nearest store first) |
| M2: flexible days, mixed fleet | **6,261 miles, 30 routes**, 5 vans + 3 straight trucks | **997 miles less** than the fair baseline of 7,258 (same fleet, stores keep their days) |
| M3: lower bound for the M1 week | No plan can be shorter than **6,225.2 miles** | The M1 plan is at most **7.8%** above the best possible. A better plan found in M3, **6,548 miles**, is **5.2%** above |

Gap = (plan − bound) ÷ bound. The bound is for the M1 rules (vans, each order on its own day). It is not a gap for the M2 plan.

**How we know the plans are legal.** Each plan is checked three ways: by our rule check, by a second checker that shares no code with ours, and by the professor's `Solution_Check.xlsm`. The M1 and M3 plans pass his checker (all six checks "Feasible"). His checker only knows vans and fixed days, so the M2 plan was checked by our adapted copy of it.

## Where to look

| I want to see… | Where |
|---|---|
| The whole project in one document | [`reports/NHG_Team4_Final_Report.pdf`](reports/NHG_Team4_Final_Report.pdf) |
| The pitch deck | [`reports/NHG_Team4_Pitch_Deck.pdf`](reports/NHG_Team4_Pitch_Deck.pdf) |
| M1: the method ladder, step by step | [`reports/M1_Progress_Report_Team4.pdf`](reports/M1_Progress_Report_Team4.pdf), [`Code/results/RESULTS.md`](Code/results/RESULTS.md) |
| M2: mixed fleet and flexible days | [`reports/NHG_Team4_M2_Decision_Memo.pdf`](reports/NHG_Team4_M2_Decision_Memo.pdf), [`Code/results/m2/RESULTS_M2.md`](Code/results/m2/RESULTS_M2.md) |
| M3: the lower bound | [`reports/NHG_Team4_M3_Insight_Memo.pdf`](reports/NHG_Team4_M3_Insight_Memo.pdf), [`Code/m3/README.md`](Code/m3/README.md) |
| Every method we tried, with miles and run time | [`Code/results/benchmark.csv`](Code/results/benchmark.csv) (M1), [`Code/results/m2/benchmark_m2.csv`](Code/results/m2/benchmark_m2.csv) (M2) |
| The routes themselves | [`Code/results/best_plan.csv`](Code/results/best_plan.csv) (M1), [`Code/results/m2/best_plan.csv`](Code/results/m2/best_plan.csv) (M2), [`Code/m3/results/cg_m1_plan.csv`](Code/m3/results/cg_m1_plan.csv) (M3) |
| Stop-by-stop driver schedules | [`Code/results/m2/best_driver_schedules.csv`](Code/results/m2/best_driver_schedules.csv) |
| The rules and what each output column means | [`Code/README.md`](Code/README.md) |
| How NHG would run this every week | [`RUNBOOK.md`](RUNBOOK.md) |
| How we used AI | [`docs/AI_USAGE.md`](docs/AI_USAGE.md) |

## Reproduce

The two course data files are not public. Put `deliveries.xlsx` and `distances.xlsx` in `Data/` first (see [`Data/README.md`](Data/README.md)). Python 3.11 or newer; tested on 3.12.

```
pip install -r Code/requirements.txt
python reproduce.py
```

It takes about 4 minutes. It runs the tests, re-solves M1, rebuilds the M2 table, replays the M2 plan in the independent checker, and rebuilds the M3 plan and the 15-order bound check. Then it prints one table: number, expected, got, match. `python reproduce.py --quick` skips the three solver runs (about 30 seconds).

Slow runs are not in the script: all 37 M2 runs (about 45 min), one M2 run (about 4 min) and one full M3 day (5–14 min). Their commands are in [`Code/README.md`](Code/README.md) and [`Code/m3/README.md`](Code/m3/README.md).

## Repository layout

| Folder | What's in it |
|---|---|
| `Code/nhg/` | The routing engine (a Python package): data, rules, the M1 method ladder, the M2 fleet and day modules |
| `Code/run.py`, `Code/run_m2.py` | One command each for M1 and M2 |
| `Code/m3/` | M3: column generation for the lower bound, its logs, and the 6,548-mile plan |
| `Code/explore/` | The first column-generation model; `m3/` imports it |
| `Code/tests/` | Rule tests and two independent checkers (M1 and M2) |
| `Code/results/` | Every saved output: plans, schedules, benchmarks, iteration logs |
| `Data/` | Empty here; the two course data files go here |
| `reports/` | The milestone reports and the deck, as PDFs |
| `docs/` | AI-use log, design spec, and the original milestone READMEs |

`Code/check_excel.py` runs a plan through the professor's checker. It is optional and needs Windows, Excel and the checker file, which is course material and not in this repo.

## Team

Aryan Gupta, Mehek Khan and Rigat Teka. Client case: NHG. Instructor: Prof. Paul Pei.

We used AI tools (Claude, Claude Code and Claude Slides) for code, checks and writing. Every use is logged with how we checked it in [`docs/AI_USAGE.md`](docs/AI_USAGE.md).
