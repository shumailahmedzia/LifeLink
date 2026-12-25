"""Read-only figures for the dashboards, map, leaderboard and match preview."""
from datetime import date, datetime, timedelta

from .constants import (BLOOD_GROUPS, CITIES, COMPATIBLE, DONATION_GAP_DAYS)
from .models import BloodRequest
from .patterns.chain import distance_km, eligibility_chain


def ready(donor):
    """Available now and past the waiting period."""
    rested = (not donor.last_donation
              or (date.today() - donor.last_donation).days >= DONATION_GAP_DAYS)
    return donor.available and rested


class Insights:
    def __init__(self, db, manager):
        self.db, self.manager = db, manager

    def supply(self):
        """Per blood group: ready donors who can give to it, against units needed."""
        donors = [d for d in self.manager.donors() if ready(d)]
        need = {r["blood_group"]: r["units"] for r in self.db.query(
            "SELECT blood_group, SUM(units) units FROM requests WHERE state='Open' "
            "GROUP BY blood_group")}
        result = []
        for group in BLOOD_GROUPS:
            exact = sum(d.blood_group == group for d in donors)
            can_help = sum(d.blood_group in COMPATIBLE[group] for d in donors)
            needed = need.get(group, 0)
            status = ("critical" if can_help < needed or not can_help
                      else "low" if can_help <= needed + 2 else "good")
            result.append(dict(group=group, donors=exact, can_help=can_help,
                               needed=needed, status=status))
        most = max((r["can_help"] for r in result), default=0) or 1
        for r in result:
            r["level"] = round(100 * r["can_help"] / most)
        return result

    def trend(self, days=14, hospital_id=None):
        """Requests posted per day, oldest first, with empty days included."""
        start = date.today() - timedelta(days=days - 1)
        sql, args = "SELECT substr(created,1,10) d, COUNT(*) c FROM requests WHERE created>=?", [start.isoformat()]
        if hospital_id:
            sql += " AND hospital_id=?"
            args.append(hospital_id)
        found = {r["d"]: r["c"] for r in self.db.query(sql + " GROUP BY d", args)}
        all_days = [start + timedelta(days=i) for i in range(days)]
        return [dict(date=d.isoformat(), label=d.strftime("%d %b"),
                     count=found.get(d.isoformat(), 0)) for d in all_days]

    def cities(self):
        donors = [d for d in self.manager.donors() if ready(d)]
        need = {r["city"]: r["c"] for r in self.db.query(
            "SELECT city, COUNT(*) c FROM requests WHERE state='Open' GROUP BY city")}
        return [dict(name=name, lat=lat, lon=lon, open=need.get(name, 0),
                     donors=sum(d.city == name for d in donors))
                for name, (lat, lon) in CITIES.items()]

    def totals(self):
        states = {r["state"]: r["c"] for r in self.db.query(
            "SELECT state, COUNT(*) c FROM requests GROUP BY state")}
        donors = self.manager.donors()
        return dict(donors=len(donors), ready=sum(ready(d) for d in donors),
                    cities=len({d.city for d in donors}),
                    donations=sum(d.donations for d in donors),
                    hospitals=self.db.one("SELECT COUNT(*) c FROM users WHERE "
                                          "role='hospital' AND verified=1")["c"],
                    **{s.lower(): states.get(s, 0) for s in
                       ("Open", "Matched", "Fulfilled", "Cancelled")})

    def leaderboard(self):
        """Donors by donations. Equal counts share a rank. No contact details."""
        donors = sorted(self.manager.donors(), key=lambda d: (-d.donations, d.name))
        counts = [d.donations for d in donors]
        return [dict(id=d.id, rank=counts.index(d.donations) + 1, name=d.name,
                     city=d.city, group=d.blood_group, donations=d.donations,
                     badge=d.badge) for d in donors]

    def candidates(self, row):
        """Donors alerted for a request, nearest first. No phone numbers."""
        found = self.db.query("SELECT u.id, u.name, u.blood_group, u.city, u.donations "
                              "FROM matches m JOIN users u ON u.id=m.donor_id "
                              "WHERE m.request_id=?", (row["id"],))
        return sorted((dict(name=u["name"], group=u["blood_group"], city=u["city"],
                            donations=u["donations"], accepted=u["id"] == row["donor_id"],
                            km=round(distance_km(u["city"], row["city"]))) for u in found),
                      key=lambda c: (not c["accepted"], c["km"]))

    def preview(self, hospital, group, city, urgency, strategy):
        """Who would be alerted if this request were posted. Saves nothing."""
        draft = BloodRequest(0, hospital.id, group, city, urgency, 1)
        chain, rejected, eligible = eligibility_chain(), {}, []
        for donor in self.manager.donors():
            if donor.blood_group not in COMPATIBLE[group]:
                continue
            reason = chain.check(donor, draft)
            if reason:
                rejected[reason] = rejected.get(reason, 0) + 1
        eligible = self.manager.find_donors(draft, strategy)
        return dict(count=len(eligible), rejected=rejected, donors=[
            dict(name=d.name, group=d.blood_group, city=d.city,
                 km=round(distance_km(d.city, city))) for d in eligible])


def load_sample_activity(db, manager):
    """Adds fictional requests so charts and lists have something to show."""
    hospital = manager.user(db.one(
        "SELECT id FROM users WHERE role='hospital' AND verified=1 ORDER BY id")["id"])
    now = datetime.now()

    def ago(days):
        return (now - timedelta(days=days)).isoformat(timespec="minutes")

    helpers = db.query("SELECT id, blood_group, city FROM users WHERE role='donor' "
                       "AND name LIKE 'Sample Donor%' AND last_donation IS NULL "
                       "ORDER BY id DESC LIMIT 3")
    for days, helper in zip((11, 8, 4), helpers):
        created = ago(days)
        rid = db.execute(
            "INSERT INTO requests(hospital_id,blood_group,city,urgency,units,state,"
            "donor_id,created) VALUES(?,?,?,'Normal',1,'Fulfilled',?,?)",
            (hospital.id, helper["blood_group"], helper["city"], helper["id"], created))
        db.execute("INSERT INTO matches VALUES(?,?)", (rid, helper["id"]))
        db.execute("UPDATE users SET donations=donations+1, last_donation=? WHERE id=?",
                   (created[:10], helper["id"]))
    for days, group, city, urgency, units in (
            (6, "O-", "Karachi", "Critical", 2), (3, "B+", "Karachi", "Normal", 1),
            (2, "A+", "Lahore", "Critical", 3), (1, "AB+", "Karachi", "Normal", 2),
            (0, "O+", "Karachi", "Critical", 1)):
        made, _ = manager.create(hospital, group, city, urgency, units, "urgency")
        db.execute("UPDATE requests SET created=? WHERE id=?", (ago(days), made.id))
