# NHG routing engine v0.3: code reference (IE 7200, Team 4)

This is the detailed reference for the code. The short front page is [`../README.md`](../README.md). M1 and M2 are below; M3 (the lower bound) is in [`m3/README.md`](m3/README.md). Run every command from this `Code/` folder, with the two data files in `../Data/`.

## M2 in one minute

```
pip install -r requirements.txt
python run_m2.py                      # all 37 runs + the report (about 45 min on one core)
python run_m2.py --only A_band10      # one run; --list shows them all (about 3 min for B_band10_seed2)
python run_m2.py --report             # rebuild results/m2/ from the saved runs (about 10 s)
python run_m2.py --group band --missing      # Method B band sweep (6 bands x 3 seeds), only unsaved runs
python run_m2.py --group penalty --missing   # disruption trade-off at +/-10% (penalty 5/10/20/50 x 3 seeds)
python tests/test_m2.py               # unit tests for fleet + flex days
python tests/independent_check_m2.py  # replay the recommended plan with no shared code
python tests/independent_check_m2.py results/m2/plans/A_band05_check_input.txt --band 0.05
```

**What M2 adds**
- `nhg/fleet.py`: mixed fleet. An order flagged `ST required?` = Yes must ride a straight truck (1,400 ft³, 0.043 min/ft³). A route with any such order is a straight-truck route; every other route is a van. Unflagged orders may ride a straight truck, so the search assigns truck types to orders. `--rule store` (sensitivity) puts every order of a flagged store on a straight truck; orders 11 and 23 are too big for one, so that reading cannot hold for them.
- `nhg/days.py`: flex days. A *block* is one store's orders on one data day; blocks move whole. A store never gets two blocks on one day, so every store keeps its visits per week. Balance: each day's cube within ±band of the week's average (band is a setting; the brief gives no dock limit). Includes the day-assignment MIP (SciPy `milp`, HiGHS).
- `nhg/flex.py`: Method A (two-stage: MIP picks ≤4 block moves per round from an estimate, a real re-route keeps or rejects them, full ladder at the end) and Method B (one simulated annealing over days and routes: block moves/swaps plus M1 ruin-and-recreate, then the same ladder polish).
- `solve.ladder(..., evaluator=...)`: the M1 ladder runs unchanged on the mixed fleet.

**Outputs (`results/m2/`)**: `band_sweep.csv` and `disruption_tradeoff.csv` (best seed per setting, all seeds listed), `benchmark_m2.csv` and `RESULTS_M2.md` (one row per run: routes, miles, vans and straight trucks at once, sleepers, fill, stores moved, day cube vs average, run time), `fleet_options.csv` (same routes, straight trucks only where needed vs wherever they fit), `best_plan.csv` (columns route R01.., day, vehicle van/straight_truck, order_ids, ...), `best_driver_schedules.csv`, `best_delivery_days.csv` (old and new days per store), `best_check_input.txt`, `plans/` (every run), `logs/` (Method A rounds, Method B every 250 rounds), `runs/` (saved runs, JSON).

**Note.** `run_m2.py` always writes to `results/m2/`; re-running one run overwrites its saved JSON in `results/m2/runs/` (fixed seeds, so the content is the same).

**Checking.** `Solution_Check.xlsm` knows only vans and the data's days, so it cannot judge M2 plans. Every M2 plan is checked by `fleet.check_plan_mixed` before it is reported and again by `tests/independent_check_m2.py`.

**Assumptions** (asked of the instructor): straight truck at 40 mph, 30-min minimum unload, same driver rules. The recommended plan has no overnight straight-truck route, so it does not depend on straight trucks having sleeper cabs.

---

# M1 reference (v0.1)

Builds NHG's weekly delivery plan from the Wilmington DC with as few road miles as possible. Every route passes `Solution_Check.xlsm`. M1 uses vans only.

## How to reproduce everything

From this `Code/` folder:

```
pip install -r requirements.txt
python run.py                       # every step of the method ladder, whole week (about 1.5 min)
python tests/test_rules.py          # our rule check vs the case's worked example and the checker's example
python tests/independent_check.py   # a second checker with no shared code; replays the best plan minute by minute
python check_excel.py --save results/Solution_Check_filled_best_plan.xlsm   # optional, Windows + Excel + the checker file (see below)
python check_excel.py --all        # every step's plan through the real checker -> results/checker_all_steps.csv

# the stricter rule readings (each about 80 s)
python run.py --unload plus --out results/sensitivity/unload_plus
python run.py --no-rest-home --out results/sensitivity/no_rest_home
python run.py --no-rest-home --unload plus --out results/sensitivity/both_strict
```

