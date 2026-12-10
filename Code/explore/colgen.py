"""Column generation: a lower bound on miles (exploration, brief A.3 / A.5).

Set-covering model for ONE day:
    minimise   sum_r miles_r * x_r
    subject to sum_r (times route r visits order i) * x_r >= 1   for every order i
               x_r >= 0
Solved as a linear program (LP). Its value is a LOWER BOUND: no plan can do better,
provided the route generator ("pricing") proves that no missing route could help.

Pricing = find a legal route whose miles minus the LP's "prices" (duals) of its
orders is negative. It walks forward from the DC, building partial routes
("labels") and dropping any label another label beats on every count (cost,
store hours, duty, driving, space, visited set). Same rules as rules.py.

To keep it fast we use the standard "ng-route" relaxation: a route may revisit an
order unless that order is among the last stop's nearest neighbours. That only
ever ADDS routes to the model, so the bound stays valid (just slightly weaker).

After the LP, we solve the integer version (each order exactly once) over every
route generated, which gives a real plan (an upper bound).
"""
import heapq
import itertools
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so `import nhg` works from Code/explore/

from nhg.config import RULES, VAN  # noqa: E402
from nhg.rules import quick_check as quick, unload_hours  # noqa: E402

EPS = 1e-9


class _Label:
    __slots__ = ("node", "cost", "T", "cube", "duty", "drive", "mask", "parent", "dead")

    def __init__(self, node, cost, T, cube, duty, drive, mask, parent):
        self.node, self.cost, self.T, self.cube = node, cost, T, cube
        self.duty, self.drive, self.mask, self.parent = duty, drive, mask, parent
        self.dead = False


