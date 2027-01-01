"""STRATEGY pattern: interchangeable ways to choose and order donors.

The hospital picks one on the request form. Every strategy starts from donors
with compatible blood, and then ranks them in its own way.

WHO PLAYS WHICH ROLE
    Strategy             (the common parent)  MatchingStrategy
    Concrete strategies  (the choices)        ByBloodGroup, ByCity, ByUrgency
    Context              (uses one of them)   RequestManager.find_donors() in manager.py
"""
from abc import ABC, abstractmethod

from ..constants import COMPATIBLE
from .chain import distance_km


class MatchingStrategy(ABC):
    """STRATEGY. match() is the same for all, so no strategy can skip the blood check.
    Only rank() differs."""
    label = ""  # the name shown on the request form

    def match(self, donors, request):
        """Removes incompatible donors, then ranks the rest."""
        allowed_groups = COMPATIBLE[request.blood_group]
        safe = [donor for donor in donors if donor.blood_group in allowed_groups]
        return self.rank(safe, request)

    @abstractmethod
    def rank(self, donors, request):
        """Each strategy writes its own version of this."""


# In the sort keys below, False comes before True. So "is a different group"
# puts donors with exactly the patient's group first.

class ByBloodGroup(MatchingStrategy):
    """STRATEGY A. The patient's exact group first, then the nearest."""
    label = "Exact blood group first"

    def rank(self, donors, request):
        def order(donor):
            different_group = donor.blood_group != request.blood_group
            return different_group, distance_km(donor.city, request.city)
        return sorted(donors, key=order)


class ByCity(MatchingStrategy):
    """STRATEGY B. Only donors in the same city, with the exact group first."""
    label = "Same city only"

    def rank(self, donors, request):
        def order(donor):
            return donor.blood_group != request.blood_group
        local = [donor for donor in donors if donor.city == request.city]
        return sorted(local, key=order)


class ByUrgency(MatchingStrategy):
    """STRATEGY C. The nearest first. Critical alerts everyone, Normal only the closest five."""
    label = "Urgency based"

    def rank(self, donors, request):
        def order(donor):
            different_group = donor.blood_group != request.blood_group
            return distance_km(donor.city, request.city), different_group
        ranked = sorted(donors, key=order)
        if request.urgency == "Critical":
            return ranked
        return ranked[:5]


# The value sent by the form -> the strategy to use
STRATEGIES = {"group": ByBloodGroup, "city": ByCity, "urgency": ByUrgency}
