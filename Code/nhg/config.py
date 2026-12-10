"""Settings for the NHG routing engine.

Every number that describes the trucks or the rules lives here. To try a
different setting, pass a different Vehicle or Rules object into the
functions. Never edit numbers inside the other files.
"""
from dataclasses import dataclass

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri")

# Order id 0 stands for the DC in every route and in the checker's paste list.
DEPOT = 0

# Wilmington DC. Both the data and Solution_Check.xlsm use this zip.
# (The project brief calls the depot "Ayer", but no Ayer zip exists in the data.)
DEPOT_ZIP = "01887"

# A route is a list of order ids in visiting order; the DC is implied at both ends.
Route = list[int]
# A plan is the week's routes, grouped by day: {"Mon": [route, route, ...], ...}
Plan = dict[str, list[Route]]


@dataclass(frozen=True)
class Vehicle:
    """One truck type: how much it holds and how fast it unloads."""
    name: str
    capacity_ft3: float
    unload_min_per_ft3: float
    min_unload_min: float = 30.0   # every stop takes at least this long


VAN = Vehicle("van", 3200, 0.03)
STRAIGHT_TRUCK = Vehicle("straight_truck", 1400, 0.043)   # M2 (the brief's "Straight Truck")
SMALL_TRUCK = STRAIGHT_TRUCK                                # old name, kept as an alias
VEHICLES = {v.name: v for v in (VAN, STRAIGHT_TRUCK)}
VEHICLES["small_truck"] = STRAIGHT_TRUCK                  # old CLI name still works


@dataclass(frozen=True)
class Rules:
    """Driving and store-hour rules (case article + checker macro)."""
    speed_mph: float = 40.0
    open_hour: float = 8.0      # the first store is reached at exactly this time
    close_hour: float = 18.0    # every store must be finished by this time
    max_drive_h: float = 11.0   # driving limit, counted up to the last store
    max_duty_h: float = 14.0    # on-duty limit, counted up to the last store
    rest_h: float = 10.0        # length of the rest a driver takes on the way home
    # The case and the checker allow a 10 h rest on the drive home (sleeper cab).
    # False = the stricter reading: every route must be home within 11 h / 14 h.
    rest_on_way_home: bool = True
    # "max": whichever is bigger, 30 min or rate x cube (case article + checker).
    # "plus": 30 min + rate x cube (what our M0 memo first assumed).
    unload_rule: str = "max"

    @property
    def store_window_h(self) -> float:
        """Hours between the first store (8:00) and the store close (18:00)."""
        return self.close_hour - self.open_hour


RULES = Rules()
