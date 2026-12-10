> Archived: the front page of the M3 submission (Dec 9). Paths are relative to that package. In this repo the code is in `../../Code/`; `memo/build_log.txt` is here as `memo_build_log.txt`, `memo/source_logs/` as `source_logs/`, and the chart as `convergence_m3.png`. The memo build script is not included (it ran from the team folder).

# NHG Team 4: M3 submission (Aryan Gupta, Mehek Khan, Rigat Teka)

**Question:** how close is our plan to the best possible?

**Answer:** No plan for the M1 week can be shorter than **6,225.2 miles**. Our M1 plan is 6,711 miles, so it is at most **7.8%** above the best possible. Using the routes that column generation found, we built a **6,548-mile** plan. That plan passes the professor's checker and sits **5.2%** above the floor.

## What's in here

| Item | What it is |
|---|---|
| `NHG_Team4_M3_Insight_Memo.pdf` | The 2-page Insight Memo, with the convergence chart and benchmark table |
| `memo/` | The script that builds the memo (every number is read from the result files, with checks), the chart, `build_log.txt` (each value the memo uses) and `source_logs/` (the 15-order and M2 test runs). The script runs from the team folder layout, so `build_log.txt` is the record of the values. |
| `Code/` | Codebase v0.3: the same package as M1 and M2, plus `Code/m3/` |
| `Code/m3/README.md` | How to run each M3 script, and the results table |
| `Data/` | The case data, unchanged |

## Reproduce the main numbers

Run from `Code/`. Python 3.11+, with numpy and scipy (see `requirements.txt`).

```
python m3/ng_scout.py . Mon 3,4                                   # 15-order check: floor 907, about 40 s
python m3/plan_from_routes.py . m3/logs results/m3_plan.csv 120    # 6,548-mile plan from saved routes, about 40 s
python m3/ng_scout.py . Tue all 8 0.025 plan 40 results/routes_Tue.json   # one full day floor, 5-14 min
```

## Scope

- The floor is for the M1 week: vans, each order on its own data day. It isn't for M2, because in M2 orders can move between days. That makes the week one 261-order problem, too big to solve in our time. A floor that ignored days and truck types would be too loose to say anything.
- Our M2 plan (6,261 miles) is unchanged. It is 36 miles above the M1 floor. That is a comparison only, not an optimality gap for M2.
- Our submitted M1 plan is unchanged. The 6,548-mile plan is an M3 result.
