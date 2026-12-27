"""The main logic: everything that can happen to a blood request.

The commands in patterns/command.py call these methods, and the methods use the
other design patterns to do the work.
"""
import threading
from datetime import date, datetime

from .constants import BLOOD_GROUPS, CITIES, URGENCY
from .models import BloodRequest
from .patterns.adapter import EmailAdapter, MailService, SmsAdapter, SmsGateway
from .patterns.chain import eligibility_chain
from .patterns.factory import UserFactory
from .patterns.state import InvalidAction
from .patterns.strategy import STRATEGIES


def time_now():
    """The current time as text, for example 2026-01-31T14:05."""
    return datetime.now().isoformat(timespec="minutes")


class RequestManager:
    def __init__(self, db):
        self.db = db
        # Every alert goes out through both of these channels
        self.senders = [SmsAdapter(SmsGateway(db)), EmailAdapter(MailService(db))]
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
        request = BloodRequest(**dict(row))
        request.loaded = (request.state, request.donor_id)  # see _save
        return request

    def _save(self, request):
        """Stores the new state, and the donor if there is one. Only works when the
        request is still as it was loaded. Online, several copies of the site can run
        at once, and the lock only guards one of them."""
        changed = self.db.change(
            "UPDATE requests SET state=?, donor_id=? WHERE id=? AND state=? AND donor_id IS ?",
            (request.state, request.donor_id, request.id, *request.loaded))
        if not changed:
            raise InvalidAction("Someone else just changed this request. Please try again.")
        request.loaded = (request.state, request.donor_id)

    # ---------- Sending messages ----------

    def _send(self, users, message, request):
        """Sends a message about a request to each user, by SMS and email."""
        for user in users:
            for sender in self.senders:
                sender.send(user, message, request.id)

    def _people(self, request):
        """Everyone who should hear about changes to this request."""
        people = []
        for user_id in (request.hospital_id, request.requester_id, request.donor_id):
            # There may be no donor yet, and most requests have no requester
            user = self.user(user_id) if user_id else None
            if user:
                people.append(user)
        return people

    def _save_and_tell(self, request):
        """Stores a change, then tells everyone who is involved."""
        self._save(request)
        self._send(self._people(request), request.status_message(), request)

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
        self._send(matched, f"{request.urgency} need: {request.units} unit(s) of "
                            f"{request.blood_group} in {request.city}. "
                            "Open LifeLink to help.", request)
        return matched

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
            self._save_and_tell(request)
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
            before = (request.state, request.donor_id)
            request.accept(donor.id)
            self._save_and_tell(request)
            return dict(before=before, after=request.state)

    # ---------- Step 3: the request ends ----------

    def fulfil(self, request_id, user):
        """The donation happened. It is added to the donor's record."""
        with self.write_lock:
            request = self._own(request_id, user)
            before = (request.state, request.donor_id)
            request.fulfil()
            self._save_and_tell(request)
            old_date = self.db.one("SELECT last_donation FROM users WHERE id=?",
                                   (request.donor_id,))["last_donation"]
            self.db.execute("UPDATE users SET donations=donations+1, last_donation=? "
                            "WHERE id=?", (date.today().isoformat(), request.donor_id))
            return dict(before=before, after=request.state, last_donation=old_date)

    def cancel(self, request_id, user):
        """Closes a request without a donation."""
        with self.write_lock:
            request = self.get(request_id)
            # The person who asked may withdraw. Anyone else must own the request.
            if user.id != request.requester_id:
                request = self._own(request_id, user)
            before = (request.state, request.donor_id)
            request.cancel()
            self._save_and_tell(request)
            return dict(before=before, after=request.state)

    # ---------- Undo ----------

    def restore(self, request_id, change):
        """Puts a request back to how it was before accept, fulfil or cancel."""
        old_state, old_donor_id = change["before"]
        with self.write_lock:
            request = self.get(request_id)
            if request.state != change["after"]:
                raise InvalidAction("This request has changed since then")
            if old_state == "Pending" and self._has_pending(request.requester_id):
                raise InvalidAction("There is already a newer request waiting for a hospital")
            people = self._people(request)  # includes the donor who may now drop out
            helper_id = request.donor_id
            request.restore(old_state, old_donor_id)
            self._save(request)
            if change["after"] == "Fulfilled":
                # Take the donation off the donor's record again
                self.db.execute("UPDATE users SET donations=donations-1, last_donation=? "
                                "WHERE id=?", (change["last_donation"], helper_id))
            self._send(people, "The last action was undone. " + request.status_message(),
                       request)
