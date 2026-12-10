# Results

Written by `python run.py`. Do not edit by hand: re-run the command instead.

**Settings:** van, 3,200 ft³ · 40 mph · unloading = 30 min + 0.03 min/ft³ × load · 10 h rest on the drive home allowed · one route is worth 50 miles (steps 4–7) · days Mon Tue Wed Thu Fri

**Best plan:** step 7, Ruin & recreate (annealing): **7,053 miles, 29 routes**. At most 6 vans are out at the same time (5 of them with a sleeper cab). 8 routes rest 10 h on the drive home. Tightest rule: 18:00 close on 22 routes, van space on 6 routes, duty 14 h on 1 routes. Files: `best_plan.csv`, `best_driver_schedules.csv`, `best_checker_paste.txt`.

## Method ladder

| Step | Method | Starts from | Routes | Mon | Tue | Wed | Thu | Fri | Miles | Change vs previous step | Vans at once | Sleeper cabs at once | Overnight routes | Avg fill | Run time (s) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | scratch | 31 | 6 | 6 | 6 | 7 | 6 | 8,433 |  | 7 | 5 | 12 | 66.0% | 0.01 |
| 2 | Greedy, farthest first | scratch | 30 | 5 | 6 | 6 | 7 | 6 | 7,901 | -532 | 7 | 4 | 10 | 68.2% | 0.01 |
| 3 | Savings (Clarke-Wright) | scratch | 32 | 5 | 7 | 7 | 7 | 6 | 7,160 | -741 | 8 | 5 | 8 | 63.9% | 0.02 |
| 4 | Empty small routes | step 3 | 31 | 5 | 6 | 7 | 7 | 6 | 7,160 | 0 | 7 | 5 | 8 | 66.0% | 0.06 |
| 5 | Move stops + 2-opt | step 4 | 31 | 5 | 6 | 7 | 7 | 6 | 7,132 | -28 | 7 | 5 | 8 | 66.0% | 0.09 |
| 6 | 3-opt + cross-route moves | step 5 | 31 | 5 | 6 | 7 | 7 | 6 | 7,126 | -6 | 7 | 5 | 8 | 66.0% | 0.79 |
| 7 | Ruin & recreate (annealing) | step 6 | 29 | 5 | 6 | 6 | 6 | 6 | 7,053 | -73 | 6 | 5 | 8 | 70.5% | 19.42 |

## Miles per day

| Step | Method | Mon | Tue | Wed | Thu | Fri | Week |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | 1,890 | 1,624 | 1,608 | 1,685 | 1,626 | 8,433 |
| 2 | Greedy, farthest first | 1,637 | 1,779 | 1,357 | 1,563 | 1,565 | 7,901 |
| 3 | Savings (Clarke-Wright) | 1,482 | 1,570 | 1,299 | 1,443 | 1,366 | 7,160 |
| 4 | Empty small routes | 1,482 | 1,570 | 1,299 | 1,443 | 1,366 | 7,160 |
| 5 | Move stops + 2-opt | 1,482 | 1,560 | 1,290 | 1,438 | 1,362 | 7,132 |
| 6 | 3-opt + cross-route moves | 1,481 | 1,560 | 1,290 | 1,438 | 1,357 | 7,126 |
| 7 | Ruin & recreate (annealing) | 1,466 | 1,557 | 1,280 | 1,430 | 1,320 | 7,053 |

## What each step does

| Step | Starts from | What it does |
|---:|---|---|
| 1 | scratch | start each route at the closest open order, then add the closest order that still fits |
| 2 | scratch | start each route at the farthest open order, then add the closest order that still fits |
| 3 | scratch | one round trip per order, then join routes in order of miles saved |
| 4 | step 3 | move all stops of a route into other routes if that costs at most 50 extra miles |
| 5 | step 4 | move single stops between routes, fix each route's order (2-opt), empty routes again, repeat |
| 6 | step 5 | 3-opt inside routes; move 1-3 stops, swap stops and swap route endings between routes (move 1-3 stops -0 mi, swap stops -5 mi, swap endings -0 mi) |
| 7 | step 6 | tear out nearby stops and put them back, 1000 rounds x 5 seeds per day, polish, keep the best |

## Iteration logs (`iterations/`)

**Steps 4–6: every accepted move** (`moves_steps4to6.csv`). A negative miles change saves miles. An "empty route" move can add a few miles, because it removes a whole route.

| Step | Move type | Moves accepted | Miles change |
|---:|---|---:|---:|
| 4 | empty route | 1 | +0 |
| 5 | 2-opt | 13 | -28 |
| 6 | 3-opt | 1 | -1 |
| 6 | swap stops | 2 | -5 |

The moves add up to each step's change in miles: step 4: +0 mi (plan went from 7,160 to 7,160), step 5: -28 mi (plan went from 7,160 to 7,132), step 6: -6 mi (plan went from 7,132 to 7,126).

**Step 7: every annealing round** (`step7_convergence.csv`). Cost = miles + 50 × routes, so removing one route is worth 50 miles. `current_cost` is the plan the search is on after the round; `best_cost` is the best seen so far with that seed. `step7_seeds.csv` has one row per seed; after polishing with step 6's moves, the cheapest seed is kept.

| Day | Start cost (step 6 plan) | Best cost after annealing | Rounds accepted | Seed kept | Miles (kept) | Routes (kept) | Cost (kept) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mon | 1,731 | 1,716 | 2,266 of 5,000 | 1 | 1,466 | 5 | 1,716 |
| Tue | 1,860 | 1,857 | 2,414 of 5,000 | 1000 | 1,557 | 6 | 1,857 |
| Wed | 1,640 | 1,580 | 2,182 of 5,000 | 2000 | 1,280 | 6 | 1,580 |
| Thu | 1,788 | 1,730 | 2,055 of 5,000 | 3002 | 1,430 | 6 | 1,730 |
| Fri | 1,657 | 1,620 | 2,467 of 5,000 | 4000 | 1,320 | 6 | 1,620 |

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
