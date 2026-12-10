"""Probe: where does the old column generation spend its time? (one day, M1 vans)

Usage: python probe_colgen.py <Code dir> <day>
"""
import csv, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

code = Path(sys.argv[1]); day = sys.argv[2]
sys.path.insert(0, str(code)); sys.path.insert(0, str(code / "explore"))
from nhg import load
from colgen import DayModel

inst = load()
plan = [[int(x) for x in r["order_ids"].split()]
        for r in csv.DictReader(open(code / "results" / "best_plan.csv", encoding="utf-8")) if r["day"] == day]
m = DayModel(inst, inst.orders_on(day))
zips = [inst.orders[o].zip for o in m.ids]
print(f"{day}: {m.n} orders, {len(set(zips))} distinct zips, plan {len(plan)} routes, "
      f"stops/route {np.mean([len(r) for r in plan]):.1f} (max {max(len(r) for r in plan)}), "
      f"plan miles {sum(m.miles(r) for r in plan):.0f}", flush=True)
print(f"  stops taking exactly 30 min: {sum(abs(x-0.5)<1e-9 for x in m.u[1:])}/{m.n}", flush=True)

index = {o: k for k, o in enumerate(m.ids)}
def lp(cols):
    keys = list(cols); r, c = [], []
    for j, k in enumerate(keys):
        for o in k: r.append(index[o]); c.append(j)
    A = csc_matrix((np.ones(len(r)), (r, c)), shape=(m.n, len(keys)))
    res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(m.n), bounds=(0, None), method="highs")
    return res.fun, [0.0] + list(-res.ineqlin.marginals)

cols = {tuple(r): m.miles(r) for r in plan + [[o] for o in m.ids]}
t0 = time.perf_counter(); t_lp = t_pr = 0.0; it = 0
for it in range(1, 1000):
    a = time.perf_counter(); val, pi = lp(cols); t_lp += time.perf_counter() - a
    a = time.perf_counter(); new, _ = m.price(pi, keep_per_node=30); t_pr += time.perf_counter() - a
    new = [k for k in new if k not in cols]
    if it % 10 == 0:
        print(f"  round {it}: LP {val:.1f}, routes {len(cols)}, LP time {t_lp:.1f}s, pricing time {t_pr:.1f}s", flush=True)
    if not new or time.perf_counter() - t0 > 300:
        break
    for k in new: cols[k] = m.miles(k)
print(f"HEURISTIC PHASE: {it} rounds, {time.perf_counter()-t0:.0f}s total (LP {t_lp:.1f}s, pricing {t_pr:.1f}s), "
      f"LP {val:.1f}, {len(cols)} routes, stalled={not new}", flush=True)

# exact search at the stalled prices, with a label budget
for budget in (300_000, 3_000_000):
    a = time.perf_counter()
    found, complete = m.price(pi, max_cols=10**9, label_budget=budget)
    print(f"EXACT SEARCH budget {budget:,} labels: {time.perf_counter()-a:.0f}s, finished={complete}, "
          f"improving routes found={len(found)}", flush=True)
    if complete:
        break

# relaxed route search (repeats allowed, time on a 0.1 h grid, no space/driving limit): how fast?
a = time.perf_counter(); LB = m.completion_bounds(pi); t_relax = time.perf_counter() - a
print(f"RELAXED DP (old completion bounds): {t_relax*1000:.0f} ms per run", flush=True)
