"""Other ways to solve the column-generation subproblem (exploration).

The subproblem: find ONE legal route minimising
    miles(route) - sum of LP prices (duals) of the orders it visits.
A negative answer means the route would improve the LP; if the best possible
answer is >= 0, the LP value is a proven lower bound.

Three formulations live here, so they can be raced on the same prices:
  1. mip_price       - integer program (yes/no arc variables), solved by HiGHS.
                       No repeat visits allowed, so its bound is the strongest.
  2. price_by_start  - labeling, split into one small search per first stop.
                       With the first stop fixed, the drive out is a constant, so
                       duty and driving limits become fixed caps on store hours
                       and between-stop driving (one fewer thing to compare).
  3. DayModel.price  - (in colgen.py) one labeling search over all first stops.
"""
import heapq
import itertools

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

EPS = 1e-9


def mip_price(m, pi, time_limit=300):
    """Integer program for the subproblem on DayModel m. Returns (route, reduced cost, proven_optimal)."""
    n, D, H, u, q = m.n, m.D, m.H, m.u, m.q
    cap, win = m.vehicle.capacity_ft3, m.win
    maxduty, maxdrive = m.rules.max_duty_h, m.rules.max_drive_h
    zipc = [None] + [m.inst.orders[o].zip for o in m.ids]
    nodes = range(n + 1)
    # arcs that can ever be used (cheap filters)
    arcs = []
    for i in nodes:
        for j in nodes:
            if i == j:
                continue
            if i and j:
                if zipc[i] == zipc[j] and j < i:
                    continue                                  # same zip: id order only
                if q[i] + q[j] > cap or u[i] + H[i][j] + u[j] > win:
                    continue
            arcs.append((i, j))
    A = len(arcs)
    # variable layout: x_arcs | y_1..n | T_1..n | B_1..n | s
    ix = {a: k for k, a in enumerate(arcs)}
    Y = A
    T = A + n
    B = A + 2 * n
    S = A + 3 * n
    nv = S + 1
    c = np.zeros(nv)
    for (i, j), k in ix.items():
        c[k] = D[i][j]
    for i in range(1, n + 1):
        c[Y + i - 1] = -pi[i]

    rows, lo, hi = [], [], []

    def add(coefs, l, h):
        rows.append(coefs); lo.append(l); hi.append(h)

    add({ix[a]: 1 for a in arcs if a[0] == 0}, 1, 1)          # leave the depot once
    add({ix[a]: 1 for a in arcs if a[1] == 0}, 1, 1)          # come back once
    for i in range(1, n + 1):
        out = {ix[a]: 1 for a in arcs if a[0] == i}
        out[Y + i - 1] = -1
        add(out, 0, 0)                                         # leave i iff visited
        inn = {ix[a]: 1 for a in arcs if a[1] == i}
        inn[Y + i - 1] = -1
        add(inn, 0, 0)                                         # enter i iff visited
    add({Y + i - 1: q[i] for i in range(1, n + 1)}, -np.inf, cap)   # van space
    s_coef = {ix[a]: H[0][a[1]] for a in arcs if a[0] == 0}
    s_coef[S] = -1
    add(s_coef, 0, 0)                                          # s = drive out to first stop
    for i in range(1, n + 1):
        add({T + i - 1: 1, Y + i - 1: -u[i]}, 0, np.inf)       # T_i >= u_i if visited
        add({T + i - 1: 1, Y + i - 1: -win}, -np.inf, 0)       # T_i <= 10 h, 0 if not visited
        bigd = max(0.0, win + max(H[0][1:]) - maxduty)
        add({S: 1, T + i - 1: 1, Y + i - 1: bigd}, -np.inf, maxduty + bigd)   # duty at i
        add({S: 1, B + i - 1: 1}, -np.inf, maxdrive)           # driving up to i
    for (i, j), k in ix.items():
        if i and j:
            mt = win + H[i][j] + u[j]
            add({T + j - 1: 1, T + i - 1: -1, k: -mt}, -mt + H[i][j] + u[j], np.inf)   # time moves forward
            mb = maxdrive + H[i][j]
            add({B + j - 1: 1, B + i - 1: -1, k: -mb}, -mb + H[i][j], np.inf)
    M = lil_matrix((len(rows), nv))
    for r, coefs in enumerate(rows):
        for k, v in coefs.items():
            M[r, k] = v
    integ = np.zeros(nv)
    integ[:A + n] = 1
    lb = np.zeros(nv)
    ub = np.concatenate([np.ones(A + n), np.full(n, win), np.full(n, maxdrive), [maxdrive]])
    res = milp(c, constraints=LinearConstraint(M.tocsr(), lo, hi), integrality=integ,
               bounds=Bounds(lb, ub), options={"time_limit": time_limit})
    if res.x is None:
        return None, None, False
    x = res.x
    nxt = {i: j for (i, j), k in ix.items() if x[k] > 0.5}
    route, cur = [], nxt[0]
    while cur != 0:
        route.append(m.ids[cur - 1])
        cur = nxt[cur]
    return route, res.fun, res.status == 0


