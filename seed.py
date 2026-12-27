"""Fills an empty database with fictional demo accounts."""
from werkzeug.security import generate_password_hash

from lifelink.sample_names import DONOR_NAMES, HOSPITAL_NAMES, update_sample_names

DEMO_PASSWORD = "demo123"  # for the local demo only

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
    # Add nothing if the database already has users
    if db.one("SELECT 1 FROM users"):
        update_sample_names(db)
        return

    # Passwords are never stored as plain text, only as a hash
    password = generate_password_hash(DEMO_PASSWORD)

    def add(role, name, email, city, group=None, verified=0, donations=0):
        db.execute("INSERT INTO users(role,name,email,password,city,phone,blood_group,"
                   "verified,donations) VALUES(?,?,?,?,?,?,?,?,?)",
                   (role, name, email, password, city, "0300-0000000", group,
                    verified, donations))

    # The accounts in the "Account" menu
    add("admin", "Admin", "admin@demo.test", "Karachi", verified=1)
    add("hospital", HOSPITAL_NAMES["hospital@demo.test"], "hospital@demo.test", "Karachi", verified=1)
    add("hospital", HOSPITAL_NAMES["clinic@demo.test"], "clinic@demo.test", "Lahore")  # not verified
    add("donor", "Demo Donor", "donor@demo.test", "Karachi", "O-", donations=5)

    # More donors, so there is someone to match with
    for number, (group, city) in enumerate(SAMPLE_DONORS, start=1):
        add("donor", DONOR_NAMES[number - 1], f"donor{number}@demo.test", city, group,
            donations=number % 4)
