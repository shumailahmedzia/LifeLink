"""CHAIN OF RESPONSIBILITY: a donor passes each check or is rejected."""
from datetime import date
from math import asin, cos, radians, sin, sqrt

from ..constants import CITIES, DONATION_GAP_DAYS


def distance_km(a, b):
    (lat1, lon1), (lat2, lon2) = CITIES[a], CITIES[b]
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    h = (sin(dlat / 2) ** 2
         + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2)
    return 12742 * asin(sqrt(h))


class Handler:
    def __init__(self, next_handler=None):
        self.next = next_handler

    def check(self, donor, request):
        """Returns None when eligible, otherwise the reason."""
        reason = self.reason(donor, request)
        if reason or not self.next:
            return reason
        return self.next.check(donor, request)

    def reason(self, donor, request):
        raise NotImplementedError


class AvailabilityCheck(Handler):
    def reason(self, donor, request):
        return None if donor.available else "Marked as unavailable"


class LastDonationCheck(Handler):
    def reason(self, donor, request):
        last = donor.last_donation
        if last and (date.today() - last).days < DONATION_GAP_DAYS:
            return "Donated too recently"
        return None


class DistanceCheck(Handler):
    LIMITS = {"Normal": 200, "Critical": 1500}

    def reason(self, donor, request):
        if distance_km(donor.city, request.city) > self.LIMITS[request.urgency]:
            return "Too far away"
        return None


def eligibility_chain():
    return AvailabilityCheck(LastDonationCheck(DistanceCheck()))
