import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, city TEXT, phone TEXT,
  blood_group TEXT, available INTEGER DEFAULT 1, last_donation TEXT,
  donations INTEGER DEFAULT 0, verified INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY, hospital_id INTEGER NOT NULL, blood_group TEXT NOT NULL,
  city TEXT NOT NULL, urgency TEXT NOT NULL, units INTEGER NOT NULL,
  state TEXT NOT NULL, donor_id INTEGER, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS matches(
  request_id INTEGER, donor_id INTEGER, PRIMARY KEY(request_id, donor_id));
CREATE TABLE IF NOT EXISTS inbox(
  id INTEGER PRIMARY KEY, user_id INTEGER, channel TEXT, message TEXT, created TEXT);
"""


class Database:
    def __init__(self, path):
        self.path = path
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def query(self, sql, args=()):
        with self.connect() as con:
            return con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        rows = self.query(sql, args)
        return rows[0] if rows else None

    def execute(self, sql, args=()):
        with self.connect() as con:
            return con.execute(sql, args).lastrowid
