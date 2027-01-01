"""DATA LAYER: a small helper around SQLite, the database. Everything is kept in one file.
Online, turso.py takes its place.

The rest of the app only uses these methods:
    query()    many rows          one()      one row, or None
    execute()  insert or update   change()   update, and say how many rows changed
"""
import os
import sqlite3
from contextlib import contextmanager

# users:    donors, hospitals and admins
# requests: every blood request
# matches:  which donors were alerted for which request
# donations: which donors accepted a request. One donor gives one unit.
#           done is 1 after the donation, and slot is the time the donor picked.
# inbox:    the simulated SMS and email messages
# action_log: who did what to a request (see patterns/command.py)
# tries:    wrong passwords of the last minutes (see limits.py)
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL,
  email TEXT NOT NULL, password TEXT NOT NULL, city TEXT, phone TEXT,
  blood_group TEXT, available INTEGER DEFAULT 1, last_donation TEXT,
  donations INTEGER DEFAULT 0, verified INTEGER DEFAULT 0,
  lat REAL, lng REAL, reminded TEXT,
  UNIQUE(email, role));
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY, hospital_id INTEGER NOT NULL, blood_group TEXT NOT NULL,
  city TEXT NOT NULL, urgency TEXT NOT NULL, units INTEGER NOT NULL,
  state TEXT NOT NULL, donor_id INTEGER, created TEXT NOT NULL,
  requester_id INTEGER, patient TEXT DEFAULT '', version INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS matches(
  request_id INTEGER, donor_id INTEGER, PRIMARY KEY(request_id, donor_id));
CREATE TABLE IF NOT EXISTS inbox(
  id INTEGER PRIMARY KEY, user_id INTEGER, channel TEXT, message TEXT, created TEXT,
  request_id INTEGER);
CREATE TABLE IF NOT EXISTS action_log(
  id INTEGER PRIMARY KEY, request_id INTEGER, user_id INTEGER, action TEXT, created TEXT,
  change TEXT);
CREATE TABLE IF NOT EXISTS tries(name TEXT, tried TEXT);
CREATE TABLE IF NOT EXISTS donations(
  request_id INTEGER, donor_id INTEGER, done INTEGER DEFAULT 0, slot TEXT,
  PRIMARY KEY(request_id, donor_id));
"""

# A request used to have only one donor, saved in requests.donor_id. This copies them to
# the donations table, and opens a request again when it still needs units. version is 0
# until the new code changes a request, so running this at every start does no harm.
COPY_DONORS = """
INSERT INTO donations(request_id,donor_id,done)
  SELECT id, donor_id, state='Fulfilled' FROM requests
  WHERE donor_id IS NOT NULL AND version=0
  ON CONFLICT(request_id,donor_id) DO UPDATE SET done=excluded.done;
UPDATE requests SET state='Open' WHERE state='Matched' AND version=0 AND donor_id IS NOT NULL
  AND units>1;
"""

# Columns added later. Older database files may not have them.
NEW_COLUMNS = [
    ("requests", "requester_id", "INTEGER"),
    ("requests", "patient", "TEXT DEFAULT ''"),
    ("inbox", "request_id", "INTEGER"),
    ("action_log", "change", "TEXT"),
    ("users", "lat", "REAL"),  # the exact location of a hospital
    ("users", "lng", "REAL"),
    ("users", "reminded", "TEXT"),  # the last donation we sent a reminder about
    ("requests", "version", "INTEGER DEFAULT 0"),  # goes up with every change
]

# Older alerts did not save which request they were about, so work it out from the
# text. First "Request #12", then "Normal need: 1 unit(s) of A- in Karachi", but only
# when exactly one request fits. Alerts that stay empty open the request list.
LINK_OLD_ALERTS = """
UPDATE inbox SET request_id=(
  SELECT r.id FROM requests r WHERE inbox.message LIKE '%request #' || r.id || ' %');
UPDATE inbox SET request_id=(
  SELECT MIN(r.id) FROM requests r JOIN matches m ON m.request_id=r.id
  WHERE m.donor_id=inbox.user_id AND inbox.message LIKE '%' || r.urgency || ' need: '
    || r.units || ' unit(s) of ' || r.blood_group || ' in ' || r.city || '.%'
  HAVING COUNT(*)=1)
WHERE request_id IS NULL;
"""


class Database:
    """The database in a file. TursoDatabase in turso.py inherits from this class."""

    def __init__(self, path):
        self.path = path
        self.prepare()

    def prepare(self):
        """Creates the tables, and upgrades an older database without losing its data."""
        self.run_script(SCHEMA)
        for table, name, kind in NEW_COLUMNS:
            columns = [row["name"] for row in self.query(f"PRAGMA table_info({table})")]
            if name in columns:
                continue
            self.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            if table == "inbox":
                self.run_script(LINK_OLD_ALERTS)
        self.run_script(COPY_DONORS)

    @contextmanager
    def connect(self):
        """Opens the database, saves the changes and always closes it again."""
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row  # lets us write row["name"] instead of row[2]
        try:
            with con:  # saves if all went well, undoes the changes on an error
                yield con
        finally:
            con.close()

    # The ? marks in the SQL are filled from args. This keeps the app safe
    # from SQL injection, so never put user input into the SQL text itself.

    def run_script(self, script):
        """Runs several commands that need no values."""
        with self.connect() as con:
            con.executescript(script)

    def query(self, sql, args=()):
        """Runs a SELECT and returns every row."""
        with self.connect() as con:
            return con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        """Runs a SELECT and returns the first row, or None."""
        rows = self.query(sql, args)
        return rows[0] if rows else None

    def execute(self, sql, args=()):
        """Runs an INSERT or UPDATE. After an INSERT it returns the new row's id."""
        with self.connect() as con:
            return con.execute(sql, args).lastrowid

    def change(self, sql, args=()):
        """Runs an UPDATE and returns how many rows it changed."""
        with self.connect() as con:
            return con.execute(sql, args).rowcount


def open_database(path="lifelink.db"):
    """The online database when its address is set (see README), otherwise the file."""
    url = os.environ.get("TURSO_DATABASE_URL")
    if url:
        from .turso import TursoDatabase
        return TursoDatabase(url, os.environ.get("TURSO_AUTH_TOKEN", ""))
    if os.environ.get("VERCEL"):
        raise RuntimeError("Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN in Vercel")
    return Database(path)
