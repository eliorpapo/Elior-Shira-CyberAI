"""An offline replay and a loopback-only interactive review server."""

from __future__ import annotations

import json
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from review import StaleReview
from routing import routes
from workflow import ROOT, encode

WEB = ROOT / "web"


def render(packet, history, token=None):
    def text(name):
        return (WEB / name).read_text(encoding="utf-8")

    state = {
        "rows": routes(packet),
        "summary": packet["summary"],
        "cases": packet["cases"],
        "history": history,
        "token": token,
    }
    # Never interpolate untrusted HTML from CSVs or saved rationales.
    serialized = encode(state).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (
        text("index.html")
        .replace("/* STYLE */", text("styles.css"))
        .replace("/* APP */", text("app.js"))
        .replace("/* PACKET */", serialized)
    )


class LocalServer(ThreadingHTTPServer):
    def __init__(self, packet, ledger, port):
        self.packet = packet
        self.ledger = ledger
        self.token = secrets.token_hex(24)
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = "http://" + self.host


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, obj, html=False):
        raw = (obj if html else encode(obj)).encode("utf-8")
        self.send_response(status)
        self.send_header(
            "Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8"
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.reply(403, {"error": "Use the printed loopback address."})
        if self.path != "/":
            return self.reply(404, {"error": "Unknown path"})
        try:
            history = self.server.ledger.history()
            page = render(self.server.packet, history, self.server.token)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            return self.reply(
                500, {"error": "Cannot load this review. Check the saved history and application files."}
            )
        self.reply(200, page, True)

    def do_POST(self):
        if self.path != "/decision":
            return self.reply(404, {"error": "Unknown path"})
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != self.server.url
            or self.headers.get("X-Review-Token") != self.server.token
        ):
            return self.reply(403, {"error": "Session changed. Reload this page at the local address."})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Send a JSON decision."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 131072:
                return self.reply(413, {"error": "Empty or oversized decision"})
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            saved = self.server.ledger.record(data)
        except StaleReview as exc:
            return self.reply(409, {"error": str(exc)})
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            return self.reply(400, {"error": "Invalid UTF-8 or JSON"})
        except ValueError as exc:
            return self.reply(400, {"error": str(exc)})
        except (OSError, sqlite3.Error, KeyError, TypeError):
            return self.reply(
                500, {"error": "Decision could not be saved. Check the review store and reload."}
            )
        self.reply(201, saved)
