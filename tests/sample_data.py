"""Made-up people and requests for the automated tests. The website never uses them."""
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from lifelink.constants import COMPATIBLE
from lifelink.patterns.chain import distance_km

DEMO_PASSWORD = "demo123"

# (email, name, city, verified). The first three have demo requests or a demo account.
HOSPITALS = [
    ("hospital@demo.test", "Aga Khan University Hospital", "Karachi", 1),
    ("clinic@demo.test", "Services Hospital", "Lahore", 0),
    ("lahore@demo.test", "Mayo Hospital", "Lahore", 1),
    ("jpmc@demo.test", "Jinnah Postgraduate Medical Centre", "Karachi", 1),
    ("indus@demo.test", "Indus Hospital", "Karachi", 1),
    ("civil@demo.test", "Civil Hospital Karachi", "Karachi", 1),
    ("skmch@demo.test", "Shaukat Khanum Memorial Cancer Hospital", "Lahore", 1),
    ("jinnah@demo.test", "Jinnah Hospital", "Lahore", 1),
    ("pims@demo.test", "Pakistan Institute of Medical Sciences", "Islamabad", 1),
    ("shifa@demo.test", "Shifa International Hospital", "Islamabad", 1),
    ("holyfamily@demo.test", "Holy Family Hospital", "Rawalpindi", 1),
    ("lrh@demo.test", "Lady Reading Hospital", "Peshawar", 1),
    ("nishtar@demo.test", "Nishtar Hospital", "Multan", 1),
    ("allied@demo.test", "Allied Hospital", "Faisalabad", 1),
    ("liaquat@demo.test", "Liaquat University Hospital", "Hyderabad", 1),
    ("sandeman@demo.test", "Sandeman Provincial Hospital", "Quetta", 1),
]
HOSPITAL_NAMES = {email: name for email, name, city, verified in HOSPITALS}

DONOR_NAMES = [
    "Ayesha Siddiqui", "Bilal Ansari", "Hina Qureshi", "Faisal Memon", "Sana Tariq",
    "Usman Rafiq", "Gulalai Khattak", "Naveed Baloch", "Mehwish Gillani", "Hamza Randhawa",
    "Zainab Hashmi", "Omer Farooqi", "Rabia Naqvi", "Kashif Mehmood", "Iqra Shaikh",
    "Tariq Javed", "Sadia Bashir", "Danish Rizvi", "Nida Kiani", "Waqas Butt",
    "Farah Bukhari", "Imran Soomro", "Palwasha Afridi", "Asad Jatoi", "Maham Zaidi",
    "Shahzaib Mirza", "Komal Lakhani", "Junaid Abbasi", "Areeba Khan", "Adeel Chaudhry",
    "Saima Arshad", "Rehan Usmani", "Bushra Satti", "Hassan Dar", "Uzma Khakwani",
    "Fahad Jafri", "Laiba Yousafzai", "Salman Talpur", "Anum Merchant", "Zeeshan Malik",
    "Kiran Pervaiz", "Haris Awan", "Mahnoor Alvi", "Talha Sheikh", "Amna Nadeem",
    "Yasir Kazmi", "Sidra Raja", "Moiz Ahmed", "Nimra Hayat", "Arslan Farooq",
]

# (blood group, city) of the ten sample donors
SAMPLE_DONORS = [
    ("A+", "Karachi"),
    ("B+", "Karachi"),
    ("O+", "Karachi"),
    ("AB+", "Hyderabad"),
    ("A-", "Lahore"),
    ("B-", "Islamabad"),
    ("O-", "Peshawar"),
    ("O+", "Quetta"),
    ("B+", "Multan"),
    ("A+", "Faisalabad"),
]


def seed(db):
    """Adds the accounts that the tests log in with."""
    # Passwords are never stored as plain text, only as a hash
    password = generate_password_hash(DEMO_PASSWORD)

    def add(role, name, email, city, group=None, verified=0, donations=0):
        db.execute("INSERT INTO users(role,name,email,password,city,phone,blood_group,"
                   "verified,donations) VALUES(?,?,?,?,?,?,?,?,?)",
                   (role, name, email, password, city, "0300-0000000", group,
                    verified, donations))

    add("admin", "Admin", "admin@demo.test", "Karachi", verified=1)
    add("hospital", HOSPITAL_NAMES["hospital@demo.test"], "hospital@demo.test", "Karachi", verified=1)
    add("hospital", HOSPITAL_NAMES["clinic@demo.test"], "clinic@demo.test", "Lahore")  # not verified
    add("donor", "Demo Donor", "donor@demo.test", "Karachi", "O-", donations=5)

    # More donors, so there is someone to match with
    for number, (group, city) in enumerate(SAMPLE_DONORS, start=1):
        add("donor", DONOR_NAMES[number - 1], f"donor{number}@demo.test", city, group,
            donations=number % 4)


def add_sample_hospitals(db):
    """Adds the hospitals that are not in the database yet."""
    password = db.one("SELECT password FROM users ORDER BY id")["password"]
    for email, name, city, verified in HOSPITALS:
        if not db.one("SELECT 1 FROM users WHERE email=?", (email,)):
            db.execute("INSERT INTO users(role,name,email,password,city,phone,verified)"
                       " VALUES('hospital',?,?,?,?,'0300-0000000',?)",
                       (name, email, password, city, verified))


# This account exists only after the sample data was added
SAMPLE_HOSPITAL = "lahore@demo.test"


