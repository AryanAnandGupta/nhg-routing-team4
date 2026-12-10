> Archived: the front page of the M2 submission (Dec 9). Paths are relative to that package. In this repo the code is in `../../Code/`. The data files it mentions are not in this repo (see `Data/README.md`).

# NHG Team 4 — Milestone 2 (code base v0.2 + Decision Memo)

- `NHG_Team4_M2_Decision_Memo.pdf` — the 2-page Decision Memo.
- `Code/` — code base v0.2. `Code/README.md` explains every module and output.
- `Code/results/m2/` — every M2 number (`RESULTS_M2.md`, `benchmark_m2.csv`, `band_sweep.csv`,
  `disruption_tradeoff.csv`, `fleet_options.csv`, `best_plan.csv`, `best_driver_schedules.csv`,
  `best_delivery_days.csv`, `plans/`, `logs/`, `runs/`).
- `Data/` — case data, read only. `CHANGES_FOR_MERGE.md` — file list for the team merge.

    cd Code && pip install -r requirements.txt
    python run_m2.py --report              # rebuild results/m2/ from the saved runs
    python run_m2.py                       # re-solve all 37 runs (~45 min, one core)
    python tests/test_m2.py && python tests/independent_check_m2.py
    python run.py                          # M1 still reproduces (27 routes, 6,711 miles)
