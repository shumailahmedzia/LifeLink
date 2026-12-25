"""Fills an empty database with fictional demo accounts."""
from werkzeug.security import generate_password_hash

DEMO_PASSWORD = "demo123"  # for the local demo only


def seed(db):
    if db.one("SELECT 1 FROM users"):
        return
    pw = generate_password_hash(DEMO_PASSWORD)

    def add(role, name, email, city, group=None, verified=0, donations=0):
        db.execute("INSERT INTO users(role,name,email,password,city,phone,blood_group,"
                   "verified,donations) VALUES(?,?,?,?,?,?,?,?,?)",
                   (role, name, email, pw, city, "0300-0000000", group,
                    verified, donations))

    add("admin", "Admin", "admin@demo.test", "Karachi", verified=1)
    add("hospital", "Demo City Hospital", "hospital@demo.test", "Karachi", verified=1)
    add("hospital", "Demo Care Clinic", "clinic@demo.test", "Lahore")
    add("donor", "Demo Donor", "donor@demo.test", "Karachi", "O-", donations=5)
    groups = ["A+", "B+", "O+", "AB+", "A-", "B-", "O-", "O+", "B+", "A+"]
    cities = ["Karachi", "Karachi", "Karachi", "Hyderabad", "Lahore", "Islamabad",
              "Peshawar", "Quetta", "Multan", "Faisalabad", ]
    for i, (g, c) in enumerate(zip(groups, cities), 1):
        add("donor", f"Sample Donor {i}", f"donor{i}@demo.test", c, g, donations=i % 4)
