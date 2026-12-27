"""A small helper around SQLite, the database. Everything is kept in one file."""
import sqlite3
from contextlib import contextmanager

# users:    donors, hospitals and admins
# requests: every blood request
# matches:  which donors were alerted for which request
# inbox:    the simulated SMS and email messages
# action_log: who did what to a request (see patterns/command.py)
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL,
  email TEXT NOT NULL, password TEXT NOT NULL, city TEXT, phone TEXT,
  blood_group TEXT, available INTEGER DEFAULT 1, last_donation TEXT,
  donations INTEGER DEFAULT 0, verified INTEGER DEFAULT 0,
  UNIQUE(email, role));
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY, hospital_id INTEGER NOT NULL, blood_group TEXT NOT NULL,
  city TEXT NOT NULL, urgency TEXT NOT NULL, units INTEGER NOT NULL,
  state TEXT NOT NULL, donor_id INTEGER, created TEXT NOT NULL,
  requester_id INTEGER, patient TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS matches(
  request_id INTEGER, donor_id INTEGER, PRIMARY KEY(request_id, donor_id));
CREATE TABLE IF NOT EXISTS inbox(
  id INTEGER PRIMARY KEY, user_id INTEGER, channel TEXT, message TEXT, created TEXT,
  request_id INTEGER);
CREATE TABLE IF NOT EXISTS action_log(
  id INTEGER PRIMARY KEY, request_id INTEGER, user_id INTEGER, action TEXT, created TEXT);
"""

# Columns added later. Older database files may not have them.
NEW_COLUMNS = [
    ("requests", "requester_id", "INTEGER"),
    ("requests", "patient", "TEXT DEFAULT ''"),
    ("inbox", "request_id", "INTEGER"),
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
    def __init__(self, path):
        self.path = path
        with self.connect() as con:
            con.executescript(SCHEMA)
            self._add_missing_columns(con)

    @staticmethod
    def _add_missing_columns(con):
        """Upgrades an older database file without losing its data."""
        for table, name, kind in NEW_COLUMNS:
            columns = [row["name"] for row in con.execute(f"PRAGMA table_info({table})")]
            if name in columns:
                continue
            con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            if table == "inbox":
                con.executescript(LINK_OLD_ALERTS)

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
