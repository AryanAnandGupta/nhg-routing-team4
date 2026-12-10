> The design spec written before building M1 and M2 (it was `Code/_SPEC.md`). Kept as a record of what we set out to build.

# NHG routing engine: spec (M1)

**Goal.** Build the weekly van plan for NHG with as few road miles as possible. Every route must pass `Solution_Check.xlsm`. One command must reproduce every number we report.

**Inputs.** `../Data/deliveries.xlsx` and `../Data/distances.xlsx`. They are read only, never edited.

**Rules** (copied from the checker's macro, `Module1`)
- Depot: Wilmington, zip 01887.
- Van: 3,200 ft³. Unloading takes max(30 min, 0.03 min/ft³ × cube).
- Speed: 40 mph. The truck leaves so it reaches its first store at 8:00.
- Every store is finished by 18:00 on its own day, with no rest before any store. A rest before a store pushes that delivery to the next day, and the checker marks it wrong.
- Driving at most 11 h and duty at most 14 h, counted up to the last store. If the drive home would break either limit, the driver takes a 10 h rest on the way home.
- One day per route.

**Settings, not edits.** Vehicle (capacity, unloading rate), rules (speed, hours), days, and how many miles one route is worth when we try to drop it. Everything is passed in, so M2 can reuse the same code.

**Method ladder** (each step is logged with routes, miles, vans needed at once, run time and what it does)
1. Greedy, nearest first
2. Greedy, farthest first
3. Savings (Clarke-Wright)
4. Savings + empty out small routes
5. + move single stops between routes + 2-opt (repeat until nothing improves)
6. + 3-opt + moves between routes (move 1–3 stops, swap stops, swap route endings)
7. + ruin and recreate with simulated annealing (fixed seeds, so it reproduces)

Separately: the exact best stop order for each route (ground truth, brief A.2).

**Outputs** (in `results/`): the benchmark table (CSV + Markdown, with miles per day), every step's plan, driver schedules for the best plan, the list to paste into the checker, and iteration logs (`iterations/`: every accepted move of steps 4–6, every annealing round and seed of step 7). Every column says what it measures and its limit; `README.md` has the column guide. Logging never changes a result.

**Code layout.** The package `nhg/` holds only the M1 method. Exploration code (the column-generation lower bound) lives in `explore/` and is not part of the submission.

**Done when**
- `python run.py` prints the table and writes `results/`
- `python tests/test_rules.py` passes: our rule check agrees with the checker's own 51-route example, route by route
- `python check_excel.py` runs the best plan through the real checker and every check reads "Feasible"
- `python tests/independent_check.py` (no shared code with `nhg/`) agrees on miles and finds no broken rule

# M2 spec (v0.2)

**Goal.** Mixed fleet (vans + straight trucks) and flexible delivery days, with as few miles and trucks as possible. One command (`python run_m2.py`) reproduces every number.
**Rules added.** Flagged orders ride a straight truck (1,400 ft³, max(30 min, 0.043 min/ft³ × cube)). A store keeps its number of delivery days per week; a store's orders on one data day move together. Each day's cube within ±band of the week's average (default 10%).
**Methods compared.** Fixed days + mixed fleet (M1 ladder); A: two-stage (MIP day moves + real re-route feedback); B: integrated annealing over days and routes; B with a move penalty. Balance sweep for A (5%, 10%, 15%, none); B with 3 fixed seeds.
**Done when.** `run_m2.py` writes `results/m2/`; `tests/test_m2.py` passes; `tests/independent_check_m2.py` passes on every M2 plan; `run.py` still reproduces M1.