class DayModel:
    def __init__(self, inst, ids, vehicle=VAN, rules=RULES, ng_size=8):
        self.inst, self.vehicle, self.rules = inst, vehicle, rules
        self.ids = list(ids)
        n = self.n = len(self.ids)
        pts = [0] + self.ids                      # index 0 = depot, 1..n = orders
        self.D = [[inst.miles(a, b) for b in pts] for a in pts]
        self.H = [[m / rules.speed_mph for m in row] for row in self.D]
        self.u = [0.0] + [unload_hours(inst.orders[o].cube, vehicle, rules) for o in self.ids]
        self.q = [0.0] + [inst.orders[o].cube for o in self.ids]
        self.win = rules.close_hour - rules.open_hour
        # ng neighbourhoods: each order + its nearest orders (same zip = 0 miles comes first)
        self.ng = [0] * (n + 1)
        for i in range(1, n + 1):
            near = sorted(range(1, n + 1), key=lambda j: (self.D[i][j], j))[:ng_size]
            self.ng[i] = sum(1 << j for j in set(near) | {i})

    # ---------- completion bounds ----------
    def completion_bounds(self, pi, step=0.1):
        """LB[j][b] = a lower bound on the reduced cost of finishing a route that is at
        order j with b*step hours of store time left: the cheapest way home, allowing
        repeat visits and ignoring space/driving (a relaxation, so it never cuts a good route).
        Each stop uses >= 30 min, so the table fills from small to large time left."""
        n = self.n
        D = np.array(self.D, float)
        need = np.array(self.H, float)[1:, 1:] + np.array(self.u[1:])[None, :]   # j -> k, then unload k
        gain = D[1:, 1:] - np.array(pi[1:])[None, :]                              # miles j->k minus price of k
        nb = int(round(self.win / step)) + 1
        LB = np.zeros((n, nb))
        home = D[1:, 0]
        cols = np.arange(n)[None, :].repeat(n, axis=0)
        for b in range(nb):
            left = b * step - need
            ok = left >= -1e-9
            bp = np.ceil(np.maximum(left, 0) / step - 1e-9).astype(int)
            via = np.where(ok, gain + LB[cols, np.minimum(bp, nb - 1)], np.inf)
            LB[:, b] = np.minimum(home, via.min(axis=1))
        self._lb, self._lb_step = LB, step
        return LB

    def _lower(self, j, T, duty):
        """Bound on the best reduced-cost finish from order j (1-based) given time used."""
        left = min(self.win - T, self.rules.max_duty_h - duty)
        b = int(np.ceil(max(left, 0.0) / self._lb_step - 1e-9))
        return self._lb[j - 1, min(b, self._lb.shape[1] - 1)]

    # ---------- pricing ----------
    def price(self, pi, keep_per_node=None, max_cols=60, label_budget=3_000_000, bounds=True):
        """Returns (columns with negative reduced cost, searched_everything).

        keep_per_node=None -> exact search. It stops early once max_cols good routes
        are found; only a FULL search that finds none proves the LP is optimal.
        keep_per_node=k    -> fast heuristic (keeps the k cheapest labels per order).
        Orders at the same zip are 0 miles apart, so any order among them costs the
        same: we only allow them to be visited back-to-back in id order (no loss)."""
        n, D, H, u, q = self.n, self.D, self.H, self.u, self.q
        cap, win = self.vehicle.capacity_ft3, self.win
        maxduty, maxdrive = self.rules.max_duty_h, self.rules.max_drive_h
        zipc = [None] + [self.inst.orders[o].zip for o in self.ids]
        at = [[] for _ in range(n + 1)]
        heap, tick, made = [], itertools.count(), 0
        found = {}
        if bounds:
            self.completion_bounds(pi)
        lower = self._lower if bounds else (lambda j, T, duty: -np.inf)

        def record(lab):
            rc = lab.cost + D[lab.node][0]
            if rc < -1e-6:
                path, x = [], lab
                while x:
                    path.append(self.ids[x.node - 1])
                    x = x.parent
                key = tuple(reversed(path))
                if key not in found or rc < found[key]:
                    found[key] = rc

        def insert(lab):
            L = at[lab.node]
            for o in L:
                if o.cost > lab.cost + EPS:
                    break                          # L is sorted by cost: nobody further can dominate
                if (o.T <= lab.T + EPS and o.cube <= lab.cube and o.duty <= lab.duty + EPS
                        and o.drive <= lab.drive + EPS and not (o.mask & ~lab.mask)):
                    return False
            keep, placed = [], False
            for o in L:
                if not placed and o.cost > lab.cost:
                    keep.append(lab); placed = True
                if (o.cost >= lab.cost - EPS and lab.T <= o.T + EPS and lab.cube <= o.cube
                        and lab.duty <= o.duty + EPS and lab.drive <= o.drive + EPS
                        and not (lab.mask & ~o.mask)):
                    o.dead = True
                else:
                    keep.append(o)
            if not placed:
                keep.append(lab)
            if keep_per_node and len(keep) > keep_per_node:
                for o in keep[keep_per_node:]:
                    o.dead = True
                keep = keep[:keep_per_node]
            at[lab.node] = keep
            if not lab.dead:
                record(lab)
            return not lab.dead

        for i in range(1, n + 1):
            d0 = H[0][i]
            if q[i] <= cap and u[i] <= win + EPS and d0 + u[i] <= maxduty + EPS and d0 <= maxdrive + EPS:
                lab = _Label(i, D[0][i] - pi[i], u[i], q[i], d0 + u[i], d0, 1 << i, None)
                if lab.cost + lower(i, lab.T, lab.duty) >= -1e-6:
                    continue                            # can never become an improving route
                if insert(lab):
                    heapq.heappush(heap, (lab.T, next(tick), lab))
        while heap:
            _, _, lab = heapq.heappop(heap)
            if lab.dead:
                continue
            i = lab.node
            if keep_per_node is None and len(found) >= max_cols:
                break                                   # enough good routes for this round
            for j in range(1, n + 1):
                if (lab.mask >> j) & 1:
                    continue
                if zipc[j] == zipc[i] and j < i:
                    continue                            # same zip: id order only
                cube = lab.cube + q[j]
                if cube > cap:
                    continue
                h = H[i][j]
                T = lab.T + h + u[j]
                if T > win + EPS:
                    continue
                duty = lab.duty + h + u[j]
                if duty > maxduty + EPS:
                    continue
                drive = lab.drive + h
                if drive > maxdrive + EPS:
                    continue
                cost = lab.cost + D[i][j] - pi[j]
                if cost + lower(j, T, duty) >= -1e-6:
                    continue                            # completion bound: can't pay off
                new = _Label(j, cost, T, cube, duty, drive, (lab.mask & self.ng[j]) | (1 << j), lab)
                made += 1
                if made > label_budget:
                    return sorted(found, key=found.get)[:max_cols], False
                if insert(new):
                    heapq.heappush(heap, (new.T, next(tick), new))

        complete = not heap or keep_per_node is not None
        return sorted(found, key=found.get)[:max_cols], complete

    # ---------- the LP and the loop ----------
    def miles(self, route):
        pts = [0] + list(route) + [0]
        return sum(self.inst.miles(a, b) for a, b in zip(pts, pts[1:]))

    def solve(self, start_routes, max_iter=400, heuristic_keep=30, log=None):
        index = {o: k for k, o in enumerate(self.ids)}
        cols = {}
        for r in list(start_routes) + [[o] for o in self.ids]:
            cols[tuple(r)] = self.miles(r)
        t0 = time.perf_counter()
        exact_done, lp_value, it = False, None, 0
        for it in range(1, max_iter + 1):
            keys = list(cols)
            rows, colix, vals = [], [], []
            for c, r in enumerate(keys):
                for o in r:
                    rows.append(index[o]); colix.append(c); vals.append(1.0)
            A = csc_matrix((vals, (rows, colix)), shape=(self.n, len(keys)))   # repeats add up
            res = linprog(np.array([cols[k] for k in keys], float), A_ub=-A, b_ub=-np.ones(self.n),
                          bounds=(0, None), method="highs")
            lp_value = res.fun
            pi = [0.0] + list(-res.ineqlin.marginals)
            new, _ = self.price(pi, keep_per_node=heuristic_keep)
            new = [k for k in new if k not in cols]
            if not new:
                new, complete = self.price(pi)             # exact search
                new = [k for k in new if k not in cols]
                if not new:
                    exact_done = complete                  # full search found nothing = proof
                    break
            for k in new:
                cols[k] = self.miles(k)
            if log:
                log(f"  iter {it:3d}  LP {lp_value:9.2f}  routes in model {len(cols):6d}  "
                    f"{time.perf_counter() - t0:6.1f}s")
        self.cols, self.lp_value, self.proven = cols, lp_value, exact_done
        return lp_value, exact_done, it, time.perf_counter() - t0

    def best_integer_plan(self, time_limit=120):
        """Pick routes (each order exactly once) from every legal, non-repeating route generated."""
        index = {o: k for k, o in enumerate(self.ids)}
        keys = [k for k in self.cols
                if len(set(k)) == len(k) and quick(self.inst, list(k), self.vehicle, self.rules)[0]]
        rows, colix = [], []
        for c, r in enumerate(keys):
            for o in r:
                rows.append(index[o]); colix.append(c)
        A = csc_matrix((np.ones(len(rows)), (rows, colix)), shape=(self.n, len(keys)))
        res = milp(np.array([self.cols[k] for k in keys], float),
                   constraints=LinearConstraint(A, 1, 1), integrality=np.ones(len(keys)),
                   bounds=Bounds(0, 1), options={"time_limit": time_limit})
        if res.x is None:
            return None, None
        chosen = [list(keys[c]) for c in range(len(keys)) if res.x[c] > 0.5]
        return chosen, sum(self.cols[tuple(r)] for r in chosen)
