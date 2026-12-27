"""Creates your own accounts: an admin, a hospital and a donor with one login.

Run it once on a new database: python seed.py
It asks for the email and password, so they are never written in the code.
"""
from getpass import getpass

from werkzeug.security import generate_password_hash

from lifelink.constants import BLOOD_GROUPS, CITIES
from lifelink.db import Database


def add_owner(db, email, password, name, hospital, city, blood_group):
    """Adds the three accounts. They share the email and the password."""
    if db.one("SELECT 1 FROM users WHERE email=?", (email,)):
        raise ValueError("That email is already registered.")
    # Passwords are never stored as plain text, only as a hash
    password = generate_password_hash(password)
    for role, shown, group in (("admin", name, None), ("hospital", hospital, None),
                               ("donor", name, blood_group)):
        db.execute("INSERT INTO users(role,name,email,password,city,phone,blood_group,"
                   "verified) VALUES(?,?,?,?,?,'',?,?)",
                   (role, shown, email, password, city, group, int(role != "donor")))


if __name__ == "__main__":
    email = input("Email: ").strip().lower()
    password = getpass("Password (at least 6 characters): ")
    name = input("Your name: ").strip()
    hospital = input("Hospital name: ").strip()
    city = input("City: ").strip().title()
    group = input("Blood group: ").strip().upper()
    if ("@" not in email or len(password) < 6 or not name or not hospital
            or city not in CITIES or group not in BLOOD_GROUPS):
        raise SystemExit("Something is missing or wrong. Nothing was saved.")
    add_owner(Database("lifelink.db"), email, password, name, hospital, city, group)
    print("Done. Log in with this email to use all three accounts.")
