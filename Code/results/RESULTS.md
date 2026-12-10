# Results

Written by `python run.py`. Do not edit by hand: re-run the command instead.

**Settings:** van, 3,200 ft³ · 40 mph · unloading = max(30 min, 0.03 min/ft³ × load) · 10 h rest on the drive home allowed · one route is worth 50 miles (steps 4–7) · days Mon Tue Wed Thu Fri

**Best plan:** step 7, Ruin & recreate (annealing): **6,711 miles, 27 routes**. At most 7 vans are out at the same time (4 of them with a sleeper cab). 9 routes rest 10 h on the drive home. Tightest rule: 18:00 close on 20 routes, van space on 7 routes. Files: `best_plan.csv`, `best_driver_schedules.csv`, `best_checker_paste.txt`.

## Method ladder

| Step | Method | Starts from | Routes | Mon | Tue | Wed | Thu | Fri | Miles | Change vs previous step | Vans at once | Sleeper cabs at once | Overnight routes | Avg fill | Run time (s) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | scratch | 30 | 5 | 6 | 6 | 7 | 6 | 8,561 |  | 7 | 3 | 8 | 68.2% | 0.00 |
| 2 | Greedy, farthest first | scratch | 29 | 5 | 6 | 6 | 6 | 6 | 7,878 | -683 | 6 | 4 | 9 | 70.5% | 0.00 |
| 3 | Savings (Clarke-Wright) | scratch | 30 | 5 | 7 | 6 | 6 | 6 | 6,886 | -992 | 7 | 5 | 9 | 68.2% | 0.01 |
| 4 | Empty small routes | step 3 | 28 | 5 | 6 | 6 | 6 | 5 | 6,889 | +3 | 6 | 5 | 9 | 73.0% | 0.04 |
| 5 | Move stops + 2-opt | step 4 | 28 | 5 | 6 | 6 | 6 | 5 | 6,835 | -54 | 6 | 5 | 9 | 73.0% | 0.14 |
| 6 | 3-opt + cross-route moves | step 5 | 28 | 5 | 6 | 6 | 6 | 5 | 6,811 | -24 | 7 | 5 | 9 | 73.0% | 1.01 |
| 7 | Ruin & recreate (annealing) | step 6 | 27 | 4 | 6 | 6 | 6 | 5 | 6,711 | -100 | 7 | 4 | 9 | 75.7% | 28.36 |

## Miles per day

| Step | Method | Mon | Tue | Wed | Thu | Fri | Week |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | 1,572 | 1,869 | 1,640 | 1,794 | 1,686 | 8,561 |
| 2 | Greedy, farthest first | 1,619 | 1,834 | 1,323 | 1,541 | 1,561 | 7,878 |
| 3 | Savings (Clarke-Wright) | 1,440 | 1,568 | 1,213 | 1,419 | 1,246 | 6,886 |
| 4 | Empty small routes | 1,440 | 1,568 | 1,213 | 1,419 | 1,249 | 6,889 |
| 5 | Move stops + 2-opt | 1,428 | 1,550 | 1,202 | 1,410 | 1,245 | 6,835 |
| 6 | 3-opt + cross-route moves | 1,428 | 1,540 | 1,196 | 1,402 | 1,245 | 6,811 |
| 7 | Ruin & recreate (annealing) | 1,338 | 1,534 | 1,193 | 1,402 | 1,244 | 6,711 |

## What each step does

| Step | Starts from | What it does |
|---:|---|---|
| 1 | scratch | start each route at the closest open order, then add the closest order that still fits |
| 2 | scratch | start each route at the farthest open order, then add the closest order that still fits |
| 3 | scratch | one round trip per order, then join routes in order of miles saved |
| 4 | step 3 | move all stops of a route into other routes if that costs at most 50 extra miles |
| 5 | step 4 | move single stops between routes, fix each route's order (2-opt), empty routes again, repeat |
| 6 | step 5 | 3-opt inside routes; move 1-3 stops, swap stops and swap route endings between routes (move 1-3 stops -16 mi, swap stops -6 mi, swap endings -1 mi) |
| 7 | step 6 | tear out nearby stops and put them back, 1000 rounds x 5 seeds per day, polish, keep the best |

## Iteration logs (`iterations/`)

**Steps 4–6: every accepted move** (`moves_steps4to6.csv`). A negative miles change saves miles. An "empty route" move can add a few miles, because it removes a whole route.

| Step | Move type | Moves accepted | Miles change |
|---:|---|---:|---:|
| 4 | empty route | 2 | +3 |
| 5 | relocate | 8 | -30 |
| 5 | 2-opt | 14 | -24 |
| 6 | move 1-3 stops | 6 | -16 |
| 6 | swap stops | 1 | -6 |
| 6 | swap endings | 1 | -1 |
| 6 | 3-opt | 1 | -1 |

The moves add up to each step's change in miles: step 4: +3 mi (plan went from 6,886 to 6,889), step 5: -54 mi (plan went from 6,889 to 6,835), step 6: -24 mi (plan went from 6,835 to 6,811).

**Step 7: every annealing round** (`step7_convergence.csv`). Cost = miles + 50 × routes, so removing one route is worth 50 miles. `current_cost` is the plan the search is on after the round; `best_cost` is the best seen so far with that seed. `step7_seeds.csv` has one row per seed; after polishing with step 6's moves, the cheapest seed is kept.

| Day | Start cost (step 6 plan) | Best cost after annealing | Rounds accepted | Seed kept | Miles (kept) | Routes (kept) | Cost (kept) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mon | 1,678 | 1,538 | 2,245 of 5,000 | 0 | 1,338 | 4 | 1,538 |
| Tue | 1,840 | 1,835 | 2,331 of 5,000 | 1004 | 1,534 | 6 | 1,834 |
| Wed | 1,496 | 1,493 | 2,511 of 5,000 | 2000 | 1,193 | 6 | 1,493 |
| Thu | 1,702 | 1,702 | 2,451 of 5,000 | 3000 | 1,402 | 6 | 1,702 |
| Fri | 1,495 | 1,494 | 2,219 of 5,000 | 4000 | 1,244 | 5 | 1,494 |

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
- **Drive home:** no limit. If 11 h driving / 14 h duty would be passed, the driver takes a 10 h rest on the way (sleeper cab) and is back the next day.
- **Days:** orders from different days never share a route.

The full column guide for every output file is in `README.md`.
