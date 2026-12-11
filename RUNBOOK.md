# Runbook: running the NHG routing tool each week

For an NHG dispatcher or analyst. It covers setup, the weekly run, what to do when something goes wrong, and what the tool cannot do. Setup (section 1) runs from the repo root; every command after that runs from the `Code/` folder.

## 1. Set up once

| Step | What to do | Check |
|---|---|---|
| 1 | Install Python 3.11 or newer (tested on 3.12) | `python --version` |
| 2 | Get this repo (download the zip or `git clone`) | You see `Code/`, `Data/`, `README.md` |
| 3 | `pip install -r Code/requirements.txt` (openpyxl, numpy, scipy; pywin32 on Windows only) | No errors |
| 4 | Put `deliveries.xlsx` and `distances.xlsx` in `Data/` | See `Data/README.md` |
| 5 | From the repo root: `python reproduce.py --quick` | Last line says every checked number matches |
| 6 | Optional, Windows + Excel: put the professor's `Solution_Check.xlsm` at `Checker/Solution_Check.xlsm`, or set `NHG_CHECKER` to its path | `python check_excel.py` prints six "Feasible" |

## 2. Standard weekly workflow

Store delivery days are a one-time decision. Choose them once (step A), then route every week on those days (step B).

**A. Once (or when the store list changes): choose delivery days**

| Step | Command | Time | Output |
|---|---|---|---|
| A1 | `python run_m2.py --only B_band10_seed2` | about 3 min | `results/m2/best_delivery_days.csv`: old and new days per store |
| A2 | Tell stores their new days. Update the `DayOfWeek` column of the orders file to match | – | – |

**B. Every week: route the week's orders**

| Step | What to do | Time | Output |
|---|---|---|---|
| B1 | Save last week's `Code/results/m2/` somewhere else, then empty `Code/results/m2/runs/` (see "Software limitations", item 3) | – | – |
| B2 | Put the week's `deliveries.xlsx` in `Data/`. Same sheets (`OrderTable`, `LocationTable`) and same columns as the course file | – | – |
| B3 | `python run_m2.py --only M2_0_fixed_days` (mixed fleet, days as in the file) | about 20 s | `results/m2/plans/M2_0_fixed_days_plan.csv`: one row per route, with truck type, stops in order, miles, leave and return times |
| B4 | `python tests/independent_check_m2.py results/m2/plans/M2_0_fixed_days_check_input.txt --band -1` (`-1` = days are fixed, so no day-balance check) | 2 s | Must print `ALL RULES PASS` |
| B5 | Hand each driver their route row: day, truck type, order of stops, leave time | – | – |

The plan file gives each route's leave time, last-store time, return time and the tightest rule. A stop-by-stop driver schedule is written only for the recommended M2 run (`results/m2/best_driver_schedules.csv`) and for `run.py` plans.

## 3. When something goes wrong

| What you see | Why | What to do |
|---|---|---|
| `Missing Data/deliveries.xlsx` or `FileNotFoundError` | Data files not in `Data/` | Copy both files into `Data/`, or pass `--data FOLDER` |
| `order N: unknown day '...'` | A day in the orders file is not Mon–Fri | Fix the `DayOfWeek` cell (use Mon, Tue, Wed, Thu, Fri) |
| `KeyError` with a zip code | A store's zip is missing from `distances.xlsx` or `LocationTable` | Add the new store's row and column of road miles, and its location row |
| `invalid plan` or `produced an invalid plan` | A plan broke a rule; the tool stops before writing it | Do not dispatch. Check the order named in the message (too big? store too far to reach by 18:00?) |
| An order flagged "ST required" is bigger than a straight truck (1,400 ft³) | The flag cannot be met. It does not happen in the course data, where the flag is read order by order | Split the order in the orders file, then re-run |
| `independent_check_m2.py` prints problems | The two checkers disagree | Do not dispatch. Re-run step B3; if it repeats, report it to the analyst |
| A truck breaks down or a driver is missing on the day | The plan assumes the whole fleet is there; the tool has no "fewer trucks" setting | Give the route to a truck that is already back at the DC (the plan file shows return times). Write the changed plan in the same format as the `_check_input.txt` file and run step B4 on it |
| `PermissionError` on an `.xlsx` or `.xlsm` | The file is open in Excel | Close Excel and re-run |
| `check_excel.py` says `SKIPPED` | The professor's checker file is not present | Optional; see setup step 6 |
| `run.py` is too slow | Step 7 (annealing) is the slow part | `python run.py --rounds 0` skips it. On the course week that costs about 100 miles (6,811 instead of 6,711) |

## 4. Software limitations

| # | Limitation | Effect |
|---|---|---|
| 1 | Built and tested on one week of course data (261 orders, 123 stores) | A very different week (many more orders, new region) has not been tested |
| 2 | Cost = road miles only. No lease, fuel or labor prices were given | The fleet choice (5 vans + 3 straight trucks) is about miles and trucks at once, not dollars |
| 3 | `run_m2.py` always writes to `Code/results/m2/` and rebuilds its report from every saved run in `results/m2/runs/` | Runs from an older week sit next to the new one. Use a fresh copy of the repo each week, or empty `results/m2/runs/` first |
| 4 | Driving times come from road miles at a flat 40 mph | No traffic, weather or time-of-day effects |
| 5 | Every driver rule is read as the professor's checker reads it (11 h driving / 14 h duty up to the last store, a 10 h rest on the way home if needed) | A route that rests on the way home needs a sleeper cab |
| 6 | The M3 lower bound covers the fixed-day, vans-only week | There is no proven bound for the M2 plan |
| 7 | `check_excel.py` needs Windows, Excel and the checker file | On Mac or Linux, use the two Python checkers |
| 8 | The M3 scripts take plain arguments with no `--help` | Copy the commands from `Code/m3/README.md` |
