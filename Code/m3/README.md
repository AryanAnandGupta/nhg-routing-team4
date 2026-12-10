# M3: column-generation floor (codebase v0.3)

This folder adds M3 to the same codebase as M1 and M2. It reuses `nhg/` (data, rules, route checker) and `explore/colgen.py` (the route model; the M3 scripts import it, so keep `explore/`). Nothing from M1 or M2 is changed.

Run every command from the `Code/` folder. The first argument is always the Code folder (`.`).

| Script | What it does | Example | Time |
|---|---|---|---|
| `ng_scout.py` | Column generation for one day. The LP prices each order. The scout looks for a cheaper route, keeping a short memory of nearby stores it has visited. When the scout finds nothing, the LP value is a proven floor. | `python m3/ng_scout.py . Mon all 8 0.025 plan 40 results/routes_Mon.json` | 5–14 min per day |
| `ng_scout.py` (small piece) | Same scout on the 15 orders of Monday routes 3 and 4 | `python m3/ng_scout.py . Mon 3,4` | about 1 min, floor 907 |
| `perform_cg.py` | Exact column generation (full memory) on the same 15 orders, to check the scout | `python m3/perform_cg.py . Mon 3,4 m3/logs/cg_mon_34.json` | about 6 min, floor 907 |
| `fast_scout.py` | The no-memory scout. Fast, but it allows a store to be visited twice, so its floor is looser (848 on the 15 orders) | `python m3/fast_scout.py . Mon 3,4` | a few seconds |
| `probe_colgen.py` | The original exact search on a full day. It shows why the full search does not finish. | `python m3/probe_colgen.py . Mon` | stopped at its label limit |
| `plan_from_routes.py` | Takes every route the scout found, keeps the legal ones (checked by `nhg`), and picks the best set with an integer program | `python m3/plan_from_routes.py . m3/logs results/m3_plan.csv 120` | about 1 min, 6,548 miles |
| `ng_loop.py` | Extra, not used in the memo. Like `ng_scout.py`, but a store's memory grows wherever the LP's routes visit a store twice, so the floor can only rise. Its floors come out slightly higher (e.g. Monday 1,306.4 vs 1,303.8) but are not used in the memo or the headline numbers. Logs: `logs/loop_<Day>.log/.json` | `python m3/ng_loop.py . Mon all` | 5–16 min per day |

## Results (from `logs/`)

| Day | Floor | M1 plan | Gap points |
|---|---|---|---|
| Mon | 1,303.8 | 1,338 | 0.5 |
| Tue | 1,357.7 | 1,534 | 2.8 |
| Wed | 1,093.9 | 1,193 | 1.6 |
| Thu | 1,314.1 | 1,402 | 1.4 |
| Fri | 1,155.8 | 1,244 | 1.4 |
| Week | 6,225.2 | 6,711 | 7.8% (gap = (plan − floor) ÷ floor) |

- The floors are in `logs/routes_<Day>.json` (field `floor`). The run output is in `logs/ng2_<Day>.log` and `logs/ng_mon_full.log`.
- `results/cg_m1_plan.csv` is the 6,548-mile plan built from the scout's routes. It is 5.2% above the floor.
- The professor's checker (`Solution_Check.xlsm`), filled with that plan, gave all six checks "Feasible". The filled workbook is course material, so it is not in the public repo; `results/cg_m1_paste.txt` is the list we pasted into it.

The scripts take plain positional arguments (no `--help`). Running one with no arguments stops with an error; copy a line from the table above.
