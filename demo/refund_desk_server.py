"""Serve one explicitly started, in-memory desk on this machine, one request at a time."""
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import secrets
from socketserver import TCPServer
import time

from integrations.openjiuwen.inquiry.sources import canonical, strict

LIFETIME = 45 * 60
MAX_REQUESTS = 1200
MAX_COMMAND = 2048
ASSETS = {"/": ("refund_desk.html", "text/html"), "/desk.js": ("refund_desk.js", "text/javascript"),
          "/orders.js": ("refund_orders.js", "text/javascript"),
          "/order-review.js": ("refund_order_review.js", "text/javascript"),
          "/order-queue.js": ("refund_order_queue.js", "text/javascript"),
          "/order-handover.js": ("refund_order_handover.js", "text/javascript"),
          "/intake.js": ("refund_desk_intake.js", "text/javascript"),
          "/one.js": ("refund_desk_one.js", "text/javascript"),
          "/range.js": ("refund_desk_range.js", "text/javascript"),
          "/retest.js": ("refund_desk_retest.js", "text/javascript"),
          "/duel.js": ("refund_desk_duel.js", "text/javascript"),
          "/lab.css": ("refund_desk_lab.css", "text/css"),
          "/coach.css": ("refund_desk_coach.css", "text/css"),
          "/drill.css": ("refund_desk_drill.css", "text/css"),
          "/context.css": ("refund_desk_context.css", "text/css"),
          "/reply.css": ("refund_desk_reply.css", "text/css"),
          "/clues.js": ("refund_desk_questions.js", "text/javascript"), "/desk.css": ("refund_desk.css", "text/css")}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
          "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


class Rejected(ValueError):
    """No state changed. The caller may reload the current position."""


def assets():
    from demo import refund_desk_lab_view, refund_desk_reply_view
    pages = {url: (mime, Path(__file__).with_name(name).read_bytes()) for url, (name, mime) in ASSETS.items()}
    if any(not body.decode("utf-8").strip() for _, body in pages.values()):
        raise OSError("empty desk resource")
    pages["/lab.js"] = ("text/javascript", (refund_desk_lab_view.script() + "\nexport {labDigest, mountLab};").encode())
    reply = refund_desk_reply_view.script()
    pages["/reply.js"] = ("text/javascript", (reply + "\nexport {mountReply, replyPins, replyExamples};").encode())
    coach = Path(__file__).with_name("refund_desk_coach.js").read_text(encoding="utf-8")
    pages["/coach.js"] = ("text/javascript", (coach + "\nexport {mountCoach, coachPins};").encode())
    drill = Path(__file__).with_name("refund_desk_drill.js").read_text(encoding="utf-8")
    pages["/drill.js"] = ("text/javascript", (drill + "\nexport {mountDrill, drillFile, drillPins};").encode())
    from demo import refund_desk_context_view
    script = refund_desk_context_view.script()
    pages["/context.js"] = ("text/javascript", (script + "\nexport {contextPins, mountContext};").encode())
    return pages


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = 3

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code, b"{}")

    def reply(self, code, body, mime="application/json"):
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        if body is not None:
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD" and body is not None:
            self.wfile.write(body)

    def one(self, name):
        values = self.headers.get_all(name, [])
        return values[0] if len(values) == 1 else ""

    def local(self):
        return (self.client_address[0] == "127.0.0.1" and self.one("Host") == self.server.address
                and "Transfer-Encoding" not in self.headers and time.monotonic() < self.server.deadline)

    def do_GET(self):
        if not self.local() or self.path not in self.server.pages:
            return self.send_error(404)
        mime, page = self.server.pages[self.path]
        self.reply(200, page, mime)

    def stream(self, command):
        # HTTP/1.0 closes after the last line. A lost reader must not interrupt a save.
        self.reply(200, None, "application/x-ndjson")
        connected = True

        def emit(row):
            nonlocal connected
            if connected:
                try:
                    self.wfile.write(canonical(row) + b"\n")
                except OSError:
                    connected = False

        def progress(step, action):
            emit({"step": step, "action": action})

        try:
            snapshot = self.server.desk.command(command, progress=progress)
        except Rejected as exc:
            emit({"rejected": str(exc)})
        except Exception as exc:
            self.server.failure = exc
            emit({"error": "DESK_STOPPED"})
        else:
            emit({"saved": snapshot})

    def do_POST(self):
        if not (self.local() and self.path == "/desk" and self.one("Origin") == self.server.origin and
                self.one("Content-Type") == "application/json" and
                secrets.compare_digest(self.one("X-Desk-Key").encode(), self.server.key.encode())):
            return self.send_error(403)
        length = self.one("Content-Length")
        if not length.isascii() or not length.isdecimal() or len(length) > 4 or not 0 < int(length) <= MAX_COMMAND:
            return self.send_error(413)
        raw = self.rfile.read(int(length))
        if len(raw) != int(length) or not self.local():
            return self.send_error(400)
        try:
            command = strict(raw)
        except (ValueError, RecursionError):
            return self.send_error(400)
        if (self.one("Accept") == "application/x-ndjson" and type(command) is dict
                and command.get("op") in ("begin", "deliver")):
            return self.stream(command)
        try:
            result = self.server.desk.command(command)
        except Rejected as exc:
            return self.reply(409, canonical({"error": str(exc)}))
        except Exception as exc:
            # Never repeat a call or send private paths back to the browser after an uncertain save.
            self.server.failure = exc
            return self.reply(500, canonical({"error": "DESK_STOPPED"}))
        self.reply(200, canonical(result))


class LocalDesk(TCPServer):
    timeout = 0.5

    def __init__(self, desk, pages):
        self.desk, self.pages = desk, pages
        self.key = secrets.token_hex(24)
        self.failure = None
        self.handled = 0
        super().__init__(("127.0.0.1", 0), Handler)
        self.address = "127.0.0.1:" + str(self.server_address[1])
        self.origin = "http://" + self.address
        self.deadline = time.monotonic() + LIFETIME

    def verify_request(self, request, client_address):
        self.handled += 1
        return client_address[0] == "127.0.0.1"

    def handle_error(self, request, client_address):
        # Browsers may close a speculative connection or leave while a response is being sent.
        import sys
        exc = sys.exception()
        if not isinstance(exc, (ConnectionError, TimeoutError)):
            self.failure = exc

    def listen(self):
        while not self.desk.stopped and not self.failure and self.handled < MAX_REQUESTS:
            if time.monotonic() >= self.deadline:
                return "EXPIRED"
            self.handle_request()
        if self.failure:
            raise self.failure
        return "CLOSED" if self.desk.stopped else "REQUEST_LIMIT"
