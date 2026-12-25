import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from lifelink.manager import RequestManager
from lifelink.models import BloodRequest
from lifelink.patterns.chain import eligibility_chain
from lifelink.patterns.factory import Donor, Hospital, UserFactory
from lifelink.patterns.state import InvalidAction
from lifelink.patterns.strategy import ByCity, ByUrgency


def request(group="A+", city="Karachi", urgency="Normal"):
    return BloodRequest(1, 1, group, city, urgency, 1)


def donor(group="A+", city="Karachi", **kw):
    return Donor(blood_group=group, city=city, **kw)


class PatternTests(unittest.TestCase):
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

    def test_observer(self):
        seen = []

        class Spy:
            def update(self, subject, message):
                seen.append(message)

        r = request()
        r.attach(Spy())
        r.cancel()
        self.assertIn("Cancelled", seen[0])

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
    def setUp(self):
        RequestManager._instance = None
        handle, self.path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.app = create_app(self.path)

    def tearDown(self):
        os.remove(self.path)

    def login(self, email):
        client = self.app.test_client()
        # login is disabled for testing, so put the user in the session directly
        user = RequestManager().db.one("SELECT id FROM users WHERE email=?", (email,))
        with client.session_transaction() as s:
            s["uid"] = user["id"]
        client.get("/dashboard")
        with client.session_transaction() as s:
            token = s["csrf"]
        return client, token

    def test_singleton(self):
        self.assertIs(RequestManager(), RequestManager())

    def test_full_journey(self):
        hospital, h = self.login("hospital@demo.test")
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        donor_client, d = self.login("donor@demo.test")
        donor_client.post("/requests/1/accept", data={"csrf": d})
        hospital.post("/requests/1/fulfil", data={"csrf": h})
        manager = RequestManager()
        self.assertEqual(manager.get(1).state, "Fulfilled")
        self.assertIn(b"Fulfilled", hospital.get("/dashboard").data)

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
        for url in ("/", "/story"):
            self.assertEqual(client.get(url).status_code, 200)
        for url in ("/login", "/register", "/as/nobody"):
            self.assertEqual(client.get(url).status_code, 404)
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
        db = RequestManager().db
        self.assertIsNone(db.one("SELECT 1 FROM requests"))
        hospital.post("/requests", data={
            "csrf": h, "blood_group": "A+", "city": "Karachi",
            "urgency": "Critical", "units": "1", "strategy": "urgency"})
        self.assertEqual(preview["count"], db.one("SELECT COUNT(*) c FROM matches")["c"])
        query["group"] = "Z"
        self.assertEqual(hospital.get("/api/preview", query_string=query).status_code, 400)

    def test_account_switcher(self):
        client = self.app.test_client()
        for key, name in (("hospital", b"Demo City Hospital"), ("donor", b"Demo Donor"),
                          ("admin", b"Administration"), ("clinic", b"Demo Care Clinic")):
            page = client.get("/as/" + key, follow_redirects=True)
            self.assertEqual(page.status_code, 200)
            self.assertIn(name, page.data)


if __name__ == "__main__":
    unittest.main()
