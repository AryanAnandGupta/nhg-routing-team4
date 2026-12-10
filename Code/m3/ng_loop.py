"""Loop scout: column generation with a notebook that grows only where the scout cheats.

Pass 1 = the tiny-notebook scout (each store remembers itself + its g nearest stores).
After each pass, look at the routes in the final mix. Wherever a route visits store i twice
(i -> ... -> i), add i to the notebook of every store on that loop, so that exact loop is no
longer possible. Drop the cheating routes from the pool and run again. Stop when the final mix
has no repeats, or no notebook can grow.
Every pass is a valid floor (each pass's route set still holds every legal route), and the
floor can only go up from pass to pass.

Usage: python ng_loop.py <Code dir> <day> <plan routes or all> [g] [max notebook size] [max passes] [out json]
"""
import csv, json, sys, time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

code = Path(sys.argv[1]); day = sys.argv[2]; pick = sys.argv[3]
g = int(sys.argv[4]) if len(sys.argv) > 4 else 8
CAP = int(sys.argv[5]) if len(sys.argv) > 5 else 13           # notebook size limit (bits) per store
PASSES = int(sys.argv[6]) if len(sys.argv) > 6 else 10
OUT = sys.argv[7] if len(sys.argv) > 7 else None
step, MAXC = 0.025, 40
sys.path.insert(0, str(code)); sys.path.insert(0, str(code / "explore"))
from nhg import load
from colgen import DayModel

inst = load()
plan = [[int(x) for x in r["order_ids"].split()]
        for r in csv.DictReader(open(code / "results" / "best_plan.csv", encoding="utf-8")) if r["day"] == day]
chosen = plan if pick == "all" else [plan[int(k) - 1] for k in pick.split(",")]
ids = sorted(o for r in chosen for o in r)
m = DayModel(inst, ids); n = m.n
plan_miles = sum(m.miles(r) for r in chosen)
D = np.array(m.D, float); H = np.array(m.H, float); u = np.array(m.u); Dl = D[1:, 1:]
zipc = [inst.orders[o].zip for o in ids]
B = int(np.floor(m.win / step + 1e-9)) + 1
allowed = np.array([[j != k and not (zipc[j] == zipc[k] and k < j) for k in range(n)] for j in range(n)])
dt = np.floor((H[1:, 1:] + u[None, 1:]) / step + 1e-9).astype(int)
b0 = np.floor(u[1:] / step + 1e-9).astype(int)
W = int(dt[allowed].min())
SELF = 1
N = [[k] + sorted((j for j in range(n) if j != k), key=lambda j: (Dl[k, j], j))[:g] for k in range(n)]


def build():
    """Move tables for the current notebooks (vectorised over all masks)."""
    pos = [{s: p for p, s in enumerate(N[k])} for k in range(n)]
    pre = {}
    for k in range(n):
        masks = np.arange(1 << len(N[k]))
        masks = masks[masks & SELF > 0]                         # the notebook at k always holds k
        for l in range(n):
            if not allowed[k, l]:
                continue
            ok = np.ones(len(masks), bool)
            if l in pos[k]:
                ok = (masks >> pos[k][l]) & 1 == 0              # l is in the notebook: not allowed
            src = masks[ok]
            tgt = np.full(len(src), SELF)
            for p, s in enumerate(N[k]):
                if s in pos[l] and s != l:
                    tgt |= ((src >> p) & 1) << pos[l][s]
            o = np.argsort(tgt, kind="stable"); src, tgt = src[o], tgt[o]
            starts = np.flatnonzero(np.r_[True, tgt[1:] != tgt[:-1]])
            pre[k, l] = (src, starts, tgt[starts])
    return pre


