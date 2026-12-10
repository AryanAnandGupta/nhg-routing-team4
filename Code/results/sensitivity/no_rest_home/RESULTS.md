# Results

Written by `python run.py`. Do not edit by hand: re-run the command instead.

**Settings:** van, 3,200 ft³ · 40 mph · unloading = max(30 min, 0.03 min/ft³ × load) · no rest allowed: every route home within 11 h driving / 14 h duty · one route is worth 50 miles (steps 4–7) · days Mon Tue Wed Thu Fri

**Best plan:** step 7, Ruin & recreate (annealing): **7,583 miles, 29 routes**. At most 6 vans are out at the same time (0 of them with a sleeper cab). 0 routes rest 10 h on the drive home. Tightest rule: 18:00 close on 14 routes, van space on 10 routes, duty 14 h on 4 routes, driving 11 h on 1 routes. Files: `best_plan.csv`, `best_driver_schedules.csv`, `best_checker_paste.txt`.

## Method ladder

| Step | Method | Starts from | Routes | Mon | Tue | Wed | Thu | Fri | Miles | Change vs previous step | Vans at once | Sleeper cabs at once | Overnight routes | Avg fill | Run time (s) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | scratch | 35 | 6 | 8 | 6 | 8 | 7 | 9,786 |  | 8 | 0 | 0 | 58.4% | 0.01 |
| 2 | Greedy, farthest first | scratch | 31 | 5 | 6 | 7 | 7 | 6 | 8,520 | -1,266 | 7 | 0 | 0 | 66.0% | 0.01 |
| 3 | Savings (Clarke-Wright) | scratch | 33 | 5 | 8 | 7 | 7 | 6 | 7,915 | -605 | 8 | 0 | 0 | 62.0% | 0.03 |
| 4 | Empty small routes | step 3 | 32 | 5 | 7 | 7 | 7 | 6 | 7,915 | 0 | 7 | 0 | 0 | 63.9% | 0.05 |
| 5 | Move stops + 2-opt | step 4 | 32 | 5 | 7 | 7 | 7 | 6 | 7,875 | -40 | 7 | 0 | 0 | 63.9% | 0.15 |
| 6 | 3-opt + cross-route moves | step 5 | 32 | 5 | 7 | 7 | 7 | 6 | 7,857 | -18 | 7 | 0 | 0 | 63.9% | 1.11 |
| 7 | Ruin & recreate (annealing) | step 6 | 29 | 5 | 6 | 6 | 6 | 6 | 7,583 | -274 | 6 | 0 | 0 | 70.5% | 24.81 |

## Miles per day

| Step | Method | Mon | Tue | Wed | Thu | Fri | Week |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | 1,856 | 2,378 | 1,616 | 1,870 | 2,066 | 9,786 |
| 2 | Greedy, farthest first | 1,627 | 1,856 | 1,604 | 1,847 | 1,586 | 8,520 |
| 3 | Savings (Clarke-Wright) | 1,525 | 1,950 | 1,407 | 1,548 | 1,485 | 7,915 |
| 4 | Empty small routes | 1,525 | 1,950 | 1,407 | 1,548 | 1,485 | 7,915 |
| 5 | Move stops + 2-opt | 1,525 | 1,940 | 1,406 | 1,527 | 1,477 | 7,875 |
| 6 | 3-opt + cross-route moves | 1,516 | 1,935 | 1,406 | 1,527 | 1,473 | 7,857 |
| 7 | Ruin & recreate (annealing) | 1,516 | 1,762 | 1,354 | 1,515 | 1,436 | 7,583 |

## What each step does

