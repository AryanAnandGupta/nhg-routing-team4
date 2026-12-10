# Results

Written by `python run.py`. Do not edit by hand: re-run the command instead.

**Settings:** van, 3,200 ft³ · 40 mph · unloading = 30 min + 0.03 min/ft³ × load · no rest allowed: every route home within 11 h driving / 14 h duty · one route is worth 50 miles (steps 4–7) · days Mon Tue Wed Thu Fri

**Best plan:** step 7, Ruin & recreate (annealing): **8,298 miles, 33 routes**. At most 7 vans are out at the same time (0 of them with a sleeper cab). 0 routes rest 10 h on the drive home. Tightest rule: 18:00 close on 22 routes, van space on 6 routes, duty 14 h on 5 routes. Files: `best_plan.csv`, `best_driver_schedules.csv`, `best_checker_paste.txt`.

## Method ladder

| Step | Method | Starts from | Routes | Mon | Tue | Wed | Thu | Fri | Miles | Change vs previous step | Vans at once | Sleeper cabs at once | Overnight routes | Avg fill | Run time (s) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | scratch | 37 | 6 | 8 | 7 | 9 | 7 | 10,281 |  | 9 | 0 | 0 | 55.3% | 0.01 |
| 2 | Greedy, farthest first | scratch | 35 | 6 | 7 | 7 | 8 | 7 | 9,221 | -1,060 | 8 | 0 | 0 | 58.4% | 0.01 |
| 3 | Savings (Clarke-Wright) | scratch | 35 | 6 | 8 | 7 | 7 | 7 | 8,504 | -717 | 8 | 0 | 0 | 58.4% | 0.03 |
| 4 | Empty small routes | step 3 | 34 | 6 | 7 | 7 | 7 | 7 | 8,504 | 0 | 7 | 0 | 0 | 60.1% | 0.05 |
| 5 | Move stops + 2-opt | step 4 | 34 | 6 | 7 | 7 | 7 | 7 | 8,398 | -106 | 7 | 0 | 0 | 60.1% | 0.13 |
| 6 | 3-opt + cross-route moves | step 5 | 34 | 6 | 7 | 7 | 7 | 7 | 8,364 | -34 | 7 | 0 | 0 | 60.1% | 1.17 |
| 7 | Ruin & recreate (annealing) | step 6 | 33 | 5 | 7 | 7 | 7 | 7 | 8,298 | -66 | 7 | 0 | 0 | 62.0% | 19.89 |

## Miles per day

| Step | Method | Mon | Tue | Wed | Thu | Fri | Week |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Greedy, nearest first | 1,825 | 2,225 | 1,872 | 2,430 | 1,929 | 10,281 |
| 2 | Greedy, farthest first | 1,833 | 2,054 | 1,604 | 1,889 | 1,841 | 9,221 |
| 3 | Savings (Clarke-Wright) | 1,602 | 2,009 | 1,463 | 1,776 | 1,654 | 8,504 |
| 4 | Empty small routes | 1,602 | 2,009 | 1,463 | 1,776 | 1,654 | 8,504 |
| 5 | Move stops + 2-opt | 1,598 | 1,996 | 1,453 | 1,713 | 1,638 | 8,398 |
| 6 | 3-opt + cross-route moves | 1,590 | 1,985 | 1,452 | 1,705 | 1,632 | 8,364 |
| 7 | Ruin & recreate (annealing) | 1,575 | 1,969 | 1,427 | 1,702 | 1,625 | 8,298 |

## What each step does

| Step | Starts from | What it does |
|---:|---|---|
| 1 | scratch | start each route at the closest open order, then add the closest order that still fits |
| 2 | scratch | start each route at the farthest open order, then add the closest order that still fits |
| 3 | scratch | one round trip per order, then join routes in order of miles saved |
| 4 | step 3 | move all stops of a route into other routes if that costs at most 50 extra miles |
| 5 | step 4 | move single stops between routes, fix each route's order (2-opt), empty routes again, repeat |
| 6 | step 5 | 3-opt inside routes; move 1-3 stops, swap stops and swap route endings between routes (move 1-3 stops -11 mi, swap stops -13 mi, swap endings -6 mi) |
| 7 | step 6 | tear out nearby stops and put them back, 1000 rounds x 5 seeds per day, polish, keep the best |

## Iteration logs (`iterations/`)

**Steps 4–6: every accepted move** (`moves_steps4to6.csv`). A negative miles change saves miles. An "empty route" move can add a few miles, because it removes a whole route.

| Step | Move type | Moves accepted | Miles change |
|---:|---|---:|---:|
| 4 | empty route | 1 | +0 |
| 5 | 2-opt | 16 | -42 |
| 5 | relocate | 7 | -64 |
| 6 | swap stops | 3 | -13 |
| 6 | move 1-3 stops | 2 | -11 |
| 6 | swap endings | 3 | -6 |
| 6 | 3-opt | 3 | -4 |

The moves add up to each step's change in miles: step 4: +0 mi (plan went from 8,504 to 8,504), step 5: -106 mi (plan went from 8,504 to 8,398), step 6: -34 mi (plan went from 8,398 to 8,364).

**Step 7: every annealing round** (`step7_convergence.csv`). Cost = miles + 50 × routes, so removing one route is worth 50 miles. `current_cost` is the plan the search is on after the round; `best_cost` is the best seen so far with that seed. `step7_seeds.csv` has one row per seed; after polishing with step 6's moves, the cheapest seed is kept.

| Day | Start cost (step 6 plan) | Best cost after annealing | Rounds accepted | Seed kept | Miles (kept) | Routes (kept) | Cost (kept) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mon | 1,890 | 1,825 | 2,133 of 5,000 | 0 | 1,575 | 5 | 1,825 |
| Tue | 2,335 | 2,321 | 2,142 of 5,000 | 1001 | 1,969 | 7 | 2,319 |
| Wed | 1,802 | 1,777 | 1,926 of 5,000 | 2000 | 1,427 | 7 | 1,777 |
| Thu | 2,055 | 2,052 | 2,590 of 5,000 | 3000 | 1,702 | 7 | 2,052 |
| Fri | 1,982 | 1,975 | 1,795 of 5,000 | 4000 | 1,625 | 7 | 1,975 |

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