Every run gives the same plans and miles (fixed seeds); only the run times change. Numbers in our slides and reports come from these files, never typed in by hand.

## Outputs (`results/`)

| File | What's in it |
|---|---|
| `RESULTS.md` | The benchmark table, miles per day for every step, a summary of the iteration logs and a legend |
| `benchmark.csv` | One row per step of the ladder (same numbers as `RESULTS.md`) |
| `best_plan.csv` | The best plan: one row per route |
| `plans/<step>_plan.csv` | Every route of every step (`1_plan.csv` … `7_plan.csv`), same columns as `best_plan.csv` |
| `plans/<step>_driver_schedules.csv` | Stop-by-stop driver schedules for every step, same columns as `best_driver_schedules.csv` |
| `plans/<step>_checker_paste.txt` | Every step's plan in the checker's format |
| `checker_all_steps.csv` | Every step's plan as checked by `Solution_Check.xlsm` (made by `check_excel.py --all`) |
| `best_driver_schedules.csv` | Stop-by-stop times for every driver of the best plan |
| `best_checker_paste.txt` | Order ids to paste into column B of the checker's SolutionCheck sheet |
| `Solution_Check_filled_best_plan.xlsm` | A copy of the checker with our best plan pasted in and checked (made by `check_excel.py --save`). Not in the public repo: the checker is course material |
| `iterations/moves_steps4to6.csv` | Every move steps 4–6 accepted, with its miles change |
| `iterations/step7_convergence.csv` | Every round of step 7's annealing: current and best cost |
| `iterations/step7_seeds.csv` | Step 7: one row per seed and which seed was kept |
| `sensitivity/<reading>/` | The same files for the stricter rule readings |

## Column guide

Clock times are `HH:MM` on a 24-hour clock. A time after midnight is marked by a separate column or note (`back_day`, "next day"), never by a suffix. Hours (`_h`) are decimal hours: 7.5 = 7 h 30 min.

### `best_plan.csv` and `plans/<step>_plan.csv` (one row per route)

| Column | Meaning | Unit | Limit |
|---|---|---|---|
| `route` | Route label, numbered in plan order (Mon first) | R01, R02 … | – |
| `day` | Delivery day of every order on the route | Mon–Fri | one day per route |
| `stops` | Orders delivered on the route | count | – |
| `miles` | Road miles DC → stores → DC, from `distances.xlsx` | miles | – |
| `load_ft3` | Total cube of the orders on the truck | ft³ | ≤ 3,200 |
| `fill_pct` | `load_ft3` ÷ 3,200 | % | ≤ 100 |
| `leave_dc` | The truck leaves the DC (08:00 minus the drive to the first store) | HH:MM | – |
| `first_store_arrival` | Arrival at the first store | HH:MM | always 08:00 |
| `last_store_done` | Unloading at the last store is finished | HH:MM | ≤ 18:00 |
| `back_at_dc` | The truck is back at the DC (day in `back_day`) | HH:MM | no limit |
| `back_day` | `same day` or `next day` (next day = the driver rested on the way home) | – | – |
| `store_hours_used` | 08:00 → `last_store_done`: driving between stores + unloading | h | ≤ 10 |
| `duty_at_last_store_h` | On duty when the last store is done: drive out + `store_hours_used` | h | ≤ 14 |
| `driving_at_last_store_h` | Driving when the last store is done: drive out + driving between stores | h | ≤ 11 |
| `rest_on_way_home` | `yes` if driving straight home would pass 11 h driving or 14 h duty, so the driver rests 10 h on the way (sleeper cab) | yes/no | allowed |
| `duty_incl_drive_home_h` | **Information only.** Duty if the driver drove straight home with no rest. Over 14 only means `rest_on_way_home` = yes; it is not a broken rule | h | none |
| `tightest_rule` | The limit with the least room left, as a share of that limit: `18:00 close` (store hours vs 10 h), `van space` (load vs 3,200 ft³), `truck space` (M2 straight truck: load vs 1,400 ft³), `duty 14 h`, `driving 11 h` | – | – |
| `order_ids` | Order ids in visiting order (the DC is implied at both ends) | – | – |
| `stops_in_order` | Store cities in visiting order | – | – |

### `best_driver_schedules.csv` (one row per stop)

Each route starts with a "leave DC" row and ends with a "back at DC" row. A route that rests on the way home has an extra row in between.

