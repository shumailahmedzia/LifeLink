"""Adds one more admin: python add_admin.py

It asks for everything, so no email or password is ever written in the code.
For the site on Vercel: npx vercel env run -e production -- python add_admin.py
"""
from getpass import getpass

from werkzeug.security import generate_password_hash

from lifelink.constants import CITIES
from seed import choose_database


def add_admin(db, email, password, name, city):
    """Adds an admin account. Other accounts with this email are not changed."""
    if db.one("SELECT 1 FROM users WHERE email=? AND role='admin'", (email,)):
        raise ValueError("That email already has an admin account.")
    db.execute("INSERT INTO users(role,name,email,password,city,verified) "
               "VALUES('admin',?,?,?,?,1)",
               (name, email, generate_password_hash(password), city))


if __name__ == "__main__":
    db = choose_database()
    email = input("Email: ").strip().lower()
    password = getpass("Password (at least 6 characters): ")
    name = input("Name: ").strip()
    city = input("City: ").strip().title()
    if "@" not in email or len(password) < 6 or not name or city not in CITIES:
        raise SystemExit("Something is missing or wrong. Nothing was saved.")
    add_admin(db, email, password, name, city)
    print("Done. This person can now log in as an admin.")
