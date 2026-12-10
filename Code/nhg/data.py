"""Read deliveries.xlsx and distances.xlsx into one Instance object.

The two files are only read, never changed. Order id 0 always means the DC.
All distances are road miles from distances.xlsx (never straight-line).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import warnings

import openpyxl

from .config import DAYS, DEPOT, DEPOT_ZIP

# Code/ sits inside "4 Final Project/", next to Data/
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "Data"


@dataclass(frozen=True)
class Order:
    """One delivery: where it goes, how big it is and on which day."""
    id: int
    zip: str
    cube: float               # ft3
    day: str                  # "Mon" ... "Fri"
    needs_small_truck: bool   # 'ST required?' column, used in M2


class Instance:
    """All the data one run needs: orders, store locations and road miles."""

    def __init__(self, orders: dict[int, Order], locations: dict[str, dict],
                 miles_by_zip: dict[tuple[str, str], float]):
        self.orders = orders            # {order id: Order}
        self.locations = locations      # {zip: {'city', 'state', 'x', 'y'}}
        self.miles_by_zip = miles_by_zip
        # Look up the miles between every pair of order ids once, up front.
        # The search asks for them millions of times, so this saves a lot of time.
        zip_of = {DEPOT: DEPOT_ZIP, **{o.id: o.zip for o in orders.values()}}
        self._miles = {a: {b: miles_by_zip[(zip_a, zip_b)] for b, zip_b in zip_of.items()}
                       for a, zip_a in zip_of.items()}

    def miles(self, a: int, b: int) -> float:
        """Road miles between two order ids (0 = the DC)."""
        return self._miles[a][b]

    def city(self, order_id: int) -> str:
        """City name of an order's store (0 = the DC, Wilmington)."""
        zip_code = DEPOT_ZIP if order_id == DEPOT else self.orders[order_id].zip
        return self.locations[zip_code]["city"]

    def orders_on(self, day: str) -> list[int]:
        """Order ids delivered on one weekday, in the order of the data file."""
        return [o.id for o in self.orders.values() if o.day == day]


def _zip5(value) -> str:
    """Zips come in as numbers (1887) or text ('01887'); make them 5-digit text."""
    return str(value).strip().zfill(5)


def _read_orders(workbook) -> dict[int, Order]:
    """OrderTable sheet: one row per order (row 0 is the DC and is skipped)."""
    orders = {}
    for row in workbook["OrderTable"].iter_rows(min_row=2, values_only=True):
        order_id, _from_zip, to_zip, cube, day, small_truck_flag = row[:6]
        if order_id is None or order_id == DEPOT:
            continue
        if day not in DAYS:
            raise ValueError(f"order {order_id}: unknown day {day!r}")
        orders[int(order_id)] = Order(int(order_id), _zip5(to_zip), float(cube), day,
                                      str(small_truck_flag).strip().lower() == "yes")
    return orders


def _read_locations(workbook) -> dict[str, dict]:
    """LocationTable sheet: zip -> city, state and map coordinates."""
    locations = {}
    for row in workbook["LocationTable"].iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        locations[_zip5(row[0])] = {"x": row[1], "y": row[2], "city": row[3], "state": row[4]}
    return locations


def _read_road_miles(path: Path) -> dict[tuple[str, str], float]:
    """distances.xlsx: a zip-by-zip grid of road miles."""
    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = list(workbook.active.iter_rows(values_only=True))
    workbook.close()
    column_zips = [_zip5(z) for z in rows[0][2:]]     # row 1: zips across the top
    miles_by_zip = {}
    for row in rows[2:]:                               # rows 3+: zip, id, miles...
        if row[0] is None:
            continue
        from_zip = _zip5(row[0])
        for to_zip, miles in zip(column_zips, row[2:]):
            miles_by_zip[(from_zip, to_zip)] = miles
    return miles_by_zip


def load(data_dir: str | Path = DEFAULT_DATA_DIR) -> Instance:
    """Read both data files from data_dir and return one Instance."""
    data_dir = Path(data_dir)
    warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

    workbook = openpyxl.load_workbook(data_dir / "deliveries.xlsx", data_only=True, read_only=True)
    orders = _read_orders(workbook)
    locations = _read_locations(workbook)
    workbook.close()

    miles_by_zip = _read_road_miles(data_dir / "distances.xlsx")
    return Instance(orders, locations, miles_by_zip)