| Column | Meaning | Unit | Limit |
|---|---|---|---|
| `route`, `day` | As in `best_plan.csv` | – | – |
| `stop_no` | 0 = leave the DC; 1, 2 … = stores in order; last number = back at the DC; blank on the rest row | – | – |
| `order_id` | Order delivered (0 = the DC; blank on the rest row) | – | – |
| `city` | Store city (`on the road home` on the rest row) | – | – |
| `arrive` | Arrival time (rest row: the rest starts) | HH:MM | stores ≥ 08:00 |
| `unload_min` | Unloading time: max(30, 0.03 × cube) | min | – |
| `depart` | Departure time (rest row: the rest ends) | HH:MM | stores ≤ 18:00 |
| `leg_miles` | Road miles from the row above to this row | miles | – |
| `driving_so_far_h` | Driving since leaving the DC. Starts again from 0 after a 10 h rest | h | ≤ 11 up to the last store |
| `duty_so_far_h` | On duty (driving + unloading) since leaving the DC. Starts again from 0 after a 10 h rest | h | ≤ 14 up to the last store |
| `note` | `leave DC`; `last store: …`; `10 h rest on the drive home (sleeper cab); ends next day`; `back at DC, same day` or `back at DC, next day` | – | – |

On a route that rests, the schedule shows the driver driving home until reaching 11 h driving or 14 h duty, resting 10 h, then driving the rest of the way. The checker's macro handles a limit reached before a store the same way. On the drive home it simply adds 10 h to the arrival time, so the arrival time is the same either way.

### `benchmark.csv` (one row per step; `RESULTS.md` shows the same)

| Column | Meaning | Unit |
|---|---|---|
| `step` | Step of the method ladder, 1–7 | – |
| `method` | Short name of the method | – |
| `starts_from` | `scratch` (steps 1–3) or the step whose plan it improves | – |
| `routes` | Routes in the week (one truck, one driver, one day each) | count |
| `routes_mon` … `routes_fri` | Routes on each day | count |
| `miles` | Road miles for the week | miles |
| `miles_change_vs_previous_step` | This step's miles minus the row above (negative = fewer miles; blank for step 1) | miles |
| `vans_at_once` | Most routes out at the same moment in the week = vans needed. A van that comes back can leave again right away | vans |
| `sleeper_cabs_at_once` | The same count, for routes that rest on the way home only | vans |
| `overnight_routes` | Routes that rest 10 h on the drive home and are back the next day | count |
| `avg_fill_pct` | Total load ÷ (3,200 ft³ × routes) | % |
| `runtime_s` | Seconds the step took (changes a little from run to run) | s |
| `what_it_does` | One plain sentence; step 6 also lists the miles each kind of move saved | – |

### `iterations/` (the journey inside steps 4–7)

The logs are only written while the methods run, never read by them, so they cannot change a result.

