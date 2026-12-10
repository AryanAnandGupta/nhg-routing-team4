"""Fast scout: column generation where the route search is a small table (no notebook).

Relaxed route = may visit an order again (not straight back to itself); store time on a grid
rounded DOWN; space on a grid rounded DOWN; driving/duty not checked. Every legal route is in
this set, so the final cost is a valid floor.

Usage: python fast_scout.py <Code dir> <day> <plan routes, e.g. 3,4 or all> [space grid ft3] [time grid h]
"""
import csv, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

code = Path(sys.argv[1]); day = sys.argv[2]; pick = sys.argv[3]
capb = float(sys.argv[4]) if len(sys.argv) > 4 else 100.0
step = float(sys.argv[5]) if len(sys.argv) > 5 else 0.025
sys.path.insert(0, str(code)); sys.path.insert(0, str(code / "explore"))
from nhg import load
from colgen import DayModel

inst = load()
plan = [[int(x) for x in r["order_ids"].split()]
        for r in csv.DictReader(open(code / "results" / "best_plan.csv", encoding="utf-8")) if r["day"] == day]
chosen = plan if pick == "all" else [plan[int(k) - 1] for k in pick.split(",")]
ids = sorted(o for r in chosen for o in r)
m = DayModel(inst, ids)
n = m.n
plan_miles = sum(m.miles(r) for r in chosen)
D = np.array(m.D, float); H = np.array(m.H, float); u = np.array(m.u); q = np.array(m.q)
zipc = [inst.orders[o].zip for o in ids]
B = int(np.floor(m.win / step + 1e-9)) + 1
allowed = np.array([[j != k and not (zipc[j] == zipc[k] and k < j) for k in range(n)] for j in range(n)])
dt = np.floor((H[1:, 1:] + u[None, 1:]) / step + 1e-9).astype(int)
b0 = np.floor(u[1:] / step + 1e-9).astype(int)
cap = m.vehicle.capacity_ft3
C = int(np.floor(cap / capb + 1e-9)) + 1
qb = np.floor(q[1:] / capb + 1e-9).astype(int)


def scout(pi, max_cols=20):
    p = np.array(pi[1:])
    arc = np.where(allowed, D[1:, 1:] - p[None, :], np.inf)
    f = np.full((n, B, C), np.inf); pj = np.full((n, B, C), -1, int)
    for k in range(n):
        f[k, b0[k], qb[k]] = D[0, k + 1] - p[k]
    rows = np.arange(n)[:, None].repeat(n, 1)
    for b in range(B):
        src = b - dt; ok = (src >= 0) & allowed
        if not ok.any():
            continue
        F = np.where(ok[:, :, None], f[rows, np.where(ok, src, 0), :], np.inf)
        G = np.full_like(F, np.inf)
        for k in range(n):
            G[:, k, qb[k]:] = F[:, k, :C - qb[k]]
        G = G + arc[:, :, None]
        best, who = G.min(axis=0), G.argmin(axis=0)
        better = best < f[:, b, :]
        f[:, b, :] = np.where(better, best, f[:, b, :]); pj[:, b, :] = np.where(better, who, pj[:, b, :])
    tot = f + D[1:, 0][:, None, None]
    out, seen = [], set()
    for idx in np.argsort(tot, axis=None)[: max_cols * 20]:
        k, b, c = np.unravel_index(idx, tot.shape)
        if tot[k, b, c] >= -1e-6:
            break
        path = [k]; bb, cc = b, c
        while pj[path[-1], bb, cc] >= 0:
            j = pj[path[-1], bb, cc]; bb -= dt[j, path[-1]]; cc -= qb[path[-1]]; path.append(j)
        key = tuple(ids[x] for x in reversed(path))
        if key not in seen:
            seen.add(key); out.append(key)
        if len(out) >= max_cols:
            break
    return out


index = {o: k for k, o in enumerate(ids)}
def lp(cols):
    keys = list(cols); r, c = [], []
    for j, k in enumerate(keys):
        for o in k: r.append(index[o]); c.append(j)
    A = csc_matrix((np.ones(len(r)), (r, c)), shape=(n, len(keys)))   # a repeat counts twice
    res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(n), bounds=(0, None), method="highs")
    return res.fun, [0.0] + list(-res.ineqlin.marginals), [(keys[j], res.x[j]) for j in range(len(keys)) if res.x[j] > 1e-6]


cols = {(o,): m.miles([o]) for o in ids}
print(f"{day} routes {pick}: {n} orders, our plan {plan_miles:.0f} miles", flush=True)
t0 = time.perf_counter(); first_cheat = None
for it in range(1, 5000):
    val, pi, used = lp(cols)
    new = [k for k in scout(pi) if k not in cols]
    if first_cheat is None:
        ch = [k for k in new if len(set(k)) < len(k)]
        if ch: first_cheat = (it, [inst.city(o) for o in ch[0]])
    if it <= 3 or it % 20 == 0:
        print(f"  round {it:3d}: cost {val:8.1f}  routes known {len(cols)}  {time.perf_counter()-t0:5.1f}s", flush=True)
    if not new:
        break
    for k in new: cols[k] = m.miles(k)
reps = sum(len(set(k)) < len(k) for k in cols)
print(f"  round {it:3d}: cost {val:8.1f}  scout found nothing -> floor", flush=True)
print(f"FLOOR {val:.1f}  (our plan {plan_miles:.0f}, gap {(plan_miles-val)/val*100:.1f}%)  {it} rounds, "
      f"{time.perf_counter()-t0:.1f}s; routes with a repeat {reps} of {len(cols)}", flush=True)
if first_cheat: print("first cheating route, round", first_cheat[0], ":", " > ".join(first_cheat[1]), flush=True)
print("final mix:", flush=True)
for k, x in sorted(used, key=lambda t: -t[1]):
    print(f"  {x:.2f} x  {m.miles(k):4.0f} mi  {' > '.join(inst.city(o) for o in k)}", flush=True)