def scout(pi, pre):
    p = np.array(pi[1:]); start = D[0, 1:] - p
    f = [np.full((B, 1 << len(N[k])), np.inf) for k in range(n)]
    for k in range(n):
        f[k][b0[k], SELF] = start[k]
    for bs in range(0, B, W):
        for (k, l), (src, starts, tg) in pre.items():
            d = dt[k, l]; t0 = max(bs, d); t1 = min(bs + W, B)
            if t1 <= t0:
                continue
            red = np.minimum.reduceat(f[k][t0 - d:t1 - d][:, src], starts, axis=1) + (Dl[k, l] - p[l])
            view = f[l][t0:t1]
            view[:, tg] = np.minimum(view[:, tg], red)

    def back(l, b, mm):
        path = [l]
        while not (b == b0[l] and mm == SELF and abs(f[l][b, mm] - start[l]) < 1e-7):
            for k in range(n):
                if (k, l) not in pre or b - dt[k, l] < 0:
                    continue
                src, starts, tg = pre[k, l]
                gi = np.searchsorted(tg, mm)
                if gi >= len(tg) or tg[gi] != mm:
                    continue
                cand = src[starts[gi]: starts[gi + 1] if gi + 1 < len(starts) else len(src)]
                v = f[k][b - dt[k, l], cand] + Dl[k, l] - p[l]
                j = int(np.argmin(v))
                if abs(v[j] - f[l][b, mm]) < 1e-7:
                    b -= dt[k, l]; l, mm = k, int(cand[j]); path.append(l)
                    break
            else:
                raise RuntimeError("path lost")
        return tuple(ids[x] for x in reversed(path))

    ends = []
    for l in range(n):
        tot = f[l] + D[l + 1, 0]
        idx = np.argsort(tot, axis=None)[:MAXC * 3]
        for i in idx:
            b, mm = np.unravel_index(i, tot.shape)
            if tot[b, mm] < -1e-6:
                ends.append((tot[b, mm], l, int(b), int(mm)))
    out, seen = [], set()
    for _, l, b, mm in sorted(ends):
        key = back(l, b, mm)
        if key not in seen:
            seen.add(key); out.append(key)
        if len(out) >= MAXC:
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
cols.update({tuple(r): m.miles(r) for r in chosen})
print(f"{day}: {n} orders, our plan {plan_miles:.0f} miles; notebook starts at itself + {g} nearest, max {CAP}", flush=True)
history, t_all = [], time.perf_counter()
for ps in range(1, PASSES + 1):
    pre = build(); t0 = time.perf_counter(); it = 0
    while True:
        it += 1
        val, pi, used = lp(cols)
        new = [k for k in scout(pi, pre) if k not in cols]
        if not new:
            break
        for k in new: cols[k] = m.miles(k)
    cheats = [(k, x) for k, x in used if len(set(k)) < len(k)]
    share = sum(x for _, x in cheats)
    added = 0
    for k, _ in cheats:
        loc = [index[o] for o in k]
        last = {}
        for t, s in enumerate(loc):
            if s in last:                                   # loop s -> ... -> s
                for j in loc[last[s] + 1:t]:
                    if s not in N[j] and len(N[j]) < CAP:
                        N[j].append(s); added += 1
            last[s] = t
    sizes = [len(x) for x in N]
    history.append({"pass": ps, "floor": val, "rounds": it, "seconds": time.perf_counter() - t0,
                    "cheating_routes_in_mix": len(cheats), "cheating_share": share, "notebook_entries_added": added,
                    "largest_notebook": max(sizes)})
    print(f"pass {ps}: FLOOR {val:8.1f} (gap {(plan_miles-val)/val*100:4.1f}%) | {it} rounds, {time.perf_counter()-t0:5.0f}s | "
          f"cheating routes in the mix {len(cheats)} | notebook entries added {added} | largest notebook {max(sizes)}", flush=True)
    if not cheats or not added:
        break
    cols = {k: v for k, v in cols.items() if len(set(k)) == len(k)}   # drop routes with repeats
print(f"DONE {day}: floor {val:.1f}, our plan {plan_miles:.0f}, gap {(plan_miles-val)/val*100:.1f}%, "
      f"{time.perf_counter()-t_all:.0f}s, mix has repeats: {bool(cheats)}", flush=True)
if OUT:
    json.dump({"day": day, "plan_miles": plan_miles, "plan": chosen, "floor": val, "history": history,
               "routes": [[list(k), v] for k, v in cols.items()]}, open(OUT, "w", encoding="utf-8"))
