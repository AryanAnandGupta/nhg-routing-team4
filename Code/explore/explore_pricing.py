"""Race different formulations of the column-generation subproblem on the SAME LP prices.

Step 1: run column generation with the fast heuristic pricing only, until it finds
        nothing. Those prices are the hard case: the subproblem must now search fully.
Step 2: time each formulation on those prices and compare the best route it finds.

    python explore/explore_pricing.py --day Mon     (from Code/)
"""
import argparse
import csv
from pathlib import Path
import sys
import time

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so `import nhg` works from Code/explore/

from nhg import load  # noqa: E402
from colgen import DayModel  # noqa: E402
from pricing_alt import mip_price, price_by_start  # noqa: E402


def lp(m, cols):
    index = {o: k for k, o in enumerate(m.ids)}
    keys = list(cols)
    r, c = [], []
    for j, k in enumerate(keys):
        for o in k:
            r.append(index[o]); c.append(j)
    A = csc_matrix((np.ones(len(r)), (r, c)), shape=(m.n, len(keys)))
    res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(m.n),
                  bounds=(0, None), method="highs")
    return res.fun, [0.0] + list(-res.ineqlin.marginals)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--day", default="Mon")
    p.add_argument("--mip-seconds", type=float, default=300)
    a = p.parse_args()
    inst = load()
    start = [[int(x) for x in r["order_ids"].split()]
             for r in csv.DictReader(open(Path(__file__).resolve().parents[1] / "results" / "best_plan.csv", encoding="utf-8")) if r["day"] == a.day]
    m = DayModel(inst, inst.orders_on(a.day))
    cols = {tuple(r): m.miles(r) for r in start + [[o] for o in m.ids]}

    t = time.perf_counter()
    for it in range(1, 500):
        val, pi = lp(m, cols)
        new, _ = m.price(pi, keep_per_node=30)
        new = [k for k in new if k not in cols]
        if not new:
            break
        for k in new:
            cols[k] = m.miles(k)
    print(f"{a.day}: heuristic pricing stalls after {it} rounds, {time.perf_counter() - t:.0f}s; "
          f"LP = {val:.1f}, {len(cols)} routes in the model; our plan = {sum(m.miles(r) for r in start)}")

    t = time.perf_counter()
    cols_b, best_b = price_by_start(m, pi)
    print(f"  split by first stop : best reduced cost {best_b:8.2f}  ({len(cols_b)} routes)  {time.perf_counter() - t:7.1f}s")

    t = time.perf_counter()
    cols_a, complete = m.price(pi, max_cols=10**9)
    best_a = min([m.miles(k) - sum(pi[m.ids.index(o) + 1] for o in k) for k in cols_a] or [0.0])
    print(f"  one joint search     : best reduced cost {best_a:8.2f}  ({len(cols_a)} routes, complete={complete})  "
          f"{time.perf_counter() - t:7.1f}s")

    t = time.perf_counter()
    route, rc, proven = mip_price(m, pi, time_limit=a.mip_seconds)
    print(f"  integer program      : best reduced cost {rc if rc is not None else float('nan'):8.2f}  "
          f"(proven optimal={proven})  {time.perf_counter() - t:7.1f}s")
    if route:
        print("    MIP route:", " > ".join(inst.city(o) for o in route))


if __name__ == "__main__":
    main()