| Step | Starts from | What it does |
|---:|---|---|
| 1 | scratch | start each route at the closest open order, then add the closest order that still fits |
| 2 | scratch | start each route at the farthest open order, then add the closest order that still fits |
| 3 | scratch | one round trip per order, then join routes in order of miles saved |
| 4 | step 3 | move all stops of a route into other routes if that costs at most 50 extra miles |
| 5 | step 4 | move single stops between routes, fix each route's order (2-opt), empty routes again, repeat |
| 6 | step 5 | 3-opt inside routes; move 1-3 stops, swap stops and swap route endings between routes (move 1-3 stops -2 mi, swap stops -4 mi, swap endings -2 mi) |
| 7 | step 6 | tear out nearby stops and put them back, 1000 rounds x 5 seeds per day, polish, keep the best |

## Iteration logs (`iterations/`)

**Steps 4–6: every accepted move** (`moves_steps4to6.csv`). A negative miles change saves miles. An "empty route" move can add a few miles, because it removes a whole route.

| Step | Move type | Moves accepted | Miles change |
|---:|---|---:|---:|
| 4 | empty route | 1 | +0 |
| 5 | relocate | 4 | -7 |
| 5 | 2-opt | 14 | -33 |
| 6 | 3-opt | 4 | -10 |
| 6 | swap stops | 1 | -4 |
| 6 | move 1-3 stops | 1 | -2 |
| 6 | swap endings | 2 | -2 |

The moves add up to each step's change in miles: step 4: +0 mi (plan went from 7,915 to 7,915), step 5: -40 mi (plan went from 7,915 to 7,875), step 6: -18 mi (plan went from 7,875 to 7,857).

**Step 7: every annealing round** (`step7_convergence.csv`). Cost = miles + 50 × routes, so removing one route is worth 50 miles. `current_cost` is the plan the search is on after the round; `best_cost` is the best seen so far with that seed. `step7_seeds.csv` has one row per seed; after polishing with step 6's moves, the cheapest seed is kept.

| Day | Start cost (step 6 plan) | Best cost after annealing | Rounds accepted | Seed kept | Miles (kept) | Routes (kept) | Cost (kept) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mon | 1,766 | 1,766 | 2,468 of 5,000 | 0 | 1,516 | 5 | 1,766 |
| Tue | 2,285 | 2,075 | 2,154 of 5,000 | 1004 | 1,762 | 6 | 2,062 |
| Wed | 1,756 | 1,654 | 2,098 of 5,000 | 2003 | 1,354 | 6 | 1,654 |
| Thu | 1,877 | 1,815 | 2,500 of 5,000 | 3001 | 1,515 | 6 | 1,815 |
| Fri | 1,773 | 1,736 | 2,192 of 5,000 | 4000 | 1,436 | 6 | 1,736 |

## Legend

Columns of the method ladder (also in `benchmark.csv`):

- **Step / Method / Starts from:** steps 1–3 build a plan from scratch; steps 4–7 improve the plan of the step before.
- **Routes:** truck routes in the week (one truck, one driver, one day each). Mon–Fri: routes per day.
- **Miles:** road miles for the week (from `distances.xlsx`), DC to DC.
- **Change vs previous step:** this step's miles minus the row above (negative = fewer miles).
- **Vans at once:** the most routes out at the same moment in the week, i.e. the vans needed. A van that comes back can leave again right away.
- **Sleeper cabs at once:** the same count, for routes that rest overnight on the drive home only.
- **Overnight routes:** routes whose driver rests 10 h on the drive home and is back the next day.
- **Avg fill:** total load ÷ (3,200 ft³ × routes).
- **Run time (s):** seconds the step took on our laptop. It changes a little from run to run; every other number is the same on every run.

Limits every route passes (checked by our code, `tests/independent_check.py` and `Solution_Check.xlsm`):

- **Van space:** load ≤ 3,200 ft³.
- **Store hours:** the first store is reached at 8:00 and every store is finished by 18:00, so store hours used ≤ 10 h.
- **Driver, up to the last store:** driving ≤ 11 h and duty ≤ 14 h (duty = drive out + driving between stores + unloading).
- **Drive home (strict reading used here):** the 11 h / 14 h limits also cover the drive home, so no route rests.
- **Days:** orders from different days never share a route.

The full column guide for every output file is in `README.md`.
