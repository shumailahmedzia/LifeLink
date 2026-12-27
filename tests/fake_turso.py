"""A small stand-in for Turso that runs on this computer. It follows
https://docs.turso.tech/sdk/http/reference and keeps the data in a SQLite file."""
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "test-token"


def start(path):
    """Starts it and returns (server, url)."""
    def pack(value):
        if value is None:
            return {"type": "null"}
        kind = {int: "integer", float: "float"}.get(type(value), "text")
        return {"type": kind, "value": value if kind == "float" else str(value)}

    def run(con, stmt):
        args = [None if a["type"] == "null" else
                {"integer": int, "float": float}.get(a["type"], str)(a["value"])
                for a in stmt["args"]]
        cursor = con.execute(stmt["sql"], args)
        rows = [[pack(value) for value in row] for row in cursor.fetchall()]
        return {"cols": [{"name": c[0]} for c in cursor.description or []], "rows": rows,
                "affected_row_count": max(cursor.rowcount, 0),
                "last_insert_rowid": str(cursor.lastrowid) if cursor.lastrowid else None}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            allowed = self.headers["Authorization"] == "Bearer " + TOKEN
            results = []
            if allowed and self.path == "/v2/pipeline":
                con = sqlite3.connect(path, isolation_level=None)
                for step in data["requests"]:
                    if step["type"] == "close":
                        results.append({"type": "ok", "response": {"type": "close"}})
                        continue
                    try:
                        results.append({"type": "ok", "response": {
                            "type": "execute", "result": run(con, step["stmt"])}})
                    except sqlite3.Error as error:
                        results.append({"type": "error", "error": {"message": str(error)}})
                con.close()
            body = json.dumps({"baton": None, "base_url": None, "results": results}).encode()
            self.send_response(200 if allowed else 401)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
