"""Unit tests for the M2 modules (fleet, days). Run: python tests/test_m2.py"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhg import DAYS, SMALL_TRUCK, VAN, load
from nhg.days import apply_days, assign_days_mip, band_limits, blocks, check_assignment, day_cube, home_assignment
from nhg.fleet import MixedEvaluator, st_orders, with_st_rule
from nhg.rules import quick_check

inst = load()


def test_flags():
    must, exc = st_orders(inst, "order")
    assert len(must) == 60 and exc == []
    must_s, exc_s = st_orders(inst, "store")
    assert exc_s == [11, 23], exc_s                      # too big for a straight truck
    assert all(inst.orders[i].cube > SMALL_TRUCK.capacity_ft3 for i in exc_s)
    assert must <= must_s | set(exc_s)


def test_truck_choice():
    ev = MixedEvaluator(inst)
    st = next(o for o in inst.orders.values() if o.needs_small_truck).id
    plain = next(o for o in inst.orders.values() if not o.needs_small_truck).id
    assert ev.vehicle_for([plain]) is VAN
    assert ev.vehicle_for([plain, st]) is SMALL_TRUCK
    # the evaluator gives exactly the straight-truck answer on a straight-truck route
    assert ev.legal_and_miles([plain, st]) == quick_check(inst, [plain, st], SMALL_TRUCK)
    # an order too big for a straight truck cannot share a route with a flagged one
    assert not ev.is_legal([11, st])


def test_blocks_and_balance():
    bl = blocks(inst)
    assert len(bl) == 200 and sum(len(b.orders) for b in bl) == 261
    home = home_assignment(bl)
    assert check_assignment(bl, home, None) == []          # data days keep every visit
    assert check_assignment(bl, home, 0.10) != []          # but are out of a +/-10% band
    lo, hi = band_limits(bl, 0.10)
    import numpy as np
    new = assign_days_mip(bl, np.zeros((len(bl), 5)), 0.10)
    assert check_assignment(bl, new, 0.10) == []
    assert all(lo - 1e-6 <= c <= hi + 1e-6 for c in day_cube(bl, new).values())
    moved = apply_days(inst, bl, new)
    assert {o.id for o in moved.orders.values()} == set(inst.orders)
    for k, b in enumerate(bl):
        assert all(moved.orders[i].day == new[k] for i in b.orders)


if __name__ == "__main__":
    for t in (test_flags, test_truck_choice, test_blocks_and_balance):
        t()
        print(f"{t.__name__}: ok")
    print("all M2 tests pass")
