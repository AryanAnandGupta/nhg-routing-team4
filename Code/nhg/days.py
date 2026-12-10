"""M2: flexible delivery days.

Words used here:
  * block = all orders of one store on one of its original days. A block moves
    as one piece, so a store that got 2 orders on Tuesday gets both on the new
    day. Moving whole blocks keeps every store's number of visits per week.
  * a store may never have two blocks on the same day (that would drop a visit).
  * balance = every day's outbound cube stays within +/- band of the week's
    average (week cube / 5). The brief gives no dock limit, so band is a
    setting and we report what each band costs. band=None means no limit.

Method A (two stages, this file): choose days with a small integer program,
then route each day with the normal ladder. The program needs a cost for
"block b on day d". We take it from a reference plan: the miles saved by taking
the block out of its current routes, and the cheapest detour to drop it into
the other day's routes. That ignores truck space and the clock, so it is only
a guide; the routing afterwards measures the true miles. We repeat
(new plan -> new costs -> new days) a few times and keep the best real result.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .config import DAYS, DEPOT, Plan
from .data import Instance


@dataclass(frozen=True)
class Block:
    store: str            # zip
    home_day: str         # the day in the data
    orders: tuple         # order ids
    cube: float


def blocks(inst: Instance) -> list[Block]:
    """All store-day blocks, in a fixed order (store zip, then day)."""
    groups = {}
    for o in inst.orders.values():
        groups.setdefault((o.zip, o.day), []).append(o.id)
    out = []
    for (z, d) in sorted(groups, key=lambda k: (k[0], DAYS.index(k[1]))):
        ids = tuple(sorted(groups[(z, d)]))
        out.append(Block(z, d, ids, sum(inst.orders[i].cube for i in ids)))
    return out


def home_assignment(bl: list[Block]) -> dict[int, str]:
    """Block number -> day, as in the data."""
    return {k: b.home_day for k, b in enumerate(bl)}


def apply_days(inst: Instance, bl: list[Block], assign: dict[int, str]) -> Instance:
    """A copy of inst whose order days follow the block assignment."""
    day_of = {o: assign[k] for k, b in enumerate(bl) for o in b.orders}
    new = copy.copy(inst)
    new.orders = {i: replace(o, day=day_of[i]) for i, o in inst.orders.items()}
    return new


def day_cube(bl: list[Block], assign: dict[int, str]) -> dict[str, float]:
    cube = {d: 0.0 for d in DAYS}
    for k, b in enumerate(bl):
        cube[assign[k]] += b.cube
    return cube


def band_limits(bl: list[Block], band: float | None) -> tuple[float, float]:
    """(lowest, highest) cube allowed per day."""
    mean = sum(b.cube for b in bl) / len(DAYS)
    if band is None:
        return 0.0, float("inf")
    return (1 - band) * mean, (1 + band) * mean


def check_assignment(bl: list[Block], assign: dict[int, str], band: float | None) -> list[str]:
    """Problems with a day assignment (empty = valid)."""
    problems = []
    seen = {}
    for k, b in enumerate(bl):
        key = (b.store, assign[k])
        if key in seen:
            problems.append(f"store {b.store} twice on {assign[k]} (visits lost)")
        seen[key] = k
    visits = {}
    for b in bl:
        visits[b.store] = visits.get(b.store, 0) + 1
    got = {}
    for k, b in enumerate(bl):
        got.setdefault(b.store, set()).add(assign[k])
    for s, n in visits.items():
        if len(got[s]) != n:
            problems.append(f"store {s}: {len(got[s])} visit days, needs {n}")
    lo, hi = band_limits(bl, band)
    for d, c in day_cube(bl, assign).items():
        if not lo - 1e-6 <= c <= hi + 1e-6:
            problems.append(f"{d}: {c:.0f} ft3 outside [{lo:.0f}, {hi:.0f}]")
    return problems


def block_costs(inst: Instance, bl: list[Block], assign: dict[int, str], plan: Plan) -> np.ndarray:
    """cost[b, d] = estimated miles change of putting block b on day d instead of
    its current day in `plan` (0 for its current day)."""
    miles = inst.miles
    cost = np.zeros((len(bl), len(DAYS)))
    for k, b in enumerate(bl):
        here = assign[k]
        # miles saved by taking the block's orders out of their routes
        saved = 0.0
        for r in plan[here]:
            if any(o in b.orders for o in r):
                seq = [DEPOT] + r + [DEPOT]
                rest = [DEPOT] + [o for o in r if o not in b.orders] + [DEPOT]
                before = sum(miles(a, c) for a, c in zip(seq, seq[1:]))
                after = sum(miles(a, c) for a, c in zip(rest, rest[1:])) if len(rest) > 2 else 0.0
                saved += before - after
        stop = b.orders[0]       # all orders of a block share one location
        for j, d in enumerate(DAYS):
            if d == here:
                continue
            best = miles(DEPOT, stop) * 2          # a route of its own
            for r in plan[d]:
                seq = [DEPOT] + r + [DEPOT]
                for a, c in zip(seq, seq[1:]):
                    best = min(best, miles(a, stop) + miles(stop, c) - miles(a, c))
            cost[k, j] = best - saved
    return cost


def assign_days_mip(bl: list[Block], cost: np.ndarray, band: float | None,
                    max_moves: int | None = None, time_limit: float = 60.0,
                    current: dict[int, str] | None = None,
                    frozen: set[int] | None = None) -> dict[int, str] | None:
    """Method A, stage 1: the cheapest day for every block (by `cost`) such that
    every store keeps its visits and every day stays inside the band.

    Variables x[b, d] (binary). Rows: one day per block; a store at most once
    per day; day cube inside the band; optionally at most max_moves blocks
    leave their `current` day (default: the data's day).
    frozen: blocks that must stay on their current day.
    Returns None if no assignment meets the rows.
    """
    nb, nd = len(bl), len(DAYS)
    n = nb * nd
    idx = lambda b, d: b * nd + d
    rows, lo, hi = [], [], []

    def add(coefs: dict[int, float], low: float, high: float):
        row = np.zeros(n)
        for i, v in coefs.items():
            row[i] = v
        rows.append(row)
        lo.append(low)
        hi.append(high)

    for b in range(nb):
        add({idx(b, d): 1 for d in range(nd)}, 1, 1)
    by_store = {}
    for b, blk in enumerate(bl):
        by_store.setdefault(blk.store, []).append(b)
    for members in by_store.values():
        if len(members) > 1:
            for d in range(nd):
                add({idx(b, d): 1 for b in members}, 0, 1)
    cube_lo, cube_hi = band_limits(bl, band)
    if band is not None:
        for d in range(nd):
            add({idx(b, d): bl[b].cube for b in range(nb)}, cube_lo, cube_hi)
    now = {b: DAYS.index((current or {}).get(b, blk.home_day)) for b, blk in enumerate(bl)}
    if max_moves is not None:
        add({idx(b, d): 1 for b in range(nb) for d in range(nd) if d != now[b]}, 0, max_moves)
    for b in frozen or ():
        add({idx(b, now[b]): 1}, 1, 1)

    res = milp(c=cost.reshape(-1), constraints=LinearConstraint(np.array(rows), lo, hi),
               integrality=np.ones(n), bounds=Bounds(0, 1),
               options={"time_limit": time_limit, "disp": False})
    if res.x is None:
        return None
    x = res.x.reshape(nb, nd)
    return {b: DAYS[int(np.argmax(x[b]))] for b in range(nb)}


def moves_from_home(bl: list[Block], assign: dict[int, str]) -> dict[str, int]:
    """How much the schedule changed vs the data.

    stores_changed: stores whose SET of delivery days differs from the data
    (the number store managers feel; used everywhere we report "stores moved").
    blocks_moved: store-day blocks that are not on their data day.
    stores_with_swapped_days: stores with moved blocks but the same set of days
    (their orders swapped between days they already had).
    """
    old, new, moved_stores = {}, {}, set()
    for k, b in enumerate(bl):
        old.setdefault(b.store, set()).add(b.home_day)
        new.setdefault(b.store, set()).add(assign[k])
        if assign[k] != b.home_day:
            moved_stores.add(b.store)
    changed = {s for s in old if old[s] != new[s]}
    return {"stores_changed": len(changed),
            "blocks_moved": sum(assign[k] != b.home_day for k, b in enumerate(bl)),
            "stores_with_swapped_days": len(moved_stores - changed)}
