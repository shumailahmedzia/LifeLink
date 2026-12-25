"""STRATEGY: interchangeable ways to find and rank donors.
Every strategy starts from blood-compatible donors only."""
from abc import ABC, abstractmethod

from ..constants import COMPATIBLE
from .chain import distance_km


class MatchingStrategy(ABC):
    label = ""

    def match(self, donors, request):
        safe = [d for d in donors if d.blood_group in COMPATIBLE[request.blood_group]]
        return self.rank(safe, request)

    @abstractmethod
    def rank(self, donors, request):
        ...


class ByBloodGroup(MatchingStrategy):
    label = "Exact blood group first"

    def rank(self, donors, request):
        return sorted(donors, key=lambda d: (d.blood_group != request.blood_group,
                                             distance_km(d.city, request.city)))


class ByCity(MatchingStrategy):
    label = "Same city only"

    def rank(self, donors, request):
        local = [d for d in donors if d.city == request.city]
        return sorted(local, key=lambda d: d.blood_group != request.blood_group)


class ByUrgency(MatchingStrategy):
    label = "Urgency based"

    def rank(self, donors, request):
        ranked = sorted(donors, key=lambda d: (distance_km(d.city, request.city),
                                               d.blood_group != request.blood_group))
        return ranked if request.urgency == "Critical" else ranked[:5]


STRATEGIES = {"group": ByBloodGroup, "city": ByCity, "urgency": ByUrgency}
