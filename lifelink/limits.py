"""Slows down people who guess passwords.

Every wrong try is written down. Too many in a short time, and the next one is refused.
"""
from datetime import datetime, timedelta

MINUTES = 15


class TryLimit:
    """Counts wrong tries. A name says what is counted, such as "login:a@b.c"."""

    def __init__(self, db):
        self.db = db

    def blocked(self, limits):
        """limits says how many tries each name may have, such as {"login:a@b.c": 5}."""
        start = (datetime.now() - timedelta(minutes=MINUTES)).isoformat()
        for name, most in limits.items():
            row = self.db.one("SELECT COUNT(*) total FROM tries WHERE name=? AND tried>?",
                              (name, start))
            if row["total"] >= most:
                return True
        return False

    def add(self, *names):
        """Writes down one try, and forgets the old ones."""
        now = datetime.now()
        self.db.execute("DELETE FROM tries WHERE tried<?",
                        ((now - timedelta(minutes=MINUTES)).isoformat(),))
        for name in names:
            self.db.execute("INSERT INTO tries VALUES(?,?)", (name, now.isoformat()))

    def clear(self, *names):
        """After a correct password, the earlier mistakes no longer count."""
        for name in names:
            self.db.execute("DELETE FROM tries WHERE name=?", (name,))
