"""The main logic: everything that can happen to a blood request.

The commands in patterns/command.py call these methods, and the methods use the
other design patterns to do the work.
"""
import threading
from datetime import date, datetime, time, timedelta

from .constants import (BLOOD_GROUPS, CITIES, DAYS_AHEAD, DONATION_GAP_DAYS,
                        DONATION_HOURS, URGENCY)
from .mail import Outbox
from .models import BloodRequest
from .patterns.adapter import EmailAdapter, MailService, SmsAdapter, SmsGateway
from .patterns.chain import eligibility_chain
from .patterns.factory import UserFactory
from .patterns.state import InvalidAction
from .patterns.strategy import STRATEGIES


def time_now():
    """The current time as text, for example 2026-01-31T14:05."""
    return datetime.now().isoformat(timespec="minutes")


def free_slots():
    """The times a donor can pick, as (day, [times]). Hours that have passed are left out."""
    now = datetime.now()
    days = []
    for ahead in range(DAYS_AHEAD):
        day = now.date() + timedelta(days=ahead)
        times = [datetime.combine(day, time(hour)) for hour in DONATION_HOURS]
        times = [moment.isoformat(timespec="minutes") for moment in times if moment > now]
        if times:
            days.append((day, times))
    return days


class RequestManager:
    def __init__(self, db):
        self.db = db
        self.outbox = Outbox()  # real emails wait here until the page is done
        # Every alert goes out through both of these channels
        self.senders = [SmsAdapter(SmsGateway(db)),
                        EmailAdapter(MailService(db, self.outbox))]
        # Only one request may change at a time, so two donors cannot both accept it
        self.write_lock = threading.Lock()

    # ---------- Users ----------

    def user(self, user_id):
        """Finds one user, or returns None."""
        row = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        if row is None:
            return None
        return self._to_user(row)

    def _to_user(self, row):
        """Turns a database row into a Donor, Hospital or Admin object."""
        data = dict(row)
        data.pop("password", None)  # the rest of the app never needs the password
        role = data.pop("role")
        factory = UserFactory.for_role(role)
        return factory.create(**data)

    def donors(self):
        """Every donor in the database."""
        rows = self.db.query("SELECT * FROM users WHERE role='donor'")
        return [self._to_user(row) for row in rows]

    # ---------- Loading and saving requests ----------

    def get(self, request_id):
        """Finds one request, or raises an error."""
        row = self.db.one("SELECT * FROM requests WHERE id=?", (request_id,))
        if row is None:
            raise InvalidAction("Request not found")
        donors = self.db.query("SELECT donor_id, done FROM donations WHERE request_id=?",
                               (request_id,))
        return BloodRequest(**dict(row),
                            waiting=[d["donor_id"] for d in donors if not d["done"]],
                            donated=[d["donor_id"] for d in donors if d["done"]])

    def _save(self, request):
        """Stores the new state. Only works when the request is still as it was loaded.
        Online, several copies of the site can run at once, and the lock only guards
        one of them. So call this first, before saving anything else."""
        changed = self.db.change(
            "UPDATE requests SET state=?, version=version+1 WHERE id=? AND version=?",
            (request.state, request.id, request.version))
        if not changed:
            raise InvalidAction("Someone else just changed this request. Please try again.")
        request.version += 1

    # ---------- Sending messages ----------

    def _send(self, users, message, request=None):
        """Sends a message to each user, by SMS and email."""
        for user in users:
            for sender in self.senders:
                sender.send(user, message, request.id if request else None)

    def _tell(self, request, *donor_ids, start=""):
        """Tells the hospital, the person who asked and these donors about a change."""
        people = []
        for user_id in (request.hospital_id, request.requester_id, *donor_ids):
            user = self.user(user_id) if user_id else None  # most have no requester
            if user:
                people.append(user)
        self._send(people, start + request.status_message(), request)

    # ---------- Checks ----------

    @staticmethod
    def _check(blood_group, city, urgency, units):
        """Stops a request that has a missing or impossible value."""
        valid = (blood_group in BLOOD_GROUPS
                 and city in CITIES
                 and urgency in URGENCY
                 and 1 <= units <= 10)
        if not valid:
            raise InvalidAction("Invalid request details")

    def _own(self, request_id, user):
        """Finds a request, but only for its own hospital or an admin."""
        request = self.get(request_id)
        if user.role != "admin" and request.hospital_id != user.id:
            raise InvalidAction("This is not your request")
        return request

    def _has_pending(self, requester_id):
        """True when this donor already has a request waiting for a hospital."""
        return self.db.one(
            "SELECT 1 FROM requests WHERE requester_id=? AND state='Pending'",
            (requester_id,)) is not None

    # ---------- Finding and alerting donors ----------

    def find_donors(self, request, strategy):
        """The donors who should be alerted, best match first."""
        # Step 1 (Chain of Responsibility): keep only the eligible donors
        chain = eligibility_chain()
        eligible = []
        for donor in self.donors():
            reason = chain.check(donor, request)
            if reason is None:
                eligible.append(donor)
        # Step 2 (Strategy): keep compatible blood and put the donors in order
        chosen_strategy = STRATEGIES[strategy]()
        return chosen_strategy.match(eligible, request)

    def _alert_donors(self, request, strategy):
        """Finds donors, remembers who they are and alerts them."""
        matched = self.find_donors(request, strategy)
        for donor in matched:
            self.db.execute("INSERT INTO matches VALUES(?,?)", (request.id, donor.id))
        self._send(matched, self._need(request), request)
        return matched

    @staticmethod
    def _need(request):
        """The alert that donors get."""
        return (f"{request.urgency} need: {request.units - request.found} unit(s) of "
                f"{request.blood_group} in {request.city}. Open LifeLink to help.")

    def _alert_again(self, request, dropped_id):
        """A donor dropped out, so ask the others who were alerted and can still help."""
        chain = eligibility_chain()
        rows = self.db.query("SELECT donor_id FROM matches WHERE request_id=?", (request.id,))
        busy = {dropped_id, *request.waiting, *request.donated}
        others = [self.user(row["donor_id"]) for row in rows if row["donor_id"] not in busy]
        self._send([donor for donor in others if chain.check(donor, request) is None],
                   self._need(request), request)

    # ---------- Step 1: a request is made ----------

    def create(self, hospital, blood_group, city, urgency, units, strategy="urgency"):
        """A hospital posts a request. Donors are alerted straight away."""
        if not hospital.verified:
            raise InvalidAction("An admin must verify your hospital first")
        self._check(blood_group, city, urgency, units)
        if strategy not in STRATEGIES:
            raise InvalidAction("Invalid request details")

        request_id = self.db.execute(
            "INSERT INTO requests(hospital_id,blood_group,city,urgency,units,state,created)"
            " VALUES(?,?,?,?,?,'Open',?)",
            (hospital.id, blood_group, city, urgency, units, time_now()))
        request = self.get(request_id)
        matched = self._alert_donors(request, strategy)
        return request, matched

    def ask(self, requester, hospital_id, blood_group, urgency, units, patient):
        """A donor needs blood. The hospital must confirm before donors are alerted."""
        hospital = self.user(hospital_id)
        if not hospital or hospital.role != "hospital" or not hospital.verified:
            raise InvalidAction("Choose a verified hospital")
        self._check(blood_group, hospital.city, urgency, units)
        patient = " ".join(patient.split())  # removes extra spaces
        if not 1 <= len(patient) <= 80:
            raise InvalidAction("Enter the patient's name, up to 80 characters")

        with self.write_lock:
            # One unconfirmed request at a time, so nobody can flood a hospital
            if self._has_pending(requester.id):
                raise InvalidAction("You already have a request waiting for a hospital. "
                                    "Withdraw it first to ask again.")
            request_id = self.db.execute(
                "INSERT INTO requests(hospital_id,blood_group,city,urgency,units,state,"
                "created,requester_id,patient) VALUES(?,?,?,?,?,'Pending',?,?,?)",
                (hospital.id, blood_group, hospital.city, urgency, units,
                 time_now(), requester.id, patient))

        # Tell only the hospital. Donors hear about it after the hospital confirms.
        request = self.get(request_id)
        message = (f"{requester.name} asked for {units} unit(s) of {blood_group} for a "
                   f"patient at your hospital ({urgency}). "
                   f"Check request #{request_id} and confirm it.")
        self._send([hospital], message, request)
        return request

    def confirm(self, request_id, hospital):
        """The hospital says a donor's request is real, so donors can be alerted."""
        with self.write_lock:
            request = self.get(request_id)
            if request.hospital_id != hospital.id:
                raise InvalidAction("This is not your request")
            if not hospital.verified:
                raise InvalidAction("An admin must verify your hospital first")
            request.confirm()
            self._save(request)
            self._tell(request)
            return self._alert_donors(request, "urgency")

    # accept, fulfil and cancel return what they changed, so it can be undone

    # ---------- Step 2: a donor accepts ----------

    def accept(self, request_id, donor):
        """A donor who was alerted agrees to donate."""
        with self.write_lock:
            was_alerted = self.db.one(
                "SELECT 1 FROM matches WHERE request_id=? AND donor_id=?",
                (request_id, donor.id))
            if not was_alerted:
                raise InvalidAction("You were not matched to this request")
            request = self.get(request_id)
            # Check again: things may have changed since the alert was sent
            reason = eligibility_chain().check(donor, request)
            if reason:
                raise InvalidAction(reason)
            before = request.state
            request.accept(donor.id)
            self._save(request)
            self.db.execute("INSERT INTO donations(request_id,donor_id) VALUES(?,?)",
                            (request_id, donor.id))
            self._tell(request, donor.id)
            return dict(action="accept", before=before, donor=donor.id, version=request.version)

    def pick_time(self, request_id, donor, slot):
        """A donor who accepted says when they will come."""
        with self.write_lock:
            request = self.get(request_id)
            if request.state not in ("Open", "Matched") or donor.id not in request.waiting:
                raise InvalidAction("You have no donation waiting on this request")
            if not any(slot in times for _, times in free_slots()):
                raise InvalidAction("Choose a time from the list")
            self.db.execute("UPDATE donations SET slot=? WHERE request_id=? AND donor_id=?",
                            (slot, request_id, donor.id))
            when = datetime.fromisoformat(slot).strftime("%d %b %Y, %H:%M")
            self._send([self.user(request.hospital_id)],
                       f"{donor.name} plans to come on {when} (request #{request_id}).", request)

    def drop(self, request_id, user, donor_id):
        """A donor who accepted cannot come, so their unit needs someone else."""
        with self.write_lock:
            request = self.get(request_id)
            if user.id != donor_id:  # donors may only take themselves off
                request = self._own(request_id, user)
            request.drop(donor_id)
            self._save(request)
            self.db.execute("DELETE FROM donations WHERE request_id=? AND donor_id=?",
                            (request_id, donor_id))
            self._tell(request, donor_id, start="A donor cannot come. ")
            self._alert_again(request, donor_id)

    # ---------- Step 3: the request ends ----------

    def fulfil(self, request_id, user, donor_id=None):
        """One donor has donated. It is added to the donor's record."""
        with self.write_lock:
            request = self._own(request_id, user)
            if donor_id is None and len(request.waiting) == 1:
                donor_id = request.waiting[0]  # nobody else it could be
            before = request.state
            request.fulfil(donor_id)
            self._save(request)
            self.db.execute("UPDATE donations SET done=1 WHERE request_id=? AND donor_id=?",
                            (request_id, donor_id))
            old_date = self.db.one("SELECT last_donation FROM users WHERE id=?",
                                   (donor_id,))["last_donation"]
            self.db.execute("UPDATE users SET donations=donations+1, last_donation=? "
                            "WHERE id=?", (date.today().isoformat(), donor_id))
            self._tell(request, donor_id)
            return dict(action="fulfil", before=before, donor=donor_id,
                        last_donation=old_date, version=request.version)

    def cancel(self, request_id, user):
        """Closes a request without a donation."""
        with self.write_lock:
            request = self.get(request_id)
            # The person who asked may withdraw. Anyone else must own the request.
            if user.id != request.requester_id:
                request = self._own(request_id, user)
            before = request.state
            request.cancel()
            self._save(request)
            self._tell(request, *request.waiting)
            return dict(action="cancel", before=before, version=request.version)

    # ---------- Undo ----------

    def restore(self, request_id, change):
        """Puts a request back to how it was before accept, fulfil or cancel."""
        donor_id = change.get("donor")
        with self.write_lock:
            request = self.get(request_id)
            if request.version != change["version"]:
                raise InvalidAction("This request has changed since then")
            if change["before"] == "Pending" and self._has_pending(request.requester_id):
                raise InvalidAction("There is already a newer request waiting for a hospital")
            request.restore(change["before"])
            self._save(request)
            if change["action"] == "accept":
                self.db.execute("DELETE FROM donations WHERE request_id=? AND donor_id=?",
                                (request_id, donor_id))
            elif change["action"] == "fulfil":
                self.db.execute("UPDATE donations SET done=0 WHERE request_id=? AND donor_id=?",
                                (request_id, donor_id))
                # Take the donation off the donor's record again
                self.db.execute("UPDATE users SET donations=donations-1, last_donation=? "
                                "WHERE id=?", (change["last_donation"], donor_id))
            request = self.get(request_id)  # with the donors as they are now
            people = {*request.waiting, donor_id} - {None}
            self._tell(request, *people, start="The last action was undone. ")

    # ---------- Reminders ----------

    def remind_rested(self, donor_id=None):
        """Tells donors that their rest is over. Every donation is reminded about once.
        Runs once a day for everyone, and for one donor when they open LifeLink."""
        today = date.today()
        newest = (today - timedelta(days=DONATION_GAP_DAYS)).isoformat()
        # Two weeks, so a day that was missed is caught up, but old news is not sent
        oldest = (today - timedelta(days=DONATION_GAP_DAYS + 14)).isoformat()
        sql = ("SELECT id, last_donation FROM users WHERE role='donor' AND available=1 "
               "AND last_donation BETWEEN ? AND ? AND reminded IS NOT last_donation")
        args = [oldest, newest]
        if donor_id:
            sql += " AND id=?"
            args.append(donor_id)
        count = 0
        for row in self.db.query(sql, args):
            # Only one copy of the site can mark it, so nobody gets it twice
            count += (marked := self.db.change(
                "UPDATE users SET reminded=? WHERE id=? AND reminded IS NOT ?",
                (row["last_donation"], row["id"], row["last_donation"])))
            if marked:
                self._send([self.user(row["id"])],
                           "Your rest is over: you can donate blood again. Thank you for "
                           "helping. We will alert you when a patient needs you.")
        return count
