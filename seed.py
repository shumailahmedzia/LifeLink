"""Creates your own accounts: an admin, a hospital and a donor with one login.

Run it once on a new database: python seed.py
It asks for everything, so no password or key is ever written in the code.
For the site on Vercel: npx vercel env run -e production -- python seed.py
"""
import os
from getpass import getpass

from werkzeug.security import generate_password_hash

from lifelink.constants import BLOOD_GROUPS, CITIES
from lifelink.db import open_database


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


def choose_database():
    """Opens the online database or the one on this computer, and asks which when unsure."""
    if os.environ.get("TURSO_DATABASE_URL"):
        print("Using the online database.")
    else:
        url = input("Turso database URL (or press Enter for the database on this computer): ").strip()
        if url:
            os.environ["TURSO_DATABASE_URL"] = url
            os.environ["TURSO_AUTH_TOKEN"] = getpass("Turso token (stays hidden while you paste): ")
    return open_database()


if __name__ == "__main__":
    db = choose_database()
    email = input("Email: ").strip().lower()
    password = getpass("Password (at least 6 characters): ")
    name = input("Your name: ").strip()
    hospital = input("Hospital name: ").strip()
    city = input("City: ").strip().title()
    group = input("Blood group: ").strip().upper()
    if ("@" not in email or len(password) < 6 or not name or not hospital
            or city not in CITIES or group not in BLOOD_GROUPS):
        raise SystemExit("Something is missing or wrong. Nothing was saved.")
    add_owner(db, email, password, name, hospital, city, group)
    print("Done. Log in with this email to use all three accounts.")
