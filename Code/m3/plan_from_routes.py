"""Best real plan from the routes the scout found (one day at a time, M1: vans, data days).

For every route the scout saved: drop repeat visits (keep the first), try both directions, keep it
only if it passes the full rules (space, 18:00, 11 h driving, 14 h duty), then shorten it with 2-opt.
Our own plan's routes and single-order routes are always in the pool, so the answer is never worse.
Then pick routes so every order is covered exactly once, with the fewest miles (integer program).

Usage: python plan_from_routes.py <Code dir> <folder with routes_<Day>.json> <out plan csv> [seconds per day]
"""
import csv, json, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

code, folder, out_csv = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
limit = float(sys.argv[4]) if len(sys.argv) > 4 else 300
sys.path.insert(0, str(code))
from nhg import load
from nhg.evaluator import Evaluator
from nhg.improve import two_opt

inst = load(); ev = Evaluator(inst)
rows_out, tot_new, tot_old = [], 0, 0
for day in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
    d = json.load(open(folder / f"routes_{day}.json", encoding="utf-8"))
    ids = sorted(inst.orders_on(day)); index = {o: k for k, o in enumerate(ids)}
    pool = {}
    def add(r):
        r = list(dict.fromkeys(r))                       # drop repeat visits
        for cand in (r, r[::-1]):
            if ev.is_legal(cand):
                cand = two_opt(ev, cand)
                key = tuple(cand)
                pool[key] = ev.miles(cand)
                return True
        return False
    t0 = time.perf_counter()
    legal = sum(add(r) for r, _ in d["routes"])
    for r in d["plan"]: add(r)
    for o in ids: add([o])
    keys = list(pool)
    rr, cc = [], []
    for j, k in enumerate(keys):
        for o in k: rr.append(index[o]); cc.append(j)
    A = csc_matrix((np.ones(len(rr)), (rr, cc)), shape=(len(ids), len(keys)))
    res = milp(np.array([pool[k] for k in keys]), constraints=LinearConstraint(A, 1, 1),
               integrality=np.ones(len(keys)), bounds=Bounds(0, 1), options={"time_limit": limit})
    pick = [list(keys[j]) for j in range(len(keys)) if res.x[j] > 0.5]
    miles = sum(pool[tuple(r)] for r in pick)
    old = d["plan_miles"]; tot_new += miles; tot_old += old
    gap_proven = res.status == 0
    print(f"{day}: scout routes {len(d['routes'])}, legal after repair {legal}, pool {len(keys)} | "
          f"best plan {miles:.0f} in {len(pick)} routes (ours {old:.0f} in {len(d['plan'])}) | floor {d['floor']:.1f} | "
          f"solved to the end: {gap_proven} | {time.perf_counter()-t0:.0f}s", flush=True)
    for n, r in enumerate(pick, 1):
        rows_out.append({"route": f"{day[:2]}{n:02d}", "day": day, "vehicle": "van", "order_ids": " ".join(map(str, r))})
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["route", "day", "vehicle", "order_ids"]); w.writeheader(); w.writerows(rows_out)
print(f"WEEK: best plan from scout routes {tot_new:.0f} miles (ours {tot_old:.0f}); written to {out_csv}", flush=True)
