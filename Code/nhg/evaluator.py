"""A small helper every search method shares: is a route legal, and how many miles is it?

It remembers the answers it has already worked out. The search asks about the
same routes many times, so this makes the whole run several times faster.
Remembering never changes an answer: the same route always gets the same result.
"""
from __future__ import annotations

from .config import RULES, VAN, Route, Rules, Vehicle
from .data import Instance
from .rules import quick_check


class Evaluator:
    """Legal-or-not and miles for any route, with a memory of past answers."""

    MAX_REMEMBERED = 500_000   # forget everything past this, to keep memory in check

    def __init__(self, inst: Instance, vehicle: Vehicle = VAN, rules: Rules = RULES):
        self.inst, self.vehicle, self.rules = inst, vehicle, rules
        self._memory = {}

    def legal_and_miles(self, route: Route) -> tuple[bool, float]:
        """(legal?, miles) for one route. An empty route is legal and costs 0."""
        key = tuple(route)
        if key not in self._memory:
            if len(self._memory) > self.MAX_REMEMBERED:
                self._memory.clear()
            self._memory[key] = quick_check(self.inst, route, self.vehicle, self.rules)
        return self._memory[key]

    def is_legal(self, route: Route) -> bool:
        """True if the route passes every rule."""
        return self.legal_and_miles(route)[0]

    def miles(self, route: Route) -> float:
        """Road miles of one route, DC to DC."""
        return self.legal_and_miles(route)[1]

    def total_miles(self, routes: list[Route]) -> float:
        """Road miles of several routes added up."""
        return sum(self.miles(r) for r in routes)
