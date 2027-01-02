"""Offline Agent regression lab. Browser requests carry content, never server-side paths."""
import argparse
import errno
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from secrets import SystemRandom
import sys
import time

from demo.inquiry_practice import LIMIT, ROOT, _fresh, _path, _read, error_code, write_new
from demo.prepare_openjiuwen import local
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry import changes, lab, practice
from integrations.openjiuwen.inquiry.session import Once
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict

API = "/api/inquiry-lab"
PAGE = "/effectwitness/workbench"
BUILD = ".local/inquiry-lab/dist"
SPA = re.compile(r"/(?:overview|effectwitness(?:/(?:workbench|cross-domain|agent|live-local|recorded))?|"
                 r"failure-intelligence|(?:agents|runs|executions|failures|regressions|evaluations|comparisons|"
                 r"statistical-evaluations|statistical-comparisons|release-decisions|version-bisects|"
                 r"failure-intelligence/clusters)(?:/[a-zA-Z0-9_-]+)?)/?")
TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2",
         ".png": "image/png", ".webp": "image/webp", ".json": "application/json"}


def assets(folder):
    relative = folder.absolute().relative_to(ROOT)
    need(len(relative.parts) >= 3 and relative.parts[0] == ".local" and relative.name == "dist"
         and ".." not in relative.parts, "BUILD_SCOPE")
    root = local(ROOT, relative)
    page = local(root, Path("index.html")).read_bytes()
    pages = {name: ("text/html", page) for name in ("/", PAGE)}
    # No URL is ever used as a filesystem path.
    for item in local(root, Path("assets")).iterdir():
        if item.suffix in TYPES and re.fullmatch(r"[a-zA-Z0-9._-]+", item.name):
            path = local(root, Path("assets") / item.name)
            pages["/assets/" + item.name] = (TYPES[item.suffix], path.read_bytes())
    need(any(p.endswith(".js") for p in pages), "BUILD_REQUIRED")
    return pages


