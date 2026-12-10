"""Middle scout: column generation where the route search is a table WITH a tiny notebook (ng-routes).

Notebook at store k = which of N(k) (k + its g nearest stores) the route has visited recently.
He may not go to a store in his notebook. Moving to store l keeps only the notebook entries that
are also in N(l), plus l itself. Every legal route passes this (it never revisits anything), store
time is on a grid rounded DOWN, space and driving/duty are not checked -> the final cost is a valid floor.

Usage: python ng_scout.py <Code dir> <day> <plan routes, e.g. 3,4 or all> [g nearest, default 8] [time grid h]
"""
import csv, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

code = Path(sys.argv[1]); day = sys.argv[2]; pick = sys.argv[3]
g = int(sys.argv[4]) if len(sys.argv) > 4 else 8
step = float(sys.argv[5]) if len(sys.argv) > 5 else 0.025
seed = sys.argv[6] if len(sys.argv) > 6 else "none"      # "plan" = also start from our plan's routes
MAXC = int(sys.argv[7]) if len(sys.argv) > 7 else 20     # new routes taken per scout trip
DUMP = sys.argv[8] if len(sys.argv) > 8 else None        # save every route found (json)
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
D = np.array(m.D, float); H = np.array(m.H, float); u = np.array(m.u)
zipc = [inst.orders[o].zip for o in ids]
B = int(np.floor(m.win / step + 1e-9)) + 1
allowed = np.array([[j != k and not (zipc[j] == zipc[k] and k < j) for k in range(n)] for j in range(n)])
dt = np.floor((H[1:, 1:] + u[None, 1:]) / step + 1e-9).astype(int)
b0 = np.floor(u[1:] / step + 1e-9).astype(int)
W = int(dt[allowed].min())                      # every move takes at least W buckets
assert W >= 1

# notebooks: N[k] = k first, then its g nearest stores
Dl = D[1:, 1:]
N = [[k] + sorted((j for j in range(n) if j != k), key=lambda j: (Dl[k, j], j))[:g] for k in range(n)]
G = len(N[0]); M = 1 << G
pos = [{s: p for p, s in enumerate(N[k])} for k in range(n)]
SELF = 1                                        # bit 0 = the store itself
pre = {}                                        # (k, l) -> sorted source masks, group starts, target masks
for k in range(n):
    for l in range(n):
        if not allowed[k, l]:
            continue
        src, tgt = [], []
        for mk in range(M):
            if not mk & SELF:
                continue                        # notebook at k always holds k
            if l in pos[k] and mk >> pos[k][l] & 1:
                continue                        # l is in the notebook: not allowed
            ml = SELF
            for p, s in enumerate(N[k]):
                if mk >> p & 1 and s in pos[l]:
                    ml |= 1 << pos[l][s]
            src.append(mk); tgt.append(ml)
        src, tgt = np.array(src), np.array(tgt)
        o = np.argsort(tgt, kind="stable"); src, tgt = src[o], tgt[o]
        starts = np.flatnonzero(np.r_[True, tgt[1:] != tgt[:-1]])
        pre[k, l] = (src, starts, tgt[starts])
pairs = list(pre)


def scout(pi, max_cols=None):
    max_cols = max_cols or MAXC
    p = np.array(pi[1:])
    start = D[0, 1:] - p
    f = np.full((n, B, M), np.inf)
    for k in range(n):
        f[k, b0[k], SELF] = start[k]
    for bs in range(0, B, W):
        for (k, l) in pairs:
            d = dt[k, l]
            t0 = max(bs, d); t1 = min(bs + W, B)
            if t1 <= t0:
                continue
            src, starts, tg = pre[k, l]
            vals = f[k, t0 - d:t1 - d][:, src]
            red = np.minimum.reduceat(vals, starts, axis=1) + (Dl[k, l] - p[l])
            view = f[l, t0:t1]                      # a view into f
            view[:, tg] = np.minimum(view[:, tg], red)
    tot = f + D[1:, 0][:, None, None]

    def back(l, b, mm):
        path = [l]
        while not (b == b0[l] and mm == SELF and abs(f[l, b, mm] - start[l]) < 1e-7):
            for k in range(n):
                if not allowed[k, l] or b - dt[k, l] < 0:
                    continue
                src, starts, tg = pre[k, l]
                gi = np.searchsorted(tg, mm)
                if gi >= len(tg) or tg[gi] != mm:
                    continue
                cand = src[starts[gi]: starts[gi + 1] if gi + 1 < len(starts) else len(src)]
                v = f[k, b - dt[k, l], cand] + Dl[k, l] - p[l]
                j = int(np.argmin(v))
                if abs(v[j] - f[l, b, mm]) < 1e-7:
                    b -= dt[k, l]; l, mm = k, int(cand[j]); path.append(l)
                    break
            else:
                raise RuntimeError("path lost")
        return tuple(ids[x] for x in reversed(path))

    out, seen = [], set()
    for idx in np.argsort(tot, axis=None)[: max_cols * 20]:
        l, b, mm = np.unravel_index(idx, tot.shape)
        if tot[l, b, mm] >= -1e-6:
            break
        key = back(int(l), int(b), int(mm))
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
    A = csc_matrix((np.ones(len(r)), (r, c)), shape=(n, len(keys)))
    res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(n), bounds=(0, None), method="highs")
    return res.fun, [0.0] + list(-res.ineqlin.marginals), [(keys[j], res.x[j]) for j in range(len(keys)) if res.x[j] > 1e-6]


cols = {(o,): m.miles([o]) for o in ids}
if seed == "plan":
    cols.update({tuple(r): m.miles(r) for r in chosen})
print(f"{day} routes {pick}: {n} orders, our plan {plan_miles:.0f} miles; notebook = itself + {g} nearest", flush=True)
t0 = time.perf_counter(); ts = 0.0
for it in range(1, 5000):
    val, pi, used = lp(cols)
    a = time.perf_counter(); new = [k for k in scout(pi) if k not in cols]; ts += time.perf_counter() - a
    if it <= 3 or it % 5 == 0:
        print(f"  round {it:3d}: cost {val:8.1f}  routes known {len(cols)}  {time.perf_counter()-t0:6.1f}s", flush=True)
    if not new:
        break
    for k in new: cols[k] = m.miles(k)
reps = sum(len(set(k)) < len(k) for k in cols)
print(f"  round {it:3d}: cost {val:8.1f}  scout found nothing -> floor", flush=True)
print(f"FLOOR {val:.1f}  (our plan {plan_miles:.0f}, gap {(plan_miles-val)/val*100:.1f}%)  {it} rounds, "
      f"{time.perf_counter()-t0:.1f}s ({ts/it:.2f}s per scout trip); routes with a repeat {reps} of {len(cols)}", flush=True)
print("final mix:", flush=True)
for k, x in sorted(used, key=lambda t: -t[1]):
    print(f"  {x:.2f} x  {m.miles(k):4.0f} mi  {' > '.join(inst.city(o) for o in k)}", flush=True)

if DUMP:
    import json
    json.dump({"day": day, "floor": val, "plan_miles": plan_miles, "plan": chosen,
               "routes": [[list(k), cols[k]] for k in cols]}, open(DUMP, "w", encoding="utf-8"))
    print("saved", len(cols), "routes to", DUMP, flush=True)