| File | Column | Meaning |
|---|---|---|
| `moves_steps4to6.csv` | `step`, `day` | Which step and day the move belongs to |
| | `move_type` | `empty route`, `relocate`, `2-opt`, `3-opt`, `move 1-3 stops`, `swap stops`, `swap endings` (see the method ladder below) |
| | `miles_change` | Miles after the move minus miles before (negative = saved). `empty route` can be positive: it accepts up to 50 extra miles to remove a whole route. Per step, the moves add up to that step's change in miles |
| `step7_convergence.csv` | `day`, `seed` | Day and random seed (seed = 1000 × day number + 0…4; Mon = 0) |
| | `round` | Annealing round, 1–1,000 per seed |
| | `temperature_miles` | How much worse (in miles) a plan may be and still be kept fairly often; falls from 10 to 0.5 |
| | `current_cost` | Cost of the plan the search is on after this round. **Cost = miles + 50 × routes** |
| | `best_cost` | Lowest cost seen so far with this seed |
| | `accepted` | `yes` if this round's new plan was kept |
| `step7_seeds.csv` | `cost_after_annealing` | Best cost the seed's annealing found |
| | `miles_after_polish`, `routes_after_polish`, `cost_after_polish` | The same plan after step 6's moves are run on it again |
| | `kept` | `yes` for the seed with the lowest cost after polishing (that day's step 7 plan) |

### Other files

- `best_checker_paste.txt`: 0, the order ids of route 1, 0, route 2, … 0. Paste into column B of the SolutionCheck sheet.
- `Solution_Check_filled_best_plan.xlsm` (not in the public repo): the checker with that list pasted in and its button pressed. Total miles in Z13, routes in Z14, the six checks in Y18:Z23.

## The rules (as the checker's macro applies them)

- **Depot:** Wilmington, zip 01887. The brief says "Ayer", but the data and the checker use Wilmington.
- **Van space:** 3,200 ft³.
- **Unloading:** whichever is bigger, 30 min or 0.03 min/ft³. Almost every order is small, so almost every stop takes exactly 30 min.
- **Timing:** 40 mph, and the truck leaves the DC so it reaches its first store at 8:00.
- **Store hours:** every store is finished by 18:00 on its own day.
- **Driver limits:** at most 11 h driving and 14 h on duty up to the last store, with no rest before any store. (A rest before a store would push that delivery to the next day, and the checker marks it wrong.)
- **Rest:** if the drive home would break 11 h or 14 h, the driver rests 10 h on the way home. Such a route needs a sleeper cab.
- **Days:** orders from different days never share a route.

## The method ladder

| Step | What it does | Code |
|---|---|---|
| 1 | Greedy, nearest first: start each route at the closest open order, add the closest order that still fits | `build.greedy` |
| 2 | Greedy, farthest first: same, but start at the farthest open order | `build.greedy` |
| 3 | Savings (Clarke-Wright): one round trip per order, then join routes in order of the miles the join saves | `build.savings` |
| 4 | From 3: empty out a whole route if its stops fit elsewhere for ≤ 50 extra miles | `improve.drop_routes` |
| 5 | From 4: move single stops between routes (relocate), fix each route's order (2-opt), empty routes again, repeat | `solve.polish` |
| 6 | From 5: 3-opt inside each route, then move 1–3 stops / swap stops / swap route endings between routes | `solve.deep` |
| 7 | From 6: ruin and recreate with simulated annealing. Tear out a group of nearby stops (sometimes a whole short route), put them back at their cheapest legal spots, and sometimes keep a slightly worse plan to escape dead ends. 5 fixed seeds per day, each polished with step 6's moves; keep each day's best. | `search.ruin_recreate`, `solve.escape` |

`exact.best_order` finds the best possible stop order for any route (the brief's ground-truth exercise). `run.py` uses it to report how many miles a perfect order could still save.

## Settings (no hand edits)

```
python run.py --days Mon Tue --route-worth 0 --speed 40 --truck van
python run.py --no-rest-home      # stricter: every driver home within 11 h / 14 h
python run.py --unload plus       # stricter: 30 min + 0.03 min/ft3 at every stop
python run.py --rounds 0          # skip step 7
```

```python
from nhg import load, VAN, RULES
from nhg.solve import ladder
steps = ladder(load(), days=("Wed",), vehicle=VAN, rules=RULES, route_worth_miles=50)
```

## Folder map

```
nhg/                the routing engine (a package that other code imports)
  config.py         trucks, rules, days, depot: every setting lives here
  data.py           reads ../Data (never edits it)
  rules.py          route check (same logic as the checker's macro), plan check, driver schedule
  evaluator.py      remembers route checks so the search runs fast
  build.py          steps 1-3: greedy, savings
  improve.py        steps 4-6: empty routes, relocate, 2-opt, 3-opt, cross-route moves
  search.py         step 7: ruin and recreate with simulated annealing
  solve.py          runs the 7 steps (the method ladder) and collects their logs
  exact.py          best possible stop order of one route (ground truth)
  report.py         writes every output file
run.py              one command: runs the ladder and writes results/
run_m2.py           M2: mixed fleet + flexible days (writes results/m2/)
check_excel.py      optional: runs a paste list through a copy of Solution_Check.xlsm (Windows + Excel;
                    the checker is not in the repo: set NHG_CHECKER or put it at ../Checker/Solution_Check.xlsm)
m3/                 M3: column-generation lower bound and the 6,548-mile plan (see m3/README.md)
tests/
  test_rules.py         our rule check vs the case article, the checker's example and the driver schedule
  independent_check.py  a second checker that shares no code with nhg/
  test_m2.py            unit tests for the M2 modules (fleet, days)
  independent_check_m2.py  a second M2 checker that shares no code with nhg/
results/            everything run.py and check_excel.py write (see Outputs)
explore/            the first column-generation code (colgen.py, pricing_alt.py,
                    explore_pricing.py). m3/ imports colgen.py from here, so keep it.
```

## Checker quirks we found (in the macro code)

- Its duty-hours and store-hours checks in the summary table never fire: one reads the dispatch-time column, the other reads header text. Late stops are still caught by the day-of-delivery check.
- It adds up totals from whichever sheet is active. Press its button on the SolutionCheck sheet (`check_excel.py` does this).
- Its own example solution skips order 7 (the Wilmington store), so it fails the 261-stop check.

AI use is logged in [`../docs/AI_USAGE.md`](../docs/AI_USAGE.md).
