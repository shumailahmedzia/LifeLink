"""Automated tests. Run them with: python -m unittest discover -s tests"""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]

import fake_turso
from lifelink.constants import COMPATIBLE
from lifelink.db import Database, open_database
from lifelink.insights import Insights
from lifelink.models import BloodRequest
from lifelink.patterns.chain import eligibility_chain
from lifelink.patterns.command import CancelRequest, CommandHistory
from lifelink.patterns.factory import Donor, Hospital, UserFactory
from lifelink.patterns.state import InvalidAction
from lifelink.patterns.strategy import ByCity, ByUrgency
from lifelink.turso import DatabaseError, TursoDatabase
from lifelink.web import create_app
from sample_data import DONOR_NAMES, load_sample_activity, seed
from seed import add_owner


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
    """The whole website. Every test gets its own database with the test accounts."""

    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.app = create_app(self.open())
        seed(self.app.manager.db)

    def open(self):
        """LIFELINK_TEST_TURSO=1 runs every test on the online database class."""
        if os.environ.get("LIFELINK_TEST_TURSO"):
            return self.open_online()
        return Database(self.path)

    def open_online(self, token=fake_turso.TOKEN):
        server, url = fake_turso.start(self.path)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return TursoDatabase(url, token)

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
        load_sample_activity(self.app.manager.db, self.app.manager)
        hospital, h = self.login("hospital@demo.test")
        donor_client, d = self.login("donor@demo.test")
        self.assertEqual(donor_client.post("/demo", data={"csrf": d}).status_code, 404)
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

    def test_reports_add_up(self):
        admin, a = self.login("admin@demo.test")
        db = self.app.manager.db
        self.assertEqual(admin.get("/reports").status_code, 200)  # empty database
        load_sample_activity(db, self.app.manager)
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

    def test_hospital_saves_its_location(self):
        db = self.app.manager.db
        hospital, h = self.login("hospital@demo.test")  # in Karachi
        donor, d = self.login("donor@demo.test")

        def save(client, token, lat, lng):
            return client.post("/location", data={"csrf": token, "lat": lat, "lng": lng}).status_code

        def saved():
            row = db.one("SELECT lat, lng FROM users WHERE email='hospital@demo.test'")
            return row["lat"], row["lng"]

        # until then, donors get the middle of the city, not marked as exact
        page = donor.get("/ask").data
        self.assertIn(b'data-lat="24.86" data-lng="67.01">', page)
        for lat, lng in (("", ""), ("x", "1"), ("nan", "nan"), ("inf", "67"), ("91", "67")):
            self.assertEqual(save(hospital, h, lat, lng), 400)
        self.assertEqual(save(hospital, h, "31.52", "74.36"), 302)  # that is Lahore
        self.assertEqual(save(donor, d, "24.89", "67.07"), 403)
        self.assertEqual(saved(), (None, None))
        self.assertIn(b"Save this location", hospital.get("/profile").data)
        self.assertEqual(save(hospital, h, "24.8921234", "67.0743"), 302)
        self.assertEqual(saved(), (24.89212, 67.0743))
        self.assertIn(b"Update location", hospital.get("/profile").data)
        self.assertIn(b'data-lat="24.89212" data-lng="67.0743" data-exact>', donor.get("/ask").data)

    def test_older_database_is_upgraded(self):
        handle, path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE requests(id INTEGER PRIMARY KEY, state TEXT)")
            con.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, role TEXT, name TEXT)")
            con.execute("INSERT INTO users VALUES(1, 'hospital', 'Old Hospital')")
            con.commit()
            con.close()
            for _ in range(2):
                db = Database(path)
            for table, new in (("requests", {"requester_id", "patient"}), ("users", {"lat", "lng"})):
                names = {r["name"] for r in db.query(f"PRAGMA table_info({table})")}
                self.assertLessEqual(new, names)
            self.assertEqual(db.one("SELECT name FROM users")["name"], "Old Hospital")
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

    def test_owner_has_three_accounts_with_one_login(self):
        db = self.app.manager.db
        add_owner(db, "me@site.test", "secret1", "Owner", "Owner Hospital", "Karachi", "O+")
        with self.assertRaises(ValueError):
            add_owner(db, "me@site.test", "secret1", "Owner", "Owner Hospital", "Karachi", "O+")
        client = self.app.test_client()
        self.send(client, "/login", email="me@site.test", password="secret1")
        self.assertIn(b"Administration", client.get("/dashboard").data)
        for role, text in (("hospital", b"Owner Hospital"), ("donor", b"Hello, Owner"),
                           ("admin", b"Administration")):
            self.assertEqual(self.send(client, "/switch", role=role).location, "/dashboard")
            self.assertIn(text, client.get("/dashboard").data)
        # nobody else can switch
        other, _ = self.login("donor@demo.test")
        self.assertEqual(self.send(other, "/switch", role="admin").status_code, 403)
        self.assertNotIn(b'action="/switch"', other.get("/dashboard").data)

    def test_new_site_has_no_accounts(self):
        handle, path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            app = create_app(Database(path))
            self.assertIsNone(app.manager.db.one("SELECT 1 FROM users"))
            for url in ("/", "/start", "/guide"):
                self.assertEqual(app.test_client().get(url).status_code, 200)
            self.assertEqual(app.test_client().get("/as/admin").status_code, 404)
        finally:
            os.remove(path)

    def test_online_database(self):
        db = self.open_online()  # the same data, reached over HTTP
        new = db.execute("INSERT INTO users(role,name,email,password,phone) VALUES(?,?,?,?,?)",
                         ("donor", "O'Neil; \u0632\u06cc\u0627", "x@y.test", "p", None))
        row = db.one("SELECT * FROM users WHERE id=?", (new,))
        self.assertEqual((row["name"], row["phone"], row["donations"]),
                         ("O'Neil; \u0632\u06cc\u0627", None, 0))
        self.assertEqual(db.change("UPDATE users SET city='Quetta' WHERE id=?", (new,)), 1)
        self.assertEqual(db.change("UPDATE users SET city='Quetta' WHERE id=?", (-1,)), 0)
        with self.assertRaises(DatabaseError):
            db.query("SELECT * FROM nothing")
        with self.assertRaises(DatabaseError):
            self.open_online("wrong token")

    def test_two_copies_of_the_site(self):
        """Online, one click may reach another copy of the site than the next."""
        second = create_app(self.open())
        hospital, h = self.login("hospital@demo.test")
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        manager, db = self.app.manager, self.app.manager.db
        donors = [manager.user(r["donor_id"]) for r in db.query("SELECT donor_id FROM matches")]
        # Both copies load the open request, and then both donors accept it
        early = second.manager.get(1)
        manager.accept(1, donors[0])
        with mock.patch.object(second.manager, "get", return_value=early):
            with self.assertRaises(InvalidAction):
                second.manager.accept(1, donors[1])
        self.assertEqual(manager.get(1).donor_id, donors[0].id)
        # An action on one copy can be undone on the other
        me = manager.user(manager.get(1).hospital_id)
        CommandHistory(db, manager).run(CancelRequest(manager, me, 1))
        CommandHistory(second.manager.db, second.manager).undo(me, 1)
        self.assertEqual(manager.get(1).state, "Matched")

    def test_vercel_needs_its_settings(self):
        with mock.patch.dict(os.environ, {"VERCEL": "1"}):
            for name in ("TURSO_DATABASE_URL", "LIFELINK_SECRET"):
                os.environ.pop(name, None)
            with self.assertRaises(RuntimeError):
                open_database()
            with self.assertRaises(RuntimeError):
                create_app(self.app.manager.db)


if __name__ == "__main__":
    unittest.main()