class _L:
    __slots__ = ("node", "cost", "T", "cube", "drive", "mask", "parent", "dead")

    def __init__(self, node, cost, T, cube, drive, mask, parent):
        self.node, self.cost, self.T, self.cube, self.drive = node, cost, T, cube, drive
        self.mask, self.parent, self.dead = mask, parent, False


def price_by_start(m, pi, max_cols=60, ng=True):
    """Labeling split by first stop. Returns (columns with negative reduced cost, best reduced cost)."""
    n, D, H, u, q = m.n, m.D, m.H, m.u, m.q
    cap, win = m.vehicle.capacity_ft3, m.win
    zipc = [None] + [m.inst.orders[o].zip for o in m.ids]
    found, best_rc = {}, 0.0
    for s in range(1, n + 1):
        d0 = H[0][s]
        tmax = min(win, m.rules.max_duty_h - d0)       # store hours allowed for this start
        bmax = m.rules.max_drive_h - d0                # between-stop driving allowed
        if q[s] > cap or u[s] > tmax + EPS or bmax < -EPS:
            continue
        at = [[] for _ in range(n + 1)]
        heap, tick = [], itertools.count()

        def insert(lab):
            L = at[lab.node]
            for o in L:
                if o.cost > lab.cost + EPS:
                    break
                if o.T <= lab.T + EPS and o.cube <= lab.cube and o.drive <= lab.drive + EPS \
                        and not (o.mask & ~lab.mask):
                    return False
            keep, placed = [], False
            for o in L:
                if not placed and o.cost > lab.cost:
                    keep.append(lab); placed = True
                if o.cost >= lab.cost - EPS and lab.T <= o.T + EPS and lab.cube <= o.cube \
                        and lab.drive <= o.drive + EPS and not (lab.mask & ~o.mask):
                    o.dead = True
                else:
                    keep.append(o)
            if not placed:
                keep.append(lab)
            at[lab.node] = keep
            return True

        first = _L(s, D[0][s] - pi[s], u[s], q[s], 0.0, 1 << s, None)
        insert(first)
        heapq.heappush(heap, (first.T, next(tick), first))
        while heap:
            _, _, lab = heapq.heappop(heap)
            if lab.dead:
                continue
            rc = lab.cost + D[lab.node][0]
            if rc < -1e-6:
                path, x = [], lab
                while x:
                    path.append(m.ids[x.node - 1]); x = x.parent
                key = tuple(reversed(path))
                found[key] = min(found.get(key, 0), rc)
                best_rc = min(best_rc, rc)
            i = lab.node
            for j in range(1, n + 1):
                if (lab.mask >> j) & 1 or (zipc[j] == zipc[i] and j < i):
                    continue
                cube = lab.cube + q[j]
                if cube > cap:
                    continue
                h = H[i][j]
                Tn = lab.T + h + u[j]
                if Tn > tmax + EPS:
                    continue
                dr = lab.drive + h
                if dr > bmax + EPS:
                    continue
                mask = ((lab.mask & m.ng[j]) if ng else lab.mask) | (1 << j)
                new = _L(j, lab.cost + D[i][j] - pi[j], Tn, cube, dr, mask, lab)
                if insert(new):
                    heapq.heappush(heap, (Tn, next(tick), new))
    return sorted(found, key=found.get)[:max_cols], best_rc
