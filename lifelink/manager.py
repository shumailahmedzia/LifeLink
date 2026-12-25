"""SINGLETON: one RequestManager coordinates every request in the app."""
import threading
from datetime import date, datetime

from .constants import BLOOD_GROUPS, CITIES, URGENCY
from .models import BloodRequest
from .patterns.adapter import EmailAdapter, MailService, SmsAdapter, SmsGateway
from .patterns.chain import eligibility_chain
from .patterns.factory import UserFactory
from .patterns.observer import NotificationObserver
from .patterns.state import InvalidAction
from .patterns.strategy import STRATEGIES


class RequestManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, db=None):
        if db is None:
            return
        self.db = db
        self.senders = [SmsAdapter(SmsGateway(db)), EmailAdapter(MailService(db))]
        self.write_lock = threading.Lock()

    # ---- users ----
    def user(self, user_id):
        row = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        return self._to_user(row) if row else None

    def _to_user(self, row):
        data = dict(row)
        data.pop("password", None)
        return UserFactory.for_role(data.pop("role")).create(**data)

    def donors(self):
        return [self._to_user(r) for r in
                self.db.query("SELECT * FROM users WHERE role='donor'")]

    # ---- requests ----
    def _load(self, row):
        request = BloodRequest(**dict(row))
        ids = [request.hospital_id]
        if request.donor_id:
            ids.append(request.donor_id)
        for uid in ids:
            user = self.user(uid)
            if user:
                request.attach(NotificationObserver(user, self.senders))
        return request

    def get(self, request_id):
        row = self.db.one("SELECT * FROM requests WHERE id=?", (request_id,))
        if not row:
            raise InvalidAction("Request not found")
        return self._load(row)

    def create(self, hospital, blood_group, city, urgency, units, strategy="urgency"):
        if not hospital.verified:
            raise InvalidAction("An admin must verify your hospital first")
        if (blood_group not in BLOOD_GROUPS or city not in CITIES
                or urgency not in URGENCY or strategy not in STRATEGIES
                or not 1 <= units <= 10):
            raise InvalidAction("Invalid request details")
        rid = self.db.execute(
            "INSERT INTO requests(hospital_id,blood_group,city,urgency,units,state,created)"
            " VALUES(?,?,?,?,?,'Open',?)",
            (hospital.id, blood_group, city, urgency, units,
             datetime.now().isoformat(timespec="minutes")))
        request = self.get(rid)
        matched = self.find_donors(request, strategy)
        request.detach_all()  # the hospital does not need the new-need alert
        for donor in matched:
            self.db.execute("INSERT INTO matches VALUES(?,?)", (rid, donor.id))
            request.attach(NotificationObserver(donor, self.senders))
        request.notify(f"{urgency} need: {units} unit(s) of {blood_group} in {city}. "
                       "Open LifeLink to help.")
        return request, matched

    def find_donors(self, request, strategy):
        chain = eligibility_chain()
        eligible = [d for d in self.donors() if chain.check(d, request) is None]
        return STRATEGIES[strategy]().match(eligible, request)

    def _save(self, request):
        self.db.execute("UPDATE requests SET state=?, donor_id=? WHERE id=?",
                        (request.state, request.donor_id, request.id))

    def accept(self, request_id, donor):
        with self.write_lock:
            if not self.db.one("SELECT 1 FROM matches WHERE request_id=? AND donor_id=?",
                               (request_id, donor.id)):
                raise InvalidAction("You were not matched to this request")
            request = self.get(request_id)
            reason = eligibility_chain().check(donor, request)
            if reason:
                raise InvalidAction(reason)
            request.attach(NotificationObserver(donor, self.senders))
            request.accept(donor.id)
            self._save(request)

    def _own(self, request_id, user):
        request = self.get(request_id)
        if user.role != "admin" and request.hospital_id != user.id:
            raise InvalidAction("This is not your request")
        return request

    def fulfil(self, request_id, user):
        with self.write_lock:
            request = self._own(request_id, user)
            request.fulfil()
            self._save(request)
            self.db.execute("UPDATE users SET donations=donations+1, last_donation=? "
                            "WHERE id=?", (date.today().isoformat(), request.donor_id))

    def cancel(self, request_id, user):
        with self.write_lock:
            request = self._own(request_id, user)
            request.cancel()
            self._save(request)
