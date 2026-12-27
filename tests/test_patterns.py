"""Automated tests. Run them with: python -m unittest discover -s tests"""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from lifelink.constants import COMPATIBLE
from lifelink.db import Database
from lifelink.insights import Insights, load_sample_activity
from lifelink.models import BloodRequest
from lifelink.patterns.chain import eligibility_chain
from lifelink.patterns.factory import Donor, Hospital, UserFactory
from lifelink.patterns.state import InvalidAction
from lifelink.sample_names import DONOR_NAMES, HOSPITAL_NAMES, HOSPITALS
from seed import seed
from lifelink.patterns.strategy import ByCity, ByUrgency


# Small helpers that make a request or donor with sensible values

def request(group="A+", city="Karachi", urgency="Normal"):
    return BloodRequest(1, 1, group, city, urgency, 1)


def donor(group="A+", city="Karachi", **kw):
    return Donor(blood_group=group, city=city, **kw)


class PatternTests(unittest.TestCase):
    """Each design pattern on its own, without a database."""

    def test_factory(self):
        self.assertIsInstance(UserFactory.for_role("hospital").create(), Hospital)
        with self.assertRaises(ValueError):
            UserFactory.for_role("hacker")

    def test_state_flow(self):
        r = request()
        with self.assertRaises(InvalidAction):
            r.fulfil()
        r.accept(7)
        r.fulfil()
        self.assertEqual(r.state, "Fulfilled")
        with self.assertRaises(InvalidAction):
            r.cancel()

    def test_chain(self):
        chain = eligibility_chain()
        self.assertIsNone(chain.check(donor(), request()))
        self.assertIsNotNone(chain.check(donor(available=False), request()))
        self.assertIsNotNone(chain.check(donor(last_donation=date.today()), request()))
        self.assertIsNotNone(chain.check(donor(city="Lahore"), request()))

    def test_strategies_never_return_incompatible_blood(self):
        donors = [donor("B+"), donor("O-"), donor("A+", "Lahore")]
        for strategy in (ByCity(), ByUrgency()):
            found = strategy.match(donors, request("A+", urgency="Critical"))
            self.assertNotIn("B+", [d.blood_group for d in found])