def sample_loaded(db):
    """True when the sample data is already in the database."""
    return bool(db.one("SELECT 1 FROM users WHERE email=?", (SAMPLE_HOSPITAL,)))


def load_sample_activity(db, manager):
    """Adds fictional people and a month of requests, once, so every page has
    something to show. Returns False when it was already added."""
    if sample_loaded(db):
        return False
    now = datetime.now()
    password = db.one("SELECT password FROM users ORDER BY id")["password"]

    def ago(days):
        """The date and time some days ago, as text."""
        return (now - timedelta(days=days)).isoformat(timespec="minutes")

    # Small helper: adds one hospital or donor
    def person(role, name, email, city, group=None, donations=0):
        db.execute("INSERT INTO users(role,name,email,password,city,phone,blood_group,"
                   "verified,donations) VALUES(?,?,?,?,?,'0300-0000000',?,?,?)",
                   (role, name, email, password, city, group,
                    int(role == "hospital"), donations))

    # Two verified hospitals to post requests
    first = manager.user(db.one("SELECT id FROM users WHERE role='hospital' AND "
                                "verified=1 ORDER BY id")["id"])
    person("hospital", HOSPITAL_NAMES[SAMPLE_HOSPITAL], SAMPLE_HOSPITAL, "Lahore")
    second = manager.user(db.one("SELECT id FROM users WHERE email=?",
                                 (SAMPLE_HOSPITAL,))["id"])

    # Common groups and big cities appear more often, as in real life
    groups = "O+ B+ A+ O+ B+ AB+ A+ O+ B+ O- A+ B+ O+ A- B-".split()
    towns = ("Karachi Lahore Karachi Islamabad Karachi Lahore Faisalabad Karachi "
             "Rawalpindi Lahore Multan Karachi Peshawar Hyderabad").split()
    # 40 more donors. % starts a list again when it runs out.
    for i in range(40):
        person("donor", DONOR_NAMES[i + 10], f"donor{i + 11}@demo.test",
               towns[i % len(towns)], groups[i % len(groups)], donations=i * 7 % 9)

    def closed(days, hospital, group, city, urgency, state, donor_id=None):
        """Adds a request that already ended, with the donors who were alerted."""
        rid = db.execute(
            "INSERT INTO requests(hospital_id,blood_group,city,urgency,units,state,"
            "created) VALUES(?,?,?,?,1,?,?)",
            (hospital.id, group, city, urgency, state, ago(days)))
        if donor_id:
            db.execute("INSERT INTO donations(request_id,donor_id,done) VALUES(?,?,1)",
                       (rid, donor_id))
        near = [d.id for d in manager.donors() if d.blood_group in COMPATIBLE[group]
                and distance_km(d.city, city) <= 200][:5]
        # A set, so a donor is never added twice. None means nobody donated.
        for uid in {*near, donor_id} - {None}:
            db.execute("INSERT INTO matches VALUES(?,?)", (rid, uid))

    # The demo donor's own past donations. Their total already counts these.
    me = db.one("SELECT id, last_donation FROM users WHERE email='donor@demo.test'")
    if me and not me["last_donation"]:
        for days, group in ((330, "O-"), (225, "A+"), (120, "B-")):
            closed(days, first, group, "Karachi", "Normal", "Fulfilled", me["id"])
        db.execute("UPDATE users SET last_donation=? WHERE id=?", (ago(120)[:10], me["id"]))

    # 16 completed requests in the last month, each by a different donor
    helpers = db.query("SELECT id, blood_group, city FROM users WHERE role='donor' AND "
                       "email LIKE 'donor_%@demo.test' AND last_donation IS NULL ORDER BY id DESC")
    for n, days in enumerate((1, 2, 3, 5, 6, 6, 8, 10, 12, 13, 15, 18, 20, 23, 26, 28)):
        h = helpers[n * 2]
        closed(days, second if n % 3 == 2 else first, h["blood_group"], h["city"],
               "Critical" if n % 3 == 0 else "Normal", "Fulfilled", h["id"])
        db.execute("UPDATE users SET donations=donations+1, last_donation=? WHERE id=?",
                   (ago(days)[:10], h["id"]))
    # Three requests that were cancelled
    for days, group, city in ((4, "AB-", "Quetta"), (11, "B+", "Karachi"), (19, "O+", "Lahore")):
        closed(days, first, group, city, "Normal", "Cancelled")

    # Active requests go through the real matching, so donors get real alerts
    for days, hospital, group, city, urgency, units, taken in (
            (5, first, "A+", "Karachi", "Normal", 1, True),
            (4, second, "O+", "Lahore", "Critical", 2, True),
            (3, first, "B+", "Karachi", "Normal", 1, True),
            (2, second, "A+", "Lahore", "Critical", 3, False),
            (1, first, "AB+", "Karachi", "Normal", 2, False),
            (1, first, "O-", "Karachi", "Critical", 2, False),
            (0, first, "O+", "Karachi", "Critical", 1, False)):
        made, matched = manager.create(hospital, group, city, urgency, units, "urgency")
        db.execute("UPDATE requests SET created=? WHERE id=?", (ago(days), made.id))
        helper = next((d for d in matched if d.name in DONOR_NAMES), None)
        if taken and helper:
            manager.accept(made.id, helper)
    add_sample_hospitals(db)  # the rest have no requests yet
    return True
