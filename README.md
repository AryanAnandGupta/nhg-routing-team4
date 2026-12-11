<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark/banner.svg">
  <img src="assets/light/banner.svg" width="100%" alt="NHG weekly truck routing. Fixed-day plan 6,711 miles, flexible-day plan 6,261 miles, proven floor 6,225 miles, over a map of the recommended plan's routes.">
</picture>

<br>

[![code-health](https://github.com/AryanAnandGupta/nhg-routing-team4/actions/workflows/ci.yml/badge.svg)](https://github.com/AryanAnandGupta/nhg-routing-team4/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)
![Reproduces 19 of 19 numbers](https://img.shields.io/badge/reproduces-19%20of%2019%20numbers-2ea44f)
[![Final report](https://img.shields.io/badge/final%20report-PDF-2a78d6)](reports/NHG_Team4_Final_Report.pdf)
[![Results dashboard](https://img.shields.io/badge/results-dashboard-eb6834)](https://aryananandgupta.github.io/nhg-routing-team4/)

**[Final report](reports/NHG_Team4_Final_Report.pdf)** &nbsp;·&nbsp; **[Pitch deck](reports/NHG_Team4_Pitch_Deck.pdf)** &nbsp;·&nbsp; **[Results dashboard](https://aryananandgupta.github.io/nhg-routing-team4/)** &nbsp;·&nbsp; [Results](#results) &nbsp;·&nbsp; [How it works](#how-it-works) &nbsp;·&nbsp; [Reproduce](#reproduce) &nbsp;·&nbsp; [Runbook](RUNBOOK.md)

</div>

<br>

Northeastern Home Goods ships **261 orders a week** from one warehouse in Wilmington, MA to **123 stores** across New England. This engine decides which truck visits which stores, in what order and on which day, so the fleet drives as few road miles as possible while every route keeps the rules on truck space, store hours and driver hours.

> [!TIP]
> **Reviewing this project? Start with the [final report](reports/NHG_Team4_Final_Report.pdf)** (12 pages), or click through the **[results dashboard](https://aryananandgupta.github.io/nhg-routing-team4/)**: every milestone's charts, and each reported number next to a fresh run. Nothing needs to be run: every plan, schedule and log is already in this repository.

<br>

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark/summary.svg">
  <img src="assets/light/summary.svg" width="100%" alt="Weekly road miles: M1 from 8,561 to 6,711; M2 from 7,258 to 6,261; floor for the M1 week 6,225.2.">
</picture>

| | Plan | Weekly road miles | What it means |
|:--|:--|--:|:--|
| **M1** | Fixed days, vans only | **6,711** | 27 routes. 1,850 miles below our first plan. |
| **M2** | Flexible days, mixed fleet | **6,261** | 5 vans + 3 straight trucks. 997 miles below keeping today's days (7,258). |
| **M3** | Proven floor, fixed-day week | **6,225.2** | No legal fixed-day plan can be shorter. M1 is 7.8% above it; the M3 plan (6,548) is 5.2%. |

<sub>Gap = (plan − floor) ÷ floor. The floor is for the M1 rules only; it is not a gap for the M2 plan.</sub>

<br>

## How it works

```mermaid
flowchart LR
    D[("Case data")] --> E["Rule engine"]
    E --> M1["M1 · 7 methods<br><b>6,711 mi</b>"]
    E --> M2["M2 · fleet + days<br><b>6,261 mi</b>"]
    E --> M3["M3 · column generation<br><b>floor 6,225 mi</b>"]
    M1 & M2 & M3 --> C{{"3 checkers"}}
    C --> R[("Results")]
```

- **One rule engine, three milestones.** Every method calls the same check for truck space, the 8 AM to 6 PM store window, and the 11 h driving / 14 h duty / 10 h rest rules, so no plan can quietly break a rule.
- **Each method builds on the last.** Construction, local search, then ruin and recreate with simulated annealing. M2 runs the same search over delivery days and truck types at once.
- **A proof, not just a plan.** Column generation prices new routes against the plan until none is cheaper, which proves no fixed-day plan can go below 6,225.2 miles.

<br>

## The journey

<details open>
<summary><b>M1 · Seven methods, 8,561 → 6,711 miles</b></summary>
<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark/m1_ladder.svg">
  <img src="assets/light/m1_ladder.svg" width="100%" alt="M1 method ladder from 8,561 to 6,711 weekly miles in 7 steps.">
</picture>

Joining nearby round trips (Clarke-Wright savings) did most of the work: 1,675 of the 1,850 miles. Local search added 75 and then stalled; simulated annealing escaped that dead end for 100 more miles and one fewer route. On 20 of 27 routes the 6 PM store close, not truck space, is what stops the route.

Every method's miles, routes, fleet and run time: [`Code/results/RESULTS.md`](Code/results/RESULTS.md)
</details>

<details>
<summary><b>M2 · Straight trucks and flexible days, 7,258 → 6,261 miles</b></summary>
<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark/m2_ladder.svg">
  <img src="assets/light/m2_ladder.svg" width="100%" alt="M2: fixed days 7,258, Method A 6,463, Method B 6,261 weekly miles.">
</picture>

60 orders at 25 tight-dock stores must ride the 1,400 ft³ straight truck, and stores may move to other days if they keep their weekly visits and the warehouse load stays balanced (we chose ±10%). Searching days and routes together (Method B) beat the two-stage Method A by 202 miles, 3 routes and 1 truck. Trucks run 85.9% full, up from 75.7% in M1.

All 37 runs, the balance sweep and the store-disruption trade-off: [`Code/results/m2/RESULTS_M2.md`](Code/results/m2/RESULTS_M2.md)
</details>

<details>
<summary><b>M3 · How close to the best? Within 7.8%</b></summary>
<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark/m3_days.svg">
  <img src="assets/light/m3_days.svg" width="100%" alt="Per day: floor, M1 plan and M3 plan. Only Tuesday changes, 1,534 to 1,371.">
</picture>

Tuesday holds 2.8 of the 7.8 points. The routes the scout found make a better Tuesday (1,371 miles instead of 1,534), which brings the week to 6,548 miles, 5.2% above the floor. On a 15-order check the exact method and our faster relaxation give the same floor, 907.

Method, logs and every run: [`Code/m3/README.md`](Code/m3/README.md)
</details>

<br>

## Every plan is legal

| Plan | Miles | Our rule check | Independent checker | Professor's checker |
|:--|--:|:-:|:-:|:--|
| Fixed days (M1) | 6,711 | ✓ | ✓ | ✓ all six checks "Feasible" |
| Fixed days, M2 rules | 7,258 | ✓ | ✓ | ✓ van rules only |
| Flexible days (M2) | 6,261 | ✓ | ✓ | ✓ our copy adapted for straight trucks |
| M3 plan | 6,548 | ✓ | ✓ | ✓ all six checks "Feasible" |

The independent checkers share no code with the engine: they read the raw spreadsheets and replay every route minute by minute.

<br>

## Reproduce

The two course data files are not public. Put `deliveries.xlsx` and `distances.xlsx` in [`Data/`](Data/README.md) (in our submitted zip they are already there), then:

```bash
pip install -r Code/requirements.txt
python reproduce.py            # about 2-5 min · add --quick for a 30 s check
```

It runs the tests, re-solves M1, rebuilds the M2 results, replays the M2 plan in the independent checker, and rebuilds the M3 plan and bound check. Then it prints expected against actual, saves the run to [`docs/verification.json`](docs/verification.json) and rebuilds the [results dashboard](https://aryananandgupta.github.io/nhg-routing-team4/) (`docs/index.html`), which it opens in your browser. `--quick` only prints its table and leaves the dashboard as it was. Python 3.11 or newer (CI uses 3.12); on a Mac, type `python3` and `pip3`.

<details>
<summary>Sample output</summary>

```
| Number                                               | Expected   | Got        | Match |
| M1 re-solved from scratch (run.py): miles / routes   | 6,711 / 27 | 6,711 / 27 | yes   |
| M2 fair baseline (fixed days, mixed fleet): miles    | 7,258      | 7,258      | yes   |
| M2 recommended plan: miles                           | 6,261      | 6,261      | yes   |
| M2 recommended plan: vans + straight trucks at once  | 5 + 3      | 5 + 3      | yes   |
| M3 lower bound for the M1 week (sum of 5 day floors) | 6,225.2    | 6,225.2    | yes   |
| M3 15-order check: scout floor = exact floor         | 907.0      | 907.0      | yes   |
| M3 plan from scout routes: miles                     | 6,548      | 6,548      | yes   |
| ...                                                  |            |            |       |
19 of 19 checked numbers match.
```
</details>

Longer runs (all 37 M2 runs, about 45 min; one full M3 day, 5 to 14 min) are listed in [`Code/README.md`](Code/README.md) and [`Code/m3/README.md`](Code/m3/README.md).

<br>

## Where to look

| I want to… | Go to |
|:--|:--|
| Read the whole story | [`reports/NHG_Team4_Final_Report.pdf`](reports/NHG_Team4_Final_Report.pdf) |
| See the pitch | [`reports/NHG_Team4_Pitch_Deck.pdf`](reports/NHG_Team4_Pitch_Deck.pdf) |
| Read each milestone's memo | [M1 report](reports/M1_Progress_Report_Team4.pdf) · [M2 memo](reports/NHG_Team4_M2_Decision_Memo.pdf) · [M3 memo](reports/NHG_Team4_M3_Insight_Memo.pdf) |
| See the routes themselves | [M1](Code/results/best_plan.csv) · [M2](Code/results/m2/best_plan.csv) · [M3](Code/m3/results/cg_m1_plan.csv) |
| See stop-by-stop driver schedules | [`Code/results/m2/best_driver_schedules.csv`](Code/results/m2/best_driver_schedules.csv) |
| Compare every method we tried | [M1 benchmark](Code/results/benchmark.csv) · [M2 benchmark](Code/results/m2/benchmark_m2.csv) |
| Understand the rules and output columns | [`Code/README.md`](Code/README.md) |
| Run it every week at NHG | [`RUNBOOK.md`](RUNBOOK.md) |
| See how we used AI | [`docs/AI_USAGE.md`](docs/AI_USAGE.md) |

<details>
<summary><b>Repository map</b></summary>

```
├── reports/        final report, pitch deck, M1 report, M2 and M3 memos (PDF)
├── Code/
│   ├── nhg/        the routing engine: data, rules, M1 methods, M2 fleet and days
│   ├── run.py      M1 in one command
│   ├── run_m2.py   M2 in one command
│   ├── m3/         column generation, its logs, the 6,548-mile plan
│   ├── explore/    first column-generation model (m3/ imports it)
│   ├── tests/      rule tests and two independent checkers
│   └── results/    every saved plan, schedule, benchmark and iteration log
├── Data/           the two course files go here (not public)
├── docs/           AI-use log, design spec, original milestone READMEs
├── assets/         README artwork, drawn from the result files
├── reproduce.py    one command, every headline number
└── RUNBOOK.md      how NHG would run this each week
```
</details>

<br>

## Team

**Aryan Gupta · Mehek Khan · Rigat Teka**
<br>IE 7200 Supply Chain Engineering, Northeastern University, Fall 2026 · Instructor: Prof. Paul Pei

We used AI tools (Claude, Claude Code and Claude Slides) for code, checks and writing. Every use is logged, with how we checked it, in [`docs/AI_USAGE.md`](docs/AI_USAGE.md).

<sub>The case data and the professor's `Solution_Check.xlsm` are course material and are not in this repository. `Code/check_excel.py` runs a plan through that checker on Windows with Excel.</sub>