class AppTests(unittest.TestCase):
    """The whole website. Every test gets its own empty database."""

    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.app = create_app(self.path)

    def tearDown(self):
        os.remove(self.path)

    def login(self, email):
        """Returns a browser for this user, and the token its forms need."""
        client = self.app.test_client()
        # put the user in the session directly, which is faster than the login page
        user = self.app.manager.db.one("SELECT id FROM users WHERE email=?", (email,))
        with client.session_transaction() as s:
            s["uid"] = user["id"]
        client.get("/dashboard")
        with client.session_transaction() as s:
            token = s["csrf"]
        return client, token

    def undo(self, client, token, rid=1):
        return client.post(f"/requests/{rid}/undo", data={"csrf": token})

    def test_commands_are_logged_and_undone(self):
        manager = self.app.manager
        hospital, h = self.login("hospital@demo.test")
        donor_client, d = self.login("donor@demo.test")
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "O-", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        self.undo(hospital, h)  # alerts were sent, so posting cannot be undone
        self.assertEqual(manager.get(1).state, "Open")

        donor_client.post("/requests/1/accept", data={"csrf": d})
        self.assertIn(b"Undo my last action", donor_client.get("/request/1").data)
        self.assertNotIn(b"Undo my last action", hospital.get("/request/1").data)
        self.undo(hospital, h)  # not the hospital's own action
        self.assertEqual(manager.get(1).state, "Matched")
        self.undo(donor_client, d)
        self.assertEqual((manager.get(1).state, manager.get(1).donor_id), ("Open", None))
        self.undo(donor_client, d)  # only once

        donor_client.post("/requests/1/accept", data={"csrf": d})
        me = manager.get(1).donor_id
        before = manager.user(me)
        hospital.post("/requests/1/fulfil", data={"csrf": h})
        self.assertEqual(manager.user(me).donations, before.donations + 1)
        self.undo(donor_client, d)  # no longer the last action
        self.assertEqual(manager.get(1).state, "Fulfilled")
        self.undo(hospital, h)
        after = manager.user(me)
        self.assertEqual((after.donations, after.last_donation),
                         (before.donations, before.last_donation))
        hospital.post("/requests/1/cancel", data={"csrf": h})
        self.undo(hospital, h)
        self.assertEqual((manager.get(1).state, manager.get(1).donor_id), ("Matched", me))

        log = [r["action"] for r in manager.db.query("SELECT action FROM action_log ORDER BY id")]
        self.assertEqual(log, [
            "Posted the request", "Accepted the request", "Undone: Accepted the request",
            "Accepted the request", "Marked it as completed", "Undone: Marked it as completed",
            "Closed the request", "Undone: Closed the request"])
        self.assertIn(b"Action log", hospital.get("/request/1").data)
        self.assertNotIn(b"Action log", donor_client.get("/request/1").data)

    def test_undo_expires_and_keeps_one_pending_request(self):
        manager = self.app.manager
        asker, a = self.login("donor@demo.test")
        self.ask(asker, a)
        asker.post("/requests/1/cancel", data={"csrf": a})
        self.ask(asker, a)
        self.undo(asker, a)  # would leave two unconfirmed requests
        self.assertEqual(manager.get(1).state, "Declined")
        asker.post("/requests/2/cancel", data={"csrf": a})
        with mock.patch("lifelink.patterns.command.UNDO_MINUTES", 0):
            self.undo(asker, a, 2)
        self.assertEqual(manager.get(2).state, "Declined")
        self.undo(asker, a, 2)
        self.assertEqual(manager.get(2).state, "Pending")

    def test_full_journey(self):
        hospital, h = self.login("hospital@demo.test")
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        donor_client, d = self.login("donor@demo.test")
        donor_client.post("/requests/1/accept", data={"csrf": d})
        hospital.post("/requests/1/fulfil", data={"csrf": h})
        manager = self.app.manager
        self.assertEqual(manager.get(1).state, "Fulfilled")
        self.assertIn(b"Completed", hospital.get("/request/1").data)

    def test_new_screens_and_access_control(self):
        hospital, h = self.login("hospital@demo.test")
        response = hospital.post("/requests", data={
            "csrf": h, "blood_group": "O-", "city": "Karachi",
            "urgency": "Normal", "units": "2", "strategy": "group"})
        self.assertTrue(response.location.endswith("/request/1"))
        for url in ("/dashboard", "/find", "/new", "/activity", "/profile", "/request/1"):
            self.assertEqual(hospital.get(url).status_code, 200, url)
        donor_client, _ = self.login("donor@demo.test")
        for url in ("/dashboard", "/find", "/activity", "/profile", "/request/1"):
            self.assertEqual(donor_client.get(url).status_code, 200, url)
        self.assertEqual(donor_client.get("/new").status_code, 403)
        self.assertNotIn(b"0300-", donor_client.get("/find").data)
        other, _ = self.login("donor1@demo.test")
        self.assertEqual(other.get("/request/1").status_code, 404)

    def test_pages_and_protection(self):
        client = self.app.test_client()
        for url in ("/", "/start", "/login", "/register"):
            self.assertEqual(client.get(url).status_code, 200)
        self.assertIn(b"One drop.", client.get("/").data)  # the story is the landing page
        self.assertIn(b'href="/start"', client.get("/").data)
        self.assertEqual(client.get("/story").location, "/")
        self.assertEqual(client.get("/dashboard").location, "/start")
        self.assertEqual(client.get("/as/nobody").status_code, 404)
        self.assertEqual(client.get("/dashboard").status_code, 302)
        self.assertEqual(client.post("/requests").status_code, 400)

    def test_background_requests_leave_session_alone(self):
        for url in ("/favicon.ico", "/static/css/style.css"):
            with self.app.test_client().get(url) as response:
                self.assertNotIn("Set-Cookie", response.headers)

    def test_new_features(self):
        admin, a = self.login("admin@demo.test")
        self.assertEqual(admin.post("/demo", data={"csrf": a}).status_code, 302)
        hospital, h = self.login("hospital@demo.test")
        donor_client, d = self.login("donor@demo.test")
        self.assertEqual(donor_client.post("/demo", data={"csrf": d}).status_code, 403)
        for client in (admin, hospital, donor_client):
            for url in ("/dashboard", "/find", "/activity", "/profile", "/heroes",
                        "/guide", "/api/live", "/export.csv"):
                self.assertEqual(client.get(url).status_code, 200, url)
        self.assertEqual(donor_client.get("/certificate").status_code, 200)
        self.assertEqual(hospital.get("/certificate").status_code, 403)
        self.assertNotIn(b"0300-", donor_client.get("/heroes").data)

    def test_preview_agrees_with_posting_and_saves_nothing(self):
        hospital, h = self.login("hospital@demo.test")
        query = {"group": "A+", "city": "Karachi", "urgency": "Critical",
                 "strategy": "urgency"}
        preview = hospital.get("/api/preview", query_string=query).get_json()
        db = self.app.manager.db
        self.assertIsNone(db.one("SELECT 1 FROM requests"))
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        self.assertEqual(preview["count"], db.one("SELECT COUNT(*) c FROM matches")["c"])
        query["group"] = "Z"
        self.assertEqual(hospital.get("/api/preview", query_string=query).status_code, 400)

    def test_each_role_sees_only_its_pages(self):
        clients = {r: self.login(f"{r}@demo.test")[0] for r in ("hospital", "donor", "admin")}
        allowed = {"/eligibility": ["donor"], "/reports": ["hospital", "admin"],
                   "/hospitals": ["admin"], "/ask": ["donor"], "/new": ["hospital"], "/certificate": ["donor"]}
        for url, roles in allowed.items():
            for role, client in clients.items():
                self.assertEqual(client.get(url).status_code,
                                 200 if role in roles else 403, (url, role))
                shown = f'href="{url}"'.encode() in client.get("/guide").data
                if url != "/certificate":
                    self.assertEqual(shown, role in roles, (url, role))
        self.assertNotIn(b"weigh", clients["hospital"].get("/guide").data)
        self.assertEqual(self.app.test_client().get("/eligibility").status_code, 200)

    def test_sample_data_is_added_once_and_reports_add_up(self):
        admin, a = self.login("admin@demo.test")
        db, count = self.app.manager.db, "SELECT COUNT(*) c FROM requests"
        self.assertEqual(admin.get("/reports").status_code, 200)  # empty database
        admin.post("/demo", data={"csrf": a})
        first = db.one(count)["c"]
        admin.post("/demo", data={"csrf": a})
        self.assertEqual(db.one(count)["c"], first)
        insights = Insights(db, self.app.manager)
        me = db.one("SELECT id FROM users WHERE email='hospital@demo.test'")["id"]
        for hospital in (None, me):
            for days in (7, 30, 90):
                r = insights.report(days, hospital)
                self.assertGreater(r["total"], 0)
                self.assertEqual(sum(r["states"].values()), r["total"])
                self.assertEqual(sum(n for _, n in r["groups"]), r["total"])
                self.assertEqual(sum(n for _, n in r["cities"]), r["total"])
                self.assertEqual(sum(t["count"] for t in insights.trend(days, hospital)), r["total"])
        for donor in db.query("SELECT m.request_id, u.blood_group g, r.blood_group p FROM matches m "
                              "JOIN users u ON u.id=m.donor_id JOIN requests r ON r.id=m.request_id"):
            self.assertIn(donor["g"], COMPATIBLE[donor["p"]])
        for bad in ("x", "-1", "9999"):
            self.assertEqual(admin.get("/reports?days=" + bad).status_code, 200)

    def test_admin_can_verify_and_stop_a_hospital(self):
        admin, a = self.login("admin@demo.test")
        clinic, _ = self.login("clinic@demo.test")
        hid = self.app.manager.db.one("SELECT id FROM users WHERE email='clinic@demo.test'")["id"]
        admin.post(f"/verify/{hid}", data={"csrf": a})
        self.assertTrue(self.app.manager.user(hid).verified)
        self.assertEqual(clinic.get("/dashboard").status_code, 200)
        admin.post(f"/verify/{hid}", data={"csrf": a, "stop": "1"})
        self.assertFalse(self.app.manager.user(hid).verified)

    def ask(self, client, token, **changes):
        """Sends a valid "Ask for blood" form. "changes" replaces some of its fields."""
        place = self.app.manager.db.one("SELECT id FROM users WHERE email='hospital@demo.test'")
        return client.post("/ask", data={
            "csrf": token, "blood_group": "A+", "hospital": place["id"], "units": "1",
            "urgency": "Critical", "patient": "Zed Patient", **changes})

    def test_donor_asks_and_hospital_confirms(self):
        db = self.app.manager.db
        asker, a = self.login("donor@demo.test")  # O-, so could match their own request
        hospital, h = self.login("hospital@demo.test")
        other, o = self.login("donor1@demo.test")
        self.assertTrue(self.ask(asker, a).location.endswith("/request/1"))
        # nobody is alerted, and no figure counts it, until the hospital confirms
        self.assertIsNone(db.one("SELECT 1 FROM matches"))
        self.assertEqual(Insights(db, self.app.manager).report()["total"], 0)
        self.assertEqual(other.get("/request/1").status_code, 404)
        self.assertIn(b"Confirm and alert donors", hospital.get("/request/1").data)
        for client, token in ((asker, a), (other, o)):
            self.assertEqual(client.post("/requests/1/confirm", data={"csrf": token}).status_code, 403)
        hospital.post("/requests/1/confirm", data={"csrf": h})
        self.assertEqual(self.app.manager.get(1).state, "Open")
        me = db.one("SELECT id FROM users WHERE email='donor@demo.test'")["id"]
        alerted = [r["donor_id"] for r in db.query("SELECT donor_id FROM matches")]
        self.assertTrue(alerted)
        self.assertNotIn(me, alerted)
        # donors never see who the patient is
        self.assertNotIn(b"Zed Patient", other.get("/request/1").data)
        other.post("/requests/1/cancel", data={"csrf": o})
        self.assertEqual(self.app.manager.get(1).state, "Open")
        other.post("/requests/1/accept", data={"csrf": o})
        page = asker.get("/request/1").data
        self.assertIn(b"A donor accepted", page)
        for name in DONOR_NAMES:
            self.assertNotIn(name.encode(), page)
        self.assertNotIn(b"0300-", page)
        asker.post("/requests/1/fulfil", data={"csrf": a})
        self.assertEqual(self.app.manager.get(1).state, "Matched")
        hospital.post("/requests/1/fulfil", data={"csrf": h})
        for client in (asker, hospital, self.login("admin@demo.test")[0]):
            for url in ("/dashboard", "/activity", "/request/1"):
                self.assertEqual(client.get(url).status_code, 200, url)

    def test_asking_is_limited_and_can_be_withdrawn_or_declined(self):
        db, count = self.app.manager.db, "SELECT COUNT(*) c FROM requests"
        asker, a = self.login("donor@demo.test")
        hospital, h = self.login("hospital@demo.test")
        clinic = db.one("SELECT id FROM users WHERE email='clinic@demo.test'")["id"]
        for bad in ({"hospital": clinic}, {"hospital": "x"}, {"patient": " "}, {"units": "11"},
                    {"blood_group": "Z"}, {"urgency": "x"}):
            self.ask(asker, a, **bad)
            self.assertEqual(db.one(count)["c"], 0, bad)
        self.ask(asker, a)
        self.ask(asker, a)  # one unconfirmed request at a time
        self.assertEqual(db.one(count)["c"], 1)
        admin, _ = self.login("admin@demo.test")
        for client in (asker, hospital, admin):
            for url in ("/dashboard", "/activity", "/request/1"):
                self.assertEqual(client.get(url).status_code, 200, url)
        asker.post("/requests/1/cancel", data={"csrf": a})
        self.ask(asker, a)
        hospital.post("/requests/2/cancel", data={"csrf": h})
        for rid in (1, 2):
            self.assertEqual(self.app.manager.get(rid).state, "Declined")
        hospital.post("/requests/2/confirm", data={"csrf": h})
        self.assertIsNone(db.one("SELECT 1 FROM matches"))

    def test_older_database_is_upgraded(self):
        handle, path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE requests(id INTEGER PRIMARY KEY, state TEXT)")
            con.commit()
            con.close()
            for _ in range(2):
                row = Database(path).query("PRAGMA table_info(requests)")
            self.assertLessEqual({"requester_id", "patient"}, {r["name"] for r in row})
        finally:
            os.remove(path)

    def send(self, client, url, **fields):
        """Opens a page and submits a form to it with the right token."""
        client.get("/login")
        with client.session_transaction() as s:
            fields["csrf"] = s["csrf"]
        return client.post(url, data=fields)

    def test_log_in_and_out(self):
        client = self.app.test_client()
        for email, password in (("donor@demo.test", "wrong"), ("nobody@demo.test", "demo123")):
            reply = self.send(client, "/login", email=email, password=password)
            self.assertIn(b"Wrong email or password", reply.data)
            self.assertEqual(client.get("/dashboard").status_code, 302)
        reply = self.send(client, "/login", email=" Donor@demo.test ", password="demo123")
        self.assertEqual(reply.location, "/dashboard")
        self.assertIn(b"Hello, Demo Donor", client.get("/dashboard").data)
        self.send(client, "/logout")
        self.assertEqual(client.get("/dashboard").status_code, 302)

    def test_sign_up(self):
        db = self.app.manager.db
        good = dict(role="donor", name="New Person", email="new@demo.test",
                    password="secret1", city="Lahore", blood_group="B+")
        client = self.app.test_client()
        for bad in ({"role": "admin"}, {"password": "short"}, {"city": "X"}, {"name": " "},
                    {"blood_group": "Z"}, {"email": "donor@demo.test"}):
            self.assertEqual(self.send(client, "/register", **{**good, **bad}).status_code, 200)
            self.assertIsNone(db.one("SELECT 1 FROM users WHERE name='New Person'"), bad)
        self.assertEqual(self.send(client, "/register", **good).location, "/dashboard")
        self.assertIn(b"Hello, New Person", client.get("/dashboard").data)
        row = db.one("SELECT * FROM users WHERE email='new@demo.test'")
        self.assertNotIn("secret1", row["password"])
        # a new hospital must wait for the admin
        other = self.app.test_client()
        self.send(other, "/register", **{**good, "role": "hospital", "email": "h@demo.test"})
        self.assertIn(b"Waiting for verification", other.get("/dashboard").data)

    def test_alert_opens_its_request(self):
        hospital, h = self.login("hospital@demo.test")
        first, f = self.login("donor@demo.test")
        second, _ = self.login("donor1@demo.test")
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})

        def newest(client):
            return "/alert/%d" % client.get("/api/live").get_json()["inbox"][0]["id"]

        # sent by SMS and email, but shown once
        self.assertEqual(len(second.get("/api/live").get_json()["inbox"]), 1)
        alert = newest(second)
        self.assertEqual(second.get(alert).location, "/request/1")
        self.assertEqual(first.get(alert).status_code, 404)  # someone else's alert
        first.post("/requests/1/accept", data={"csrf": f})
        self.assertEqual(hospital.get(newest(hospital)).location, "/request/1")
        # too late for the second donor: a friendly message, not an error page
        reply = second.get(alert, follow_redirects=True)
        self.assertEqual(reply.status_code, 200)
        self.assertIn(b"no longer needs you", reply.data)

    def test_old_alerts_are_linked_to_their_request(self):
        handle, path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            db = Database(path)
            db.execute("ALTER TABLE inbox DROP COLUMN request_id")  # as it was before
            for group in ("A-", "B+", "B+"):
                rid = db.execute("INSERT INTO requests(hospital_id,blood_group,city,urgency,"
                                 "units,state,created) VALUES(1,?,'Karachi','Normal',1,'Open','')",
                                 (group,))
                db.execute("INSERT INTO matches VALUES(?,7)", (rid,))
            for text in ("LifeLink alert: Normal need: 1 unit(s) of A- in Karachi. Open",
                         "Request #2 (B+, Karachi) is now: Donor found",
                         "Normal need: 1 unit(s) of B+ in Karachi. Open"):  # could be 2 or 3
                db.execute("INSERT INTO inbox(user_id,message) VALUES(7,?)", (text,))
            found = Database(path).query("SELECT request_id FROM inbox ORDER BY id")
            self.assertEqual([r["request_id"] for r in found], [1, 2, None])
        finally:
            os.remove(path)

    def test_older_sample_donors_get_names(self):
        db = self.app.manager.db
        db.execute("UPDATE users SET name='Sample Donor 1' WHERE email='donor1@demo.test'")
        db.execute("UPDATE users SET name='Sample Donor 2' WHERE email='donor@demo.test'")
        seed(db)
        names = {r["email"]: r["name"] for r in db.query("SELECT email, name FROM users")}
        self.assertEqual(names["donor1@demo.test"], DONOR_NAMES[0])
        self.assertEqual(names["donor@demo.test"], "Sample Donor 2")  # not one of the 50

    def test_older_sample_hospitals_get_names(self):
        db = self.app.manager.db
        db.execute("UPDATE users SET name='Demo City Hospital' WHERE email='hospital@demo.test'")
        db.execute("UPDATE users SET name='My own name' WHERE email='clinic@demo.test'")
        seed(db)
        def count():
            return db.one("SELECT COUNT(*) c FROM users WHERE role='hospital'")["c"]
        names = {r["email"]: r["name"] for r in db.query("SELECT email, name FROM users")}
        self.assertEqual(names["hospital@demo.test"], HOSPITAL_NAMES["hospital@demo.test"])
        self.assertEqual(names["clinic@demo.test"], "My own name")  # changed by the user
        self.assertEqual(count(), 2)  # no sample data, so nothing is added
        load_sample_activity(db, self.app.manager)
        seed(db)
        self.assertEqual(count(), len(HOSPITALS))  # added once, not twice

    def test_hospital_sees_why_a_donor_is_not_ready(self):
        db = self.app.manager.db
        db.execute("UPDATE users SET last_donation=? WHERE email='donor1@demo.test'",
                   (date.today().isoformat(),))
        db.execute("UPDATE users SET available=0 WHERE email='donor2@demo.test'")
        hospital, _ = self.login("hospital@demo.test")
        page = hospital.get("/find").data
        self.assertIn(b"Resting until", page)
        self.assertIn(b"Alerts turned off", page)
        # other donors see only the donors who are ready
        page = self.login("donor@demo.test")[0].get("/find").data
        for hidden in (b"Resting until", b"Alerts turned off", DONOR_NAMES[0].encode()):
            self.assertNotIn(hidden, page)

    def test_account_switcher(self):
        client = self.app.test_client()
        for key, name in (("hospital", HOSPITAL_NAMES["hospital@demo.test"].encode()), ("donor", b"Demo Donor"),
                          ("admin", b"Administration"), ("clinic", HOSPITAL_NAMES["clinic@demo.test"].encode())):
            page = client.get("/as/" + key, follow_redirects=True)
            self.assertEqual(page.status_code, 200)
            self.assertIn(name, page.data)


if __name__ == "__main__":
    unittest.main()
