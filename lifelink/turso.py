"""DATA LAYER: the same database, but online at Turso instead of in a file.

A website on Vercel cannot keep files, so there the data is stored at Turso. Turso
uses the same SQL as SQLite. Each command is sent to it over HTTPS as JSON, so no
extra package is needed. See https://docs.turso.tech/sdk/http/reference
"""
import base64
import http.client
import json
import threading
import time
from urllib.parse import urlsplit

from .db import Database

IDLE_SECONDS = 5  # a connection that was unused for longer may have been closed


class DatabaseError(Exception):
    """Turso refused a command or could not be reached."""


def pack(value):
    """Turns a Python value into the form Turso expects."""
    if value is None:
        return {"type": "null"}
    if isinstance(value, int):  # also True and False
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def unpack(cell):
    """Turns a value from Turso back into a Python value."""
    if cell["type"] == "null":
        return None
    if cell["type"] == "integer":
        return int(cell["value"])
    if cell["type"] == "float":
        return float(cell["value"])
    if cell["type"] == "blob":
        return base64.b64decode(cell["base64"])
    return cell["value"]


class TursoDatabase(Database):
    """Has the same methods as Database, so the rest of the app sees no difference."""

    def __init__(self, url, token):
        address = urlsplit(url.strip())
        if not address.hostname:
            raise DatabaseError("TURSO_DATABASE_URL should look like libsql://name.turso.io")
        self.host, self.port = address.hostname, address.port
        # Always encrypted. Plain http is only for tests on this computer.
        self.plain = address.scheme == "http" and self.host in ("localhost", "127.0.0.1")
        self.headers = {"Authorization": "Bearer " + token.strip(),
                        "Content-Type": "application/json"}
        self.local = threading.local()  # every thread keeps its own connection open
        self.prepare()

    def _connection(self):
        """Opens a connection, or uses the last one again, which is much faster."""
        con = getattr(self.local, "con", None)
        if con and time.monotonic() - self.local.used < IDLE_SECONDS:
            return con
        if con:
            con.close()
        kind = http.client.HTTPConnection if self.plain else http.client.HTTPSConnection
        self.local.con = kind(self.host, self.port, timeout=15)
        return self.local.con

    def _send(self, *steps):
        """Sends SQL commands, given as (sql, args), and returns their results."""
        requests = [{"type": "execute", "stmt": {"sql": sql, "args": [pack(a) for a in args]}}
                    for sql, args in steps]
        body = json.dumps({"requests": requests + [{"type": "close"}]})
        con = self._connection()
        try:
            con.request("POST", "/v2/pipeline", body, self.headers)
            reply = con.getresponse()
            text = reply.read()
        except (OSError, http.client.HTTPException) as error:
            con.close()
            self.local.con = None
            # Not sent again: the command may already have been carried out
            raise DatabaseError("The online database could not be reached") from error
        self.local.used = time.monotonic()
        if reply.status != 200:
            raise DatabaseError(f"The online database answered with error {reply.status}")
        results = json.loads(text)["results"]
        for result in results:
            if result["type"] == "error":
                raise DatabaseError(result["error"]["message"])
        return [result["response"]["result"] for result in results[:len(steps)]]

    # ---------- The methods that Database has ----------

    def run_script(self, script):
        parts = [part.strip() for part in script.split(";")]
        self._send(*[(part, ()) for part in parts if part])

    def query(self, sql, args=()):
        result = self._send((sql, args))[0]
        names = [column["name"] for column in result["cols"]]
        return [dict(zip(names, map(unpack, row))) for row in result["rows"]]

    def execute(self, sql, args=()):
        new_id = self._send((sql, args))[0]["last_insert_rowid"]
        return int(new_id) if new_id is not None else None

    def change(self, sql, args=()):
        return self._send((sql, args))[0]["affected_row_count"]