class Handler(BaseHTTPRequestHandler):
    timeout = 6

    def log_message(self, *args):
        pass

    def reply(self, data, status=200, mime="application/json", pin=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if pin:
            self.send_header("X-Request-Sha256", pin)
        try:
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A browser may abort a previous read when its selection changes.
            self.close_connection = True

    def allowed(self):
        return (self.headers.get_all("Host") == [self.server.host]
                and not self.headers.get_all("Transfer-Encoding")
                and self.headers.get_all("Origin", []) in ([], [self.server.origin]))

    def do_GET(self):
        if not self.allowed():
            return self.reply(b"{}", 403)
        if self.path == API:
            return self.reply(canonical({"schema": lab.SCHEMA, "attached": list(self.server.reports)}))
        path = self.path.split("?")[0]
        item = self.server.pages.get(PAGE if SPA.fullmatch(path) else path)
        if not item:
            return self.reply(b"{}", 404)
        self.reply(item[1], mime=item[0])

    def do_POST(self):
        if (self.path != API or not self.allowed() or self.headers.get_all("Origin") != [self.server.origin]
                or self.headers.get_all("Content-Type") != ["application/json"]):
            return self.reply(b"{}", 403)
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch("[1-9][0-9]{0,5}", lengths[0]) or int(lengths[0]) > LIMIT:
            return self.reply(b"{}", 413)
        raw = self.rfile.read(int(lengths[0]))
        pin = sha256(raw).hexdigest()
        try:
            need(len(raw) == int(lengths[0]), "INCOMPLETE")
            body = strict(raw)
            if isinstance(body, dict) and ("workflow_probe" in body or
                                          body.get("schema") == "runproof.workflow-probe.v1"):
                from integrations.openjiuwen.inquiry import workflow_probe
                result = workflow_probe.command(body)
            elif isinstance(body, dict) and ("workflow_comparison" in body or
                                          body.get("schema") == "runproof.workflow-comparison.v1"):
                from integrations.openjiuwen.inquiry import workflow_comparison
                result = workflow_comparison.command(body)
            elif isinstance(body, dict) and body.get("regression") == "config":
                from demo.incident import project_config
                result = project_config(body)
            elif isinstance(body, dict) and ("regression" in body or body.get("schema") in (
                    "runproof.incident-suite.v1", "runproof.incident-comparison.v1")):
                from integrations.openjiuwen.inquiry import regression
                result = regression.command(body)
            elif isinstance(body, dict) and ("workflow" in body or body.get("schema") in (
                    "runproof.workflow.v1", "runproof.workflow-report.v1", "runproof.workflow-csv.v1")):
                from integrations.openjiuwen.inquiry import workflow
                result = workflow.command(body)
            elif isinstance(body, dict) and body.get("trial") == "feedback":
                from demo import feedback_trial
                result = feedback_trial.command(body)
            elif isinstance(body, dict) and "feedback" in body:
                from integrations.openjiuwen.inquiry import change_feedback
                result = change_feedback.command(body)
            elif isinstance(body, dict) and "order" in body:
                from demo import evidence_order
                result = evidence_order.command(body)
            elif isinstance(body, dict) and ("native" in body or "native_example" in body):
                from demo import native_review
                result = native_review.command(body)
            elif isinstance(body, dict) and ("changes" in body or body.get("schema") in (changes.INPUT, changes.REPORT)):
                result = changes.command(body)
            elif isinstance(body, dict) and set(body) == {"strategies"}:
                from integrations.openjiuwen.inquiry.change_agent import run
                result = run(body["strategies"])
            elif isinstance(body, dict) and "probe" in body:
                from demo.business_probe import probe
                result = probe(body, self.server.reports)
            else:
                result = lab.command(self.server.group, body)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as error:
            return self.reply(canonical({"error": error_code(error)}), 400, pin=pin)
        self.reply(canonical(result), pin=pin)


class LocalGateway(ThreadingHTTPServer):
    # On Windows another listener may already own a manually chosen port.
    allow_reuse_address = False


def _listen(port):
    # Some hosts assign low ephemeral ports, including ports blocked by the browser.
    # Bind directly, never test a port and release it before starting the service.
    if port:
        return LocalGateway(("127.0.0.1", port), Handler)
    for candidate in SystemRandom().sample(range(49152, 65536), 8):
        try:
            return LocalGateway(("127.0.0.1", candidate), Handler)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise
    raise ValueError("NO_AVAILABLE_PORT")


def server(group, pages, port=0, reports=None):
    gateway = _listen(port)
    gateway.group, gateway.pages = group, pages
    gateway.reports = reports or {}
    gateway.host = "127.0.0.1:" + str(gateway.server_port)
    gateway.origin = "http://" + gateway.host
    gateway.timeout = 0.5
    return gateway


def change_file(path, pin):
    # Unlike pre-existing exact-byte lab exports, operator inputs may be formatted JSON.
    path = _path(path)
    require_received_directory(ROOT, path.parent, allow_local_root=True)
    raw = read_saved_file(path, changes.LIMIT)
    need(0 < len(raw) <= changes.LIMIT and sha256(raw).hexdigest() == pin, "WRONG_FILE")
    data = strict(raw)
    need(type(data) is dict and data.get("schema") in (changes.INPUT, changes.REPORT), "CHANGE_SCHEMA")
    return data


def review_changes(args):
    data = change_file(*args.file) if args.file else changes.examples()
    result = changes.command(data)
    if args.against:
        need(data["schema"] == changes.REPORT, "REPORT_REQUIRED")
        need(canonical(change_file(*args.against)) == canonical(result["input"]), "SOURCE_MISMATCH")
    if args.out:
        folder = _fresh(args.out)
        write_new(folder / "changes.json", result["input"])
        write_new(folder / "review.json", result)
    rows = result["rows"]
    counts = {name: sum(row["assessment"] == name for row in rows)
              for name in ("supported", "blocked", "unnecessary_hold")}
    print(json.dumps({"cases": len(rows), **counts, "input_sha256": result["input_sha256"],
                      "report_sha256": digest(result), "compared_to_source": bool(args.against),
                      "writes_authorized": False}))
    return 2 if any(row["assessment"] != "supported" or not row["committed"] for row in rows) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cmds = ap.add_subparsers(dest="op", required=True)
    serve = cmds.add_parser("serve", allow_abbrev=False)
    serve.add_argument("--build", type=Path, action=Once)
    serve.add_argument("--port", type=int, action=Once)
    view = serve.add_mutually_exclusive_group()
    view.add_argument("--workflow", action="store_true", help="investigate a multi-system task")
    view.add_argument("--regression", action="store_true", help="turn one incident into a version comparison")
    view.add_argument("--changes", action="store_true", help="open the business change view")
    view.add_argument("--trial", action="store_true", help="compare recorded investigations with and without hints")
    view.add_argument("--native", action="store_true", help="open native file review")
    view.add_argument("--order", action="store_true", help="compare evidence acquisition strategies")
    serve.add_argument("--config-review", action=Once, nargs=2, metavar=("FOLDER", "REPORT_SHA256"))
    serve.add_argument("--acgn-review", action=Once, nargs=4, metavar=("INTENT", "SHA256", "RESPONSE", "SHA256"))
    compare = cmds.add_parser("compare", allow_abbrev=False)
    compare.add_argument("--left", choices=lab.BUILTIN, action=Once)
    compare.add_argument("--right", choices=lab.BUILTIN, action=Once)
    compare.add_argument("--previous", nargs=2, action=Once, metavar=("FILE", "SHA256"))
    compare.add_argument("--route", action="append", nargs=2, metavar=("FILE", "SHA256"))
    compare.add_argument("--out", type=Path, required=True, action=Once)
    measured = cmds.add_parser("measured", allow_abbrev=False)
    measured.add_argument("--pair", action="append", nargs=3, required=True, metavar=("NUMBER", "SUMMARY", "SHA256"))
    measured.add_argument("--out", type=Path, required=True, action=Once)
    check = cmds.add_parser("check", allow_abbrev=False)
    check.add_argument("file")
    check.add_argument("sha256")
    review = cmds.add_parser("changes", allow_abbrev=False, help="check versioned changes offline")
    source = review.add_mutually_exclusive_group(required=True)
    source.add_argument("--examples", action="store_true")
    source.add_argument("--file", nargs=2, action=Once, metavar=("JSON", "SHA256"))
    review.add_argument("--against", nargs=2, action=Once, metavar=("INPUT", "SHA256"))
    review.add_argument("--out", type=Path, action=Once)
    args = ap.parse_args(argv)
    try:
        if args.op == "changes":
            return review_changes(args)
        group = practice.study()
        if args.op == "serve":
            from demo.business_probe import attached
            reports = attached(args.config_review, args.acgn_review)
            with server(group, assets(args.build or Path(BUILD)), args.port or 0, reports) as gateway:
                modes = ("native", "changes", "order", "trial", "workflow", "regression")
                mode = next(("&mode=" + key for key in modes if getattr(args, key)), "")
                print(gateway.origin + PAGE + "?view=lab" + mode, flush=True)
                end = time.monotonic() + 45 * 60
                while time.monotonic() < end:
                    gateway.handle_request()
            return 0
        if args.op == "measured":
            result = lab.measured(group, args.pair)
            write_new(_fresh(args.out) / "lab.json", result)
        elif args.op == "check":
            result = lab.command(group, {"file": _read(args.file, args.sha256, reply=False)})
        else:
            need(not (args.previous and args.left or args.route and args.right), "CONFLICTING_INPUTS")
            previous = lab.command(group, {"file": _read(*args.previous)}) if args.previous else None
            if args.route:
                need(len(args.route) <= len(group), "ROUTE_COUNT")
                result = lab.attach(group, [_read(*p) for p in args.route], args.left or "script", previous)
            else:
                base = {"file": previous} if previous else {"left": args.left or "script"}
                result = lab.command(group, base | {"right": args.right or "adaptive"})
            write_new(_fresh(args.out) / "lab.json", result)
        print(json.dumps(lab.summary(group, result) | {"lab_sha256": digest(result)}))
    except (ValueError, TypeError, OSError, RuntimeError, KeyError, RecursionError, OverflowError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
