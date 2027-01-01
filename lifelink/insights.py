"""Works out the numbers shown on the dashboards, reports, leaderboard and preview.

The Insights class only reads from the database.
"""
from collections import Counter
from datetime import date, datetime, timedelta

from .constants import (BLOOD_GROUPS, CITIES, COMPATIBLE, DONATION_GAP_DAYS,
                        UNCONFIRMED)
from .models import BloodRequest
from .patterns.chain import distance_km, eligibility_chain


# Requests no hospital has vouched for are left out of every figure
POSTED = f"state NOT IN {UNCONFIRMED}"


def ready(donor):
    """True when a donor has alerts on and has rested long enough."""
    if not donor.available:
        return False
    if not donor.last_donation:
        return True  # never donated, so no need to wait
    return (date.today() - donor.last_donation).days >= DONATION_GAP_DAYS


def first_day(days):
    """The first day of a period that ends today."""
    return date.today() - timedelta(days=days - 1)


class Insights:
    """Answers questions about the data. RequestManager changes things, this class never does."""

    def __init__(self, db, manager):
        self.db = db
        self.manager = manager

    def _ready_donors(self):
        return [donor for donor in self.manager.donors() if ready(donor)]

    # ---------- Dashboards ----------

    def supply(self):
        """Per blood group: ready donors who can give to it, against units needed."""
        donors = self._ready_donors()
        rows = self.db.query("SELECT blood_group, SUM(units - (SELECT COUNT(*) FROM "
                             "donations d WHERE d.request_id=requests.id)) units "
                             "FROM requests WHERE state='Open' GROUP BY blood_group")
        units_needed = {row["blood_group"]: row["units"] for row in rows}

        result = []
        for group in BLOOD_GROUPS:
            # Donors with exactly this group, and donors who can give to it
            exact = sum(donor.blood_group == group for donor in donors)
            can_help = sum(donor.blood_group in COMPATIBLE[group] for donor in donors)
            needed = units_needed.get(group, 0)
            if can_help == 0 or can_help < needed:
                status = "critical"
            elif can_help <= needed + 2:
                status = "low"
            else:
                status = "good"
            result.append(dict(group=group, donors=exact, can_help=can_help,
                               needed=needed, status=status))

        # How full to draw each blood bag: the group with most donors is 100%
        most = max(row["can_help"] for row in result) or 1  # never divide by zero
        for row in result:
            row["level"] = round(100 * row["can_help"] / most)
        return result

    def trend(self, days=14, hospital_id=None):
        """Requests posted per day, oldest first, with empty days included."""
        start = first_day(days)
        sql = ("SELECT substr(created,1,10) day, COUNT(*) total FROM requests "
               f"WHERE {POSTED} AND created>=?")
        args = [start.isoformat()]
        if hospital_id:
            sql += " AND hospital_id=?"
            args.append(hospital_id)
        rows = self.db.query(sql + " GROUP BY day", args)
        found = {row["day"]: row["total"] for row in rows}

        # The database only returns days that had requests, so add the empty days
        result = []
        for i in range(days):
            day = start + timedelta(days=i)
            result.append(dict(date=day.isoformat(), label=day.strftime("%d %b"),
                               count=found.get(day.isoformat(), 0)))
        return result

    # ---------- Reports ----------

    def report(self, days=30, hospital_id=None):
        """Everything the Reports page shows, for requests posted in the period."""
        sql = ("SELECT r.*, h.name hospital, (SELECT COUNT(*) FROM matches m WHERE "
               "m.request_id=r.id) alerted FROM requests r JOIN users h ON "
               f"h.id=r.hospital_id WHERE r.{POSTED} AND r.created>=?")
        args = [first_day(days).isoformat()]
        if hospital_id:
            sql += " AND r.hospital_id=?"
            args.append(hospital_id)
        rows = self.db.query(sql, args)
        total = len(rows)
        states = Counter(row["state"] for row in rows)  # such as {"Open": 3, "Matched": 1}
        groups = Counter(row["blood_group"] for row in rows)
        done = states["Fulfilled"]
        closed = done + states["Cancelled"]
        alerted = sum(row["alerted"] for row in rows)
        return dict(
            days=days, total=total, closed=closed, done=done,
            units=sum(row["units"] for row in rows),
            critical=sum(row["urgency"] == "Critical" for row in rows),
            # Percent of closed requests that got blood. None if none has closed yet.
            success=round(100 * done / closed) if closed else None,
            # Average number of donors alerted for each request
            alerted=round(alerted / total, 1) if total else 0,
            states=states,
            groups=[(group, groups[group]) for group in BLOOD_GROUPS],
            cities=Counter(row["city"] for row in rows).most_common(),
            hospitals=Counter(row["hospital"] for row in rows).most_common())

    def donors_by_city(self):
        """Donors who could give today, most first. Cities without any come last."""
        found = Counter(donor.city for donor in self._ready_donors())
        pairs = [(city, found[city]) for city in CITIES]
        # Most donors first (that is why the number is negative), then A to Z
        return sorted(pairs, key=lambda pair: (-pair[1], pair[0]))

    def hospitals(self):
        """Every hospital, the ones waiting for verification first."""
        return self.db.query(
            "SELECT u.id, u.name, u.city, u.email, u.phone, u.verified, "
            "COUNT(r.id) requests, COALESCE(SUM(r.state='Fulfilled'),0) done, "
            "COALESCE(SUM(r.state IN ('Open','Matched')),0) active "
            "FROM users u LEFT JOIN requests r ON r.hospital_id=u.id "
            "WHERE u.role='hospital' GROUP BY u.id ORDER BY u.verified, u.name")

    def cities(self):
        """Per city: its position, open requests and ready donors."""
        donors = self._ready_donors()
        rows = self.db.query("SELECT city, COUNT(*) total FROM requests "
                             "WHERE state='Open' GROUP BY city")
        open_requests = {row["city"]: row["total"] for row in rows}
        return [dict(name=name, lat=lat, lon=lon, open=open_requests.get(name, 0),
                     donors=sum(donor.city == name for donor in donors))
                for name, (lat, lon) in CITIES.items()]

    def totals(self):
        """The big numbers for the whole site."""
        rows = self.db.query("SELECT state, COUNT(*) total FROM requests GROUP BY state")
        states = {row["state"]: row["total"] for row in rows}
        verified = self.db.one("SELECT COUNT(*) total FROM users WHERE "
                               "role='hospital' AND verified=1")
        donors = self.manager.donors()
        return dict(donors=len(donors),
                    ready=sum(ready(donor) for donor in donors),
                    cities=len({donor.city for donor in donors}),
                    donations=sum(donor.donations for donor in donors),
                    hospitals=verified["total"],
                    open=states.get("Open", 0),
                    matched=states.get("Matched", 0),
                    fulfilled=states.get("Fulfilled", 0),
                    cancelled=states.get("Cancelled", 0))

    # ---------- Donors ----------

    def leaderboard(self):
        """Donors by donations. Equal counts share a rank. No contact details."""
        donors = sorted(self.manager.donors(),
                        key=lambda donor: (-donor.donations, donor.name))
        counts = [donor.donations for donor in donors]
        # index() finds the first donor with the same count, so equal counts
        # get the same rank: 1, 2, 2, 4
        return [dict(id=donor.id, rank=counts.index(donor.donations) + 1,
                     name=donor.name, city=donor.city, group=donor.blood_group,
                     donations=donor.donations, badge=donor.badge)
                for donor in donors]

    def candidates(self, row):
        """Donors alerted for a request, nearest first. A phone number is shown only
        for a donor who accepted and has not donated yet."""
        rows = self.db.query("SELECT u.id, u.name, u.blood_group, u.city, u.donations, "
                             "u.phone, d.done, d.slot FROM matches m "
                             "JOIN users u ON u.id=m.donor_id LEFT JOIN donations d ON "
                             "d.request_id=m.request_id AND d.donor_id=u.id "
                             "WHERE m.request_id=?", (row["id"],))
        active = row["state"] in ("Open", "Matched")
        result = [dict(name=donor["name"], group=donor["blood_group"], city=donor["city"],
                       donations=donor["donations"],
                       id=donor["id"], accepted=donor["done"] is not None,
                       done=donor["done"] == 1, slot=donor["slot"],
                       phone=donor["phone"] if active and donor["done"] == 0 else None,
                       km=round(distance_km(donor["city"], row["city"])))
                  for donor in rows]
        # Donors who accepted come first, then the nearest
        return sorted(result, key=lambda donor: (not donor["accepted"], donor["km"]))

    def preview(self, hospital, group, city, urgency, strategy):
        """Who would be alerted if this request were posted. Saves nothing."""
        # A request that exists only in memory
        draft = BloodRequest(0, hospital.id, group, city, urgency, 1)

        # Count why compatible donors were rejected, such as {"Too far away": 4}
        chain = eligibility_chain()
        rejected = {}
        for donor in self.manager.donors():
            if donor.blood_group not in COMPATIBLE[group]:
                continue
            reason = chain.check(donor, draft)
            if reason:
                rejected[reason] = rejected.get(reason, 0) + 1

        # The same search that a real request uses, so the preview is always right
        matched = self.manager.find_donors(draft, strategy)
        donors = [dict(name=donor.name, group=donor.blood_group, city=donor.city,
                       km=round(distance_km(donor.city, city)))
                  for donor in matched]
        return dict(count=len(matched), rejected=rejected, donors=donors)
