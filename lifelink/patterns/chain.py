"""CHAIN OF RESPONSIBILITY pattern: a donor must pass a line of checks.

Each check either rejects the donor with a reason, or passes the donor on to
the next check. A donor who gets through all of them is eligible.

    RequesterCheck -> AvailabilityCheck -> LastDonationCheck -> DistanceCheck -> eligible

WHO PLAYS WHICH ROLE
    Handler            (one link)        Handler
    Concrete handlers  (the checks)      the four ...Check classes
    Client             (starts it)       find_donors(), accept() and _alert_again() in
                                         manager.py, and preview() in insights.py
"""
from datetime import date
from math import asin, cos, radians, sin, sqrt

from ..constants import CITIES, DONATION_GAP_DAYS

EARTH_DIAMETER_KM = 12742


def distance_km(a, b):
    """Straight-line distance between two cities."""
    return km_between(CITIES[a], CITIES[b])


def km_between(a, b):
    """Straight-line distance between two (latitude, longitude) points
    (the haversine formula)."""
    lat1, lon1 = a
    lat2, lon2 = b
    lat_gap = radians(lat2 - lat1)
    lon_gap = radians(lon2 - lon1)
    h = (sin(lat_gap / 2) ** 2
         + cos(radians(lat1)) * cos(radians(lat2)) * sin(lon_gap / 2) ** 2)
    return EARTH_DIAMETER_KM * asin(sqrt(h))


class Handler:
    """HANDLER. One link in the chain, which knows only the link after it.
    Each check below only has to write reason(). Passing on is done here, once."""

    def __init__(self, next_handler=None):
        self.next = next_handler

    def check(self, donor, request):
        """Returns None when the donor is eligible, otherwise the reason."""
        reason = self.reason(donor, request)
        if reason:
            return reason  # rejected here, so stop
        if self.next is None:
            return None    # that was the last check, so the donor is eligible
        return self.next.check(donor, request)

    def reason(self, donor, request):
        """Why this donor is rejected, or None. Each check writes its own version."""
        raise NotImplementedError


class RequesterCheck(Handler):
    """CHECK 1. Nobody is asked to answer their own call for help."""

    def reason(self, donor, request):
        if donor.id is not None and donor.id == request.requester_id:
            return "Asked for this blood"
        return None


class AvailabilityCheck(Handler):
    """CHECK 2. The donor must have alerts turned on."""

    def reason(self, donor, request):
        if not donor.available:
            return "Marked as unavailable"
        return None


class LastDonationCheck(Handler):
    """CHECK 3. The donor must have rested long enough since the last donation."""

    def reason(self, donor, request):
        if donor.last_donation is None:
            return None  # never donated before
        days_rested = (date.today() - donor.last_donation).days
        if days_rested < DONATION_GAP_DAYS:
            return "Donated too recently"
        return None


class DistanceCheck(Handler):
    """CHECK 4. The donor must live close enough. Critical requests reach further."""

    LIMITS = {"Normal": 200, "Critical": 1500}  # in km

    def reason(self, donor, request):
        limit = self.LIMITS[request.urgency]
        if distance_km(donor.city, request.city) > limit:
            return "Too far away"
        return None


def eligibility_chain():
    """Joins the checks and returns the first one. Built from the last link to the first,
    because each link must be given the link that comes after it."""
    distance = DistanceCheck()                      # 4th, nothing comes after it
    last_donation = LastDonationCheck(distance)     # 3rd
    availability = AvailabilityCheck(last_donation)  # 2nd
    return RequesterCheck(availability)             # 1st
