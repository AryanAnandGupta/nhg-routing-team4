"""Perform real column generation (fully honest scout = exact elementary pricing) on a piece of Monday.

Usage: python perform_cg.py <Code dir> <day> <route numbers in the day's plan, e.g. 1,2> <out json>
"""
import csv, json, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

code = Path(sys.argv[1]); day = sys.argv[2]; pick = [int(x) for x in sys.argv[3].split(",")]; out = Path(sys.argv[4])
sys.path.insert(0, str(code)); sys.path.insert(0, str(code / "explore"))
from nhg import load
from colgen import DayModel

inst = load()
plan = [[int(x) for x in r["order_ids"].split()]
        for r in csv.DictReader(open(code / "results" / "best_plan.csv", encoding="utf-8")) if r["day"] == day]
chosen = [plan[k - 1] for k in pick]
ids = sorted(o for r in chosen for o in r)
m = DayModel(inst, ids, ng_size=len(ids) + 1)          # ng set = everyone -> no repeats at all (honest scout)
city = lambda o: inst.city(o)
plan_miles = sum(m.miles(r) for r in chosen)
print(f"{day}, plan routes {pick}: {len(ids)} orders, our plan {plan_miles:.0f} miles in {len(chosen)} routes", flush=True)

index = {o: k for k, o in enumerate(ids)}
def lp(cols):
    keys = list(cols); r, c = [], []
    for j, k in enumerate(keys):
        for o in k: r.append(index[o]); c.append(j)
    A = csc_matrix((np.ones(len(r)), (r, c)), shape=(len(ids), len(keys)))
    res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(len(ids)), bounds=(0, None), method="highs")
    used = [(keys[j], res.x[j]) for j in range(len(keys)) if res.x[j] > 1e-6]
    return res.fun, [0.0] + list(-res.ineqlin.marginals), used

cols = {(o,): m.miles([o]) for o in ids}                # start: every order on its own truck
log, t0 = [], time.perf_counter()
for it in range(1, 500):
    val, pi, used = lp(cols)
    price = {o: pi[index[o] + 1] for o in ids}
    a = time.perf_counter()
    found, complete = m.price(pi, keep_per_node=None, max_cols=5, label_budget=20_000_000)
    t_scout = time.perf_counter() - a
    new = [k for k in found if k not in cols]
    best = None
    if new:
        k = min(new, key=lambda k: m.miles(k) - sum(price[o] for o in k))
        best = {"stops": [city(o) for o in k], "miles": m.miles(k), "worth": sum(price[o] for o in k)}
    log.append({"round": it, "cost": val, "routes_known": len(cols), "scout_s": t_scout, "complete": complete,
                "prices": {city(o) + f" #{o}": round(price[o], 1) for o in ids}, "bargain": best,
                "mix": [{"stops": [city(o) for o in k], "share": round(x, 3), "miles": cols[k]} for k, x in used]})
    msg = f"round {it:3d}: cost of best mix {val:8.1f} | routes known {len(cols):4d} | scout {t_scout:5.1f}s"
    if best:
        msg += f" | bargain: {len(best['stops'])} stops, {best['miles']:.0f} mi, worth {best['worth']:.0f}"
    else:
        msg += f" | scout found NOTHING (searched everything: {complete})"
    print(msg, flush=True)
    if not new:
        break
    for k in new: cols[k] = m.miles(k)

floor = val
m.cols = cols
chosen_int, int_miles = m.best_integer_plan(time_limit=120)
print(f"\nFLOOR (proven, scout searched everything = {complete}): {floor:.1f}", flush=True)
print(f"best whole-truck plan from the routes found: {int_miles:.0f} miles in {len(chosen_int)} routes", flush=True)
print(f"our plan: {plan_miles:.0f}   gap to floor {(plan_miles - floor) / floor * 100:.1f}%   total time {time.perf_counter() - t0:.0f}s", flush=True)
json.dump({"day": day, "orders": [city(o) + f" #{o}" for o in ids], "plan_miles": plan_miles,
           "plan_routes": [[city(o) for o in r] for r in chosen], "floor": floor, "proven": complete,
           "int_miles": int_miles, "int_routes": [[city(o) for o in r] for r in chosen_int], "rounds": log},
          open(out, "w", encoding="utf-8"), indent=1)
