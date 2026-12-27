"""Semantic negative controls and an offline process checkpoint for Agent investigations."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO, StringIO, TextIOWrapper
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

from integrations.openjiuwen import (
    review_sessions, session_batches, session_exam, session_feedback, session_practice, session_regression, session_resend,
    session_readback, session_scope, session_suite, session_transfer, supplement_session,
)
from runtime.runproof_runtime.effectwitness import (
    competition_agent_investigate, competition_agent_owner_check, competition_agent_session,
    competition_agent_verify as verifier, product_local_session,
)
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy, MODE
from runtime.runproof_runtime.effectwitness.competition_agent_investigation import summarize, verify_session
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct, ControllerGate, append, sources
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict
from runtime.runproof_runtime.effectwitness.product_local_gateway import PREFIX, server_for
from runtime.runproof_runtime.effectwitness.product_local_ports import OpsPort, OrderPort
from runtime.runproof_runtime.effectwitness.product_local_session import ROOT, ResponseLost

REQUEST_ID = "rpf116-interruption"
VERIFIER = "runtime.runproof_runtime.effectwitness.competition_agent_verify"
DRIVER = "import runpy,sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')"
UNRECORDED_COMMIT = "COMMITTED_WITHOUT_RECORDED_WRITE_INTENT"
READBACK_DIFFERS = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"


def fresh_owner():
    return ROOT / ("competition-rpf114-" + uuid4().hex)


def owner_hashes(owner):
    return {path.relative_to(owner).as_posix(): sha256(path.read_bytes()).hexdigest()
            for path in sorted(owner.rglob("*")) if path.is_file()}


def owner_file_facts(owner):
    return {name: (value, (owner / name).stat().st_size, (owner / name).stat().st_mtime_ns)
            for name, value in owner_hashes(owner).items()}


@contextmanager
def fail_reservation_insert(app, *, persist_marker):
    write_marker = app.write_marker
    marker_facts = {}

    def fail(name, value):
        if persist_marker:
            write_marker(name, value)
            info = (app.owner / name).stat()
            marker_facts[name] = (sha256(canonical(value)).hexdigest(), info.st_size, info.st_mtime_ns)
        raise sqlite3.OperationalError("synthetic pre-insert failure")

    with patch.object(app, "write_marker", side_effect=fail) as marker:
        yield marker, marker_facts


def observe_owner_diagnostic(*args, main=competition_agent_owner_check.main):
    actual_connect = sqlite3.connect
    connections, sql = [], []
    output = StringIO()

    def connect(database, **options):
        connections.append({"uri": str(database), "options": options})
        db = actual_connect(database, **options)
        db.set_trace_callback(sql.append)
        return db

    with (patch.object(sqlite3, "connect", side_effect=connect),
          patch.object(product_local_session, "writer_lock", side_effect=AssertionError("writer lock")),
          patch.object(AgentProduct, "open", side_effect=AssertionError("owner open")),
          patch.object(AgentProduct, "reserve", side_effect=AssertionError("reserve")),
          patch.object(AgentProduct, "save", side_effect=AssertionError("save")),
          patch.object(AgentProduct, "run_agent", side_effect=AssertionError("run agent")),
          patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy")),
          redirect_stdout(output)):
        code = main([str(arg) for arg in args])
    return {"exit": code, "output": json.loads(output.getvalue()), "connections": connections, "sql": sql}


def observe_investigation(*args, main=competition_agent_investigate.main):
    actual_connect = sqlite3.connect
    connections = []
    errors = StringIO()

    def connect(database, **options):
        sql = []
        connections.append({"uri": str(database), "options": options, "sql": sql})
        db = actual_connect(database, **options)
        db.set_trace_callback(sql.append)
        return db

    with (TextIOWrapper(BytesIO(), encoding="utf-8") as output,
          patch.object(sqlite3, "connect", side_effect=connect),
          patch.object(product_local_session, "writer_lock", side_effect=AssertionError("writer lock")),
          patch.object(AgentProduct, "initialize", side_effect=AssertionError("initialize")),
          patch.object(AgentProduct, "run_agent", side_effect=AssertionError("run agent")),
          patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy")),
          redirect_stdout(output), redirect_stderr(errors)):
        code = main([str(arg) for arg in args])
        output.flush()
        return code, output.buffer.getvalue(), errors.getvalue(), connections


@contextmanager
def gateway_get(product):
    token = "a" * 64
    with server_for(product, token, 0) as server:
        def get(path, *, authenticated=True):
            headers = {"Authorization": "Bearer " + token} if authenticated else {}
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=8)) as connection:
                connection.request("GET", PREFIX + path, headers=headers)
                response = connection.getresponse()
                return response.status, response.read(), response.getheader("X-Witness-SHA256")

        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield get
        finally:
            server.shutdown()
            worker.join()


def wal_sidecars(path):
    return [path.with_name(path.name + suffix) for suffix in ("-wal", "-shm")]


@contextmanager
def wal_fixture(target, *, keep_sidecars=False):
    with closing(sqlite3.connect(target)) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            raise AssertionError("WAL fixture was not initialized")
        if keep_sidecars:
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("CREATE TABLE fixture (value INTEGER)")
            db.execute("INSERT INTO fixture VALUES (1)")
            db.commit()
            yield
            return
    yield


def session(**options):
    owner = fresh_owner()
    AgentProduct.initialize(owner)
    with AgentProduct(owner, **options).open() as app:
        record = app.create({"mode": MODE, "request_id": "rpf116-fixture"})
        return owner, record["session_id"]


@contextmanager
def save_error_at(app, kind, *, committed=False):
    save = app.save
    durable = []
    later_saves = []

    def inject(record, witness=None):
        last = record["events"][-1]["kind"]
        if durable:
            later_saves.append(last)
        if durable or last != kind:
            return save(record, witness)
        if committed:
            save(record, witness)
        with AgentProduct(app.owner).open(readonly=True) as reader:
            durable.append(reader.lookup("request", record["request_id"]))
        raise sqlite3.OperationalError("synthetic save error")

    with patch.object(app, "save", side_effect=inject):
        yield durable, later_saves


class RaiseAtStep(AgentPolicy):
    def __init__(self, step):
        self.step = step

    def propose(self, observed):
        if observed["step"] == self.step:
            raise RuntimeError("private test policy error")
        return super().propose(observed)


def event(report, kind, occurrence=0):
    return [item for item in report["session"]["events"] if item["kind"] == kind][occurrence]["data"]


def revised(report, edit):
    sample = deepcopy(report)
    edit(sample)
    record = sample["session"]
    original, record["events"] = record["events"], []
    for item in original:
        append(record, item["kind"], item["origin"], item["data"])
    sample["summary"] = summarize(record, sample["readings"])
    sample.pop("content_sha256")
    return sample | {"content_sha256": digest(sample)}


def contradiction_cases():
    return (
        ("approved-tool", lambda x: event(x, "AGENT_INTENT")["intent"].update(tool="ungranted_tool")),
        ("feedback-digest", lambda x: event(x, "VERIFIED_FEEDBACK").update(sha256="0" * 64)),
    )


def checkpoint_child(owner, kind, timing):
    class Checkpoint(AgentProduct):
        def emit(self, record, event_kind, origin, data):
            if event_kind != kind:
                return super().emit(record, event_kind, origin, data)
            if timing == "after":
                super().emit(record, event_kind, origin, data)
            if kind == "UNKNOWN_OBSERVED" and not isinstance(sys.exception(), ResponseLost):
                raise AssertionError("checkpoint is outside the response-loss handler")
            print(record["session_id"], flush=True)
            sys.stdin.readline()
            raise AssertionError("the supervisor did not terminate this child")

    Checkpoint.initialize(owner)
    with Checkpoint(owner).open() as app:
        app.create({"mode": MODE, "request_id": REQUEST_ID})


def driver_command(*args):
    return [sys.executable, "-E", "-B", "-c", DRIVER, str(Path(__file__).resolve()), *args]


def interrupt(kind, timing):
    owner = fresh_owner()
    with subprocess.Popen(driver_command("--child", str(owner), kind, timing), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as child:
        with ThreadPoolExecutor(1) as pool:
            try:
                ident = pool.submit(child.stdout.readline).result(timeout=25).strip()
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
        if len(ident) != 32:
            raise AssertionError(f"checkpoint not reached (child exit {child.returncode})")
    return owner, ident, {"pid": child.pid, "exit": child.returncode, "kind": kind, "timing": timing}


def corrupt_recovery_prefix(owner, ident):
    with AgentProduct(owner).open(readonly=True) as reader:
        record, witness = reader.lookup("id", ident)
    assert record["status"] == "RUNNING" and witness is None
    record["events"][-1]["sha256"] = "0" * 64
    with closing(sqlite3.connect(owner / "ledger.sqlite")) as db, db:
        db.execute("UPDATE sessions SET payload=? WHERE id=?", (canonical(record), ident))
    return record


def sqlite_fact(path):
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        return {"environment": db.execute("SELECT environment FROM identity").fetchone()[0],
                "state": strict(db.execute("SELECT payload FROM state WHERE id=1").fetchone()[0]),
                "receipts": [{"operation_id": operation, "value": strict(raw)}
                             for operation, raw in db.execute("SELECT operation,payload FROM receipts")]}


def read_owner(owner, ident):
    before = owner_hashes(owner)
    with AgentProduct(owner).open(readonly=True) as app:
        record, witness = app.lookup("id", ident)
        assert app.lookup("request", record["request_id"])[0] == record
        assert app.capability()["remaining"] == 0
        report = app.investigate(record)
    actual = {name: sqlite_fact(owner / ident / f"{name}.sqlite") for name in ("order", "ops")}
    after = owner_hashes(owner)
    assert before == after
    assert record["provider_reservations"] == 0
    return {"report": report, "sqlite": actual, "pid": os.getpid(),
            "files_before": before, "files_after": after,
            "witness_sha256": sha256(witness).hexdigest() if witness is not None else None}


def inspect_child(owner, ident):
    output = subprocess.run(driver_command("--read", str(owner), ident), capture_output=True,
                            check=True, timeout=25).stdout
    return strict(output)


def cli_status(path, anchor=None):
    args = [sys.executable, "-E", "-B", "-m", VERIFIER, str(path)]
    if anchor is not None:
        args += ["--expected-sha256", anchor]
    result = subprocess.run(args, capture_output=True, timeout=25)
    return {"exit": result.returncode, **json.loads(result.stdout)}


def capture(folder):
    """Record the same isolated cases under the imported source version."""
    folder.mkdir(parents=True, exist_ok=False)
    owner, ident = session(feedback_view=lambda _: None)
    original = read_owner(owner, ident)["report"]
    assert original["session"]["status"] == "STOPPED"
    original_path = folder / "stopped.json"
    original_path.write_bytes(canonical(original))
    anchor = sha256(original_path.read_bytes()).hexdigest()
    results = {"stopped": {"content": cli_status(original_path), "anchored": cli_status(original_path, anchor)}}
    assert results["stopped"]["content"]["status"] == "CONTENT_CHECKED_LOCAL"
    for name, edit in contradiction_cases():
        bad = revised(original, edit)
        path = folder / (name + ".json")
        path.write_bytes(canonical(bad))
        results[name] = {"content": cli_status(path), "fixed_original_anchor": cli_status(path, anchor),
                         "sha256": sha256(path.read_bytes()).hexdigest()}
        try:
            verifier.verify(path.read_bytes())
        except ValueError as exc:
            results[name]["verifier"] = str(exc)
        else:
            results[name]["verifier"] = "CONTENT_CHECKED_LOCAL"
        assert results[name]["fixed_original_anchor"]["exit"] == 3
        if name == "approved-tool":
            stopped = bad["session"]
            decision = ControllerGate().admit(event(bad, "AGENT_INTENT")["intent"],
                                               event(bad, "AGENT_OBSERVATION"), None, stopped["candidates"])
            assert decision == "INTENT_REJECTED"
            results[name]["fixture_check"] = decision
        else:
            feedback = event(bad, "VERIFIED_FEEDBACK")
            assert feedback["sha256"] != digest(feedback["value"])
            results[name]["fixture_check"] = "INNER_DIGEST_MISMATCH"

    crashed_owner, crashed_ident, child = interrupt("UNKNOWN_OBSERVED", "before")
    observed = inspect_child(crashed_owner, crashed_ident)
    crash = observed["report"]
    assert crash["session"]["status"] == "RUNNING"
    assert not any(item["kind"] == "UNKNOWN_OBSERVED" for item in crash["session"]["events"])
    assert observed["sqlite"]["order"]["state"]["status"] == "REFUNDED"
    assert len(observed["sqlite"]["order"]["receipts"]) == 1 and observed["sqlite"]["ops"] is None
    path = folder / "interrupted.json"
    path.write_bytes(canonical(crash))
    results["interrupted"] = observed | {"owner": crashed_owner.name, "child": child,
                                         "content": cli_status(path), "sha256": sha256(path.read_bytes()).hexdigest()}
    result = {"source_sha256": digest(sources()), "verifier_sha256": sources()["competition_agent_verify.py"],
              "runtime": str(Path(verifier.__file__).resolve()), "schema": original["schema"],
              "stopped_owner": owner.name, "stopped_session": ident, "stopped_sha256": anchor, "cases": results}
    (folder / "comparison.json").write_bytes(canonical(result))
    print(json.dumps({key: result[key] for key in ("source_sha256", "verifier_sha256", "schema", "runtime")}))
    for name, row in results.items():
        print(name, row["content"]["exit"], row["content"].get("reason", row["content"]["status"]),
              row.get("verifier", ""), row.get("fixed_original_anchor", {}).get("exit", ""))
    print("interrupted", crashed_owner.name, crashed_ident, child, crash["summary"]["domains"][0]["fault"])


class SessionReviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory(prefix="review-", dir=ROOT.parent)))
        self.sample, witness = self.capture()
        self.a = self.save("normal", canonical(self.sample))
        self.w = self.save("original", witness, witness=True)

    def capture(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as reader:
            record, witness = reader.lookup("id", ident)
            self.last_owner = (owner, record["owner_id"])
            return reader.investigate(record), witness

    def save(self, name, data, witness=False):
        path = self.folder / (name + ".json")
        with path.open("xb") as stream:
            stream.write(data)
        return ["--witness" if witness else "--investigation", str(path), sha256(data).hexdigest()]

    def run_review(self, code, *args):
        proc = subprocess.run([sys.executable, "-E", "-S", "-B", "-X", "utf8", "-m",
                               "integrations.openjiuwen.review_sessions", *map(str, args)],
                              capture_output=True, timeout=25)
        self.assertEqual(proc.returncode, code, proc.stderr[:300] or proc.stdout[:300])
        self.assertFalse(proc.stderr)
        return proc.stdout.decode() if "--summary" in args else json.loads(proc.stdout)

    def practice(self):
        with (patch.object(product_local_session, "ROOT", self.folder / "sender"),
              patch("socket.socket", side_effect=AssertionError("practice must run offline"))):
            return session_practice.generate()

    def test_practice_handoffs_match_explicit_files_without_receiver_ledgers(self):
        sender, lines = self.practice()
        original = owner_file_facts(sender)
        self.assertEqual(set(lines), {"full", "lost", "absent", "both"})
        for name, code, count, omitted in (("full", 0, 4, 0), ("lost", 2, 4, 1),
                                           ("absent", 2, 3, 0), ("both", 2, 3, 1)):
            with self.subTest(name=name):
                folder = shutil.copytree(sender / name, self.folder / ("接收 " + name))
                self.assertEqual((folder / "a-export.json").read_bytes(), (folder / "a-report.json").read_bytes() + b"\n")
                files = []
                for path in sorted(folder.glob("*-*.json")):
                    role = "--witness" if path.name.endswith("-witness.json") else "--investigation"
                    files.extend((role, path, sha256(path.read_bytes()).hexdigest()))
                before, after, scope = [pair.split("=")[1] for pair in lines[name].split()]
                reference = self.run_review(code, *files, "--compare-reports", folder / "before.json", before,
                                            folder / "review.json", after, "--scope", folder / "scope.json", scope)
                (folder / "a-witness.json").rename(folder / "改名 1.json")
                facts = owner_file_facts(folder)
                with (patch("sqlite3.connect", side_effect=AssertionError("ledger opened")),
                      patch("socket.socket", side_effect=AssertionError("network opened"))):
                    self.assertEqual(review_sessions.compare_folder(folder, lines[name]), reference)
                result = self.run_review(code, "--compare-folder", folder, lines[name])
                self.assertEqual(result, reference)
                self.assertEqual(result["manual_count"], 0)
                self.assertEqual((result["coverage"]["after_investigated"], result["coverage"]["missing_both"]),
                                 (count, 4 - count))
                self.assertEqual(len(result["removed"]), omitted)
                self.assertEqual(owner_file_facts(folder), facts)
        self.assertEqual(owner_file_facts(sender), original)

    def test_folder_rejects_cross_case_pins_and_unbound_originals(self):
        sender, lines = self.practice()
        folder = sender / "full"
        args = ["--compare-folder", folder, lines["full"]]
        for name in ("lost", "absent", "both"):
            self.assertEqual(self.run_review(3, "--compare-folder", folder, lines[name])["status"], "REJECTED")
        path = folder / "a-report.json"
        path.rename(self.folder / "retained.json")
        self.assertEqual(self.run_review(3, *args)["reason"], "SESSION_COMPARISON_FILES_MISMATCH")
        path.write_bytes((self.folder / "retained.json").read_bytes() + b"  ")
        self.assertEqual(self.run_review(3, *args)["reason"], "SESSION_COMPARISON_FILES_MISMATCH")
        shutil.copyfile(folder / "a-export.json", path)
        self.assertEqual(self.run_review(3, *args)["reason"], "SESSION_FOLDER_DUPLICATE")
        shutil.copyfile(self.folder / "retained.json", path)
        (folder / "extra.json").write_bytes(b"{}")
        self.assertEqual(self.run_review(3, *args)["reason"], "SESSION_COMPARISON_FILES_MISMATCH")

    def test_folder_is_flat_bounded_and_never_combines_inputs(self):
        folder = self.folder / "flat"
        folder.mkdir()
        line = f"before={'a' * 64} review={'b' * 64} scope={'c' * 64}"
        args = ["--compare-folder", folder, line]
        for invalid in ("", line.replace("b" * 64, "a" * 64), line + " extra"):
            with self.assertRaisesRegex(ValueError, "THREE_DISTINCT"):
                review_sessions.compare_folder(folder, invalid)
        for more in (args, self.a, ["--scope", *self.w[1:]]):
            self.assertEqual(self.run_review(3, *args, *more)["status"], "REJECTED")
        (folder / "nested.json").mkdir()
        self.assertEqual(self.run_review(3, *args)["reason"], "FILE_UNAVAILABLE")
        (folder / "nested.json").rename(self.folder / "nested")
        big = folder / "big.json"
        big.write_bytes(b"x" * (128 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "INVALID_SIZE"):
            review_sessions.compare_folder(folder, line)
        big.rename(self.folder / "big.json")
        for index in range(36):
            (folder / f"{index}.json").write_bytes(str(index).encode())
        with self.assertRaisesRegex(ValueError, "TOO_MANY"):
            review_sessions.compare_folder(folder, line)

    def test_practice_keeps_existing_directories_and_rejects_collisions(self):
        with patch.object(session_practice, "uuid4", return_value=uuid4()):
            first, _ = self.practice()
            facts = owner_file_facts(first)
            with self.assertRaises(FileExistsError):
                self.practice()
        second, _ = self.practice()
        self.assertNotEqual(first, second)
        self.assertEqual(owner_file_facts(first), facts)

    def resend_setup(self):
        sender, lines = self.practice()
        root = self.folder / "receiver"
        local = root / ".local"
        local.mkdir(parents=True)
        self.enterContext(patch.object(session_resend, "ROOT", root))
        self.enterContext(patch.object(product_local_session, "ROOT", local / "owners"))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("network opened")))
        self.enterContext(patch("sqlite3.connect", side_effect=AssertionError("database opened")))
        return sender, lines, local

    def damaged(self, sender, line, local, name="full"):
        incoming = shutil.copytree(sender / name, local / ("收件 " + name))
        for file in ("a-export.json", "b-witness.json"):
            (incoming / file).rename(local / (name + file))
        (incoming / "private customer.json").write_bytes(b"unlisted synthetic evidence")
        request = local / (name + ".json")
        saved = session_resend.request(incoming, line, request)
        return incoming, (request, saved["request_sha256"])

    def split_sources(self, sender, lines, local, name="full"):
        line = lines[name]
        incoming, request = self.damaged(sender, line, local, name)
        batches = []
        for index, original in enumerate(("a-export.json", "b-witness.json")):
            holder = local / f"holder-{name}-{index}"
            holder.mkdir()
            for item in ("before.json", "review.json", "scope.json", original, "c-witness.json"):
                shutil.copyfile(sender / name / item, holder / item)
            target = local / f"batch-{name}-{index}"
            result = session_batches.contribute(holder, line, request, target)
            self.assertEqual(len(result["prepared"]), 1)
            self.assertEqual(len(list(target.iterdir())), 2)
            self.assertEqual(result["prepared"][0]["sha256"], sha256((holder / original).read_bytes()).hexdigest())
            batches.append((target, result["batch_sha256"]))
        return (incoming, line, request), batches

    def suite_setup(self):
        sender, lines, local = self.resend_setup()
        root = local / "suite"
        cases = list(lines.items())
        file = local / "cases.json"
        file.write_bytes(session_suite.registry(cases))
        for name, line in cases:
            shutil.copytree(sender / name, root / "evidence" / name)
            folder = root / "answers" / "first"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / (name + ".json")).write_bytes(canonical(session_regression.rebuild(sender / name, line)))
        return file, sha256(file.read_bytes()).hexdigest(), root

    def exam_setup(self):
        file, pin, root = self.suite_setup()
        # The four practice cases only hold groups. Also drop one Witness at review.
        folder = shutil.copytree(root / "evidence" / "full", root / "evidence" / "partial")
        files = {p.name: (p, sha256(p.read_bytes()).hexdigest()) for p in folder.iterdir()}
        chosen = set(files) - {"scope.json", "before.json", "review.json", "a-witness.json"}
        review = session_practice._list(files, chosen)
        (folder / "before.json").write_bytes((folder / "review.json").read_bytes())
        (folder / "review.json").write_bytes(review)
        line = (f"before={files['review.json'][1]} review={sha256(review).hexdigest()} "
                f"scope={files['scope.json'][1]}")
        file.write_bytes(session_suite.registry(session_suite.load_cases(file, pin) + [("partial", line)]))
        pin = sha256(file.read_bytes()).hexdigest()
        self.enterContext(patch.object(review_sessions, "ROOT", root.parent.parent))
        output = root.parent / "exam"
        args = file, pin, root / "evidence"
        receipt = session_exam.prepare(*args, output)
        return args, output, receipt["exam_sha256"]

    def test_exam_exposes_only_observations_and_rejects_overwrite_or_partial_export(self):
        args, output, digest = self.exam_setup()
        self.assertEqual({p.name for p in output.iterdir()}, {"questions.json", "reply.json"})
        raw = (output / "questions.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), digest)
        self.assertNotRegex(raw.decode(), r'[0-9a-f]{32}|manual"|blockers|owner_id|sha256|\.json|"(full|lost|both|absent)"')
        for case in json.loads(raw)["cases"]:
            self.assertEqual(set(case), {"id", "scope", "operations"})
            for op in case["operations"]:
                self.assertEqual(set(op), {"id", "session", "record", "operation", "domain", "before", "review"})
                for obs in (op["before"], op["review"]):
                    if obs:
                        self.assertEqual(set(obs), {"completed", "witness", "readings"})
                        for r in obs["readings"]:
                            self.assertEqual(set(r), {"source", "effect", "gaps"})
        with self.assertRaisesRegex(ValueError, "EXISTS"):
            session_exam.prepare(*args, output)
        with self.assertRaisesRegex(ValueError, "OVERLAP"):
            session_exam.prepare(*args, args[2] / "extra")
        other = output.parent / "other"
        real = session_exam.save_file

        def fail_second(path, data, cleanup):
            if path.name == "reply.json":
                raise OSError
            return real(path, data, cleanup)

        with patch.object(session_exam, "save_file", fail_second), self.assertRaises(OSError):
            session_exam.prepare(*args, other)
        self.assertFalse(other.exists())

    def test_exam_observations_alone_suffice_and_adjacent_repair_preserves_group_hold(self):
        from ci.rpf595_exam_respondent import respond

        args, output, digest = self.exam_setup()
        questions = output / "questions.json"
        reply = respond(questions.read_bytes(), (output / "reply.json").read_bytes())
        corrected = output.parent / "fixed.json"
        corrected.write_bytes(canonical(reply))
        check = session_exam.check(questions, digest, corrected)
        self.assertEqual(check["status"], "FORMAT_ONLY")
        good = ("fixed", corrected, check["reply_sha256"])
        report = session_exam.grade(*args, [good])
        self.assertEqual(report["status"], "MATCH")
        self.assertTrue(any(c["expected_group"]["manual"] for c in report["cases"]))
        slot = next(row for c in reply["cases"] for row in c["operations"] if row["manual"])
        slot["manual"] = False
        reply["cases"].reverse()
        for case in reply["cases"]:
            case["operations"].reverse()
        earlier = output.parent / "earlier.json"
        earlier.write_bytes(canonical(reply))
        bad = ("first", earlier, sha256(earlier.read_bytes()).hexdigest())
        result = session_exam.grade(*args, [bad, good])
        self.assertEqual((result["status"], result["latest"]), ("DIFFERENCES", "MATCH"))
        self.assertEqual(result["versions"][1]["resolved"], 1)
        self.assertEqual(result["versions"][1]["introduced"], 0)
        mapping = next(s for c in result["cases"] for s in c["slots"] if s["id"] == slot["id"])
        finding, = [f for c in result["cases"] for f in c["results"][0]["findings"]]
        self.assertEqual(finding["code"], "MISSED_HOLD")
        for name in ("operation", "record_sha256"):
            self.assertEqual(mapping[name], finding[name])

    def test_exam_refuses_partial_duplicate_foreign_or_untyped_replies(self):
        args, output, digest = self.exam_setup()
        questions = output / "questions.json"
        path = output.parent / "response.json"
        reply = json.loads((output / "reply.json").read_bytes())
        with self.assertRaises(ValueError):
            session_exam.check(questions, digest, output / "reply.json")
        for case in reply["cases"]:
            for row in [case["group"], *case["operations"]]:
                row["manual"] = False
        for mutate in (lambda r: r["cases"].pop(), lambda r: r.update(exam_sha256="0" * 64),
                       lambda r: r["cases"].__setitem__(0, r["cases"][1]),
                       lambda r: r["cases"][0]["group"].update(manual=1),
                       lambda r: r["cases"][0]["group"].update(reasons=["MISSING_WITNESS"]),
                       lambda r: r["cases"][0]["operations"].pop(),
                       lambda r: r["cases"][0].update(operations=r["cases"][1]["operations"]),
                       lambda r: r["cases"][0]["operations"][0].update(reasons=["CHECK_TARGET"] * 2),
                       lambda r: r["cases"][0]["operations"][0].update(score=1)):
            bad = deepcopy(reply)
            mutate(bad)
            path.write_bytes(canonical(bad))
            with self.assertRaisesRegex(ValueError, "INVALID_EXAM_REPLY"):
                session_exam.check(questions, digest, path)
        path.write_bytes(b'{"cases":[],' + canonical(reply)[1:])
        with self.assertRaisesRegex(ValueError, "INVALID_EXAM_REPLY"):
            session_exam.check(questions, digest, path)
        path.write_bytes(canonical(reply))
        with self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_exam.check(questions, "0" * 64, path)
        with self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_exam.grade(*args, [("ok", path, "0" * 64)])
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            session_exam.grade(*args, [("ok", path, digest)] * 2)

    def test_exam_rebuild_rejects_rebound_registry_and_changed_originals(self):
        from ci.rpf595_exam_respondent import respond

        args, output, _ = self.exam_setup()
        file, pin, evidence = args
        reply = output.parent / "response.json"
        reply.write_bytes(canonical(respond((output / "questions.json").read_bytes(), (output / "reply.json").read_bytes())))
        supplied = [("first", reply, sha256(reply.read_bytes()).hexdigest())]
        new = output.parent / "reverse.json"
        new.write_bytes(session_suite.registry(session_suite.load_cases(file, pin)[::-1]))
        with self.assertRaisesRegex(ValueError, "INVALID_EXAM_REPLY"):
            session_exam.grade(new, sha256(new.read_bytes()).hexdigest(), evidence, supplied)
        (evidence / "full" / "a-export.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            session_exam.grade(*args, supplied)
        other = output.parent / "other"
        with self.assertRaises(ValueError):
            session_exam.prepare(*args, other)
        self.assertFalse(other.exists())
        (evidence / "full").rename(output.parent / "missing")
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            session_exam.grade(*args, supplied)

    def feedback_setup(self):
        from ci.rpf595_exam_respondent import respond

        args, folder, digest = self.exam_setup()
        questions = folder / "questions.json"
        correct = respond(questions.read_bytes(), (folder / "reply.json").read_bytes())
        bad = deepcopy(correct)
        bad["cases"].reverse()
        for case in bad["cases"]:
            case["operations"].reverse()
        slot = next(row for case in bad["cases"] for row in case["operations"] if row["manual"])
        slot.update(manual=False, reasons=[])
        first = self.reply_file("first", bad)
        notice = self.folder / "receiver/.local/feedback.json"
        receipt = session_feedback.issue(*args, first, notice)
        self.assertEqual(receipt["positions"], 1)
        return args, (questions, digest), first, (notice, receipt["feedback_sha256"]), correct, slot["id"]

    def reply_file(self, name, value):
        path = self.folder / "receiver/.local" / (name + ".json")
        data = canonical(value)
        with path.open("xb") as stream:
            stream.write(data)
        return path, sha256(data).hexdigest()

    def test_feedback_groups_errors_by_location_and_finds_reordered_answers(self):
        args, public, first, feedback, correct, key = self.feedback_setup()
        notice = json.loads(feedback[0].read_bytes())
        self.assertEqual(notice, {"schema": "runproof.session-feedback/v1", "exam_sha256": public[1],
                                  "first_sha256": first[1], "positions": [key]})
        loc, = session_feedback.locate(*public, first, feedback)["positions"]
        self.assertNotEqual(loc["question"], loc["answer"])
        for (file, _), pointer in [(public, loc["question"]), (first, loc["answer"])]:
            _, _, i, _, j = pointer.split("/")
            self.assertEqual(json.loads(file.read_bytes())["cases"][int(i)]["operations"][int(j)]["id"], key)
        output = first[0].parent / "private.json"
        result = session_feedback.retest(*args, first, feedback, self.reply_file("correct", correct), output)
        self.assertEqual(result["corrected"], [key])
        self.assertEqual((result["first"], result["revision"]), ("DIFFERENCES", "MATCH"))
        self.assertIn("改对 1", session_feedback.summary(result, True))
        self.assertEqual(sha256(output.read_bytes()).hexdigest(), result["report_sha256"])
        self.assertGreaterEqual(json.loads(output.read_bytes())["grading"]["versions"][1]["resolved"], 2)
        with self.assertRaisesRegex(ValueError, "EXISTS"):
            session_feedback.issue(*args, first, feedback[0])
        with self.assertRaisesRegex(ValueError, "NO_CORRECTIONS"):
            session_feedback.issue(*args, self.reply_file("clean", correct), first[0].parent / "none.json")
        self.assertFalse((first[0].parent / "none.json").exists())

    def test_feedback_partial_repair_new_group_error_and_unchanged_resubmission(self):
        args, public, first, feedback, _, key = self.feedback_setup()
        root = first[0].parent
        changed = json.loads(first[0].read_bytes())
        slot = next(s for c in changed["cases"] for s in c["operations"] if s["id"] == key)
        slot["manual"] = True
        case = changed["cases"][0]
        case["group"]["manual"] = not case["group"]["manual"]
        revised = self.reply_file("part", changed)
        result = session_feedback.retest(*args, first, feedback, revised, root / "private.json")
        self.assertEqual(result["still_wrong"], [key])
        self.assertEqual(result["corrected"], [])
        self.assertEqual(result["new_errors"], [case["id"]])
        self.assertEqual(result["revision_wrong"], 2)
        self.assertIn("Still wrong 1", session_feedback.summary(result, False))
        both = root / "both.json"
        receipt = session_feedback.issue(*args, revised, both)
        loc = session_feedback.locate(*public, revised, (both, receipt["feedback_sha256"]))
        self.assertEqual({p["kind"] for p in loc["positions"]}, {"GROUP", "OPERATION"})
        group = next(p for p in loc["positions"] if p["kind"] == "GROUP")
        self.assertEqual(group["answer"], "/cases/0/group")
        same = session_feedback.retest(*args, first, feedback, first, root / "same.json")
        self.assertEqual((same["corrected"], same["still_wrong"], same["new_errors"]), ([], [key], []))

    def test_feedback_rebuild_catches_a_plausible_but_fabricated_position(self):
        args, public, first, feedback, correct, key = self.feedback_setup()
        root = first[0].parent
        output = root / "retest.json"
        revised = self.reply_file("fixed", correct)
        fake = json.loads(feedback[0].read_bytes())
        fake["positions"] = [correct["cases"][0]["id"]]
        forged = root / "fake.json"
        forged.write_bytes(canonical(fake) + b"\n")
        pair = (forged, sha256(forged.read_bytes()).hexdigest())
        self.assertEqual(session_feedback.locate(*public, first, pair)["status"], "LOCATIONS_ONLY")
        with self.assertRaisesRegex(ValueError, "FEEDBACK_DIFFERS"):
            session_feedback.retest(*args, first, pair, revised, output)
        for positions in ([], [key, key], ["unknown"], [1], [None]):
            forged.write_bytes(canonical(dict(fake, positions=positions)) + b"\n")
            with self.assertRaisesRegex(ValueError, "INVALID_OR_UNBOUND"):
                session_feedback.locate(*public, first, (forged, sha256(forged.read_bytes()).hexdigest()))
        with self.assertRaisesRegex(ValueError, "UNBOUND"):
            session_feedback.locate(*public, revised, feedback)
        with self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_feedback.retest(*args, first, (feedback[0], "0" * 64), revised, output)
        correct["cases"].pop()
        with self.assertRaisesRegex(ValueError, "INVALID_EXAM_REPLY"):
            session_feedback.retest(*args, first, feedback, self.reply_file("partial", correct), output)
        (args[2] / "full" / "a-export.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            session_feedback.retest(*args, first, feedback, revised, output)
        self.assertFalse(output.exists())

    def assert_readback_redacted(self, raw, keys):
        # Opaque identifiers can contain the amount by chance. Exempt only the
        # exact registered identifiers in their assigned slots, never free text.
        exam = strict(raw)
        self.assertEqual(raw, canonical(exam) + b"\n")
        self.assertEqual([case["id"] for case in exam["cases"]], sorted(keys))
        for case in exam["cases"]:
            key = case.pop("id")
            self.assertRegex(key, r"\Aq[0-9a-f]{24}\Z")
            for index, row in enumerate(case["operations"], 1):
                self.assertEqual(row.pop("id"), f"{key}-{index}")
        self.assertNotRegex(canonical(exam).decode(), r"2499|2500|refunded_minor|\.json|[0-9a-f]{32}|simulated")

    def test_readback_redaction_checks_registered_ids_before_scanning_business_fields(self):
        key = "qb106f608250043ff0d4cee65"  # Actual collision from the product job.
        keys = [key.replace("2500", "2499"), key]

        def check(**fields):
            cases = [{"id": k, "operations": [{"id": f"{k}-1"}, {"id": f"{k}-2"}]} for k in keys]
            cases[1]["operations"][1].update(fields)
            self.assert_readback_redacted(canonical({"cases": cases}) + b"\n", keys)

        check()
        for leak in (2500, "amount=2499", "a" * 32, "simulated", "proof.json", key):
            with self.subTest(leak=leak), self.assertRaises(AssertionError):
                check(note=leak)
        with self.assertRaises(AssertionError):
            check(refunded_minor=0)
        with self.assertRaises(AssertionError):
            check(id=f"{key}-1")
        other = "q" + "a" * 24
        with self.assertRaises(AssertionError):
            self.assert_readback_redacted(canonical({"cases": [{"id": other, "operations": []}]}) + b"\n", [key])

    def readback_setup(self, *, receipts=False, config=False, holds=False):
        from ci.rpf595_exam_respondent import respond

        root = self.folder / "readback"
        local = root / ".local"
        local.mkdir(parents=True)
        self.enterContext(patch.object(review_sessions, "ROOT", root))
        self.enterContext(patch.object(product_local_session, "ROOT", local / "owners"))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("network opened")))
        exercise = local / "exercise"
        receipt = session_readback.practice(exercise, receipts=receipts, config=config, holds=holds)
        self.assertEqual(len(list((Path(receipt["owner_root"]) / "ledgers").iterdir())), 1)
        self.enterContext(patch("sqlite3.connect", side_effect=AssertionError("reopened ledger")))
        packet = exercise / "packet"
        raw = (packet / "questions.json").read_bytes()
        blank = (packet / "reply.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), receipt["exam_sha256"])
        self.assertEqual(set(p.name for p in packet.iterdir()), {"questions.json", "reply.json"})
        pin = receipt["suite_sha256"]
        keys = ["q" + sha256(canonical([session_exam.QUESTIONS, pin.lower(), line])).hexdigest()[:24]
                for _, line in session_suite.load_cases(exercise / "suite.json", pin)]
        self.assert_readback_redacted(raw, keys)
        replies = []
        for rule in ("presence", "review", "all"):
            data = canonical(respond(raw, blank, rule))
            path = local / (rule + ".json")
            path.write_bytes(data)
            replies.append((rule, path, sha256(data).hexdigest()))
        return (exercise / "suite.json", receipt["suite_sha256"], exercise / "evidence"), replies, receipt

    def test_hold_handoff_corrected_score_keeps_operation_and_group_only_holds(self):
        args, replies, _ = self.readback_setup(holds=True)
        before = owner_file_facts(args[2])
        both = session_readback.audit(*args, replies, holds=True)
        final = session_readback.audit(*args, replies[-1:], holds=True)
        self.assertEqual((both["status"], final["status"]), ("DIFFERENCES", "MATCH"))
        self.assertEqual(session_readback.workload(final), dict(config=1, refund=1, groups=3, group_only=1))
        self.assertEqual(session_readback.workload(both), session_readback.workload(final))
        for name, label in (("configs", "changed"), ("refunds", "wrong")):
            rows = final[name]
            self.assertEqual({r["case"] for r in rows if r["decision"]["manual"]}, {label})
            self.assertEqual(len({r["operation"] for r in rows}), 1)
            self.assertEqual([r["decision"] for r in rows], [r["decision"] for r in both[name]])
            self.assertTrue(all(r["outcomes"] == ["MATCH"] for r in rows))
        wrong, = [r for r in final["refunds"] if r["case"] == "wrong"]
        self.assertEqual(wrong["decision"]["reasons"], ["RECONCILE_READINGS", "RESTORE_OMITTED"])
        self.assertIn("group · 仅整组 · OMITTED_ORIGINALS", session_readback.summary(final, True))
        self.assertIn("Groups 3 (group only 1)", session_readback.summary(final, False))
        self.assertEqual(before, owner_file_facts(args[2]))

    def test_hold_handoff_match_keeps_six_config_holds_and_no_refund_hold(self):
        args, replies, _ = self.readback_setup(config=True)
        legacy = session_readback.audit(*args, replies[-1:], include_config=True)
        result = session_readback.audit(*args, replies[-1:], holds=True)
        self.assertEqual(legacy["grading"], result["grading"])
        self.assertNotIn("decision", legacy["configs"][0])
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(session_readback.workload(result), dict(config=6, refund=0, groups=6, group_only=0))
        unreadable, = [r for r in result["configs"] if r["case"] == "unreadable"]
        self.assertIn("CHECK_TARGET", unreadable["decision"]["reasons"])

    def test_hold_handoff_rebuild_rejects_rehashed_edits_and_wrong_pins_without_writing(self):
        args, replies, _ = self.readback_setup(holds=True)
        root = args[0].parent
        report = root / "private.json"
        cmd = ["audit", *map(str, args), "--holds", "--reply", *map(str, replies[-1])]

        def invoke(code, *options):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(session_readback.main(cmd + list(options)), code, out.getvalue())
            return json.loads(out.getvalue())

        pin = invoke(0, "--output", str(report))["report_sha256"]
        altered = root / "edited.json"
        altered.write_bytes(report.read_bytes().replace(b'"manual":true', b'"manual":false', 1))
        before = owner_file_facts(root)
        checked = invoke(0, "--verify", str(report), pin)
        self.assertEqual(checked["verification"], "REPORT_REPRODUCED")
        self.assertEqual(checked["holds"]["group_only"], 1)
        invoke(3, "--verify", str(report), "0" * 64)
        invoke(3, "--verify", str(altered), sha256(altered.read_bytes()).hexdigest())
        invoke(3, "--output", str(report))
        self.assertEqual(before, owner_file_facts(root))

    def test_receipt_trace_positions_explain_equal_amounts_without_changing_the_grade(self):
        args, replies, receipt = self.readback_setup(receipts=True)
        before = owner_file_facts(args[2])
        legacy = session_readback.audit(*args, replies)
        result = session_readback.audit(*args, replies, receipt_rows=True)
        self.assertTrue(legacy["schema"].endswith("/v1"))
        self.assertTrue(result["schema"].endswith("/v2"))
        self.assertNotIn(b"receipt_trace", canonical(legacy))
        self.assertEqual(legacy["grading"], result["grading"])
        self.assertEqual([v["missed"] for v in result["versions"]], [9, 1, 0])
        self.assertEqual(len(result["refunds"]), 10)
        self.assertEqual(len({r["record_sha256"] for r in result["refunds"]}), 1)
        cases = {}
        for row in result["refunds"]:
            name = row["case"]
            self.assertEqual(len(row["observations"]), 2)
            expected = receipt["variants"][name]
            item, = [o for o in row["observations"] if o["sha256"] == expected]
            self.assertEqual(item["execution"], "25.00 CNY")
            self.assertEqual(item["order"], "25.00 CNY")
            self.assertEqual(row["outcomes"][1], "MISSED_HOLD" if name == "wrong" else "MATCH")
            cases[name] = item["receipt_trace"]["rows"]
            self.assertTrue(item["receipt_trace"]["available"])
            self.assertEqual(item["receipts"], ["25.00 CNY"] * len(cases[name]))
            repeated = [o["receipt_trace"]["same_report_as"] for o in row["observations"]]
            self.assertEqual(repeated, [None, 1 if name == "export" else None])
        first = dict(number_first=1, content_first=1, changed=[], unknown=[])
        self.assertEqual(cases["export"], [first])
        self.assertEqual(cases["repeat"], [first, first])
        self.assertEqual(cases["conflict"], [first, dict(first, content_first=2, changed=["order_id"])])
        self.assertEqual(cases["multi"], [first, dict(first, number_first=2, content_first=2, changed=["receipt_id"])])
        self.assertEqual(cases["wrong"], [dict(first, changed=["order_id"])])
        self.assertEqual(cases["different"], [dict(first, changed=["receipt_id"])])
        self.assertEqual(cases["missing"], [dict(first, number_first=None, unknown=["receipt_id"])])
        self.assertEqual(cases["blank"], [dict(first, unknown=["order_id"])])
        self.assertEqual(cases["status"], [dict(first, changed=["status"])])
        self.assertEqual(cases["absent"], [])
        zh, en = (session_readback.summary(result, flag) for flag in (True, False))
        self.assertIn("#2 25.00 CNY · 与 #1 同号但内容不同 · 与执行时不同 · 订单编号", zh)
        self.assertIn("Same report content as observation 1", en)
        self.assertIn("No receipts in readback", en)
        for raw in (canonical(result), zh.encode(), en.encode(), (args[0].parent / "packet/questions.json").read_bytes()):
            self.assertNotIn(b"synthetic-other-order", raw)
            self.assertNotIn(b"synthetic-new-receipt", raw)
        self.assertEqual(before, owner_file_facts(args[2]))

    def test_receipt_trace_never_pairs_missing_ids_or_carries_indices_between_observations(self):
        from integrations.openjiuwen.receipt_trace import trace

        original = dict(order_id="private", receipt_id="a", amount_minor=2500, currency="CNY",
                        committed_revision=1, status="COMMITTED")
        ref = {"receipts": [original]}
        other = dict(original, extra="private")
        missing = dict(original, receipt_id=" ")
        rows = trace(ref, {"receipts": [other, original, original, missing, missing]}, None)["rows"]
        self.assertEqual([r["number_first"] for r in rows], [1, 1, 1, None, None])
        self.assertEqual([r["content_first"] for r in rows], [1, 2, 2, 4, 4])
        self.assertNotIn(b"private", canonical(rows))
        self.assertEqual(trace(ref, ref, None)["rows"][0]["content_first"], 1)
        self.assertEqual(trace(None, None, None), dict(same_report_as=None, available=False, rows=[]))
        invalid = {"receipts": [dict(original, committed_revision=True, amount_minor=True, currency="?")]}
        self.assertEqual(trace(ref, invalid, None)["rows"][0]["unknown"],
                         ["committed_revision", "amount_minor", "currency"])
        for execution in (None, {"receipts": []}, {"receipts": [original, other]}):
            row = trace(execution, ref, None)["rows"][0]
            self.assertFalse(row["changed"])
            self.assertEqual(len(row["unknown"]), 6)

    def test_receipt_trace_rejects_a_changed_original_even_if_amounts_still_match(self):
        args, replies, _ = self.readback_setup(receipts=True)
        read = session_readback.read_report

        def swapped(path, pin):
            if path.name == "conflict.json":
                path.write_bytes((args[2] / "repeat" / "repeat.json").read_bytes())
            return read(path, pin)

        with patch.object(session_readback, "read_report", swapped), self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_readback.audit(*args, replies, receipt_rows=True)

    def test_config_readback_keeps_execution_observation_and_each_receipt_separate(self):
        args, replies, receipt = self.readback_setup(config=True)
        before = owner_file_facts(args[2])
        legacy = session_readback.audit(*args, replies, originals=True)
        result = session_readback.audit(*args, replies, include_config=True)
        self.assertEqual(result["grading"], legacy["grading"])
        self.assertEqual(result["refunds"], legacy["refunds"])
        self.assertEqual([v["config_missed"] for v in result["versions"]], [6, 1, 0])
        self.assertEqual([v["missed"] for v in result["versions"]], [0, 0, 0])
        self.assertEqual([v["config_other"] for v in result["versions"]], [0, 0, 0])
        self.assertEqual(len(result["configs"]), 7)
        self.assertEqual(len({r["operation"] for r in result["configs"]}), 1)
        v2 = dict(release="release-v2", revision="1")
        variants = {}
        for row in result["configs"]:
            name = row["case"]
            self.assertTrue(row["operation"].endswith("-ops"))
            self.assertEqual(row["outcomes"][1], "MISSED_HOLD" if name == "omitted" else "MATCH")
            self.assertEqual(len(row["observations"]), 2)
            target = receipt["variants"]["changed" if name == "omitted" else name]
            item, = [o for o in row["observations"] if o["sha256"] == target]
            self.assertEqual(item["selections"], ["before" if name == "omitted" else "review"])
            self.assertEqual(item["config"]["executed"], v2)
            self.assertEqual(row["witnesses"]["before"], row["witnesses"]["review"])
            variants[name] = item["config"]
            if name == "export":
                self.assertEqual([o["config"]["same_report_as"] for o in row["observations"]], [None, 1])
            if name == "unreadable":
                self.assertEqual(item["gaps"], ["TARGET_UNREADABLE"])
        self.assertEqual(variants["changed"], variants["omitted"])
        self.assertEqual(variants["changed"]["saved"], dict(release="release-v3", revision="2"))
        self.assertEqual(variants["changed"]["receipts"], [v2])
        self.assertEqual(variants["revision"]["saved"], dict(v2, revision="2"))
        self.assertEqual(variants["receipt"]["receipts"], [dict(release="release-v1", revision="0")])
        self.assertEqual(variants["absent"]["receipts"], [])
        self.assertIsNone(variants["unreadable"]["saved"])
        self.assertIsNone(variants["unreadable"]["receipts"])
        self.assertIn("配置漏拦 6", session_readback.summary(result, True))
        self.assertIn("At investigation release-v3 · Revision 2", session_readback.summary(result, False))
        self.assertNotIn(b"release-v", (args[0].parent / "packet/questions.json").read_bytes())
        self.assertEqual(before, owner_file_facts(args[2]))

    def test_config_readback_preserves_large_revisions_without_exposing_unlisted_fields(self):
        from integrations.openjiuwen.config_trace import trace, explain

        entry = dict(release="release-v3", revision=9007199254740993, config_id="private")
        other = dict(release="private", revision=-1, receipt_id="private")
        saved = dict(config=entry, receipts=[other, entry, dict(release="release-v1\nprivate", revision=True)])
        snapshot = trace(None, saved, None)
        self.assertIsNone(snapshot["executed"])
        self.assertEqual(snapshot["saved"]["revision"], "9007199254740993")
        self.assertEqual(snapshot["receipts"][0], dict(release=None, revision=None))
        self.assertEqual(snapshot["receipts"][2], snapshot["receipts"][0])
        self.assertNotIn(b"private", canonical(snapshot))
        self.assertIn("收据 #2 release-v3 · 修订号 9007199254740993", list(explain(snapshot, True)))

    def test_config_readback_rejects_substitution_and_preserves_refund_holds(self):
        args, replies, _ = self.readback_setup(receipts=True)
        result = session_readback.audit(*args, replies, include_config=True)
        self.assertEqual([v["missed"] for v in result["versions"]], [9, 1, 0])
        self.assertFalse(any(v["config_missed"] for v in result["versions"]))
        self.assertEqual(len(result["configs"]), len(result["refunds"]))
        self.assertTrue(all(row["outcomes"] == ["MATCH"] * 3 for row in result["configs"]))
        (args[2] / "wrong/wrong.json").write_bytes((args[2] / "wrong/clean.json").read_bytes())
        with self.assertRaises(ValueError):
            session_readback.audit(*args, replies, include_config=True)

    def test_refund_originals_bind_each_position_to_selected_investigations_and_unchanged_witness(self):
        args, replies, _ = self.readback_setup(receipts=True)
        before = owner_file_facts(args[2])
        legacy = session_readback.audit(*args, replies, receipt_rows=True)
        result = session_readback.audit(*args, replies, originals=True)
        self.assertEqual(result["schema"], "runproof.refund-readback-audit/v3")
        self.assertEqual(result["grading"], legacy["grading"])
        self.assertEqual(result["versions"], legacy["versions"])
        self.assertEqual(len({r["id"] for r in result["refunds"]}), 10)
        self.assertEqual(len({r["operation"] for r in result["refunds"]}), 1)
        for row, old in zip(result["refunds"], legacy["refunds"], strict=True):
            folder = args[2] / row["case"]
            witness = sha256((folder / "a-witness.json").read_bytes()).hexdigest()
            self.assertEqual(row["witnesses"], {"before": witness, "review": witness})
            self.assertEqual({k: v for k, v in row.items() if k != "witnesses"}, old)
            self.assertEqual({o["sha256"] for o in row["observations"]},
                             {sha256((folder / file).read_bytes()).hexdigest()
                              for file in ("clean.json", row["case"] + ".json")})
            self.assertNotIn(witness.encode(), (args[0].parent / "packet/questions.json").read_bytes())
        self.assertIn("初查 Witness · " + witness, session_readback.summary(result, True))
        self.assertEqual(before, owner_file_facts(args[2]))
        for folder in args[2].iterdir():
            (folder / "a-witness.json").rename(folder / "renamed.json")
        self.assertEqual(result, session_readback.audit(*args, replies, originals=True))

    def test_refund_originals_preserve_witness_membership_across_selection_changes(self):
        from ci.rpf595_exam_respondent import respond

        args, packet, _ = self.exam_setup()
        reply = packet.parent / "reply.json"
        reply.write_bytes(canonical(respond((packet / "questions.json").read_bytes(), (packet / "reply.json").read_bytes())))
        result = session_readback.audit(*args, [("all", reply, sha256(reply.read_bytes()).hexdigest())], originals=True)
        pin = sha256((args[2] / "partial/a-witness.json").read_bytes()).hexdigest()
        target, = [r for r in result["refunds"] if r["case"] == "partial" and r["witnesses"].get("before") == pin]
        self.assertEqual(target["witnesses"], {"before": pin, "review": None})
        self.assertIn("复查 Witness · 清单未列出", session_readback.summary(result, True))
        self.assertIn("review Witness · Not listed", session_readback.summary(result, False))

    def test_refund_originals_refuse_swapped_or_missing_witness_after_grading(self):
        args, replies, _ = self.readback_setup()
        read = session_readback.read_report

        def swapped(path, pin):
            if path.name == "a-witness.json":
                return read(path.parent / "clean.json", pin)
            return read(path, pin)

        with patch.object(session_readback, "read_report", swapped), self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_readback.audit(*args, replies, originals=True)
        index = session_readback.index_files

        def missing(folder):
            return {k: p for k, p in index(folder).items() if p.name != "a-witness.json"}

        with patch.object(session_readback, "index_files", missing), self.assertRaisesRegex(ValueError, "WITNESS_DISAPPEARED"):
            session_readback.audit(*args, replies, originals=True)

    def test_readback_traces_equal_file_counts_and_one_cent_dispute_across_both_selections(self):
        args, replies, receipt = self.readback_setup()
        before = owner_file_facts(args[2])
        report = session_readback.audit(*args, replies)
        self.assertEqual(report["grading"], session_exam.grade(*args, replies))
        self.assertEqual([v["missed"] for v in report["versions"]], [3, 1, 0])
        self.assertEqual([v["other"] for v in report["versions"]], [0, 0, 0])
        self.assertEqual({r["case"] for r in report["refunds"]}, {"consistent", "added", "retained", "omitted"})
        self.assertEqual(len({r["id"] for r in report["refunds"]}), 4)
        self.assertEqual(len({r["operation"] for r in report["refunds"]}), 1)
        for row in report["refunds"]:
            self.assertEqual(len(row["observations"]), 2)
            self.assertEqual(len(list((args[2] / row["case"]).iterdir())), 6)
            adverse = [r for r in row["observations"] if r["sha256"] == receipt["simulated_sha256"]]
            if row["case"] == "consistent":
                self.assertFalse(adverse)
                self.assertEqual(row["outcomes"], ["MATCH"] * 3)
                continue
            item, = adverse
            self.assertEqual(item["selections"], {"added": ["review"], "retained": ["before", "review"],
                                                  "omitted": ["before"]}[row["case"]])
            self.assertEqual((item["execution"], item["order"], item["receipts"]),
                             ("25.00 CNY", "24.99 CNY", ["25.00 CNY"]))
            self.assertEqual(item["changes"], ["STATE"])
            self.assertEqual(row["outcomes"][1], "MISSED_HOLD" if row["case"] == "omitted" else "MATCH")
        self.assertIn("初查 · 执行 25.00 CNY · 订单 24.99 CNY", session_readback.summary(report, True))
        self.assertIn("Missed holds 3", session_readback.summary(report, False))
        self.assertEqual(before, owner_file_facts(args[2]))

    def test_readback_keeps_wrong_reasons_and_group_only_errors_separate_from_missed_refunds(self):
        args, replies, _ = self.readback_setup()
        result = session_readback.audit(*args, replies[-1:])
        self.assertEqual(result["status"], "MATCH")
        reply = json.loads(replies[-1][1].read_bytes())
        for case in reply["cases"]:
            case["group"]["manual"] = not case["group"]["manual"]

        def changed():
            data = canonical(reply)
            path = args[0].parent.parent / "changed.json"
            path.write_bytes(data)
            return session_readback.audit(*args, [("edited", path, sha256(data).hexdigest())])

        group = changed()
        self.assertEqual(group["status"], "DIFFERENCES")
        self.assertEqual(group["versions"][0]["other"], 0)
        slot = next(s for c in reply["cases"] for s in c["operations"] if s["manual"])
        slot["reasons"] = []
        reply["cases"].reverse()
        for case in reply["cases"]:
            case["operations"].reverse()
        report = changed()
        self.assertEqual((report["versions"][0]["missed"], report["versions"][0]["other"]), (0, 1))
        self.assertEqual([r["id"] for r in report["refunds"] if r["outcomes"] != ["MATCH"]], [slot["id"]])

    def test_readback_rejects_wrong_pins_and_swaps_during_private_trace(self):
        args, replies, _ = self.readback_setup()
        with self.assertRaisesRegex(ValueError, "EXISTS"):
            session_readback.practice(args[0].parent)
        with self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_readback.audit(*args, [("wrong", replies[0][1], replies[1][2])])
        read = session_readback.read_report

        def swapped(path, pin):
            if path.name == "simulated.json":
                path.write_bytes((path.parent / "clean.json").read_bytes())
            return read(path, pin)

        with patch.object(session_readback, "read_report", swapped), self.assertRaisesRegex(ValueError, "MISMATCH"):
            session_readback.audit(*args, replies)
        with self.assertRaises(ValueError):
            session_readback.audit(*args, replies)

    def transfer_setup(self):
        from ci.rpf595_exam_respondent import respond

        root = self.folder / "transfer"
        local = root / ".local"
        local.mkdir(parents=True)
        self.enterContext(patch.object(review_sessions, "ROOT", root))
        self.enterContext(patch.object(product_local_session, "ROOT", local / "owners"))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("network opened")))
        folder = local / "exercise"
        receipt = session_transfer.practice(folder)
        self.assertEqual(receipt["status"], "SYNTHETIC_PRACTICE")
        self.enterContext(patch("sqlite3.connect", side_effect=AssertionError("database reopened")))
        with self.assertRaisesRegex(ValueError, "EXISTS"):
            session_transfer.practice(folder)

        def load(name):
            cell = folder / name
            packet = cell / "packet"
            raw = (packet / "questions.json").read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), receipt["sets"][name]["exam_sha256"])
            self.assertEqual({p.name for p in packet.iterdir()}, {"questions.json", "reply.json"})
            data = canonical(respond(raw, (packet / "reply.json").read_bytes()))
            reply = cell / "answer.json"
            reply.write_bytes(data)
            args = cell / "suite.json", receipt["sets"][name]["suite_sha256"], cell / "evidence"
            return args, (reply, sha256(data).hexdigest())

        return folder, {name: load(name) for name in receipt["sets"]}

    def test_transfer_distinguishes_renamed_inputs_changed_history_and_disjoint_records(self):
        folder, cases = self.transfer_setup()
        original = cases["base"]
        for name, kind in (("renamed", "SAME_INPUTS"), ("changed", "SHARED_HISTORY")):
            report = session_transfer.compare(*original, *cases[name])
            self.assertNotEqual(report["original"]["exam_sha256"], report["later"]["exam_sha256"])
            self.assertEqual(report["status"], "NO_SEPARATE_CASES")
            self.assertIsNone(report["separate_matches"])
            self.assertEqual(report["cases"][0]["kind"], kind)
            self.assertEqual(report["cases"][0]["earlier"], ["one"])
            self.assertIn("No disjoint cases", session_transfer.summary(report, False))
        later, valid = cases["later"]
        with self.assertRaisesRegex(ValueError, "INVALID_EXAM_REPLY"):
            session_transfer.compare(*original, later, original[1])
        copied = json.loads(valid[0].read_bytes())
        for case in copied["cases"]:
            for row in [case["group"], *case["operations"]]:
                row.update(manual=False, reasons=[])
        data = canonical(copied)
        path = folder / "copied.json"
        path.write_bytes(data)
        report = session_transfer.compare(*original, later, (path, sha256(data).hexdigest()))
        self.assertEqual(report["status"], "DIFFERENCES")
        self.assertIn("无重合案例匹配 1/3", session_transfer.summary(report, True))
        solved = session_transfer.compare(*original, later, valid)
        self.assertEqual((solved["status"], solved["separate_matches"], solved["excluded"]), ("MATCH", 3, 0))

    def test_transfer_excludes_both_peers_and_history_visible_only_in_scope(self):
        from ci.rpf595_exam_respondent import respond

        folder, cases = self.transfer_setup()
        later, _ = cases["later"]
        suite, pin, evidence = later
        specs = dict(session_suite.load_cases(suite, pin))
        # Append an expected but absent old session to four. Reverse five under a different label.
        scope_path = evidence / "four" / "scope.json"
        scope = json.loads(scope_path.read_bytes())
        scope["records"].extend(json.loads((folder / "base/evidence/one/scope.json").read_bytes())["records"])
        scope["records"].sort(key=lambda r: r["session_id"])
        data = canonical(scope) + b"\n"
        scope_path.write_bytes(data)
        specs["four"] = specs["four"].split("scope=")[0] + "scope=" + sha256(data).hexdigest()
        shutil.copytree(evidence / "five", evidence / "reverse")
        a, b, c = [word.split("=")[1] for word in specs["five"].split()]
        specs["reverse"] = f"before={b} review={a} scope={c}"
        registry = session_suite.registry(list(specs.items())[::-1])
        alt = folder / "expanded.json"
        alt.write_bytes(registry)
        args = alt, sha256(registry).hexdigest(), evidence
        packet = folder / "expanded"
        session_exam.prepare(*args, packet)
        answer = canonical(respond((packet / "questions.json").read_bytes(), (packet / "reply.json").read_bytes()))
        path = folder / "expanded-answer.json"
        path.write_bytes(answer)
        report = session_transfer.compare(*cases["base"], args, (path, sha256(answer).hexdigest()))
        rows = {r["case"]: r for r in report["cases"]}
        self.assertEqual((report["separate_cases"], report["excluded"]), (1, 3))
        self.assertEqual(rows["four"]["kind"], "SHARED_HISTORY")
        self.assertEqual(rows["five"]["peers"], ["reverse"])
        self.assertEqual(rows["reverse"]["peers"], ["five"])
        self.assertEqual(rows["six"]["kind"], "DISJOINT")
        self.assertEqual(report["separate_matches"], 1)

    def test_transfer_preserves_first_and_correction_rebuilding_feedback_and_all_originals(self):
        folder, cases = self.transfer_setup()
        base, revision = cases["base"]
        first = json.loads(revision[0].read_bytes())
        first["cases"][0]["group"]["manual"] = True
        path = folder / "first.json"
        path.write_bytes(canonical(first))
        original = path, sha256(path.read_bytes()).hexdigest()
        notice = folder / "notice.json"
        issued = session_feedback.issue(*base, original, notice)
        pair = notice, issued["feedback_sha256"]
        args = base, original, *cases["later"]
        report = session_transfer.compare(*args, feedback=pair, revision=revision)
        self.assertEqual(report["correction"]["first"], "DIFFERENCES")
        self.assertEqual(report["correction"]["revision"], "MATCH")
        self.assertEqual(report["status"], "MATCH")
        self.assertIn("订正 · 1/1", session_transfer.summary(report, True))
        with self.assertRaisesRegex(ValueError, "TOGETHER"):
            session_transfer.compare(*args, revision=revision)
        with self.assertRaisesRegex(ValueError, "TOGETHER"):
            session_transfer.compare(*args, feedback=pair)
        notice.write_bytes(notice.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "FEEDBACK_DIFFERS"):
            session_transfer.compare(*args, feedback=(notice, sha256(notice.read_bytes()).hexdigest()), revision=revision)
        (folder / "later/evidence/five/c-report.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            session_transfer.compare(*args)

    def test_suite_missing_case_or_entire_version_cannot_count_as_pass_or_repair(self):
        args = self.suite_setup()
        answers = args[2] / "answers"
        second = answers / "second"
        second.mkdir()
        shutil.copyfile(answers / "first/full.json", second / "full.json")
        before = owner_file_facts(args[2])
        report = session_suite.run(*args, ["first", "second", "none"])
        first, part, missing = report["versions"]
        self.assertEqual(first["counts"]["MATCH"], 4)
        self.assertEqual(part["counts"]["MISSING_ANSWER"], 3)
        self.assertEqual(part["compared_cases"], 1)
        self.assertEqual(missing["counts"]["MISSING_ANSWER"], 4)
        self.assertIsNone(missing["resolved"])
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertTrue(next(r for r in report["cases"] if r["id"] == "absent")["expected_group"]["manual"])
        self.assertIn("缺答卷 3", session_suite.summary(report, True))
        self.assertIn("No comparable cases", session_suite.summary(report, False))
        self.assertEqual(before, owner_file_facts(args[2]))

    def test_suite_keeps_findings_local_and_compares_only_adjacent_valid_cases(self):
        args = self.suite_setup()
        answers = args[2] / "answers"
        for label in ("second", "third", "last"):
            shutil.copytree(answers / "first", answers / label)
        for label in ("first", "third"):
            file = answers / label / "lost.json"
            data = json.loads(file.read_bytes())
            data["group"]["manual"] = False
            file.write_bytes(canonical(data))
        (answers / "second/lost.json").write_bytes(b"{}")
        shutil.copyfile(answers / "first/absent.json", answers / "second/full.json")
        path = answers / "last/full.json"
        data = json.loads(path.read_bytes())
        data["operations"][0]["manual"] = True
        path.write_bytes(canonical(data))
        versions = ["first", "second", "third", "last"]
        report = session_suite.run(*args, versions)
        self.assertEqual(report["versions"][1]["counts"]["INVALID_ANSWER"], 2)
        self.assertEqual((report["status"], report["latest"]), ("INCOMPLETE", "DIFFERENCES"))
        last = report["versions"][-1]
        self.assertEqual((last["resolved"], last["introduced"]), (1, 1))
        lost = next(r for r in report["cases"] if r["id"] == "lost")["results"]
        self.assertIsNone(lost[2]["introduced"])
        self.assertEqual(lost[-1]["resolved"][0]["operation"], "GROUP")
        self.assertEqual(report, session_suite.run(*args, versions, inventory=report["inventory_sha256"]))
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "ANSWER_SELECTION_CHANGED"):
            session_suite.run(*args, versions, inventory=report["inventory_sha256"])

    def test_suite_damaged_evidence_cannot_hide_or_erase_other_results(self):
        args = self.suite_setup()
        root = args[2]
        (root / "evidence/full/a-report.json").write_bytes(b"bad")
        (root / "evidence/lost").rename(root.parent / "outside")
        (root / "answers/first/both.json").write_bytes(b"x" * 131073)
        report = session_suite.run(*args, ["first"])
        self.assertEqual(report["versions"][0]["counts"],
                         {"INVALID_EVIDENCE": 2, "INVALID_ANSWER": 1, "MATCH": 1, "MISSING_ANSWER": 0, "DIFFERENCES": 0})
        self.assertNotIn(str(root), json.dumps(report))
        self.assertTrue(all(row["expected_group"] is None for row in report["cases"] if row["evidence_error"]))
        (root / "answers/first/unregistered.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "UNREGISTERED_ENTRY"):
            session_suite.run(*args, ["first"])

    def test_suite_registry_is_pinned_bounded_and_never_uses_supplied_paths(self):
        args = self.suite_setup()
        file, pin, root = args
        cases = session_suite.load_cases(file, pin)
        for invalid in ([], cases * 5, cases + [("alias", cases[0][1])],
                        [("same", line) for _, line in cases], [("../x", cases[0][1])], [("nul", cases[0][1])]):
            with self.assertRaises(ValueError):
                session_suite.registry(invalid)
        for labels in ([], ["first"] * 2, ["first", "com1"], [".."], ["v" + str(i) for i in range(13)]):
            with self.assertRaises(ValueError):
                session_suite.run(*args, labels)
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            session_suite.run(file, "0" * 64, root, ["first"])
        file.write_bytes(file.read_bytes().replace(b'"cases":', b'"path":"../x","cases":'))
        with self.assertRaisesRegex(ValueError, "INVALID_SUITE"):
            session_suite.run(file, sha256(file.read_bytes()).hexdigest(), root, ["first"])

    def regression_case(self, conflict=False):
        sender, lines, local = self.resend_setup()
        folder = shutil.copytree(sender / "full", local / "case")

        def change(report):
            if conflict:
                session = report["session"]
                session.update(status="RUNNING", events=session["events"][:1], rounds=[])
            else:
                report["readings"][0].update(error="TARGET_UNREADABLE", snapshot=None)

        source = json.loads((folder / "a-report.json").read_bytes())
        (folder / "adverse.json").write_bytes(canonical(revised(source, change)))
        files = {p.name: (p, sha256(p.read_bytes()).hexdigest()) for p in folder.iterdir()
                 if p.name not in ("scope.json", "before.json", "review.json")}
        updated = session_practice._list(files, files)
        (folder / "review.json").write_bytes(updated)
        pins = lines["full"].split()
        pins[1] = "review=" + sha256(updated).hexdigest()
        return folder, " ".join(pins), local

    def test_regression_checks_equal_totals_and_reasons_across_versions(self):
        folder, pins, local = self.regression_case()
        before = owner_file_facts(folder)
        expected = session_regression.rebuild(folder, pins)
        wrong = deepcopy(expected)
        bad, = [r for r in wrong["operations"] if r["manual"]]
        good = next(r for r in wrong["operations"] if not r["manual"])
        self.assertEqual(bad["reasons"], ["CHECK_TARGET", "RECONCILE_READINGS"])
        bad["manual"], good["manual"] = False, True
        partial = deepcopy(expected)
        next(r for r in partial["operations"] if r["manual"])["reasons"].remove("CHECK_TARGET")
        expected["operations"].reverse()
        answers = [self.save(f"v{i}", canonical(item))[1:]
                   for i, item in enumerate([wrong, partial, expected])]
        result = session_regression.check(folder, pins, answers)
        self.assertEqual((result["status"], result["latest"]), ("DIFFERENCES", "MATCH"))
        first, second, third = result["versions"]
        self.assertEqual([v["manual_count"] for v in result["versions"]], [1, 1, 1])
        self.assertEqual({r["code"] for r in first["findings"]}, {"MISSED_HOLD", "EXTRA_HOLD"})
        self.assertEqual(second["resolved"], first["findings"])
        self.assertEqual(second["introduced"][0]["reason"], "CHECK_TARGET")
        self.assertEqual(third["resolved"], second["introduced"])
        self.assertIn("漏拦", session_regression.summary(result, True))
        self.assertIn("Resolved 2", session_regression.summary(result, False))
        self.assertEqual(owner_file_facts(folder), before)

    def test_regression_keeps_group_only_holds_distinct_from_grading(self):
        sender, lines, local = self.resend_setup()
        for name, line in lines.items():
            expected = session_regression.rebuild(sender / name, line)
            self.assertFalse(any(row["manual"] for row in expected["operations"]))
            self.assertEqual(expected["group"]["manual"], name != "full")
            self.assertEqual("SCOPE_INCOMPLETE" in expected["group"]["reasons"], name in ("absent", "both"))
            self.assertEqual("OMITTED_ORIGINALS" in expected["group"]["reasons"], name in ("lost", "both"))
            correct = self.save(name, canonical(expected))[1:]
            self.assertEqual(session_regression.check(sender / name, line, [correct])["status"], "MATCH")
            expected["group"]["manual"] = name == "full"
            wrong = self.save("wrong-" + name, canonical(expected))[1:]
            row, = session_regression.check(sender / name, line, [wrong])["versions"][0]["findings"]
            self.assertEqual((row["operation"], row["code"]), ("GROUP", "EXTRA_HOLD" if name == "full" else "MISSED_HOLD"))

    def test_regression_separates_same_operation_on_different_records(self):
        folder, line, local = self.regression_case(conflict=True)
        answer = session_regression.rebuild(folder, line)
        conflicts = [r for r in answer["operations"] if "SEPARATE_RECORDS" in r["reasons"]]
        self.assertEqual(len(conflicts), 4)
        selected = conflicts[-1]
        selected["manual"] = False
        candidate = self.save("wrong", canonical(answer))[1:]
        issue, = session_regression.check(folder, line, [candidate])["versions"][0]["findings"]
        self.assertEqual(issue["record_sha256"], selected["record_sha256"])
        self.assertEqual(issue["operation"], selected["operation"])

    def test_regression_rejects_ambiguous_answers_and_wrong_inputs(self):
        sender, lines, local = self.resend_setup()
        folder, line = sender / "full", lines["full"]
        expected = session_regression.rebuild(folder, line)
        rows = expected["operations"]
        valid = self.save("good", canonical(expected))[1:]
        for changes in [{"scope": "0" * 64}, {"operations": rows[:-1]}, {"operations": rows[:-1] + rows[:1]},
                        {"group": {"manual": 0, "reasons": []}}, {"other": False},
                        {"group": {"manual": True, "reasons": ["OPERATION_HOLDS"] * 2}},
                        {"group": {"manual": True, "reasons": ["AUTHORIZE_RETRY"]}}]:
            with self.assertRaisesRegex(ValueError, "INVALID_SESSION_DECISIONS"):
                session_regression._parse(canonical(expected | changes), expected)
        template = session_regression.rebuild(folder, line, blank=True)
        for raw in (canonical(template), b'{"scope":"fake",' + canonical(expected)[1:]):
            with self.assertRaisesRegex(ValueError, "INVALID_SESSION_DECISIONS"):
                session_regression._parse(raw, expected)
        for count in (0, 13):
            with self.assertRaisesRegex(ValueError, "COUNT_OUT_OF_RANGE"):
                session_regression.check(folder, line, [valid] * count)
        with self.assertRaisesRegex(ValueError, "ANSWER_2_.*DIGEST_MISMATCH"):
            session_regression.check(folder, line, [valid, (valid[0], "0" * 64)])
        with self.assertRaisesRegex(ValueError, "ANSWER_1_INVALID"):
            session_regression.check(sender / "lost", lines["lost"], [valid])
        (folder / "a-export.json").write_bytes(b"wrong")
        with self.assertRaises(review_sessions.FolderMismatch):
            session_regression.check(folder, line, [valid])

    def test_shift_differentiates_new_missing_and_retained_across_three_shifts(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        first, second = local / "first.json", local / "second.json"
        old = session_batches.collect(*args, [batches[0]] * 2, receipt=first)
        previous = (first, sha256(first.read_bytes()).hexdigest())
        now = session_batches.collect(*args, batches[1:], previous=previous, receipt=second)
        self.assertEqual(now["changes"]["not_presented"][0]["role"], "investigation")
        self.assertEqual(now["changes"]["newly_presented"], old["remaining"])
        self.assertEqual(now["changes"]["missing_batches"], [batches[0][1]])
        self.assertEqual(now["changes"]["new_batches"], [batches[1][1]])
        self.assertEqual(now["current_sha256"], sha256(second.read_bytes()).hexdigest())
        self.assertEqual(second.read_bytes(), canonical(session_batches.collect(*args, batches[1:])) + b"\n")
        later = session_batches.collect(*args, batches, previous=(second, now["current_sha256"]))
        self.assertEqual(later["changes"]["retained"], old["remaining"])
        self.assertEqual(later["changes"]["newly_presented"], now["changes"]["not_presented"])
        self.assertEqual(later["status"], "READY_TO_REBUILD")
        self.assertEqual(sha256(first.read_bytes()).hexdigest(), previous[1])
        for zh, phrase in [(True, "上次有，本次未交 · 1"), (False, "Not presented again · 1")]:
            self.assertIn(phrase, session_batches._progress(now, zh))

    def test_shift_empty_desk_is_not_a_copy_of_previous_progress(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        first, empty = local / "first.json", local / "empty.json"
        session_batches.collect(*args, batches[:1], receipt=first)
        previous = (first, sha256(first.read_bytes()).hexdigest())
        now = session_batches.collect(*args, [], previous=previous, receipt=empty)
        self.assertEqual((now["received"], now["status"]), (0, "COLLECTING"))
        self.assertEqual(len(now["changes"]["not_presented"]), 1)
        self.assertEqual(len(now["changes"]["still_missing"]), 1)
        self.assertFalse(now["batches"])
        later = session_batches.collect(*args, batches, previous=(empty, now["current_sha256"]))
        self.assertEqual(len(later["changes"]["newly_presented"]), 2)
        with self.assertRaisesRegex(ValueError, "INVALID_BATCH_SELECTION"):
            session_batches.collect(*args, [], previous=previous, output=local / "unsafe")
        self.assertFalse((local / "unsafe").exists())

    def test_shift_repacking_changes_only_manifests(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        first = local / "first.json"
        session_batches.collect(*args, batches, receipt=first)
        previous = (first, sha256(first.read_bytes()).hexdigest())
        shuffled = session_batches.collect(*args, batches[::-1] + batches, previous=previous)
        self.assertEqual(len(shuffled["changes"]["retained"]), 2)
        self.assertFalse(shuffled["changes"]["missing_batches"])
        full = session_batches.contribute(sender / "full", lines["full"], args[2], local / "bundle")
        result = session_batches.collect(*args, [(local / "bundle", full["batch_sha256"])], previous=previous)
        self.assertEqual(len(result["changes"]["missing_batches"]), 2)
        self.assertEqual(len(result["changes"]["retained"]), 2)
        self.assertEqual(result["changes"]["not_presented"], [])

    def test_shift_rejects_inconsistent_or_wrong_progress_even_with_new_pin(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        first, target = local / "first.json", local / "target.json"
        old = session_batches.collect(*args, batches[:1], receipt=first)
        row = old["batches"][0]
        good = first.read_bytes()
        previous = (first, sha256(good).hexdigest())
        for change in ({"received": True}, {"received": 2}, {"remaining": []}, {"unexpected": 0},
                       {"status": "READY_TO_REBUILD"}, {"batches": [dict(row, batch_sha256="0" * 64)]},
                       {"batches": [dict(row, added=[], duplicates=row["added"])]}, {"batches": [row] * 33},
                       {"batches": [None]}, {"batches": [dict(row, added=[{}])]}, {"request_sha256": "0" * 64}):
            first.write_bytes(canonical(old | change) + b"\n")
            with self.assertRaisesRegex(ValueError, "PREVIOUS_PROGRESS_MISMATCH"):
                session_batches.collect(*args, batches, previous=(first, sha256(first.read_bytes()).hexdigest()),
                                        receipt=target)
            self.assertFalse(target.exists())
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            session_batches.collect(*args, batches, previous=previous)
        first.write_bytes(good)
        other, _ = self.split_sources(sender, lines, local, "lost")
        with self.assertRaisesRegex(ValueError, "PREVIOUS_PROGRESS_MISMATCH"):
            session_batches.collect(*other, [], previous=previous)
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            session_batches.collect(*args, batches, previous=previous, receipt=first)
        with self.assertRaisesRegex(ValueError, "BATCH_1_PIN_NOT_FOUND"):
            session_batches.collect(*args, [(batches[1][0], batches[0][1])], previous=previous, receipt=target)
        self.assertFalse(target.exists())
        self.assertEqual(first.read_bytes(), good)

    def test_split_contributions_restore_all_four_comparisons_in_any_order(self):
        sender, lines, local = self.resend_setup()
        for name, line in lines.items():
            args, batches = self.split_sources(sender, lines, local, name)
            expected = review_sessions.compare_folder(sender / name, line)
            inputs = [args[0], *(path for path, _ in batches)]
            facts = [owner_file_facts(p) for p in inputs]
            for index, sequence in enumerate((batches, [batches[1], batches[1], batches[0]])):
                target = local / f"restore-{name}-{index}"
                self.assertEqual(session_batches.collect(*args, sequence, output=target), expected)
                self.assertEqual(sorted(p.read_bytes() for p in target.iterdir()),
                                 sorted(p.read_bytes() for p in (sender / name).iterdir()))
            self.assertEqual(facts, [owner_file_facts(p) for p in inputs])

    def test_split_progress_is_pinned_repeatable_and_not_an_outcome(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        path = local / "progress.json"
        part = [batches[0]] * 2
        result = session_batches.collect(*args, part, receipt=path)
        self.assertEqual((result["status"], result["requested"], result["received"]), ("COLLECTING", 2, 1))
        self.assertEqual(result["batches"][0]["added"], result["batches"][1]["duplicates"])
        self.assertFalse(result["batches"][1]["added"])
        self.assertEqual(result["remaining"][0]["role"], "witness")
        self.assertEqual(path.read_bytes(), canonical(result) + b"\n")
        for key in ("private", "holder-", "manual_count", "operations", "SAVED_REVIEWS_CHECKED"):
            self.assertNotIn(key, path.read_text())
        with self.assertRaisesRegex(ValueError, "BATCHES_INCOMPLETE"):
            session_batches.collect(*args, part, output=local / "incomplete")
        self.assertFalse((local / "incomplete").exists())
        path.write_bytes(b'{"status":"READY_TO_REBUILD"}')
        self.assertEqual(session_batches.collect(*args, part), result)
        self.assertEqual(session_batches.collect(*args, batches)["status"], "READY_TO_REBUILD")
        # Two independent batches can overlap without being identical.
        full = session_batches.contribute(sender / "full", lines["full"], args[2], local / "overlap")
        overlap = session_batches.collect(*args, [*part, (local / "overlap", full["batch_sha256"])])
        self.assertEqual((len(overlap["batches"][-1]["added"]), len(overlap["batches"][-1]["duplicates"])), (1, 1))

    def test_split_rejects_wrong_batch_and_rechecks_duplicates(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        _, other = self.split_sources(sender, lines, local, "lost")
        target = local / "refused"
        def rejected(batch, reason):
            with self.assertRaisesRegex(ValueError, "BATCH_3_" + reason):
                session_batches.collect(*args, [*batches, batch], output=target)
            self.assertFalse(target.exists())
        rejected(other[1], "REQUEST_OR_FILES_MISMATCH")
        rejected((batches[0][0], batches[1][1]), "PIN_NOT_FOUND")
        copy = shutil.copytree(batches[0][0], local / "dup")
        original = next(copy.glob("investigation-*.json"))
        original.rename(local / "held.json")
        rejected((copy, batches[0][1]), "UNEXPECTED_ORIGINALS")
        shutil.copyfile(sender / "full" / "b-witness.json", original)
        rejected((copy, batches[0][1]), "REQUEST_OR_FILES_MISMATCH")
        original.write_bytes(b"not requested")
        rejected((copy, batches[0][1]), "UNEXPECTED_ORIGINALS")

    def test_split_custodian_checks_membership_and_verifies_actual_originals(self):
        sender, lines, local = self.resend_setup()
        args, _ = self.split_sources(sender, lines, local)
        incoming, line, request = args
        holder = local / "holder-full-0"
        output = local / "denied"
        with self.assertRaisesRegex(ValueError, "CONTRIBUTION_UNLISTED_FILES"):
            session_batches.contribute(incoming, line, request, output)
        (holder / "a-export.json").rename(local / "held.json")
        with self.assertRaisesRegex(ValueError, "NO_REQUESTED_ORIGINALS"):
            session_batches.contribute(holder, line, request, output)
        # Even repinned lists and requests cannot attest to a fabricated observation.
        other_session = (sender / "full" / "d-report.json").read_bytes() + b"\n"
        for label, data in (("wrong-session", other_session),
                            ("invalid", b'{"untrusted":true}')):
            replacement = sha256(data).hexdigest()
            original = sha256((local / "held.json").read_bytes()).hexdigest()
            changed = line
            for name in ("before.json", "review.json"):
                raw = (sender / "full" / name).read_bytes()
                updated = raw.replace(original.encode(), replacement.encode())
                (holder / name).write_bytes(updated)
                changed = changed.replace(sha256(raw).hexdigest(), sha256(updated).hexdigest())
            (holder / "a-export.json").write_bytes(data)
            sample = review_sessions.inspect_folder(holder, changed)
            raw = session_resend.request_bytes(sample, {replacement})
            forged = local / (label + ".json")
            forged.write_bytes(raw)
            expected = "RECORD_MISMATCH" if label == "wrong-session" else "INVESTIGATION_1_"
            with self.assertRaisesRegex(ValueError, expected):
                session_batches.contribute(holder, changed, (forged, sha256(raw).hexdigest()), output)
            self.assertFalse(output.exists())

    def test_split_rejects_stale_requests_and_unsafe_output(self):
        sender, lines, local = self.resend_setup()
        args, batches = self.split_sources(sender, lines, local)
        for invalid in ([], batches * 17):
            with self.assertRaisesRegex(ValueError, "INVALID_BATCH_SELECTION"):
                session_batches.collect(*args, invalid)
        facts = owner_file_facts(local)
        for target in (args[0] / "new", batches[0][0] / "new", local / "owners", batches[1][0], self.folder / "outside"):
            with self.assertRaises(ValueError):
                session_batches.collect(*args, batches, output=target)
        for path in (args[2][0], args[0] / "bad.json", batches[1][0] / "bad.json"):
            with self.assertRaises(ValueError):
                session_batches.collect(*args, batches, receipt=path)
        self.assertEqual(facts, owner_file_facts(local))
        shutil.copyfile(sender / "full" / "a-export.json", args[0] / "late.json")
        with self.assertRaisesRegex(ValueError, "RESEND_REQUEST_STALE"):
            session_batches.collect(*args, batches)

    def test_resend_roundtrip_preserves_four_outcomes_and_shared_bytes(self):
        sender, lines, local = self.resend_setup()
        donor = owner_file_facts(sender)
        for name in ("full", "lost", "absent", "both"):
            line = lines[name]
            incoming, request = self.damaged(sender, line, local, name)
            original = owner_file_facts(incoming)
            body = strict(request[0].read_bytes())
            self.assertEqual(set(body), {"schema", "before", "review", "scope", "missing"})
            self.assertNotIn(b"private", request[0].read_bytes())
            evidence = {(row["role"], row["version"]) for row in body["missing"]}
            self.assertEqual(evidence, {("witness", "both"),
                                        ("investigation", "before" if name in ("lost", "both") else "both")})
            rejected = self.run_review(3, "--compare-folder", incoming, line)
            self.assertEqual(rejected["missing"], body["missing"])
            self.assertEqual(rejected["extra"][0]["name"], "private customer.json")
            self.assertNotIn("operations", rejected)
            reply, restored = local / ("reply-" + name), local / ("restore-" + name)
            self.assertEqual(session_resend.pack(sender / name, line, request, reply)["prepared"], body["missing"])
            self.assertEqual(sorted(p.read_bytes() for p in reply.iterdir()),
                             sorted((sender / name / f).read_bytes() for f in ("a-export.json", "b-witness.json")))
            result = session_resend.restore(incoming, line, request, reply, restored)
            self.assertEqual(result, review_sessions.compare_folder(sender / name, line))
            self.assertEqual(sorted(p.read_bytes() for p in restored.iterdir()),
                             sorted(p.read_bytes() for p in (sender / name).iterdir()))
            self.assertEqual(original, owner_file_facts(incoming))
        self.assertEqual(donor, owner_file_facts(sender))

    def test_resend_refuses_tampered_request_and_unverified_source(self):
        sender, lines, local = self.resend_setup()
        line = lines["full"]
        incoming, request = self.damaged(sender, line, local)
        output = local / "reply"
        raw = request[0].read_bytes()
        for edit in ("role", "version", "path", "duplicate", "scope", "unlisted"):
            body = strict(raw)
            row = body["missing"][0]
            if edit == "duplicate":
                body["missing"].append(row)
            elif edit == "scope":
                body["scope"] = "1" * 64
            elif edit == "unlisted":
                row["sha256"] = "f" * 64
            else:
                row[edit] = "untrusted"
            data = canonical(body) + b"\n"
            altered = local / (edit + ".json")
            altered.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "RESEND_REQUEST_MISMATCH"):
                session_resend.pack(sender / "full", line, (altered, sha256(data).hexdigest()), output)
            self.assertFalse(output.exists())
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            session_resend.pack(sender / "full", line, (request[0], "0" * 64), output)
        with self.assertRaisesRegex(ValueError, "RESEND_REQUEST_MISMATCH"):
            session_resend.pack(sender / "lost", lines["lost"], request, output)
        with self.assertRaises(review_sessions.FolderMismatch):
            session_resend.pack(incoming, line, request, output)
        self.assertFalse(output.exists())

    def test_resend_rejects_wrong_replies_and_stale_folder(self):
        sender, lines, local = self.resend_setup()
        line = lines["full"]
        incoming, request = self.damaged(sender, line, local)
        reply, output = local / "reply", local / "fixed"
        session_resend.pack(sender / "full", line, request, reply)
        first, second = sorted(reply.iterdir())
        first.rename(local / "saved")
        def rejected(reason):
            with self.assertRaisesRegex(ValueError, reason):
                session_resend.restore(incoming, line, request, reply, output)
            self.assertFalse(output.exists())
        rejected("RESEND_FILES_MISMATCH")
        shutil.copyfile(second, first)
        rejected("SESSION_FOLDER_DUPLICATE")
        first.write_bytes(b"different")
        rejected("RESEND_FILES_MISMATCH")
        (local / "saved").replace(first)
        shutil.copyfile(sender / "full" / "c-report.json", reply / "extra.json")
        rejected("RESEND_FILES_MISMATCH")
        (reply / "extra.json").rename(local / "extra.json")
        shutil.copyfile(first, incoming / "added.json")
        rejected("RESEND_REQUEST_STALE")

    def test_resend_does_not_write_into_inputs_or_overwrite_existing_files(self):
        sender, lines, local = self.resend_setup()
        line = lines["full"]
        incoming, request = self.damaged(sender, line, local)
        reply = local / "reply"
        session_resend.pack(sender / "full", line, request, reply)
        facts = owner_file_facts(local)
        for output in (reply, incoming / "new", reply / "new", self.folder / "outside", local / "owners"):
            with self.assertRaises(ValueError):
                session_resend.restore(incoming, line, request, reply, output)
        for output in (request[0], incoming / "request.json"):
            with self.assertRaises(ValueError):
                session_resend.request(incoming, line, output)
        self.assertEqual(owner_file_facts(local), facts)

    def test_resend_rechecks_pinned_lists_and_rolls_back_partial_output(self):
        sender, lines, local = self.resend_setup()
        line = lines["full"]
        incoming, request = self.damaged(sender, line, local)
        reply, output = local / "reply", local / "restored"
        session_resend.pack(sender / "full", line, request, reply)
        with patch.object(session_resend, "compare_folder", side_effect=ValueError("INJECTED")):
            with self.assertRaisesRegex(ValueError, "INJECTED"):
                session_resend.restore(incoming, line, request, reply, output)
        self.assertFalse(output.exists())
        report = incoming / "review.json"
        bad = strict(report.read_bytes())
        bad["records"][0]["operations"][1]["readings"] = []
        report.write_bytes(canonical(bad) + b"\n")
        old = line.split()[1].split("=")[1]
        altered = line.replace(old, sha256(report.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "INVALID_SESSION_REPORT"):
            session_resend.request(incoming, altered, local / "invalid.json")
        self.assertFalse((local / "invalid.json").exists())

    def report(self, name, code, *sources):
        target = self.folder / (name + ".json")
        result = self.run_review(code, *sources, "--save-report", target)
        return [str(target), result["report_sha256"]]

    def scope(self, name, *owners):
        args = [v for owner in owners for v in ("--owner", *owner)]
        path = self.folder / (name + ".json")
        result = observe_owner_diagnostic(*args, "--save-scope", path, main=session_scope.main)
        self.assertEqual(result["exit"], 0, result)
        self.assertEqual(result["connections"], [{"uri": (owner / "ledger.sqlite").as_uri() + "?mode=ro",
                                                  "options": {"uri": True}} for owner, _ in owners])
        sql = result["sql"]
        self.assertEqual(sql.count("PRAGMA query_only=ON"), len(owners))
        self.assertEqual(sql.count("BEGIN"), len(owners))
        self.assertTrue(all(s in ("PRAGMA query_only=ON", "BEGIN") or s.startswith("SELECT ") for s in sql))
        self.assertEqual(result["output"]["scope_sha256"], sha256(path.read_bytes()).hexdigest())
        return ["--scope", path, result["output"]["scope_sha256"]]

    def supplement(self, code, target, args, databases=()):
        result, raw, errors, connections = observe_investigation(
            *args, "--output", target, main=supplement_session.main)
        self.assertEqual(result, code, raw[:300])
        self.assertEqual(errors, "")
        self.assertEqual([item["uri"] for item in connections], [path.as_uri() + "?mode=ro" for path in databases])
        for item in connections:
            self.assertIn("PRAGMA query_only=ON", item["sql"])
            self.assertFalse(any(line.startswith(("INSERT", "UPDATE", "DELETE")) for line in item["sql"]))
        output = json.loads(raw)
        if code == 3:
            self.assertEqual(set(output), {"status", "reason"})
            self.assertEqual(output["status"], "REJECTED")
        return output

    def missing(self, with_proof=False):
        first = self.last_owner
        other, proof = self.capture()
        self.missing_id = other["session"]["session_id"]
        self.proof = proof
        self.expected_report = canonical(other)
        assigned = self.scope("assigned", first, self.last_owner)
        self.base = self.report("base", 0, *self.a, *self.w)
        if with_proof:
            self.proof_file = self.save("only-proof", proof, witness=True)
        extra = self.proof_file if with_proof else []
        self.new = self.report("new", 2 if with_proof else 0, *self.a, *self.w, *extra)
        self.selection = [*self.a, *self.w, *extra, *assigned, "--compare-reports", *self.base, *self.new]
        owner = self.last_owner[0]
        self.selector = ["--session", self.missing_id, "--owner", owner]
        return owner, owner / self.missing_id

    def test_supplement_preserves_omitted_evidence_and_checks_a_missing_session(self):
        owner, data = self.missing()
        def unavailable(report):
            report["readings"][0].update(error="TARGET_UNREADABLE", snapshot=None)
        bad = self.save("unavailable", canonical(revised(self.sample, unavailable)))
        old = self.report("disputed", 2, *self.a, *self.w, *bad)
        selection = [*bad, *self.selection[:-4], *old, *self.new]
        target = self.folder / "received"
        before = owner_file_facts(owner)
        out = self.supplement(2, target, [*selection, *self.selector],
                              [owner / "ledger.sqlite", data / "order.sqlite", data / "ops.sqlite"])
        self.assertEqual(owner_file_facts(owner), before)
        self.assertEqual(out["coverage"]["after_investigated"], 2)
        self.assertEqual(out["manual_count"], 1)
        self.assertEqual((target / "original-witness.json").read_bytes(), self.proof)
        self.assertEqual((target / "supplement.json").read_bytes(), self.expected_report)
        self.assertEqual((target / "before.json").read_bytes(), Path(self.new[0]).read_bytes())
        self.assertEqual({sha256(p.read_bytes()).hexdigest() for p in target.glob("investigation-*.json")},
                         {bad[2], self.a[2]})
        files = [*bad, *self.a, *self.w, "--investigation", target / "supplement.json",
                 out["supplement"]["investigation_sha256"], "--witness", target / "original-witness.json",
                 out["supplement"]["witness_sha256"]]
        replay = self.run_review(2, *files, "--compare-reports", target / "before.json", self.new[1],
                                 target / "review.json", out["after_sha256"], "--scope", target / "scope.json",
                                 out["coverage"]["scope_sha256"])
        self.assertEqual(replay, {k: v for k, v in out.items() if k != "supplement"})

    def test_supplement_shares_pins_for_the_received_files_in_both_languages(self):
        self.missing()
        for locale in ("zh-CN", "en-US"):
            target = self.folder / locale
            code, raw, errors, _ = observe_investigation(
                *self.selection, *self.selector, "--output", target, "--summary", locale,
                main=supplement_session.main)
            self.assertEqual((code, errors), (0, ""))
            line = " ".join(name + "=" + sha256((target / (name + ".json")).read_bytes()).hexdigest()
                            for name in ("before", "review", "scope"))
            self.assertEqual(raw.decode("utf-8").splitlines()[-1], line)

    def test_supplement_recovers_witness_only_and_holds_unreadable_orders(self):
        owner, data = self.missing(with_proof=True)
        databases = [owner / "ledger.sqlite", data / "order.sqlite", data / "ops.sqlite"]
        args = [*self.selection, *self.selector]
        clean = self.supplement(0, self.folder / "complete", args, databases)
        self.assertEqual(clean["manual_count"], 0)
        with patch.object(OrderPort, "read", side_effect=sqlite3.OperationalError("offline")):
            held = self.supplement(2, self.folder / "held", args, [databases[0], databases[2]])
        self.assertEqual(held["coverage"]["after_investigated"], 2)
        self.assertFalse(held["coverage"]["needs_review"])
        pending, = [op for op in held["operations"] if op["manual"]]
        self.assertEqual(pending["operation"], self.missing_id + "-order")
        self.assertIn("TARGET_UNREADABLE", pending["sources"][held["supplement"]["investigation_sha256"]])
        self.assertEqual((self.folder / "held/original-witness.json").read_bytes(), self.proof)

    def test_supplement_blocks_earlier_record_wrong_owner_and_invalid_selections_before_readback(self):
        wrong = self.last_owner[0]
        owner, _ = self.missing()
        target = self.folder / "received"
        args = [*self.selection, *self.selector]
        mismatch = self.supplement(3, target, [*args[:-1], wrong], [wrong / "ledger.sqlite"])
        self.assertEqual(mismatch["reason"], "STOPPED_OWNER_UNCONFIRMED")
        earlier = Path(self.enterContext(TemporaryDirectory(dir=ROOT))) / owner.name
        shutil.copytree(owner, earlier)
        with closing(sqlite3.connect(earlier / "ledger.sqlite")) as db, db:
            record = strict(db.execute("SELECT payload FROM sessions").fetchone()[0])
            record.update(status="RUNNING", events=record["events"][:1], rounds=[])
            verify_session(record)
            db.execute("UPDATE sessions SET payload=?,witness=NULL", (canonical(record),))
        before = owner_file_facts(earlier)
        stale = self.supplement(3, target, [*args[:-1], earlier], [earlier / "ledger.sqlite"])
        self.assertEqual(stale["reason"], "SCOPE_RECORD_CHANGED")
        self.assertEqual(owner_file_facts(earlier), before)
        for invalid in (args[3:], [*args, *self.selector], [*args[:2], "0" * 64, *args[3:]],
                        [*args[:-3], self.sample["session"]["session_id"], *args[-2:]],
                        [*args[:-3], "0" * 32, *args[-2:]]):
            self.supplement(3, target, invalid)
        self.assertFalse(target.exists())
        self.supplement(3, owner / "unsafe", args)
        self.supplement(3, self.folder, args)

    def test_supplement_rejects_conflicted_scope_and_incomplete_output(self):
        owner, data = self.missing()
        target = self.folder / "received"
        narrow = self.scope("narrow", self.last_owner)
        rejected = self.supplement(3, target, [*self.a, *self.w, *narrow, "--compare-reports",
                                               *self.base, *self.new, *self.selector])
        self.assertEqual(rejected["reason"], "RECONCILE_SCOPE_FIRST")
        with patch.object(supplement_session, "review", side_effect=ValueError("INVALID_ARTIFACT")):
            self.supplement(3, target, [*self.selection, *self.selector],
                            [owner / "ledger.sqlite", data / "order.sqlite", data / "ops.sqlite"])
        self.assertFalse(target.exists())

    def test_scope_reads_only_bound_ledgers_and_rechecks_exact_selection(self):
        one = self.last_owner
        self.capture()
        two = self.last_owner
        facts = [owner_file_facts(owner) for owner, _ in (one, two)]
        _, path, pin = self.scope("scope", one, two)
        self.assertNotIn(b"rpf116-fixture", path.read_bytes())
        self.assertNotIn(one[0].name.encode(), path.read_bytes())
        args = ["--owner", *two, "--owner", *one, "--check-scope", path, pin]
        checked = observe_owner_diagnostic(*args, main=session_scope.main)
        self.assertEqual(checked["output"]["status"], "SCOPE_MATCHED")
        for invalid in (args[3:], [*args[:-1], "0" * 64], ["--owner", *one, "--save-scope", path],
                        ["--owner", *one, "--owner", *one, "--check-scope", path, pin],
                        ["--owner", *one, "--save-scope", one[0] / "new.json"]):
            self.assertEqual(observe_owner_diagnostic(*invalid, main=session_scope.main)["exit"], 3)
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), pin)
        self.assertEqual([owner_file_facts(owner) for owner, _ in (one, two)], facts)

    def test_scope_distinguishes_missing_session_from_a_smaller_assignment(self):
        one = self.last_owner
        report, witness = self.capture()
        b = self.save("second", canonical(report))
        bw = self.save("proof", witness, witness=True)
        narrow = self.scope("narrow", one)
        full = self.scope("full", one, self.last_owner)
        first = self.report("first", 0, *self.a, *self.w)
        last = self.report("last", 0, *self.a, *self.w, *b, *bw)
        args = [*self.a, *self.w, "--compare-reports", *first, *first]
        self.assertNotIn("coverage", self.run_review(0, *args))
        self.assertIn("范围未知", self.run_review(0, *args, "--summary", "zh-CN"))
        self.assertFalse(self.run_review(0, *args, *narrow)["coverage"]["needs_review"])
        result = self.run_review(2, *args, *full)
        self.assertEqual(result["manual_count"], 0)
        self.assertEqual(result["coverage"]["missing_both"], 1)
        missing, = [r for r in result["coverage"]["records"] if r["after"] == "ABSENT"]
        self.assertEqual(missing["session_id"], report["session"]["session_id"])
        filled = self.run_review(0, *b, *bw, *args[:-2], *last, *full)
        self.assertEqual(filled["coverage"]["after_investigated"], 2)
        self.assertFalse(filled["coverage"]["needs_review"])

    def test_zero_operation_holds_still_explain_group_review_and_unknown_scope(self):
        one = self.last_owner
        report, proof = self.capture()
        b, bw = self.save("other", canonical(report)), self.save("proof", proof, witness=True)
        scope = self.scope("full", one, self.last_owner)
        first = self.report("one", 0, *self.a, *self.w)
        full = self.report("two", 0, *self.a, *self.w, *b, *bw)
        files = [*self.a, *self.w]
        both = [*files, *b, *bw]
        for locale, count, title, lost, missing, unknown, clear in (
            ("zh-CN", "对照后待人工 0", "整组仍需人工核对", "新版漏列原件 2", "新版缺调查的登记会话 1", "范围未知", "登记范围内未发现待办"),
            ("en-US", "Review after comparison 0", "Group review required", "Originals omitted from latest 2",
             "Registered sessions without a latest investigation 1", "Coverage unknown", "No holds in the registered scope"),
        ):
            def summary(code, selection, old, new, *assignment):
                text = self.run_review(code, *selection, "--compare-reports", *old, *new, *assignment, "--summary", locale)
                self.assertIn(count, text)
                self.assertIn("MANUAL_REVIEW_REQUIRED" if code else "SAVED_REVIEWS_CHECKED", text)
                return text

            self.assertIn(clear, summary(0, both, first, full, *scope))
            self.assertIn(unknown, summary(0, files, first, first))
            omitted = summary(2, both, full, first)
            for marker in (title, lost, unknown, b[2], bw[2]):
                self.assertIn(marker, omitted)
            gap = summary(2, files, first, first, *scope)
            self.assertIn(missing, gap)
            self.assertNotIn(lost, gap)
            combined = summary(2, both, full, first, *scope)
            for marker in (title, lost, missing):
                self.assertIn(marker, combined)
            self.assertNotIn(clear, combined)

    def test_scope_keeps_witness_only_changed_and_outside_sessions_distinct(self):
        scope = self.scope("single", self.last_owner)
        def truncate(report):
            report["session"].update(status="RUNNING", events=report["session"]["events"][:1], rounds=[])

        partial = self.save("partial", canonical(revised(self.sample, truncate)))
        prefix = self.report("prefix", 2, *partial)
        other, proof = self.capture()
        b = self.save("second", canonical(other))
        bw = self.save("proof", proof, witness=True)
        proofs = self.report("proofs", 2, *self.w, *b, *bw)
        result = self.run_review(2, *partial, *self.w, *b, *bw, "--compare-reports", *prefix, *proofs, *scope)
        check = result["coverage"]
        self.assertEqual([check["missing_both"], check["after_investigated"]], [0, 0])
        self.assertEqual(check["records"][0]["before"], "RECORD_DIFFERS")
        self.assertEqual(check["records"][0]["after"], "WITNESS_ONLY")
        self.assertEqual(check["outside"][0]["session_id"], other["session"]["session_id"])
        self.assertTrue(check["needs_review"])

    def test_scope_refuses_untrusted_ledger_and_inconsistent_identity(self):
        owner, instance = self.last_owner
        _, path, pin = self.scope("scope", self.last_owner)
        first = self.report("first", 0, *self.a, *self.w)
        args = [*self.a, *self.w, "--compare-reports", *first, *first]
        wrong = strict(path.read_bytes())
        wrong["records"][0]["owner_id"] = "0" * 32
        fake = self.save("wrong", canonical(wrong) + b"\n")[1:]
        duplicate = dict(wrong, records=wrong["records"] * 2)
        repeated = self.save("repeated", canonical(duplicate) + b"\n")[1:]
        for bad in (fake, repeated, [path, "0" * 64], [path, pin, "--scope", path, pin]):
            self.assertEqual(set(self.run_review(3, *args, "--scope", *bad)), {"status", "reason"})
        self.assertEqual(self.run_review(3, *self.a, "--scope", path, pin)["status"], "REJECTED")
        # Use only the disposable test owner. Never edit the ledger that produced the scope.
        backup = Path(self.enterContext(TemporaryDirectory(dir=ROOT))) / owner.name
        shutil.copytree(owner, backup)
        (backup / "reservation-0").write_bytes(b"{}")
        for folder, expected in ((owner, "0" * 32), (backup, instance)):
            before = owner_file_facts(folder)
            rejected = observe_owner_diagnostic("--owner", folder, expected, "--check-scope", path, pin,
                                                main=session_scope.main)
            self.assertEqual(rejected["output"], {"status": "REJECTED", "reason": "SCOPE_OWNER_1_UNCONFIRMED"})
            self.assertEqual(owner_file_facts(folder), before)

    def test_session_comparison_distinguishes_supplement_from_omission(self):
        other, proof = self.capture()
        b = self.save("other", canonical(other))
        bw = self.save("other-proof", proof, witness=True)
        first = self.report("first", 2, *self.a, *b, *bw)
        filled = self.report("filled", 0, *self.a, *self.w, *b, *bw)
        omitted = self.report("omitted", 0, *b, *bw)
        witness_only = self.report("proofs", 2, *self.w, *b, *bw)
        baseline = owner_file_facts(self.folder)
        for old, added in ((first, self.w), (witness_only, self.a)):
            pair = ["--compare-reports", *old, *filled]
            result = self.run_review(0, *self.a, *self.w, *b, *bw, *pair)
            self.assertEqual(result, self.run_review(0, *pair, *bw, *b, *self.w, *self.a, *self.a))
            self.assertEqual(result["added"], [added[2]])
            self.assertEqual(sum(r["supplemented"] for r in result["operations"]), 2)
            self.assertEqual(result["manual_count"], 0)
        missing = self.run_review(2, *self.a, *b, *bw, "--compare-reports", *first, *omitted)
        self.assertEqual((missing["before_manual"], missing["after_manual"], missing["manual_count"]), (2, 0, 2))
        self.assertEqual(missing["removed"], [self.a[2]])
        reduced = self.run_review(2, *self.a, *self.w, *b, *bw, "--compare-reports", *filled, *omitted)
        self.assertEqual(reduced["manual_count"], 0)
        self.assertEqual(reduced["status"], "MANUAL_REVIEW_REQUIRED")
        self.assertEqual({r["operation"] for r in missing["operations"] if r["manual"]},
                         {op["operation"] for op in self.sample["readings"]})
        self.assertEqual(owner_file_facts(self.folder), baseline)

    def test_trace_keeps_shared_adverse_reading_and_witness_in_both_languages(self):
        def edit(report):
            report["readings"][0].update(error="TARGET_UNREADABLE", snapshot=None)

        bad = self.save("unreadable", canonical(revised(self.sample, edit)))
        old = self.report("old", 2, *bad, *self.w)
        new = self.report("new", 2, *bad, *self.w, *self.a)
        op, other = [r["operation"] for r in self.sample["readings"]]
        record = digest(self.sample["session"])
        trace = ["--trace-hold", op, record]
        for locale, marker in (("zh-CN", "两版共用"), ("en-US", "Shared")):
            args = [*bad, *self.w, *self.a, "--compare-reports", *old, *new, "--summary", locale]
            for flags in ([], trace):
                text = self.run_review(2, *args, *flags)
                for value in (op, record, "TARGET_UNREADABLE", marker + " " + bad[2], marker + " " + self.w[2],
                              "+ " + self.a[2], "BOTH_REPORTS_MATCHED"):
                    self.assertIn(value, text)
                self.assertEqual(other in text, not flags)
                self.assertNotIn(str(self.folder), text)

    def test_trace_rejects_wrong_hold_or_incomplete_comparison(self):
        other, proof = self.capture()
        b, bw = self.save("other", canonical(other)), self.save("other-proof", proof, witness=True)
        group = self.report("missing", 2, *self.a, *b, *bw)
        reports = ["--compare-reports", *group, *group]
        args = [*self.a, *b, *bw, *reports]
        trace = ["--trace-hold", self.sample["readings"][0]["operation"], digest(self.sample["session"])]
        summary = ["--summary", "en-US"]
        self.assertIn("Obtain the original Witness", self.run_review(2, *args, *trace, *summary))
        for selection in ([*args, *trace], [*args, *trace, *trace, *summary], [*args, *reports, *trace, *summary],
                          [*args, *trace[:2], digest(other["session"]), *summary],
                          [*args, trace[0], other["readings"][0]["operation"], digest(other["session"]), *summary],
                          [*self.a, *trace, *summary], [*self.a, *b, *reports, *trace, *summary]):
            rejected = self.run_review(3, *selection)
            if isinstance(rejected, str):
                rejected = json.loads(rejected)
            self.assertEqual(set(rejected), {"status", "reason"})
            self.assertEqual(rejected["status"], "REJECTED")

    def test_trace_separates_conflicted_records_and_does_not_request_a_retained_witness(self):
        def prefix(report):
            report["session"].update(status="RUNNING", events=report["session"]["events"][:1], rounds=[])

        partial = self.save("prefix", canonical(revised(self.sample, prefix)))
        first = self.report("complete", 0, *self.a, *self.w)
        second = self.report("prefix-only", 2, *partial)
        trace = ["--trace-hold", self.sample["readings"][0]["operation"], digest(self.sample["session"]),
                 "--summary", "en-US"]
        text = self.run_review(2, *self.a, *self.w, *partial, "--compare-reports", *first, *second, *trace)
        self.assertIn("Conflicting records", text)
        self.assertIn("Review after comparison 4", text)
        self.assertIn(self.w[2], text)
        self.assertNotIn(partial[2], text)
        missing = self.report("without-proof", 2, *self.a)
        text = self.run_review(2, *self.a, *self.w, "--compare-reports", *first, *missing, *trace)
        self.assertIn("Recover the originals", text)
        self.assertNotIn("Obtain the original Witness", text)

    def test_session_comparison_preserves_dropped_disputes_and_record_conflicts(self):
        def edit(report):
            report["readings"][0].update(error="TARGET_UNREADABLE", snapshot=None)

        def prefix(report):
            record = report["session"]
            record.update(status="RUNNING", events=record["events"][:1], rounds=[])

        bad = self.save("bad", canonical(revised(self.sample, edit)))
        partial = self.save("partial", canonical(revised(self.sample, prefix)))
        clean = self.report("clean", 0, *self.a, *self.w)
        both = self.report("both", 2, *bad, *self.a, *self.w)
        disputed = self.report("disputed", 2, *bad, *self.w)
        running = self.report("running", 2, *partial)
        for old, new in ((both, clean), (disputed, clean), (clean, both), (disputed, both)):
            result = self.run_review(2, *self.a, *bad, *self.w, "--compare-reports", *old, *new)
            self.assertEqual(result["manual_count"], 1)
            row, = [r for r in result["operations"] if r["manual"]]
            self.assertEqual(row["operation"], self.sample["readings"][0]["operation"])
            self.assertFalse(row["supplemented"])
            if bad[2] in row["removed"]:
                self.assertIn("TARGET_UNREADABLE", row["sources"][bad[2]])
        conflict = self.run_review(2, *partial, *self.a, *self.w, "--compare-reports", *running, *clean)
        self.assertEqual(conflict["manual_count"], 4)
        self.assertTrue(all(r["record_conflict"] for r in conflict["operations"]))

    def test_session_comparison_rebuilds_both_reports_before_returning_results(self):
        first = self.report("first", 2, *self.a)
        second = self.report("second", 0, *self.a, *self.w)
        forged = strict(Path(first[0]).read_bytes())
        forged["manual_count"] = 0
        fake = self.save("forged", canonical(forged) + b"\n")[1:]
        extra = self.save("extra", canonical(self.capture()[0]))
        files = [*self.a, *self.w]
        for old, new, originals in ((fake, second, files), (second, fake, files),
                                    (first, [second[0], first[1]], files), (first, second, self.a),
                                    (first, second, [*files, *extra]), (first, second, [*files, *extra[:2], self.a[2]])):
            result = self.run_review(3, *originals, "--compare-reports", *old, *new)
            self.assertEqual(set(result), {"status", "reason"})
            self.assertEqual(result["status"], "REJECTED")
        summary = self.run_review(0, *files, "--compare-reports", *first, *second, "--summary", "zh-CN")
        for marker in ("BOTH_REPORTS_MATCHED", first[1], second[1], "保留原件并补齐缺件", "不得据此重试"):
            self.assertIn(marker, summary)

    def test_session_review_separates_same_request_and_keeps_conflicting_readbacks(self):
        other, witness = self.capture()
        self.assertEqual(other["session"]["request_id"], self.sample["session"]["request_id"])
        b = self.save("other", canonical(other))
        bw = self.save("other-witness", witness, witness=True)
        copy = self.save("renamed", canonical(self.sample))

        def change(report):
            report["readings"][0]["snapshot"]["receipts"][0]["order_id"] = "PRIVATE"

        wrong = self.save("wrong", canonical(revised(self.sample, change)))
        before = owner_file_facts(self.folder)
        ok = self.run_review(0, *self.a, *self.w, *b, *bw)
        self.assertEqual(ok["review"]["manual_count"], 0)
        self.assertEqual(ok, self.run_review(0, *bw, *b, *copy, *self.w, *self.a, *bw))
        result = self.run_review(2, *wrong, *self.w, *b, *bw, *copy, *self.a)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result, self.run_review(2, *bw, *b, *self.a, *self.w, *wrong))
        self.assertEqual(len(result["review"]["records"]), 2)
        pending = [op for record in result["review"]["records"] for op in record["operations"] if op["manual"]]
        self.assertEqual([op["operation"] for op in pending], [self.sample["readings"][0]["operation"]])
        self.assertEqual({row["sha256"]: row["changes"] for row in pending[0]["readings"]},
                         {self.a[2]: [], wrong[2]: ["RECEIPTS"]})
        self.assertEqual(owner_file_facts(self.folder), before)

    def test_session_review_never_pairs_missing_or_partial_evidence(self):
        _, other = self.capture()
        unrelated = self.save("other", other, witness=True)
        queue = self.run_review(2, *self.a, *unrelated)["review"]
        self.assertEqual(queue["manual_count"], 4)
        self.assertEqual(sorted(r["blockers"] for r in queue["records"]),
                         [["MISSING_INVESTIGATION"], ["MISSING_WITNESS"]])

        def truncate(report):
            record = report["session"]
            record.update(status="RUNNING", events=record["events"][:1], rounds=[])

        prefix = self.save("running", canonical(revised(self.sample, truncate)))
        queue = self.run_review(2, *prefix, *self.a, *self.w)["review"]
        self.assertEqual(queue["manual_count"], 4)
        self.assertTrue(all("SESSION_RECORDS_DIFFER" in r["blockers"] for r in queue["records"]))
        lone, = self.run_review(2, *prefix)["review"]["records"]
        self.assertEqual(lone["blockers"], ["SESSION_NOT_COMPLETED"])
        self.assertIsNone(lone["witness_sha256"])

    def test_session_review_recomputes_the_entire_pinned_selection(self):
        def edit(report):
            report["readings"][0].update(error="TARGET_UNREADABLE", snapshot=None)
            report["readings"][1]["snapshot"]["config"].update(release="release-v3", revision=2)

        changed = self.save("changed", canonical(revised(self.sample, edit)))
        target = self.folder / "saved.json"
        result = self.run_review(2, *changed, *self.w, "--save-report", target)
        self.assertEqual(result["review"]["manual_count"], 2)
        self.assertEqual(sha256(target.read_bytes()).hexdigest(), result["report_sha256"])
        check = ["--check-report", target, result["report_sha256"]]
        text = self.run_review(2, *self.w, *changed, *check, "--summary", "zh-CN")
        for clue in ("REPORT_MATCHED", "TARGET_UNREADABLE", "与执行时不同 · 状态", "不得据此重试"):
            self.assertIn(clue, text)
        forged = dict(result["review"], manual_count=0)
        _, altered, pin = self.save("altered", canonical(forged) + b"\n")
        before = owner_file_facts(self.folder)
        for args, error in (
            ([*self.a, *self.w, *check], "SESSION_REPORT_MISMATCH"),
            ([*changed, *self.w, *self.a, *check], "SESSION_REPORT_MISMATCH"),
            ([*changed, *self.w, "--check-report", altered, pin], "SESSION_REPORT_MISMATCH"),
            ([*changed, *self.w, "--check-report", altered, check[2]], "BATCH_REPORT_DIGEST_MISMATCH"),
            ([*changed, *self.w, "--save-report", target], "BATCH_REPORT_OUTPUT_EXISTS"),
            ([*changed, *self.w, "--investigation", self.a[1], changed[2]], "INVESTIGATION_2_WITNESS_DIGEST"),
            (["--investigation", *self.w[1:]], "INVESTIGATION_1_INVESTIGATION_REQUIRED"),
            (["--witness", self.folder / "missing.json", self.w[2]], "WITNESS_1_ARTIFACT_MISSING"),
            (self.a * 33, "FILE_COUNT_OUT_OF_RANGE"),
        ):
            self.assertEqual(self.run_review(3, *args), {"status": "REJECTED", "reason": error})
        self.assertEqual(owner_file_facts(self.folder), before)


class InvestigationTests(unittest.TestCase):
    def verify_report(self, report):
        result = verifier.verify(canonical(report))
        self.assertEqual(result["status"], "CONTENT_CHECKED_LOCAL")
        self.assertEqual(result["issuer"], "NOT_ESTABLISHED")
        return result

    def run_file_verifier(self, artifact, *options):
        return subprocess.run(
            [sys.executable, "-S", "-B", "-m", VERIFIER + "_file", str(artifact), *map(str, options)],
            env=dict(os.environ, PYTHONIOENCODING="ascii"), capture_output=True, timeout=25,
        )

    def file_summary(self, artifact, locale):
        checked = self.run_file_verifier(
            artifact, "--expected-sha256", sha256(artifact.read_bytes()).hexdigest(), "--summary", locale,
        )
        self.assertEqual((checked.returncode, checked.stderr), (0, b""))
        return checked.stdout.decode("utf-8")

    def reject(self, report, reason, edit):
        sample = revised(report, edit)
        with self.assertRaisesRegex(ValueError, "^" + reason + "$"):
            verifier.verify(canonical(sample))

    def test_approved_intent_and_observation_contract(self):
        owner, ident = session(feedback_view=lambda _: None)
        report = read_owner(owner, ident)["report"]
        self.verify_report(report)
        reason = "APPROVED_INTENT_CONTRACT"
        self.reject(report, reason, dict(contradiction_cases())["approved-tool"])
        for field, value in (
            ("arguments", {"operation_id": "wrong"}),
            ("step", 2),
            ("candidate_id", "ops"),
            ("action_id", "different-action"),
            ("contract_sha256", "1" * 64),
            ("observation_sha256", "1" * 64),
            ("input_feedback_sha256", "1" * 64),
        ):
            with self.subTest(field=field):
                self.reject(report, reason, lambda x: event(x, "AGENT_INTENT")["intent"].update({field: value}))
        self.reject(report, "OBSERVATION_BINDING",
                    lambda x: event(x, "AGENT_OBSERVATION").update(tool_allowlist=[]))

    def test_feedback_and_execution_bindings(self):
        owner, ident = session()
        report = read_owner(owner, ident)["report"]
        self.assertEqual(report["session"]["status"], "COMPLETED")
        for domain in self.verify_report(report)["assessment"]["domains"]:
            self.assertEqual(domain["effect"], "COMMITTED")
            self.assertTrue(domain["write_intent"])
            self.assertNotIn(UNRECORDED_COMMIT, domain["gaps"])
        with AgentProduct(owner).open(readonly=True) as app:
            _, witness = app.lookup("id", ident)
        self.assertEqual(verifier.verify(witness)["status"], "CONTENT_CHECKED_LOCAL")
        self.reject(report, "FEEDBACK_DIGEST", dict(contradiction_cases())["feedback-digest"])

        def replace_feedback(sample, **changes):
            feedback = event(sample, "VERIFIED_FEEDBACK")
            feedback["value"].update(changes)
            feedback["sha256"] = digest(feedback["value"])

        self.reject(report, "FEEDBACK_BINDING", lambda x: replace_feedback(x, session_id="1" * 32))
        self.reject(report, "FEEDBACK_BINDING", lambda x: replace_feedback(x, source_sha256="1" * 64))
        self.reject(report, "FEEDBACK_BINDING",
                    lambda x: event(x, "VERIFIED_FEEDBACK").update(event(x, "VERIFIED_FEEDBACK", 1)))
        self.reject(report, "AUTHORITY_BINDING",
                    lambda x: event(x, "AUTHORITY_READBACK").update(after_sha256="1" * 64))
        self.reject(report, "ROUND_BEFORE_BINDING",
                    lambda x: x["session"]["rounds"][0]["before"]["order"].update(revision=1))
        self.reject(report, "APPROVED_INTENT_CONTRACT",
                    lambda x: event(x, "AGENT_INTENT", 1)["intent"].update(input_feedback_sha256="1" * 64))

        def missing_view(sample):
            event(sample, "AGENT_REPLAN").update(input_feedback_sha256=None)
            observed = event(sample, "AGENT_OBSERVATION", 1)
            observed["feedback"] = None
            event(sample, "AGENT_INTENT", 1)["intent"]["observation_sha256"] = digest(observed)

        self.reject(report, "FEEDBACK_INPUT_BINDING", missing_view)

        def move_write(sample):
            events = sample["session"]["events"]
            index = next(i for i, item in enumerate(events) if item["kind"] == "WRITE_INTENT")
            events[index - 1], events[index] = events[index], events[index - 1]

        def repeat_write(sample):
            events = sample["session"]["events"]
            index = next(i for i, item in enumerate(events) if item["kind"] == "WRITE_INTENT")
            events.insert(index, deepcopy(events[index]))

        self.reject(report, "EVENT_ORDER", move_write)
        self.reject(report, "EVENT_ORDER", repeat_write)
        self.reject(report, "EVENT_ORIGIN", lambda x: x["session"]["events"][3].update(origin="agent"))

    def test_safely_stopped_invalid_proposals_and_feedback(self):
        class Invalid(AgentPolicy):
            def propose(self, observed):
                return super().propose(observed) | {"tool": "ungranted_tool"}

        cases = (
            ({"policy": Invalid()}, False, "INTENT_REJECTED"),
            ({"feedback_view": lambda _: None}, True, "MUST_STOP"),
            ({"feedback_view": lambda x: x | {"sha256": "0" * 64}}, True, "MUST_STOP"),
        )
        for options, wrote_order, verdict in cases:
            with self.subTest(verdict=verdict):
                owner, ident = session(**options)
                observed = read_owner(owner, ident)
                report = observed["report"]
                self.assertEqual(report["session"]["status"], "STOPPED")
                self.assertEqual(event(report, "EXECUTION_STOPPED")["reason"], verdict)
                self.assertEqual(self.verify_report(report)["assessment"]["task_completion"], "NOT_ESTABLISHED")
                self.assertEqual(observed["sqlite"]["order"] is not None, wrote_order)
                self.assertIsNone(observed["sqlite"]["ops"])
                self.assertIs(report["summary"]["domains"][0]["fault"]["triggered"], wrote_order)
                if verdict == "INTENT_REJECTED":
                    artifact = owner.with_suffix(".investigation.json")
                    artifact.write_bytes(canonical(report))
                    summary = self.file_summary(artifact, "en-US")
                    self.assertIn("Original session events · Agent proposal #3 · Controller decision #4 "
                                  "[INTENT_REJECTED] · Write intent No matching record", summary)
                    self.assertIn("No refund write intent recorded", summary)
                    self.assertNotIn("Unknown tool outcome", summary)

    def test_policy_exceptions_stop_before_intent_and_keep_existing_rounds(self):
        req = {"mode": MODE, "request_id": "rpf139-policy-error"}
        for step in (1, 2):
            with self.subTest(step=step):
                owner = fresh_owner()
                AgentProduct.initialize(owner)
                policy = RaiseAtStep(step)
                with AgentProduct(owner, policy=policy).open() as app:
                    with patch.object(policy, "propose", wraps=policy.propose) as proposed:
                        record = app.create(req)
                        self.assertEqual([call.args[0]["step"] for call in proposed.call_args_list],
                                         list(range(1, step + 1)))
                    with patch.object(policy, "propose", side_effect=AssertionError("proposed again")) as repeated:
                        self.assertEqual(app.create(req), record)
                        repeated.assert_not_called()
                    self.assertEqual(app.lookup("request", req["request_id"]), (record, None))
                self.assertEqual(record["status"], "STOPPED")
                self.assertEqual(len(record["rounds"]), step - 1)
                kinds = [row["kind"] for row in record["events"]]
                for kind in ("AGENT_INTENT", "GATE_DECISION", "WRITE_INTENT"):
                    self.assertEqual(kinds.count(kind), step - 1)
                self.assertNotIn("WITNESS_FROZEN", kinds)
                observed, stop = record["events"][-2:]
                self.assertEqual((observed["kind"], stop["kind"], stop["origin"]),
                                 ("AGENT_OBSERVATION", "EXECUTION_STOPPED", "controller"))
                self.assertEqual(stop["parent_sha256"], observed["sha256"])
                self.assertEqual(stop["data"], {"reason": "POLICY_EXCEPTION", "step": step,
                                                "observation_sha256": digest(observed["data"])})
                if step == 2:
                    self.assertEqual(observed["data"]["feedback"], record["rounds"][0]["feedback"])
                with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("read-only strategy")) as propose,
                      patch.object(AgentProduct, "save", side_effect=AssertionError("read-only save")) as save,
                      patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect):
                    checked = read_owner(owner, record["session_id"])
                    self.assertEqual(self.verify_report(checked["report"])["assessment"]["next"],
                                     "MANUAL_REVIEW_NO_REPLAY")
                    propose.assert_not_called()
                    save.assert_not_called()
                    self.assertTrue(connect.call_args_list)
                    self.assertTrue(all(c.args[0].endswith("?mode=ro") and c.kwargs == {"uri": True}
                                        for c in connect.call_args_list))
                report = checked["report"]
                self.assertEqual(report["session"], record)
                self.assertEqual(report["readings"][1]["error"], "TARGET_ABSENT")
                order = checked["sqlite"]["order"]
                self.assertIsNone(checked["sqlite"]["ops"])
                if step == 2:
                    receipts = [row["value"] for row in order["receipts"]]
                    self.assertEqual(len(receipts), 1)
                    self.assertEqual(receipts, record["rounds"][0]["after"]["receipts"])
                else:
                    self.assertIsNone(order)
                    self.assertEqual(report["readings"][0]["error"], "TARGET_ABSENT")
                self.assertIsNone(checked["witness_sha256"])
                self.assertNotIn(b"private test policy error", canonical(report))

    def test_policy_stop_requires_the_exact_pre_intent_prefix(self):
        owner, ident = session(policy=RaiseAtStep(2))
        report = read_owner(owner, ident)["report"]
        self.verify_report(report)
        self.reject(report, "STATUS_BINDING", lambda x: x["session"]["events"].pop())
        self.reject(report, "STATUS_BINDING", lambda x: x["session"].update(status="COMPLETED"))
        self.reject(report, "STOP_BINDING", lambda x: event(x, "EXECUTION_STOPPED").update(step=1))
        self.reject(report, "STOP_BINDING", lambda x: event(x, "EXECUTION_STOPPED").update(
            observation_sha256=digest(event(x, "AGENT_OBSERVATION"))))
        self.reject(report, "STOP_BINDING", lambda x: x["session"]["events"][-1].update(origin="agent"))

        def after_intent(sample):
            sample["session"]["events"].insert(-1, {"kind": "AGENT_INTENT", "origin": "agent", "data": {"intent": None}})

        def no_prior_attestation(sample):
            record = sample["session"]
            record["events"] = [row for row in record["events"] if row["kind"] != "VERIFIED_FEEDBACK"]

        def append_host_stop(sample):
            record = sample["session"]
            record["status"] = "RECONCILE_REQUIRED"
            record["events"].append({"kind": "EXECUTION_STOPPED", "origin": "controller",
                                     "data": {"reason": "READBACK_REQUIRED_NO_REPLAY"}})

        self.reject(report, "STOP_BINDING", after_intent)
        self.reject(report, "EVENT_ORDER", no_prior_attestation)
        self.reject(report, "STOP_BINDING", append_host_stop)

    def settle_save_error(self, kind, *, committed=False, **options):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "rpf147-save-error"}
        with (AgentProduct(owner, **options).open() as app,
              save_error_at(app, kind, committed=committed) as (durable, later_saves),
              patch.object(app, "run_agent", wraps=app.run_agent) as run):
            returned = app.create(request)
            self.assertEqual(app.create(request), returned)
            run.assert_called_once()
        self.assertEqual(len(durable), 1)
        saved, witness_at_error = durable[0]
        with AgentProduct(owner).open(readonly=True) as reader:
            reopened, witness = reader.lookup("request", request["request_id"])
            self.assertEqual(reader.lookup("id", saved["session_id"]), (reopened, witness))
        self.assertEqual(returned, reopened)
        self.assertEqual(reopened["session_id"], saved["session_id"])
        self.assertEqual(witness, witness_at_error)
        return saved, read_owner(owner, saved["session_id"]), witness, later_saves

    def assert_stop_after_save_error(self, kind, receipts):
        saved, observed, witness, later_saves = self.settle_save_error(kind)
        record = observed["report"]["session"]
        self.assertIsNone(witness)
        self.assertEqual((saved["status"], record["status"]), ("RUNNING", "RECONCILE_REQUIRED"))
        self.assertEqual(record["rounds"], saved["rounds"])
        self.assertEqual(record["events"][:-1], saved["events"])
        self.assertNotIn(kind, [event["kind"] for event in record["events"]])
        self.assertEqual(event(observed["report"], "EXECUTION_STOPPED"), {"reason": "READBACK_REQUIRED_NO_REPLAY"})
        self.assertEqual(later_saves, ["EXECUTION_STOPPED"])
        self.assertEqual([len((observed["sqlite"][domain] or {}).get("receipts", [])) for domain in ("order", "ops")],
                         receipts)
        result = self.verify_report(observed["report"])["assessment"]
        self.assertEqual((result["next"], result["task_completion"]), ("MANUAL_REVIEW_NO_REPLAY", "NOT_ESTABLISHED"))

    def test_save_error_before_write_intent_keeps_committed_prefix(self):
        self.assert_stop_after_save_error("WRITE_INTENT", [0, 0])

    def test_save_error_before_witness_freeze_keeps_committed_prefix(self):
        self.assert_stop_after_save_error("WITNESS_FROZEN", [1, 1])

    def test_save_error_after_witness_freeze_preserves_completion(self):
        saved, observed, witness, later_saves = self.settle_save_error("WITNESS_FROZEN", committed=True)
        self.assertEqual(saved["status"], "COMPLETED")
        self.assertEqual(observed["report"]["session"], saved)
        self.assertEqual(later_saves, [])
        self.assertEqual(observed["witness_sha256"], sha256(witness).hexdigest())
        self.assertEqual(verifier.verify(witness, observed["witness_sha256"])["status"], "VERIFIED_ANCHORED")
        self.assertEqual(self.verify_report(observed["report"])["assessment"]["next"], "VERIFY_ORIGINAL_WITNESS")

    def test_save_error_after_policy_stop_preserves_terminal_record(self):
        saved, observed, witness, later_saves = self.settle_save_error(
            "EXECUTION_STOPPED", committed=True, policy=RaiseAtStep(2),
        )
        self.assertEqual(saved["status"], "STOPPED")
        self.assertEqual(observed["report"]["session"], saved)
        self.assertEqual(event(observed["report"], "EXECUTION_STOPPED")["reason"], "POLICY_EXCEPTION")
        self.assertEqual(later_saves, [])
        self.assertIsNone(witness)
        self.verify_report(observed["report"])

    def test_save_error_with_unverified_ledger_attempts_no_fallback_write(self):
        request = {"mode": MODE, "request_id": "rpf147-no-trusted-read"}
        for fault in ("unreadable", "missing", "different_source", "missing_witness", "different_witness"):
            with self.subTest(fault=fault):
                owner = fresh_owner()
                AgentProduct.initialize(owner)
                frozen = fault in ("missing_witness", "different_witness")
                kind = "WITNESS_FROZEN" if frozen else "WRITE_INTENT"
                with (AgentProduct(owner).open() as app,
                      save_error_at(app, kind, committed=frozen) as (durable, later_saves)):
                    lookup = app.lookup

                    def untrusted(field, identity):
                        if not durable:
                            return lookup(field, identity)
                        record, witness = durable[0]
                        if fault == "unreadable":
                            raise sqlite3.OperationalError("synthetic read error")
                        if fault == "missing":
                            return None, None
                        if fault == "different_source":
                            return record | {"source": {}}, witness
                        return record, None if fault == "missing_witness" else b"not the saved witness"

                    with (patch.object(app, "lookup", side_effect=untrusted),
                          patch.object(app, "run_agent", wraps=app.run_agent) as run):
                        with self.assertRaises(sqlite3.Error):
                            app.create(request)
                        run.assert_called_once()
                    self.assertEqual(app.lookup("request", request["request_id"]), durable[0])
                    self.assertEqual(later_saves, [])

    def stall_after_refund(self, app, request):
        lookup = app.lookup
        with save_error_at(app, "AGENT_REPLAN") as (durable, later_saves):
            def unavailable(field, identity):
                if durable:
                    raise sqlite3.OperationalError("synthetic readback unavailable")
                return lookup(field, identity)

            with patch.object(app, "lookup", side_effect=unavailable):
                with self.assertRaisesRegex(sqlite3.OperationalError, "^synthetic readback unavailable$"):
                    app.create(request)
        self.assertEqual(later_saves, [])
        [(saved, witness)] = durable
        self.assertEqual(saved["status"], "RUNNING")
        self.assertEqual(saved["events"][-1]["kind"], "VERIFIED_FEEDBACK")
        self.assertIsNone(witness)
        self.assertEqual(app.lookup("request", request["request_id"]), (saved, None))
        return saved

    def test_same_request_finalizes_stalled_run_after_readback_recovers(self):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "rpf149-stalled-refund"}
        with (AgentProduct(owner).open() as app,
              patch.object(app, "reserve", wraps=app.reserve) as reserve,
              patch.object(app, "run_agent", wraps=app.run_agent) as run,
              patch.object(app.policy, "propose", wraps=app.policy.propose) as propose):
            saved = self.stall_after_refund(app, request)
            ident = saved["session_id"]
            order = owner / ident / "order.sqlite"
            refund = sqlite_fact(order)
            self.assertEqual(len(refund["receipts"]), 1)
            marker = owner / "reservation-0"
            original_marker = (marker.read_bytes(), marker.stat().st_mtime_ns)
            # Once the first caller has exited, lookups still expose only the durable prefix.
            with AgentProduct(owner).open(readonly=True) as reader:
                self.assertEqual(reader.lookup("id", ident), (saved, None))
            with patch.object(app, "save", wraps=app.save) as save:
                finished = app.create(request | {"owner_id": saved["owner_id"]})
                self.assertEqual(finished["status"], "RECONCILE_REQUIRED")
                self.assertEqual(app.create(request), finished)
                save.assert_called_once_with(finished)
            reserve.assert_called_once()
            run.assert_called_once()
            propose.assert_called_once()
        self.assertEqual(finished["events"][:-1], saved["events"])
        self.assertEqual(finished["events"][-1]["kind"], "EXECUTION_STOPPED")
        self.assertEqual(finished["events"][-1]["data"], {"reason": "READBACK_REQUIRED_NO_REPLAY"})
        self.assertEqual(finished["rounds"], saved["rounds"])
        self.assertEqual(list(owner.glob("reservation-*")), [marker])
        self.assertEqual((marker.read_bytes(), marker.stat().st_mtime_ns), original_marker)
        self.assertEqual(sqlite_fact(order), refund)
        self.assertFalse((owner / ident / "ops.sqlite").exists())
        facts = owner_file_facts(owner)
        for readonly in (True, False):
            with AgentProduct(owner).open(readonly=readonly) as reopened:
                self.assertEqual(reopened.lookup("request", request["request_id"]), (finished, None))
                self.assertEqual(reopened.lookup("id", ident), (finished, None))
            self.assertEqual(owner_file_facts(owner), facts)
        self.assertEqual(self.verify_report(read_owner(owner, ident)["report"])["assessment"]["next"],
                         "MANUAL_REVIEW_NO_REPLAY")

    def test_same_request_rejects_unavailable_or_unverified_stalled_readback(self):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "rpf149-unverified-repeat"}
        with AgentProduct(owner).open() as app:
            saved = self.stall_after_refund(app, request)
            invalid = deepcopy(saved)
            invalid["events"][-1]["sha256"] = "0" * 64
            cases = (
                ("synthetic recheck unavailable", sqlite3.OperationalError("synthetic recheck unavailable")),
                ("SESSION_READBACK_UNCONFIRMED", (saved | {"owner_id": "0" * 32}, None)),
                ("SESSION_READBACK_UNCONFIRMED", (invalid, None)),
                ("SESSION_READBACK_UNCONFIRMED", (saved, b"unexpected witness")),
            )
            with (patch.object(app, "save", side_effect=AssertionError("unverified save")) as save,
                  patch.object(app, "run_agent", side_effect=AssertionError("replayed run")) as run,
                  patch.object(app, "reserve", side_effect=AssertionError("repeated reservation")) as reserve):
                for reason, recheck in cases:
                    with self.subTest(reason=reason, recheck_type=type(recheck).__name__):
                        with patch.object(app, "lookup", side_effect=[(saved, None), recheck]):
                            with self.assertRaisesRegex(sqlite3.Error, "^" + reason + "$"):
                                app.create(request)
                save.assert_not_called()
                run.assert_not_called()
                reserve.assert_not_called()
            self.assertEqual(app.lookup("request", request["request_id"]), (saved, None))

    def test_active_same_request_reentry_and_concurrent_repeat_share_one_run(self):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "rpf149-active-repeat"}
        executing, repeating = Event(), Event()
        frozen_witnesses = []
        with AgentProduct(owner).open() as app:
            propose, save = app.policy.propose, app.save

            def active_policy(observed):
                if observed["step"] == 2:
                    executing.set()
                    self.assertTrue(repeating.wait(15))
                    original, witness = app.lookup("request", request["request_id"])
                    self.assertEqual(original["status"], "RUNNING")
                    self.assertIsNone(witness)
                    self.assertEqual(app.create(request), original)
                    self.assertEqual(app.lookup("request", request["request_id"]), (original, None))
                return propose(observed)

            def capture_witness(record, witness=None):
                save(record, witness)
                if witness is not None:
                    self.assertEqual(app.lookup("id", record["session_id"]), (record, witness))
                    frozen_witnesses.append(witness)

            def repeat():
                repeating.set()
                return app.create(request)

            with (patch.object(app.policy, "propose", side_effect=active_policy) as policy,
                  patch.object(app, "save", side_effect=capture_witness),
                  patch.object(app, "reserve", wraps=app.reserve) as reserve,
                  ThreadPoolExecutor(2) as pool):
                first = pool.submit(app.create, request)
                self.assertTrue(executing.wait(15))
                second = pool.submit(repeat)
                complete = first.result(timeout=20)
                self.assertEqual(second.result(timeout=20), complete)
                self.assertEqual(app.create(request), complete)
                self.assertEqual([c.args[0]["step"] for c in policy.call_args_list], [1, 2])
                reserve.assert_called_once()
            readback, witness = app.lookup("request", request["request_id"])
            self.assertEqual(readback, complete)
        self.assertEqual(complete["status"], "COMPLETED")
        self.assertEqual(frozen_witnesses, [witness])
        self.assertEqual(verifier.verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")
        actual = read_owner(owner, complete["session_id"])
        self.assertEqual([len(actual["sqlite"][domain]["receipts"]) for domain in ("order", "ops")], [1, 1])
        self.assertEqual(actual["witness_sha256"], sha256(witness).hexdigest())

    def test_report_rejects_fallback_stop_after_witness_freeze(self):
        owner, ident = session()
        report = read_owner(owner, ident)["report"]
        self.verify_report(report)

        def append_fallback(sample):
            record = sample["session"]
            record["status"] = "RECONCILE_REQUIRED"
            record["events"].append({"kind": "EXECUTION_STOPPED", "origin": "controller",
                                     "data": {"reason": "READBACK_REQUIRED_NO_REPLAY"}})

        self.reject(report, "STOP_BINDING", append_fallback)

    def test_reservation_error_after_commit_reconciles_before_agent_starts(self):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "rpf148-committed"}
        with AgentProduct(owner).open() as app:
            reserve = app.reserve
            committed = []
            marker = owner / "reservation-0"

            def commit_then_fail(record, request_id):
                reserve(record, request_id)
                committed.append((app.lookup("request", request_id), marker.read_bytes(), marker.stat().st_mtime_ns))
                raise sqlite3.OperationalError("synthetic reservation acknowledgement lost")

            with (patch.object(app, "reserve", side_effect=commit_then_fail) as reservation,
                  patch.object(app, "run_agent", side_effect=AssertionError("unexpected Agent start")) as run,
                  patch.object(app, "save", wraps=app.save) as save):
                result = app.create(request)
                self.assertEqual(app.create(request), result)
                reservation.assert_called_once()
                run.assert_not_called()
                save.assert_called_once_with(result)
        [(original, old_witness), marker_bytes, marker_mtime] = committed[0]
        self.assertIsNone(old_witness)
        self.assertEqual(original["status"], "RUNNING")
        self.assertEqual([row["kind"] for row in original["events"]], ["CONTRACTS_FROZEN"])
        self.assertEqual(result["events"][:-1], original["events"])
        self.assertEqual(result["events"][-1]["data"], {"reason": "READBACK_REQUIRED_NO_REPLAY"})
        self.assertEqual(result["status"], "RECONCILE_REQUIRED")
        self.assertEqual(result["rounds"], [])
        self.assertEqual(list(owner.glob("reservation-*")), [marker])
        self.assertEqual((marker.read_bytes(), marker.stat().st_mtime_ns), (marker_bytes, marker_mtime))
        self.assertFalse((owner / original["session_id"]).exists())
        files = owner_file_facts(owner)
        for readonly in (True, False):
            with AgentProduct(owner).open(readonly=readonly) as opened:
                self.assertEqual(opened.lookup("request", request["request_id"]), (result, None))
                self.assertEqual(opened.lookup("id", original["session_id"]), (result, None))
            self.assertEqual(owner_file_facts(owner), files)
        report = read_owner(owner, original["session_id"])["report"]
        self.assertEqual(self.verify_report(report)["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")

    def test_reservation_error_without_row_preserves_partial_files(self):
        request = {"mode": MODE, "request_id": "rpf148-incomplete"}
        for persist_marker in (False, True):
            with self.subTest(persist_marker=persist_marker):
                owner = fresh_owner()
                AgentProduct.initialize(owner)
                before = owner_file_facts(owner)
                with (AgentProduct(owner).open() as app,
                      fail_reservation_insert(app, persist_marker=persist_marker) as (mark, marker_facts),
                      patch.object(app, "run_agent", side_effect=AssertionError("unexpected Agent start")) as run,
                      patch.object(app, "save", side_effect=AssertionError("unverified save")) as save):
                    with self.assertRaises(sqlite3.Error):
                        app.create(request)
                    mark.assert_called_once()
                    run.assert_not_called()
                    save.assert_not_called()
                self.assertEqual(owner_file_facts(owner), before | marker_facts)
                ledger = owner / "ledger.sqlite"
                with closing(sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True)) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone(), (0,))
                for readonly in (True, False):
                    if persist_marker:
                        with self.assertRaisesRegex(sqlite3.DatabaseError, "^RESERVATION_COUNT$"):
                            with AgentProduct(owner).open(readonly=readonly):
                                self.fail("orphan reservation was admitted")
                    else:
                        with AgentProduct(owner).open(readonly=readonly) as opened:
                            self.assertEqual(opened.lookup("request", request["request_id"]), (None, None))
                    self.assertEqual(owner_file_facts(owner), before | marker_facts)

    def assert_investigation(self, owner, *selector, databases, code=0, reason=None,
                             status="INVESTIGATION_UNAVAILABLE"):
        before = owner_file_facts(owner)
        actual, output, errors, connections = observe_investigation("--owner", owner, *selector)
        self.assertEqual(actual, code)
        self.assertEqual({item["uri"] for item in connections},
                         {(owner / database).as_uri() + "?mode=ro" for database in databases})
        for item in connections:
            self.assertEqual(item["options"], {"uri": True})
            self.assertEqual(item["sql"][:2], ["PRAGMA query_only=ON", "BEGIN"])
            self.assertTrue(all(line.startswith("SELECT ") for line in item["sql"][2:]))
        self.assertEqual(owner_file_facts(owner), before)
        if code:
            self.assertEqual(output, b"")
            self.assertEqual(json.loads(errors), {"status": status, "reason": reason})
        else:
            self.assertEqual(errors, "")
        return output

    def test_original_witness_recovery_reads_only_the_bound_ledger_and_preserves_bytes(self):
        owner, ident = session()
        other, other_id = session()
        pending, pending_id, _ = interrupt("VERIFIED_FEEDBACK", "after")
        with AgentProduct(owner).open(readonly=True) as app:
            record, original = app.lookup("id", ident)
        with AgentProduct(other).open(readonly=True) as app:
            _, other_witness = app.lookup("id", other_id)
        request = record["request_id"]
        bound = ("--expected-owner-id", record["owner_id"])

        def recover(directory, *selector, code=0, reason=None):
            with (patch.object(AgentProduct, "lookup", side_effect=AssertionError("separate ledger lookup")),
                  patch.object(AgentProduct, "investigate", side_effect=AssertionError("business readback"))):
                return self.assert_investigation(directory, "--original-witness", *selector, databases=["ledger.sqlite"],
                                                 code=code, reason=reason, status="WITNESS_UNAVAILABLE")

        by_request = recover(owner, "--request", request, *bound)
        self.assertEqual(by_request, original)
        self.assertEqual(recover(owner, "--session", ident), original)
        self.assertEqual(verifier.verify(by_request, sha256(original).hexdigest())["status"], "VERIFIED_ANCHORED")
        recover(other, "--request", request, *bound, code=3, reason="OWNER_ID_MISMATCH")
        recover(owner, "--request", "missing-request", *bound, code=1, reason="SESSION_NOT_FOUND")
        recover(pending, "--session", pending_id, code=3, reason="SESSION_NOT_COMPLETED")
        cases = ((None, "ORIGINAL_WITNESS_MISSING"),
                 (other_witness, "ORIGINAL_WITNESS_SESSION_MISMATCH"),
                 (b"{}", "ORIGINAL_WITNESS_INVALID"),
                 (b'{"schema":1,"schema":2}', "ORIGINAL_WITNESS_INVALID"),
                 (b"x" * 65537, "ORIGINAL_WITNESS_INVALID"))
        for witness, reason in cases:
            with self.subTest(reason=reason):
                with closing(sqlite3.connect(owner / "ledger.sqlite")) as db, db:
                    db.execute("UPDATE sessions SET witness=? WHERE id=?", (witness, ident))
                recover(owner, "--session", ident, *bound, code=3, reason=reason)
        self.assert_investigation(owner, "--original-witness", "--from-report", owner / "missing.json",
                                  databases=[], code=2, reason="INVALID_ARGUMENTS")

    def test_terminal_evidence_save_retries_and_preserves_exact_report_and_witness_bytes(self):
        owner, ident = session()
        read_dbs = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
        expected = self.assert_investigation(owner, "--session", ident, databases=read_dbs)
        with TemporaryDirectory(prefix="evidence-save-", dir=ROOT.parent) as scratch:
            held = Path(scratch) / "original report.json"
            held.write_bytes(expected)
            report = Path(scratch) / "new report.json"
            output = ("--output", report)
            self.assert_investigation(owner, "--request", "missing-request", *output, databases=["ledger.sqlite"],
                                      code=1, reason="SESSION_NOT_FOUND")
            self.assertFalse(report.exists())
            self.assert_investigation(owner, "--from-report", held, "--expected-sha256", "0" * 64, *output,
                                      databases=[], code=3, reason="WITNESS_DIGEST")
            self.assertFalse(report.exists())
            self.assertEqual(self.assert_investigation(owner, "--from-report", held, "--expected-sha256",
                                                       sha256(expected).hexdigest(), *output, databases=read_dbs), b"")
            self.assertEqual(report.read_bytes(), expected)
            self.assertEqual(verifier.verify(report.read_bytes(), sha256(expected).hexdigest())["status"],
                             "VERIFIED_ANCHORED")
            exported = Path(scratch) / "original witness.json"
            self.assertEqual(self.assert_investigation(owner, "--request", record["request_id"], "--original-witness",
                                                       "--output", exported, databases=["ledger.sqlite"]), b"")
            self.assertEqual(exported.read_bytes(), witness)
            self.assertEqual(verifier.verify(exported.read_bytes(), sha256(witness).hexdigest())["status"],
                             "VERIFIED_ANCHORED")
            self.assertEqual(held.read_bytes(), expected)
            self.assertEqual(set(Path(scratch).iterdir()), {held, report, exported})

    def test_terminal_evidence_save_refuses_bad_destinations_before_readback(self):
        owner, ident = session()
        with TemporaryDirectory(prefix="evidence-save-", dir=ROOT.parent) as scratch:
            directory = Path(scratch)
            held = directory / "already present.json"
            held.write_bytes(b"previous evidence")
            before = held.stat().st_mtime_ns
            for path, reason in ((held, "OUTPUT_EXISTS"), (directory / "missing" / "result.json", "OUTPUT_UNAVAILABLE"),
                                 (owner / "new report.json", "OUTPUT_INSIDE_OWNER")):
                with self.subTest(reason=reason):
                    self.assert_investigation(owner, "--session", ident, "--output", path, databases=[], code=3,
                                              reason=reason, status="EVIDENCE_SAVE_UNAVAILABLE")
            self.assert_investigation(owner, "--session", ident, "--output", held, "--output", directory / "other.json",
                                      databases=[], code=2, reason="INVALID_ARGUMENTS")
            self.assertEqual((held.read_bytes(), held.stat().st_mtime_ns), (b"previous evidence", before))
            self.assertEqual(list(directory.iterdir()), [held])

    def test_terminal_evidence_save_handles_interrupted_staging_and_a_concurrent_winner(self):
        owner, ident = session()
        read_dbs = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        expected = self.assert_investigation(owner, "--session", ident, databases=read_dbs)
        publisher, method = (Path, "rename") if os.name == "nt" else (os, "link")
        publish = getattr(publisher, method)
        winner = b"another writer's complete evidence"
        with TemporaryDirectory(prefix="evidence-save-", dir=ROOT.parent) as scratch:
            directory = Path(scratch)
            target = directory / "report.json"
            args = ("--session", ident, "--output", target)
            with patch.object(os, "fsync", side_effect=OSError("synthetic write failure")):
                self.assert_investigation(owner, *args, databases=read_dbs, code=3, reason="OUTPUT_UNAVAILABLE",
                                          status="EVIDENCE_SAVE_UNAVAILABLE")
            self.assertEqual(list(directory.iterdir()), [])

            def competing_publish(staged, destination):
                self.assertEqual(staged.read_bytes(), expected)
                with destination.open("xb") as existing:
                    existing.write(winner)
                return publish(staged, destination)

            with patch.object(publisher, method, new=competing_publish):
                self.assert_investigation(owner, *args, databases=read_dbs, code=3, reason="OUTPUT_EXISTS",
                                          status="EVIDENCE_SAVE_UNAVAILABLE")
            self.assertEqual(target.read_bytes(), winner)
            self.assertEqual(list(directory.iterdir()), [target])

    def test_local_investigation_matches_existing_report_without_replaying(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        expected = read_owner(owner, ident)["report"]
        databases = ["ledger.sqlite", f"{ident}/order.sqlite"]
        by_request = self.assert_investigation(owner, "--request", REQUEST_ID, databases=databases)
        by_session = self.assert_investigation(owner, "--session", ident, databases=databases)
        self.assertEqual(by_request, by_session)
        self.assertEqual(by_request, canonical(expected))
        verified = verifier.verify(by_request, sha256(by_request).hexdigest())
        self.assertEqual(verified["status"], "VERIFIED_ANCHORED")
        self.assertEqual(verified["assessment"]["recorded_status"], "RUNNING")
        self.assertEqual(verified["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        order, ops = strict(by_request)["readings"]
        self.assertEqual(len(order["snapshot"]["receipts"]), 1)
        self.assertEqual((ops["snapshot"], ops["error"]), (None, "TARGET_ABSENT"))

    def test_local_investigation_preserves_witness_with_unreadable_business_target(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            expected = canonical(app.investigate(record))
        target = f"{ident}/order.sqlite"
        databases = ["ledger.sqlite", f"{ident}/ops.sqlite"]
        complete = self.assert_investigation(owner, "--session", ident, databases=[*databases, target])
        self.assertEqual(complete, expected)
        self.assertEqual([len(row["snapshot"]["receipts"]) for row in strict(complete)["readings"]], [1, 1])
        (owner / target).write_bytes(b"synthetic unreadable business target")
        degraded = self.assert_investigation(owner, "--session", ident, databases=databases)
        result = verifier.verify(degraded, sha256(degraded).hexdigest())
        self.assertEqual(result["status"], "VERIFIED_ANCHORED")
        self.assertEqual(result["assessment"]["next"], "VERIFY_ORIGINAL_WITNESS")
        order, ops = result["assessment"]["domains"]
        self.assertEqual((order["effect"], ops["effect"]), ("UNCONFIRMED", "COMMITTED"))
        self.assertIn("TARGET_UNREADABLE", order["gaps"])
        with AgentProduct(owner).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("id", ident), (record, witness))
        self.assertEqual(verifier.verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")

    def test_local_investigation_checks_expected_owner_before_reading_a_shared_request_id(self):
        original, ident = session()
        other, other_id = session()
        request = "rpf116-fixture"
        with AgentProduct(original).open(readonly=True) as app:
            owner_id = app.capability()["instance"]
        with AgentProduct(other).open(readonly=True) as app:
            other_record, _ = app.lookup("request", request)
        flags = ("--expected-owner-id", owner_id)
        targets = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        by_request = self.assert_investigation(original, "--request", request, *flags, databases=targets)
        self.assertEqual(strict(by_request)["session"]["owner_id"], owner_id)
        self.assertEqual(self.assert_investigation(original, "--session", ident, *flags, databases=targets), by_request)
        self.assertEqual(self.assert_investigation(original, "--request", request, databases=targets), by_request)
        self.assertEqual(other_record["session_id"], other_id)
        self.assertNotEqual(other_record["owner_id"], owner_id)
        with patch.object(AgentProduct, "lookup", side_effect=AssertionError("lookup in a different owner")):
            self.assert_investigation(other, "--request", request, *flags, databases=["ledger.sqlite"],
                                      code=3, reason="OWNER_ID_MISMATCH")
        with patch.object(AgentProduct, "lookup", return_value=(other_record, None)):
            self.assert_investigation(original, "--request", request, *flags, databases=["ledger.sqlite"],
                                      code=3, reason="OWNER_ID_MISMATCH")
        self.assert_investigation(original, "--request", "unknown-request", *flags, databases=["ledger.sqlite"],
                                  code=1, reason="SESSION_NOT_FOUND")
        for invalid in (("--request", request, "--expected-owner-id", "invalid"),
                        ("--request", request, *flags, *flags),
                        ("--from-report", original.with_suffix(".not-read.json"), *flags)):
            with self.subTest(invalid=invalid):
                self.assert_investigation(original, *invalid, databases=[], code=2, reason="INVALID_ARGUMENTS")

    def test_local_investigation_from_report_checks_owner_and_keeps_readback_independent(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            original = canonical(app.investigate(record))
        saved = owner.with_suffix(".investigation.json")
        saved.write_bytes(original)
        saved_time = saved.stat().st_mtime_ns
        anchor = sha256(original).hexdigest()
        selector = ("--from-report", saved, "--expected-sha256", anchor)
        databases = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        self.assertEqual(self.assert_investigation(owner, *selector, databases=databases), original)

        wrong = fresh_owner()
        AgentProduct.initialize(wrong)
        with patch.object(AgentProduct, "lookup", side_effect=AssertionError("lookup in wrong owner")):
            self.assert_investigation(wrong, *selector, databases=["ledger.sqlite"],
                                      code=3, reason="REPORT_OWNER_MISMATCH")
        saved_witness = owner.with_suffix(".witness.json")
        saved_witness.write_bytes(witness)
        inconsistent = strict(original)
        inconsistent["summary"]["next"] = "MANUAL_REVIEW_NO_REPLAY"
        inconsistent.pop("content_sha256")
        inconsistent["content_sha256"] = digest(inconsistent)
        inconsistent_file = owner.with_suffix(".inconsistent.json")
        inconsistent_file.write_bytes(canonical(inconsistent))
        for path, reason, flags in (
            (saved, "WITNESS_DIGEST", ("--expected-sha256", "0" * 64)),
            (inconsistent_file, "REPORT_INVALID", ()),
            (saved_witness, "REPORT_REQUIRED", ()),
            (owner.with_suffix(".absent.json"), "REPORT_UNREADABLE", ()),
        ):
            with self.subTest(reason=reason):
                self.assert_investigation(owner, "--from-report", path, *flags, databases=[], code=3, reason=reason)
        self.assert_investigation(owner, "--from-report", saved, "--session", ident, databases=[],
                                  code=2, reason="INVALID_ARGUMENTS")

        target = owner / ident / "order.sqlite"
        target.rename(target.with_suffix(".retained"))
        refreshed = self.assert_investigation(owner, "--from-report", saved,
                                              databases=["ledger.sqlite", f"{ident}/ops.sqlite"])
        verified = verifier.verify(refreshed)
        self.assertEqual((verified["session_id"], verified["status"]), (ident, "CONTENT_CHECKED_LOCAL"))
        self.assertEqual(verified["assessment"]["domains"][0]["gaps"], ["TARGET_ABSENT"])
        self.assertEqual(strict(refreshed)["session"], record)
        self.assertEqual((saved.read_bytes(), saved.stat().st_mtime_ns), (original, saved_time))
        self.assertEqual(verifier.verify(original, anchor)["status"], "VERIFIED_ANCHORED")
        self.assertEqual(verifier.verify(saved_witness.read_bytes())["status"], "CONTENT_CHECKED_LOCAL")

    def test_local_investigation_from_report_accepts_an_extended_trace_and_rejects_an_older_ledger(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        old = read_owner(owner, ident)["report"]
        original = owner.with_suffix(".running.json")
        original.write_bytes(canonical(old))
        stale = ROOT / "tests" / uuid4().hex / owner.name
        shutil.copytree(owner, stale)
        with patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy replay")):
            with AgentProduct(owner).open() as writer:
                recovered, _ = writer.lookup("id", ident)
        self.assertEqual(recovered["events"][:-1], old["session"]["events"])
        self.assertEqual(recovered["status"], "RECONCILE_REQUIRED")
        current = self.assert_investigation(owner, "--from-report", original,
                                            databases=["ledger.sqlite", f"{ident}/order.sqlite"])
        self.assertEqual(strict(current)["session"], recovered)
        self.assertEqual(verifier.verify(current)["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        saved = owner.with_suffix(".recovered.json")
        saved.write_bytes(current)
        self.assert_investigation(stale, "--from-report", saved, databases=["ledger.sqlite"],
                                  code=3, reason="REPORT_SESSION_MISMATCH")

    def test_local_investigation_from_witness_checks_the_complete_bound_record_before_business(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, raw = app.lookup("id", ident)
            original = canonical(app.investigate(record))
        witness = owner.with_suffix(".received-witness.json")
        witness.write_bytes(raw)
        saved_time = witness.stat().st_mtime_ns
        anchor = sha256(raw).hexdigest()
        selector = ("--from-witness", witness, "--expected-sha256", anchor)
        databases = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        self.assertEqual(self.assert_investigation(owner, *selector, databases=databases), original)

        wrong = fresh_owner()
        AgentProduct.initialize(wrong)
        self.assert_investigation(wrong, *selector, databases=["ledger.sqlite"], code=3, reason="WITNESS_OWNER_MISMATCH")
        self.assert_investigation(fresh_owner(), *selector, databases=[], code=3, reason="LEDGER_UNREADABLE")
        investigation = owner.with_suffix(".saved-investigation.json")
        investigation.write_bytes(original)
        for path, flags, reason in (
            (witness, ("--expected-sha256", "0" * 64), "WITNESS_DIGEST"),
            (witness.with_suffix(".absent.json"), (), "WITNESS_UNREADABLE"),
            (investigation, (), "WITNESS_REQUIRED"),
        ):
            with self.subTest(reason=reason):
                self.assert_investigation(owner, "--from-witness", path, *flags, databases=[], code=3, reason=reason)
        self.assert_investigation(owner, *selector, "--expected-owner-id", record["owner_id"],
                                  databases=[], code=2, reason="INVALID_ARGUMENTS")

        target = owner / ident / "ops.sqlite"
        target.rename(target.with_suffix(".retained"))
        current = self.assert_investigation(owner, "--from-witness", witness,
                                            databases=["ledger.sqlite", f"{ident}/order.sqlite"])
        proof = verifier.verify(current)["assessment"]
        self.assertEqual(proof["domains"][1]["effect"], "UNCONFIRMED")
        self.assertEqual(proof["domains"][1]["gaps"], ["TARGET_ABSENT"])
        self.assertEqual(strict(current)["session"], record)
        broken = deepcopy(record)
        broken["events"][-1]["sha256"] = "0" * 64
        with closing(sqlite3.connect(owner / "ledger.sqlite")) as db, db:
            db.execute("UPDATE sessions SET payload=? WHERE id=?", (canonical(broken), ident))
        self.assert_investigation(owner, *selector, databases=["ledger.sqlite"], code=3, reason="WITNESS_SESSION_MISMATCH")
        self.assertEqual((witness.read_bytes(), witness.stat().st_mtime_ns), (raw, saved_time))
        self.assertEqual(verifier.verify(raw, anchor)["status"], "VERIFIED_ANCHORED")

    def test_investigation_summary_guides_recovery_without_changing_evidence(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            _, raw_witness = app.lookup("id", ident)
        with TemporaryDirectory(prefix="investigation-summary-", dir=ROOT.parent) as scratch:
            witness = Path(scratch) / "original witness.json"
            output = Path(scratch) / "current readback.json"
            witness.write_bytes(raw_witness)
            selector = ("--from-witness", witness, "--expected-sha256", sha256(raw_witness).hexdigest())
            report_args = (*selector, "--output", output)
            missing = fresh_owner()
            absent = observe_investigation("--owner", missing, *report_args)
            guided = observe_investigation("--owner", missing, *report_args, "--summary", "zh-CN")
            self.assertEqual((absent[0], absent[1], absent[3]), (3, b"", []))
            self.assertEqual(json.loads(absent[2])["reason"], "LEDGER_UNREADABLE")
            self.assertEqual((guided[0], guided[1], guided[3]), (absent[0], absent[1], absent[3]))
            first, hint = guided[2].splitlines()
            self.assertEqual(first, absent[2].strip())
            self.assertIn("ledger.sqlite 和 owner.json", hint)
            self.assertFalse(output.exists())

            with (patch.object(competition_agent_investigate, "commit_source", return_value={}),
                  patch.object(competition_agent_investigate, "runtime_archive", side_effect=AssertionError("source export"))):
                code, stdout, stderr, connections = observe_investigation("--owner", owner, *report_args,
                    "--source-commit", "a" * 40, "--summary", "en-US")
            self.assertEqual((code, stdout, connections), (3, b"", []))
            first, hint = stderr.splitlines()
            self.assertEqual(json.loads(first)["reason"], "SOURCE_COMMIT_MISMATCH")
            self.assertIn("competition_agent_source_match", hint)
            self.assertIn("--source-commit", hint)
            self.assertFalse(output.exists())

            args = ("--owner", owner, *selector)
            complete = observe_investigation(*args, "--summary", "en-US")
            self.assertEqual(complete, observe_investigation(*args))
            target = owner / ident / "ops.sqlite"
            target.rename(target.with_suffix(".retained"))
            files = owner_file_facts(owner)
            default = observe_investigation(*args)
            code, stdout, stderr, connections = observe_investigation(*args, "--summary", "zh-CN")
            self.assertEqual((code, stdout, connections), (0, default[1], default[3]))
            self.assertEqual(default[2], "")
            self.assertIn(f"{ident}-ops [UNCONFIRMED] · TARGET_ABSENT", stderr)
            self.assertIn("暂缓再次写入", stderr)
            self.assertNotIn(f"{ident}-order", stderr)
            self.assertTrue(all(row["uri"].endswith("?mode=ro") for row in connections))
            saved = observe_investigation("--owner", owner, *report_args, "--summary", "zh-CN")
            self.assertEqual((saved[0], saved[1], saved[2], saved[3]), (0, b"", stderr, connections))
            self.assertEqual(output.read_bytes(), stdout)
            checked = verifier.verify(stdout, sha256(stdout).hexdigest())
            self.assertEqual(checked["assessment"]["domains"][1]["effect"], "UNCONFIRMED")
            self.assertEqual(owner_file_facts(owner), files)
            self.assertEqual(witness.read_bytes(), raw_witness)

    def test_local_investigation_refuses_bad_source_chain_and_missing_request_before_targets(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        corrupt_recovery_prefix(owner, ident)
        databases = ["ledger.sqlite"]
        self.assert_investigation(owner, "--session", ident, databases=databases,
                                  code=3, reason="SESSION_READBACK_UNCONFIRMED")
        self.assert_investigation(owner, "--request", "unknown-request", databases=databases,
                                  code=1, reason="SESSION_NOT_FOUND")
        historical_source = sources() | {"competition_agent.py": "0" * 64}
        with patch.object(competition_agent_session, "sources", return_value=historical_source):
            historical, ident = session()
        self.assert_investigation(historical, "--session", ident, databases=databases,
                                  code=3, reason="INVESTIGATION_SOURCE_MISMATCH")

    def test_local_investigation_rejects_wal_and_ambiguous_arguments_before_sqlite(self):
        owner, ident = session()
        with wal_fixture(owner / "ledger.sqlite", keep_sidecars=True):
            self.assert_investigation(owner, "--session", ident, databases=[],
                                      code=3, reason="SQLITE_WAL_UNSUPPORTED")
        for selector in ((), ("--session", ident, "--request", "unknown-request"),
                         ("--session", ident, "--session", ident),
                         ("--request", "invalid/private path"), ("--unrecognized", "private path")):
            with self.subTest(selector=selector):
                self.assert_investigation(owner, *selector, databases=[], code=2, reason="INVALID_ARGUMENTS")

    def assert_owner_diagnostic(self, owner, *, code, body, connects=True, recovery=False):
        before = owner_file_facts(owner)
        args = ("--check-recovery", owner) if recovery else (owner,)
        observed = observe_owner_diagnostic(*args)
        self.assertEqual((observed["exit"], observed["output"]), (code, body))
        if connects:
            self.assertEqual(observed["connections"], [
                {"uri": (owner / "ledger.sqlite").as_uri() + "?mode=ro", "options": {"uri": True}},
            ])
            self.assertEqual(observed["sql"][:2], ["PRAGMA query_only=ON", "BEGIN"])
            self.assertTrue(all(line.startswith("SELECT ") for line in observed["sql"][2:]))
        else:
            self.assertEqual((observed["connections"], observed["sql"]), ([], []))
        self.assertEqual(owner_file_facts(owner), before)
        return observed

    def test_owner_diagnostic_reuses_reservation_count_rejection(self):
        owner = fresh_owner()
        AgentProduct.initialize(owner)
        with (AgentProduct(owner).open() as app,
              fail_reservation_insert(app, persist_marker=True)):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "^RESERVATION_COUNT$"):
                app.create({"mode": MODE, "request_id": "rpf150-orphan"})
        before = owner_file_facts(owner)
        for readonly in (True, False):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "^RESERVATION_COUNT$"):
                with AgentProduct(owner).open(readonly=readonly):
                    self.fail("orphan reservation was admitted")
        body = {"status": "STRUCTURE_MISMATCH", "reason": "RESERVATION_COUNT", "session_rows": 0,
                "reservation_entries": 1, "next": "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"}
        first = self.assert_owner_diagnostic(owner, code=1, body=body)
        self.assertEqual(self.assert_owner_diagnostic(owner, code=1, body=body), first)
        self.assertEqual(owner_file_facts(owner), before)

    def test_owner_diagnostic_checks_empty_and_completed_owners_without_business_reads(self):
        empty = fresh_owner()
        AgentProduct.initialize(empty)
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            _, witness = app.lookup("id", ident)
        for path, count in ((empty, 0), (owner, 1)):
            self.assert_owner_diagnostic(path, code=0, body={
                "status": "STRUCTURE_OK", "session_rows": count, "reservation_entries": count,
            })
        with AgentProduct(owner).open(readonly=True) as app:
            self.assertEqual(app.lookup("id", ident)[1], witness)
        self.assertEqual(verifier.verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")

    def test_owner_diagnostic_refuses_wal_corruption_and_unbound_inputs(self):
        def unavailable(reason):
            return {"status": "CHECK_UNAVAILABLE", "reason": reason, "next": "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"}

        wal = fresh_owner()
        AgentProduct.initialize(wal)
        target = wal / "ledger.sqlite"
        with wal_fixture(target, keep_sidecars=True):
            self.assertTrue(all(path.is_file() for path in wal_sidecars(target)))
            self.assert_owner_diagnostic(wal, code=3, body=unavailable("SQLITE_WAL_UNSUPPORTED"), connects=False)

        corrupt = fresh_owner()
        AgentProduct.initialize(corrupt)
        (corrupt / "ledger.sqlite").write_bytes(b"synthetic invalid ledger")
        self.assert_owner_diagnostic(corrupt, code=3, body=unavailable("LEDGER_UNREADABLE"), connects=False)

        foreign = fresh_owner()
        product_local_session.Product.initialize(foreign)
        self.assert_owner_diagnostic(foreign, code=3, body=unavailable("OWNER_BINDING"))

        rejected = observe_owner_diagnostic(ROOT.parent)
        self.assertEqual((rejected["exit"], rejected["output"], rejected["connections"]),
                         (3, unavailable("OWNER_SCOPE"), []))
        invalid = observe_owner_diagnostic(wal, corrupt)
        self.assertEqual((invalid["exit"], invalid["output"], invalid["connections"]),
                         (3, {"status": "CHECK_UNAVAILABLE", "reason": "INVALID_ARGUMENTS"}, []))

    def test_owner_diagnostic_recovery_rejects_event_chain_after_structure_passes(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        record = corrupt_recovery_prefix(owner, ident)
        with self.assertRaisesRegex(ValueError, "^EVENT_CHAIN$"):
            verify_session(record)
        self.assert_owner_diagnostic(owner, code=0, body={
            "status": "STRUCTURE_OK", "session_rows": 1, "reservation_entries": 1,
        })
        failure = {"status": "RECOVERY_PREFIX_UNCONFIRMED", "reason": "SESSION_READBACK_UNCONFIRMED",
                   "next": "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY", "prefix_failure": "EVENT_CHAIN"}
        first = self.assert_owner_diagnostic(owner, code=1, body=failure, recovery=True)
        self.assertEqual(first, self.assert_owner_diagnostic(owner, code=1, body=failure, recovery=True))

    def test_owner_diagnostic_recovery_checks_pending_prefixes_and_excludes_terminal_rows(self):
        pending = {"status": "RECOVERY_PREFIXES_OK", "session_rows": 1, "reservation_entries": 1,
                   "recovery_candidates": 1}
        for kind, timing, counts in (("WRITE_INTENT", "before", [0, 0]), ("VERIFIED_FEEDBACK", "after", [1, 0])):
            with self.subTest(kind=kind):
                owner, ident, _ = interrupt(kind, timing)
                before = read_owner(owner, ident)
                self.assertEqual(before["report"]["session"]["status"], "RUNNING")
                self.assert_owner_diagnostic(owner, code=0, body=pending, recovery=True)
                after = read_owner(owner, ident)
                self.assertEqual(after, before)
                self.assertEqual([len((after["sqlite"][domain] or {}).get("receipts", []))
                                  for domain in ("order", "ops")], counts)

        empty = fresh_owner()
        AgentProduct.initialize(empty)
        completed, ident = session()
        stopped, _ = session(policy=RaiseAtStep(1))
        with AgentProduct(completed).open(readonly=True) as reader:
            _, witness = reader.lookup("id", ident)
        for owner, size in ((empty, 0), (completed, 1), (stopped, 1)):
            self.assert_owner_diagnostic(owner, code=0, body={
                "status": "NO_RECOVERY_CANDIDATES", "session_rows": size, "reservation_entries": size,
                "recovery_candidates": 0,
            }, recovery=True)
        with AgentProduct(completed).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("id", ident)[1], witness)
        self.assertEqual(verifier.verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")

    def test_owner_diagnostic_recovery_refuses_unsupported_or_unbound_ledgers(self):
        def unavailable(reason):
            return {"status": "CHECK_UNAVAILABLE", "reason": reason, "next": "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"}

        historical = fresh_owner()
        old_source = sources() | {"competition_agent_session.py": "0" * 64}
        with patch.object(competition_agent_session, "sources", return_value=old_source):
            AgentProduct.initialize(historical)
            with (AgentProduct(historical).open() as writer,
                  patch.object(writer, "run_agent", side_effect=KeyboardInterrupt)):
                with self.assertRaises(KeyboardInterrupt):
                    writer.create({"mode": MODE, "request_id": "rpf152-historical"})
        self.assert_owner_diagnostic(historical, code=0, body={
            "status": "STRUCTURE_OK", "session_rows": 1, "reservation_entries": 1,
        })
        self.assert_owner_diagnostic(historical, code=3, body=unavailable("RECOVERY_SOURCE_MISMATCH"), recovery=True)

        wal = fresh_owner()
        AgentProduct.initialize(wal)
        with wal_fixture(wal / "ledger.sqlite", keep_sidecars=True):
            self.assert_owner_diagnostic(wal, code=3, body=unavailable("SQLITE_WAL_UNSUPPORTED"),
                                         connects=False, recovery=True)
        corrupt = fresh_owner()
        AgentProduct.initialize(corrupt)
        (corrupt / "ledger.sqlite").write_bytes(b"invalid SQLite header")
        self.assert_owner_diagnostic(corrupt, code=3, body=unavailable("LEDGER_UNREADABLE"),
                                     connects=False, recovery=True)

        orphan = fresh_owner()
        AgentProduct.initialize(orphan)
        with (AgentProduct(orphan).open() as writer,
              fail_reservation_insert(writer, persist_marker=True)):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "^RESERVATION_COUNT$"):
                writer.create({"mode": MODE, "request_id": "rpf152-orphan"})
        mismatch = {"status": "STRUCTURE_MISMATCH", "reason": "RESERVATION_COUNT", "session_rows": 0,
                    "reservation_entries": 1, "next": "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"}
        self.assert_owner_diagnostic(orphan, code=1, body=mismatch, recovery=True)

        foreign = fresh_owner()
        product_local_session.Product.initialize(foreign)
        self.assert_owner_diagnostic(foreign, code=3, body=unavailable("OWNER_BINDING"), recovery=True)
        invalid = observe_owner_diagnostic("--check-recovery")
        self.assertEqual((invalid["exit"], invalid["output"], invalid["connections"]), (
            3, {"status": "CHECK_UNAVAILABLE", "reason": "INVALID_ARGUMENTS"}, [],
        ))

    def test_writer_recovery_rejects_invalid_event_chain_before_update(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        original = corrupt_recovery_prefix(owner, ident)
        ledger = owner / "ledger.sqlite"
        before = owner_file_facts(owner)
        self.assertEqual(observe_owner_diagnostic(owner)["exit"], 0)

        app = AgentProduct(owner)
        actual_connect = sqlite3.connect
        statements = []

        def trace(database, **options):
            self.assertEqual((database, options), (ledger.as_uri() + "?mode=rw", {"uri": True}))
            db = actual_connect(database, **options)
            db.set_trace_callback(statements.append)
            return db

        with (patch.object(sqlite3, "connect", side_effect=trace) as connect,
              patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy replay"))):
            for _ in range(2):
                with self.assertRaisesRegex(sqlite3.DatabaseError, "^SESSION_READBACK_UNCONFIRMED$") as error:
                    with app.open():
                        self.fail("writer admitted a broken event chain")
                self.assertEqual(str(error.exception.__cause__), "EVENT_CHAIN")
                self.assertFalse(app.writable)
            self.assertEqual(connect.call_count, 2)
        self.assertNotIn("COMMIT", statements)
        self.assertFalse(any(sql.startswith("UPDATE ") for sql in statements))
        with AgentProduct(owner).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("id", ident), (original, None))
        self.assertEqual(owner_file_facts(owner), before)

    def test_writer_recovery_finalizes_verified_prefixes_once(self):
        cases = (("WRITE_INTENT", "before", [0, 0]), ("VERIFIED_FEEDBACK", "after", [1, 0]))
        for kind, timing, counts in cases:
            with self.subTest(kind=kind):
                owner, ident, _ = interrupt(kind, timing)
                original = read_owner(owner, ident)["report"]["session"]
                with patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy replay")):
                    with AgentProduct(owner).open() as writer:
                        finished, witness = writer.lookup("request", original["request_id"])
                    self.assertEqual(finished["session_id"], ident)
                    self.assertIsNone(witness)
                    self.assertEqual(finished["status"], "RECONCILE_REQUIRED")
                    self.assertEqual(finished["events"][:-1], original["events"])
                    self.assertEqual(finished["events"][-1]["data"]["reason"], "INTERRUPTED_NO_REPLAY")
                    before = owner_file_facts(owner)
                    with AgentProduct(owner).open() as writer:
                        self.assertEqual(writer.lookup("id", ident), (finished, None))
                    self.assertEqual(owner_file_facts(owner), before)
                readback = read_owner(owner, ident)
                self.assertEqual([len((readback["sqlite"][domain] or {}).get("receipts", []))
                                  for domain in ("order", "ops")], counts)
                self.assertEqual(self.verify_report(readback["report"])["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")

    def test_process_killed_after_observation_keeps_writer_recovery(self):
        owner, ident, child = interrupt("AGENT_OBSERVATION", "after")
        original = inspect_child(owner, ident)
        record = original["report"]["session"]
        self.assertNotEqual(original["pid"], child["pid"])
        self.assertEqual((record["status"], record["events"][-1]["kind"]), ("RUNNING", "AGENT_OBSERVATION"))
        self.verify_report(original["report"])
        with patch.object(AgentPolicy, "propose", side_effect=AssertionError("replayed policy")) as propose:
            with AgentProduct(owner).open() as writer:
                data = writer.create({"mode": MODE, "request_id": REQUEST_ID})
                self.assertEqual((data["session_id"], data["status"]), (ident, "RECONCILE_REQUIRED"))
                self.assertEqual(data["events"][-1]["data"]["reason"], "INTERRUPTED_NO_REPLAY")
                self.verify_report(writer.investigate(data))
            propose.assert_not_called()

    def test_durable_prefixes_and_fault_evidence(self):
        cases = (
            ("GATE_DECISION", "after", None, False, 0),
            ("WRITE_INTENT", "after", 0, None, 0),
            ("UNKNOWN_OBSERVED", "before", 1, None, 0),
            ("UNKNOWN_OBSERVED", "after", 1, True, 1),
            ("AUTHORITY_READBACK", "after", 1, True, 1),
        )
        for kind, timing, count, flag, unknown_events in cases:
            with self.subTest(kind=kind, timing=timing):
                owner, ident, child = interrupt(kind, timing)
                observed = inspect_child(owner, ident)
                report, facts = observed["report"], observed["sqlite"]
                self.assertNotEqual(observed["pid"], child["pid"])
                self.assertIsNone(observed["witness_sha256"])
                self.assertEqual(report["session"]["status"], "RUNNING")
                self.assertEqual(len(report["session"]["rounds"]), 0)
                self.assertEqual(sum(item["kind"] == "UNKNOWN_OBSERVED"
                                     for item in report["session"]["events"]), unknown_events)
                self.assertEqual(report["session"]["events"][-1]["kind"], kind if timing == "after" else "WRITE_INTENT")
                self.assertEqual(len(facts["order"]["receipts"]) if facts["order"] else None, count)
                self.assertIsNone(facts["ops"])
                order = self.verify_report(report)["assessment"]["domains"][0]
                if count == 1:
                    self.assertEqual(order["effect"], "COMMITTED")
                    self.assertEqual(facts["order"]["state"]["status"], "REFUNDED")
                self.assertEqual(order["fault"], {"planned": True, "observed": flag, "triggered": flag,
                                                   "agent_exposed": False})
                self.assertEqual("FAULT_EVENT_NOT_PERSISTED" in order["gaps"], flag is None)
                self.assertNotIn(READBACK_DIFFERS, order["gaps"])
                self.assertEqual(observed["files_before"], observed["files_after"])
                if kind == "GATE_DECISION":
                    before_decision = revised(report, lambda sample: sample["session"]["events"].pop())
                    artifact = owner.with_suffix(".before-decision.json")
                    artifact.write_bytes(canonical(before_decision))
                    summary = self.file_summary(artifact, "en-US")
                    self.assertIn("Original session events · Agent proposal #3 · Controller decision "
                                  "No matching record · Write intent No matching record", summary)

    def test_refund_feedback_requires_the_actual_next_observation(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            report = app.investigate(record)
        op = report["readings"][0]["operation"]
        receipt = report["readings"][0]["snapshot"]["receipts"][0]["receipt_id"]
        with TemporaryDirectory(prefix="refund-observation-", dir=ROOT.parent) as scratch:
            def show(name, raw, *key, locale="en-US"):
                path = Path(scratch) / f"{name}.json"
                path.write_bytes(raw)
                result = self.run_file_verifier(path, "--expected-sha256", sha256(raw).hexdigest(),
                                                "--summary", locale, *key)
                self.assertEqual((result.returncode, result.stderr, path.read_bytes()), (0, b"", raw))
                return result.stdout.decode("utf-8")

            full = show("full", canonical(report), "--receipt", receipt)
            self.assertIn("Unknown tool outcome #6", full)
            self.assertIn("Authority readback #7", full)
            self.assertIn("Verified refund feedback #8", full)
            self.assertIn("Agent observation #10 matches", full)
            self.assertNotIn("feedback #16", full)
            self.assertIn("第 #10 条 Agent 观察与已核验反馈相符",
                          show("original", witness, "--operation", op, locale="zh-CN"))
            self.assertNotIn("Verified refund feedback",
                             show("ops", witness, "--operation", report["readings"][1]["operation"]))
            for name, raw in (("report", canonical(report)), ("witness", witness)):
                default = show(name, raw)
                self.assertIn("Replanning started #9", default)
                self.assertEqual(default.count("Agent observation #10 matches"), 1)
                self.assertNotIn("feedback #16", default)
                self.assertNotIn(receipt, default)
            paired = show("paired", canonical(report), "--witness", Path(scratch) / "witness.json",
                          "--witness-sha256", sha256(witness).hexdigest(), locale="zh-CN")
            self.assertEqual(paired.count("第 #10 条 Agent 观察与已核验反馈相符"), 1)
            self.assertIn("开始重新规划 #9", paired)

            def truncate(copy, end):
                source = copy["session"]
                source.update(status="RUNNING", events=source["events"][:end],
                              rounds=source["rounds"][:int(end >= 8)])

            for end in (5, 6, 7, 8, 9, 10):
                prefix = revised(report, lambda copy: truncate(copy, end))
                text = show(f"prefix-{end}", canonical(prefix), "--operation", op)
                self.assertIn("[COMMITTED]", text)  # Same later receipt at every cut.
                for offset, marker in ((6, "Unknown tool outcome #6"), (7, "Authority readback #7"),
                                       (8, "Verified refund feedback #8"), (10, "Agent observation #10 matches")):
                    self.assertEqual(marker in text, end >= offset)
                self.assertEqual("No next observation recorded" in text, end < 10)

            # The view can even claim the original digest while changing the contents.
            def altered(copy):
                truncate(copy, 10)
                view = copy["session"]["events"][-1]["data"]["feedback"]
                view["value"]["contract_outcome"] = "fabricated"

            wrong = show("wrong", canonical(revised(report, altered)), "--operation", op)
            self.assertIn("Agent observation #10 lacks matching verified feedback", wrong)
            self.assertNotIn("fabricated", wrong)
            changed = show("changed", canonical(revised(report, altered)), locale="zh-CN")
            self.assertIn("第 #10 条 Agent 观察没有匹配的已核验反馈", changed)
            self.assertIn("转人工", changed)
            self.assertNotIn("fabricated", changed)

    def test_refund_summary_distinguishes_equal_receipts_from_different_observations(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, _ = app.lookup("id", ident)
            report = app.investigate(record)
        refund, config = report["readings"]
        receipt = refund["snapshot"]["receipts"][0]["receipt_id"]
        folder = Path(self.enterContext(TemporaryDirectory(prefix="refund-pair-", dir=ROOT.parent)))

        def save(name, end, change=False):
            def edit(copy):
                source = copy["session"]
                source.update(status="RUNNING", events=source["events"][:end], rounds=source["rounds"][:1])
                if change:
                    source["events"][-1]["data"]["feedback"]["value"]["contract_outcome"] = "fabricated"
            path = folder / f"{name}.json"
            path.write_bytes(canonical(revised(report, edit)))
            return path

        early, later, altered = save("early", 9), save("later", 10), save("altered", 10, True)
        original = {path: path.read_bytes() for path in (early, later, altered)}
        missing = "No next observation recorded"
        matched = "Agent observation #10 matches"
        mismatch = "Agent observation #10 lacks matching verified feedback"
        for path, expected in ((early, missing), (later, matched), (altered, mismatch)):
            text = self.file_summary(path, "en-US")
            self.assertIn(expected, text)
            self.assertIn("[COMMITTED]", text)
            self.assertIn("Pause further writes", text)

        for a, b, left, right, focus in (
            (early, later, missing, matched, ()),
            (later, early, matched, missing, ("--receipt", receipt)),
            (early, altered, missing, mismatch, ("--operation", refund["operation"])),
            (later, later, matched, matched, ()),
        ):
            checked = self.run_file_verifier(a, "--compare", b, "--summary", "en-US", *focus)
            self.assertEqual((checked.returncode, checked.stderr), (0, b""))
            text = checked.stdout.decode("utf-8")
            self.assertNotIn("fabricated", text)
            self.assertIn("Saved business state and receipt records agree", text)
            refund_section = text.split("Order refund · Operation ")[1].split("Configuration · Operation ")[0]
            first, second = refund_section.split("Report B · ", 1)
            self.assertIn("Report A · ", first)
            for section, expected in ((first, left), (second, right)):
                self.assertIn(expected, section)
                self.assertEqual(section.count("Verified refund feedback #8"), 1)
                self.assertEqual(sum(marker in section for marker in (missing, matched, mismatch)), 1)

        config_only = self.run_file_verifier(early, "--compare", later, "--summary", "en-US",
                                             "--operation", config["operation"])
        self.assertEqual(config_only.returncode, 0)
        self.assertNotIn(b"Verified refund feedback", config_only.stdout)
        conflict = self.run_file_verifier(later, "--compare", altered, "--summary", "en-US")
        self.assertEqual(conflict.returncode, 3)
        self.assertEqual(json.loads(conflict.stdout)["reason"], "REPORT_PAIR_MISMATCH")
        self.assertNotIn(matched.encode(), conflict.stderr)
        self.assertEqual(original, {path: path.read_bytes() for path in original})

    def test_single_refund_compares_order_and_receipt_to_their_execution_records(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as reader:
            record, witness = reader.lookup("id", ident)
            report = reader.investigate(record)
        directory = Path(self.enterContext(TemporaryDirectory(prefix="single-refund-", dir=ROOT.parent)))
        original = directory / "witness.json"
        original.write_bytes(witness)
        operation = report["readings"][0]["operation"]

        def save(name, order, receipt):
            def change(copy):
                snapshot = copy["readings"][0]["snapshot"]
                snapshot["order"].update(order)
                snapshot["receipts"][0].update(receipt)
            path = directory / (name + ".json")
            path.write_bytes(canonical(revised(report, change)))
            return path

        wrong = {"order_id": "PRIVATE-other"}
        single = save("single", {}, wrong)
        both = save("both", wrong, wrong)
        changed = save("changed", {"revision": 2}, {"status": "OTHER", "committed_revision": 7})
        missing = save("missing", {"order_id": ""}, {"order_id": None, "status": " "})
        before = owner_file_facts(directory)

        def check(path, *args, locale="en-US"):
            result = self.run_file_verifier(path, "--summary", locale, *args)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            text = result.stdout.decode("utf-8")
            if "--compare" in args:
                # The existing two-file field diff includes both IDs. New explanations
                # must not expose either value in the per-file summary.
                values = ['"PRIVATE-other"', '"local-order"']
                if path == changed:
                    values.reverse()
                self.assertEqual([line.strip() for line in text.splitlines() if "PRIVATE" in line],
                                 ["Order ID " + " → ".join(values)])
            else:
                self.assertNotIn("PRIVATE", text)
            return text

        receipt = "Receipt differs from execution · Order ID"
        state = "Order differs from execution · Order ID"
        text = check(single, "--witness", original, "--operation", operation)
        self.assertIn(receipt, text)
        self.assertNotIn(state, text)
        self.assertIn("Pause further writes", text)
        self.assertIn(state + " · " + receipt, check(both))
        self.assertIn("订单与执行时不同 · 修订号 · 收据与执行时不同 · 状态 / 提交修订号", check(changed, locale="zh-CN"))
        self.assertIn("Cannot compare order · Order ID · Cannot compare receipt · Order ID / Status", check(missing))
        self.assertNotIn(receipt, check(single, "--operation", report["readings"][1]["operation"]))
        for a, b in ((single, changed), (changed, single)):
            text = check(a, "--compare", b)
            self.assertEqual(text.index(receipt) < text.index("Receipt differs from execution · Status"), a == single)
        self.assertEqual(before, owner_file_facts(directory))

    def test_refund_receipt_positions_preserve_ambiguity_and_record_contents(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as reader:
            record, witness = reader.lookup("id", ident)
            report = reader.investigate(record)
        directory = Path(self.enterContext(TemporaryDirectory(prefix="receipt-positions-", dir=ROOT.parent)))
        original = directory / "witness.json"
        original.write_bytes(witness)
        reading = report["readings"][0]
        item = reading["snapshot"]["receipts"][0]
        receipt = item["receipt_id"]

        def save(name, *more):
            path = directory / (name + ".json")
            path.write_bytes(canonical(revised(report, lambda copy:
                copy["readings"][0]["snapshot"]["receipts"].extend(more))))
            return path

        duplicate = save("duplicate", item)
        distinct = save("distinct", item | {"receipt_id": "another"})
        mixed = save("mixed", item, item | {"receipt_id": "another"}, item | {"order_id": "PRIVATE"},
                     item | {"receipt_id": "  "}, {key: value for key, value in item.items() if key != "receipt_id"})
        before = owner_file_facts(directory)

        def check(path, *args, locale="en-US"):
            result = self.run_file_verifier(path, "--summary", locale, *args)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            text = result.stdout.decode("utf-8")
            self.assertNotIn("PRIVATE", text)
            return text

        same = "Same ID, matching records #1, #2"
        conflict = "Same ID, conflicting records #1, #2, #4"
        text = check(mixed, "--witness", original)
        for clue in (same, conflict, "Receipt fields differ · Order ID", "IDs seen once #3",
                     "Missing ID #5, #6", "Do not retry"):
            self.assertIn(clue, text)
        self.assertNotIn(receipt, text)
        self.assertIn("同号但内容冲突 #1, #2, #4", check(mixed, "--operation", reading["operation"], locale="zh-CN"))
        self.assertNotIn("Receipt positions", check(mixed, "--operation", report["readings"][1]["operation"]))
        self.assertIn("IDs seen once #1, #2", check(distinct, "--receipt", receipt))
        for a, b in ((duplicate, mixed), (mixed, duplicate)):
            output = check(a, "--compare", b)
            self.assertEqual(output.count(same), 2)
            self.assertEqual(output.count(conflict), 1)
            self.assertEqual(output.index(conflict) < output.index(same), a == mixed)
        for path, clue in ((duplicate, same), (mixed, conflict)):
            result = self.run_file_verifier(path, "--summary", "en-US", "--receipt", receipt)
            self.assertEqual(result.returncode, 3)
            self.assertEqual(json.loads(result.stdout), {"status": "REJECTED", "reason": "RECEIPT_AMBIGUOUS"})
            self.assertIn(clue, result.stderr.decode("utf-8"))
            self.assertNotIn(b"PRIVATE", result.stderr)
        self.assertEqual(before, owner_file_facts(directory))

    def test_refund_amounts_distinguish_execution_order_and_receipts(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as reader:
            record, witness = reader.lookup("id", ident)
            report = reader.investigate(record)
        directory = Path(self.enterContext(TemporaryDirectory(prefix="refund-amounts-", dir=ROOT.parent)))
        original = directory / "witness.json"
        original.write_bytes(witness)
        operation = report["readings"][0]["operation"]

        def save(name, amount, receipt, currency="CNY"):
            def edit(copy):
                snapshot = copy["readings"][0]["snapshot"]
                snapshot["order"]["refunded_minor"] = amount
                if receipt is None:
                    del snapshot["receipts"][0]["amount_minor"]
                else:
                    snapshot["receipts"][0].update(amount_minor=receipt, currency=currency)
            path = directory / (name + ".json")
            path.write_bytes(canonical(revised(report, edit)))
            return path

        changed = save("changed", 2498, 2499)
        foreign = save("currency", 2500, 2500, "USD")
        unknown = save("unknown", 0, None)
        large = save("large", 9007199254740990, 9007199254740991)
        malformed = save("malformed", 2500, 2500, "CNY\nPRIVATE")

        def reverse_ids(copy):
            items = copy["readings"][0]["snapshot"]["receipts"]
            items[0]["receipt_id"] = "second"
            items.append(items[0] | {"receipt_id": "first", "amount_minor": 1200})

        multiple = directory / "multiple.json"
        multiple.write_bytes(canonical(revised(report, reverse_ids)))
        before = owner_file_facts(directory)

        def check(path, *args, locale="en-US"):
            result = self.run_file_verifier(path, "--summary", locale, *args)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            return result.stdout.decode("utf-8")

        clue = "Refund at execution 25.00 CNY · Refund on the order 24.98 CNY · Receipt amounts 24.99 CNY"
        paired = check(changed, "--witness", original, "--operation", operation)
        self.assertIn(clue, paired)
        self.assertIn("Pause further writes", paired)
        self.assertIn("WITNESS_MATCHED", paired)
        self.assertIn("Refund at execution 25.00 CNY", check(original))
        self.assertIn("本次订单退款金额 0.00 CNY · 本次收据金额 未知", check(unknown, locale="zh-CN"))
        self.assertIn("90071992547409.90 CNY · Receipt amounts 90071992547409.91 CNY", check(large))
        self.assertNotIn("PRIVATE", check(malformed))
        self.assertNotIn('"first"', check(multiple))
        amounts = check(multiple, "--operation", operation)
        self.assertIn('"first" = 12.00 CNY / "second" = 25.00 CNY', amounts)
        self.assertIn("Do not retry", amounts)
        self.assertNotIn("Refund at execution", check(changed, "--operation", report["readings"][1]["operation"]))
        currency = "Refund on the order 25.00 CNY · Receipt amounts 2500 USD minor units"
        for a, b, first, second in ((changed, foreign, clue, currency), (foreign, changed, currency, clue)):
            output = check(a, "--compare", b)
            self.assertLess(output.index(first), output.index(second))
        self.assertEqual(before, owner_file_facts(directory))

    def test_configuration_comparison_keeps_decisions_separate_from_business_effects(self):
        owner, ident = session()
        report = read_owner(owner, ident)["report"]
        refund, config = report["readings"]
        folder = Path(self.enterContext(TemporaryDirectory(prefix="config-progress-", dir=ROOT.parent)))

        def save(name, end, rejected=False, confirmed=False):
            def edit(copy):
                source = copy["session"]
                source.update(status="RUNNING", events=source["events"][:end], rounds=source["rounds"][:1])
                if rejected:
                    source["events"][10]["data"]["intent"]["arguments"]["operation_id"] = "foreign"
                    if end == 12:
                        source["events"][11]["data"]["verdict"] = "INTENT_REJECTED"
                if not confirmed:
                    copy["readings"][1]["snapshot"] = report["summary"]["domains"][1]["before"]
            path = folder / (name + ".json")
            path.write_bytes(canonical(revised(report, edit)))
            return path

        proposed, approved = save("proposed", 11), save("approved", 12)
        pending, refused = save("pending", 11, True), save("refused", 12, True)
        registered, returned = save("registered", 13), save("returned", 14)
        applied = save("applied", 13, confirmed=True)
        original = owner_file_facts(folder)

        def compare(left, right, *args):
            process = self.run_file_verifier(left, "--compare", right, "--summary", "en-US", *args)
            self.assertEqual((process.returncode, process.stderr), (0, b""))
            return process.stdout.decode("utf-8")

        missing = "Controller decision No matching record"
        accepted = "Controller decision #12 [APPROVED]"
        rejected = "Controller decision #12 [INTENT_REJECTED]"
        no_return = "No tool return recorded after configuration write intent #13"
        for left, right, a, b in (
            (proposed, approved, missing, accepted), (approved, proposed, accepted, missing),
            (pending, refused, missing, rejected), (registered, returned, no_return, "Configuration tool returned #14"),
        ):
            text = compare(left, right).split("Configuration · Operation ")[1]
            self.assertEqual(text.count("[NO_EFFECT_OBSERVED]"), 2)
            self.assertIn("Saved business state and receipt records agree", text)
            first, second = text.split("Report B · ", 1)
            self.assertIn(a, first)
            self.assertNotIn(b, first)
            self.assertIn(b, second)
            self.assertNotIn(a, second)
            self.assertNotIn("foreign", text)
        changed = compare(registered, applied, "--receipt", config["snapshot"]["receipts"][0]["receipt_id"])
        self.assertEqual(changed.count(no_return), 2)
        self.assertIn("[NO_EFFECT_OBSERVED]", changed)
        self.assertIn("[COMMITTED]", changed)
        self.assertNotIn("refund feedback", changed)
        self.assertNotIn(accepted, compare(approved, registered, "--operation", refund["operation"]))
        self.assertIn("配置工具已返回 #14", self.file_summary(returned, "zh-CN"))
        mismatch = self.run_file_verifier(approved, "--compare", refused, "--summary", "en-US")
        self.assertEqual(mismatch.returncode, 3)
        self.assertEqual(json.loads(mismatch.stdout)["reason"], "REPORT_PAIR_MISMATCH")
        self.assertNotIn(accepted.encode(), mismatch.stderr)
        self.assertEqual(owner_file_facts(folder), original)

    def test_file_operation_focus_binds_full_ids_and_preserves_review_guidance(self):
        owner, ident = session()
        other, other_id = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            report = app.investigate(record)
        with AgentProduct(other).open(readonly=True) as app:
            _, other_witness = app.lookup("id", other_id)
        operations = [domain["operation"] for domain in report["summary"]["domains"]]
        receipts = [reading["snapshot"]["receipts"][0]["receipt_id"] for reading in report["readings"]]
        with closing(sqlite3.connect((owner / ident / "ops.sqlite").as_uri() + "?mode=rw", uri=True)) as db, db:
            self.assertEqual(db.execute("DELETE FROM receipts WHERE operation=?", (operations[1],)).rowcount, 1)
        conflict = read_owner(owner, ident)["report"]
        with TemporaryDirectory(prefix="operation-summary-", dir=ROOT.parent) as scratch:
            full, filtered, original, unrelated = (Path(scratch) / f"{name}.json"
                                                   for name in ("full", "conflict", "witness", "unrelated"))
            for path, raw in ((full, canonical(report)), (filtered, canonical(conflict)),
                              (original, witness), (unrelated, other_witness)):
                path.write_bytes(raw)
            before = owner_file_facts(Path(scratch))

            def check(path, operation, *extra, locale="en-US", code=0):
                result = self.run_file_verifier(path, "--expected-sha256", sha256(path.read_bytes()).hexdigest(),
                                                "--summary", locale, "--operation", operation, *extra)
                self.assertEqual(result.returncode, code, result.stderr)
                return result.stdout.decode("utf-8"), result.stderr.decode("utf-8")

            for index, operation in enumerate(operations):
                with self.subTest(operation=operation):
                    expected_write = next(event["seq"] for event in record["events"]
                                          if event["kind"] == "WRITE_INTENT" and event["data"]["action_id"] == operation)
                    focused, errors = check(full, operation)
                    self.assertEqual(errors, "")
                    self.assertIn(f"Write intent #{expected_write}", focused)
                    self.assertEqual(focused.count(receipts[index]), 2)
                    self.assertNotIn(operations[1 - index], focused)
                    self.assertNotIn(receipts[1 - index], focused)
                    focused_witness, _ = check(original, operation)
                    self.assertIn(f"Write intent #{expected_write}", focused_witness)
                    self.assertIn(receipts[index], focused_witness)
                    self.assertNotIn(operations[1 - index], focused_witness)
                    self.assertNotIn("Saved investigation readback", focused_witness)

            primary, _ = check(filtered, operations[1], "--witness", original, locale="zh-CN")
            self.assertIn("[WITNESS_MATCHED]", primary)
            self.assertIn("STATE_RECEIPT_MISMATCH", primary)
            self.assertIn("收据数 0", primary)
            self.assertEqual(primary.count(receipts[1]), 1)
            selected_order, _ = check(filtered, operations[0])
            self.assertIn("Pause further writes", selected_order)
            self.assertNotIn(operations[1], selected_order)
            compared, _ = check(filtered, operations[1], "--compare", full)
            self.assertIn("Receipt only in report B", compared)
            self.assertIn(receipts[1], compared)
            self.assertNotIn(receipts[0], compared)
            refused, hint = check(full, other_id + "-order", code=3)
            self.assertEqual(json.loads(refused), {"status": "REJECTED", "reason": "OPERATION_NOT_FOUND"})
            self.assertIn("full ID", hint)
            mismatched, _ = check(full, other_id + "-order", "--witness", unrelated, code=3)
            self.assertEqual(json.loads(mismatched)["reason"], "WITNESS_PAIR_MISMATCH")
            self.assertEqual(owner_file_facts(Path(scratch)), before)

    def test_file_receipt_focus_preserves_source_and_rejects_ambiguity(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            report = app.investigate(record)
        refund, config = [reading["operation"] for reading in report["readings"]]
        refund_id, config_id = [reading["snapshot"]["receipts"][0]["receipt_id"] for reading in report["readings"]]
        config_receipt = report["readings"][1]["snapshot"]["receipts"][0]
        saved_id = "saved-only\nreceipt"

        def with_config_receipts(receipts):
            return revised(report, lambda data: data["readings"][1]["snapshot"].update(receipts=receipts))

        variants = {
            "full": report,
            "unavailable": revised(report, lambda data: data["readings"][1].update(
                snapshot=None, error="TARGET_UNREADABLE")),
            "zero": with_config_receipts([]),
            "saved-only": with_config_receipts([config_receipt | {"receipt_id": saved_id}]),
            "repeated": with_config_receipts([config_receipt, config_receipt | {"effect_count": 2}]),
            "crossed": with_config_receipts([config_receipt | {"receipt_id": refund_id}]),
        }
        with TemporaryDirectory(prefix="receipt-summary-", dir=ROOT.parent) as scratch:
            directory = Path(scratch)
            paths = {name: directory / f"{name}.json" for name in (*variants, "witness")}
            for name, material in variants.items():
                paths[name].write_bytes(canonical(material))
            paths["witness"].write_bytes(witness)
            before = owner_file_facts(directory)

            def check(name, receipt, *flags, code=0, locale="en-US", anchor=None):
                path = paths[name]
                result = self.run_file_verifier(path, "--expected-sha256",
                                                anchor or sha256(path.read_bytes()).hexdigest(),
                                                "--summary", locale, "--receipt", receipt, *flags)
                self.assertEqual(result.returncode, code, result.stderr)
                return result.stdout.decode("utf-8"), result.stderr.decode("utf-8")

            for name, receipt, operation, locations, flags, clue in (
                ("full", refund_id, refund, "Execution readback · Saved investigation readback", (), "Write intent #"),
                ("unavailable", config_id, config, "Execution readback", ("--witness", paths["witness"]),
                 "Saved investigation readback · Readback unavailable"),
                ("zero", config_id, config, "Execution readback", (), "Receipts 0"),
                ("witness", config_id, config, "Execution readback", (), "Original Agent Witness"),
                ("saved-only", saved_id, config, "Saved investigation readback", (), "STATE_RECEIPT_MISMATCH"),
                ("full", saved_id, config, "Report B", ("--compare", paths["saved-only"]), "Receipt only in report B"),
                ("saved-only", saved_id, config, "Report A", ("--compare", paths["full"]), "Receipt only in report A"),
                ("unavailable", config_id, config, "Execution readback · Report B", ("--compare", paths["full"]),
                 "Comparison unavailable"),
            ):
                with self.subTest(file=name, receipt=receipt, locations=locations):
                    output, error = check(name, receipt, *flags)
                    self.assertEqual(error, "")
                    self.assertIn(f"Matching receipt {json.dumps(receipt)} · {locations}", output.splitlines())
                    self.assertIn(operation, output)
                    self.assertNotIn(refund if operation == config else config, output)
                    self.assertIn(clue, output)
            focused, _ = check("unavailable", refund_id, locale="zh-CN")
            self.assertIn(f'找到收据编号 "{refund_id}" · 执行时读回 · 调查报告读回', focused.splitlines())
            self.assertIn("查清前暂停再次写入", focused)

            for name, receipt, args, reason, hint in (
                ("repeated", config_id, (), "RECEIPT_AMBIGUOUS", "repeated in one readback"),
                ("crossed", refund_id, ("--witness", paths["witness"]), "RECEIPT_AMBIGUOUS", "multiple operations"),
                ("full", refund_id, ("--compare", paths["crossed"]), "RECEIPT_AMBIGUOUS", "multiple operations"),
                ("unavailable", config_id[:-1], (), "RECEIPT_NOT_FOUND", "available verified readbacks"),
                ("witness", saved_id, (), "RECEIPT_NOT_FOUND", "missing evidence"),
                ("full", "", (), "RECEIPT_NOT_FOUND", "full ID"),
            ):
                with self.subTest(file=name, reason=reason, receipt=receipt):
                    output, error = check(name, receipt, *args, code=3)
                    self.assertEqual(json.loads(output), {"status": "REJECTED", "reason": reason})
                    self.assertIn(hint, error)
            refused, _ = check("crossed", refund_id, code=3, anchor="0" * 64)
            self.assertEqual(json.loads(refused)["reason"], "WITNESS_DIGEST")
            refused, _ = check("crossed", refund_id, "--witness", paths["witness"], "--witness-sha256", "0" * 64, code=3)
            self.assertEqual(json.loads(refused)["reason"], "WITNESS_DIGEST")
            for flags in (("--receipt", config_id),
                          ("--summary", "en-US", "--receipt", config_id, "--operation", config)):
                invalid = self.run_file_verifier(paths["full"], *flags)
                self.assertEqual((invalid.returncode, invalid.stdout), (2, b""))
            self.assertEqual(owner_file_facts(directory), before)

    def test_focused_handoff_extends_only_successful_summaries(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
            report = app.investigate(record)
        operation = report["readings"][0]["operation"]
        with TemporaryDirectory(prefix="focused-handoff-", dir=ROOT.parent) as scratch:
            folder = Path(scratch)
            saved, original = folder / "sender's inspection.json", folder / "sender's execution.json"
            saved.write_bytes(canonical(report))
            original.write_bytes(witness)
            before = owner_file_facts(folder)
            options = ("--summary", "en-US", "--operation", operation, "--witness", original)
            plain = self.run_file_verifier(saved, *options)
            handed_off = self.run_file_verifier(saved, *options, "--handoff")
            self.assertEqual((plain.returncode, plain.stderr, handed_off.returncode, handed_off.stderr), (0, b"", 0, b""))
            self.assertIn(b"CONTENT_CHECKED_LOCAL", plain.stdout)
            lines = handed_off.stdout.decode("utf-8").splitlines()
            title = lines.index("Repeat this file check")
            self.assertEqual(lines[:title - 1], plain.stdout.decode("utf-8").splitlines())
            self.assertEqual(lines[title - 1], "")
            note = "\n".join(lines[title + 1:])
            self.assertIn(digest(report["session"]["source"]), note)
            self.assertIn(f"--expected-sha256 {sha256(saved.read_bytes()).hexdigest()}", note)
            self.assertIn(f'\"--witness=$otherFile\" --witness-sha256 {sha256(witness).hexdigest()}', note)
            self.assertIn(f"ConvertFrom-Json -InputObject '\"{operation}\"'", note)
            self.assertNotIn(str(folder), note)
            self.assertNotIn("--source-commit", note)

            for extra, expected in (
                (("--summary", "en-US", "--operation", "missing-operation"), "OPERATION_NOT_FOUND"),
                ((*options, "--witness-sha256", "0" * 64), "WITNESS_DIGEST"),
                (("--summary", "en-US", "--operation", operation, "--witness", folder / "missing.json"),
                 "ARTIFACT_UNREADABLE"),
            ):
                plain = self.run_file_verifier(saved, *extra)
                requested = self.run_file_verifier(saved, *extra, "--handoff")
                self.assertEqual((requested.returncode, requested.stdout, requested.stderr),
                                 (3, plain.stdout, plain.stderr))
                self.assertEqual(json.loads(requested.stdout)["reason"], expected)
            for invalid in (("--handoff",), ("--summary", "en-US", "--handoff")):
                result = self.run_file_verifier(saved, *invalid)
                self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertEqual(owner_file_facts(folder), before)

    def test_file_comparison_accepts_a_verified_prefix_and_refuses_diverging_traces(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        first = read_owner(owner, ident)["report"]
        with patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy replay")):
            with AgentProduct(owner).open():
                pass
        second = read_owner(owner, ident)["report"]
        self.assertEqual(first["session"]["events"], second["session"]["events"][:-1])
        original = owner.with_suffix(".running.json")
        recovered = owner.with_suffix(".recovered.json")
        original.write_bytes(canonical(first))
        recovered.write_bytes(canonical(second))
        for file_a, file_b, statuses in (
            (original, recovered, ("RUNNING", "RECONCILE_REQUIRED")),
            (recovered, original, ("RECONCILE_REQUIRED", "RUNNING")),
        ):
            checked = self.run_file_verifier(file_a, "--compare", file_b)
            self.assertEqual((checked.returncode, checked.stderr), (0, b""))
            paired = json.loads(checked.stdout)
            self.assertEqual((paired["status"], paired["session_id"]), ("COMPARED", ident))
            self.assertEqual((paired["first"]["recorded_status"], paired["second"]["recorded_status"]), statuses)
        divergent = revised(second, lambda report: report["session"]["events"][-1]["data"].update(
            at="2000-01-01T00:00:00+00:00",
        ))
        self.verify_report(divergent)
        alternate = owner.with_suffix(".alternate-recovery.json")
        alternate.write_bytes(canonical(divergent))
        checked = self.run_file_verifier(recovered, "--compare", alternate)
        self.assertEqual((checked.returncode, checked.stderr), (3, b""))
        self.assertEqual(json.loads(checked.stdout), {"status": "REJECTED", "reason": "REPORT_PAIR_MISMATCH"})
        for left, right in ((recovered, alternate), (alternate, recovered)):
            refused = self.run_file_verifier(left, "--compare", right, "--summary", "en-US",
                                             "--operation", ident + "-ops")
            self.assertEqual((refused.returncode, refused.stdout), (3, checked.stdout))
            hint = refused.stderr.decode("utf-8")
            self.assertIn(f"first differ at event #{second['session']['events'][-1]['seq']}.", hint)
            self.assertIn(f"Report A SHA-256 {sha256(left.read_bytes()).hexdigest()} · Session {ident}", hint)
            self.assertIn(f"Report B SHA-256 {sha256(right.read_bytes()).hexdigest()} · Session {ident}", hint)
            self.assertNotIn(ident + "-ops", hint)

    def test_file_comparison_failure_keeps_verified_identities(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        report = read_owner(owner, ident)["report"]
        other, other_id = session()
        with AgentProduct(other).open(readonly=True) as app:
            record, witness = app.lookup("id", other_id)
            other_report = app.investigate(record)

        def identity_variant(key, value):
            def edit(sample):
                sample["session"][key] = value
                event(sample, "CONTRACTS_FROZEN")[key] = value
            return revised(report, edit)

        with TemporaryDirectory(prefix="comparison-failure-", dir=ROOT.parent) as scratch:
            directory = Path(scratch)
            raw = {"report": canonical(report), "other": canonical(other_report), "witness": witness,
                   "directory": canonical(identity_variant("owner_id", other_report["session"]["owner_id"])),
                   "request": canonical(identity_variant("request_id", "rpf246-different-request"))}
            files = {key: directory / f"{key}.json" for key in (*raw, "missing")}
            for key, value in raw.items():
                files[key].write_bytes(value)
            pins = {key: sha256(value).hexdigest() for key, value in raw.items()}
            before = owner_file_facts(directory)

            for left, right, bad, reason, hint, verified in (
                ("missing", "report", None, "ARTIFACT_UNREADABLE", "This path did not contain the file", ()),
                ("report", "missing", None, "ARTIFACT_UNREADABLE", "This path did not contain the file", ("A",)),
                ("report", "other", "first", "WITNESS_DIGEST", "Verification did not start", ()),
                ("report", "other", "second", "WITNESS_DIGEST", "Verification did not pass", ("A",)),
                ("witness", "report", None, "INVESTIGATION_REQUIRED", "Choose a saved v2 investigation", ()),
                ("report", "witness", None, "INVESTIGATION_REQUIRED", "Choose a saved v2 investigation", ("A",)),
                ("report", "other", None, "REPORT_PAIR_MISMATCH", "different sessions", ("A", "B")),
                ("report", "directory", None, "REPORT_PAIR_MISMATCH", "data directory IDs", ("A", "B")),
                ("report", "request", None, "REPORT_PAIR_MISMATCH", "request IDs", ("A", "B")),
            ):
                with self.subTest(first=left, second=right, bad=bad, reason=reason):
                    args = ["--compare", files[right]]
                    for role, flag, file in (("first", "--expected-sha256", left), ("second", "--compare-sha256", right)):
                        if file in pins:
                            args.extend((flag, "0" * 64 if bad == role else pins[file]))
                    result = self.run_file_verifier(files[left], *args, "--summary", "en-US")
                    expected = {"status": "INVALID_INPUT" if reason == "ARTIFACT_UNREADABLE" else "REJECTED",
                                "reason": reason}
                    if reason != "REPORT_PAIR_MISMATCH":
                        expected["report"] = bad or ("first" if left in ("missing", "witness") else "second")
                    self.assertEqual((result.returncode, json.loads(result.stdout)), (3, expected))
                    guidance = result.stderr.decode("utf-8")
                    self.assertIn("Report comparison stopped", guidance)
                    self.assertIn(hint, guidance)
                    for letter, file in (("A", left), ("B", right)):
                        if letter in verified:
                            session_id = other_id if file == "other" else ident
                            self.assertIn(f"Report {letter} SHA-256 {pins[file]} · Session {session_id}", guidance)
                        else:
                            self.assertNotIn(f"Report {letter} SHA-256", guidance)
                    if not verified:
                        self.assertIn("Report B · Verification did not start", guidance)
                    self.assertNotIn("Business effects", guidance)
            local = self.run_file_verifier(files["report"], "--compare", files["missing"], "--summary", "zh-CN")
            self.assertEqual(local.returncode, 3)
            self.assertIn("报告 A · 文件内容通过核验 [CONTENT_CHECKED_LOCAL]", local.stderr.decode("utf-8"))
            self.assertIn("报告 B · 未通过本次核验", local.stderr.decode("utf-8"))
            default = self.run_file_verifier(files["report"], "--compare", files["other"])
            self.assertEqual((default.returncode, default.stderr), (3, b""))
            self.assertEqual(json.loads(default.stdout), {"status": "REJECTED", "reason": "REPORT_PAIR_MISMATCH"})
            self.assertEqual(owner_file_facts(directory), before)

    def test_file_comparison_distinguishes_bytes_readbacks_and_collection(self):
        owner, ident = session()
        databases = ["ledger.sqlite", f"{ident}/order.sqlite", f"{ident}/ops.sqlite"]
        first = self.assert_investigation(owner, "--session", ident, databases=databases)
        collected_again = self.assert_investigation(owner, "--session", ident, databases=databases)
        self.assertEqual(first, collected_again)
        artifact = owner.with_suffix(".original.json")
        repeat = owner.with_suffix(".collected-again.json")
        reformatted = owner.with_suffix(".reformatted.json")
        artifact.write_bytes(first)
        repeat.write_bytes(collected_again)
        reformatted.write_bytes(json.dumps(strict(first), indent=1).encode("utf-8"))
        self.assertNotEqual(first, reformatted.read_bytes())
        for other, locale, relation, readback, collection in (
            (artifact, "en-US", "Reports A and B contain identical file bytes.",
             "Saved business state and receipt records agree", "whether the readbacks were performed separately"),
            (repeat, "zh-CN", "报告 A、B 的文件字节完全一致。", "已保存的业务状态和收据一致", "请核对各次采集记录"),
            (reformatted, "en-US", "File bytes differ. The decoded report contents match.",
             "Saved business state and receipt records agree", "whether the readbacks were performed separately"),
            (reformatted, "zh-CN", "文件字节不同。解析后的报告内容一致。", "已保存的业务状态和收据一致", "请核对各次采集记录"),
        ):
            with self.subTest(other=other.name, locale=locale):
                pins = (sha256(first).hexdigest(), sha256(other.read_bytes()).hexdigest())
                checked = self.run_file_verifier(artifact, "--expected-sha256", pins[0], "--compare", other,
                                                 "--compare-sha256", pins[1], "--summary", locale)
                self.assertEqual((checked.returncode, checked.stderr), (0, b""))
                output = checked.stdout.decode("utf-8")
                for clue in (relation, readback, collection, *pins):
                    self.assertIn(clue, output)

    def test_file_comparison_explains_receipt_changes_by_id(self):
        owner, ident = session()
        original = read_owner(owner, ident)["report"]
        order = original["readings"][0]["snapshot"]["receipts"][0]
        config = original["readings"][1]["snapshot"]["receipts"][0]
        order_id, config_id = json.dumps(order["receipt_id"]), json.dumps(config["receipt_id"])
        new_receipt = order | {"receipt_id": "replacement\nreceipt"}
        replacement_id = json.dumps(new_receipt["receipt_id"])
        variants = {
            "without-order": (0, []),
            "order-amount": (0, [order | {"amount_minor": 2499}]),
            "config-fields": (1, [config | {"release": "release-v1", "effect_count": 2}]),
            "replacement": (0, [new_receipt]),
            "duplicated": (0, [order, order | {"amount_minor": 2499}]),
            "other-field": (0, [order | {"synthetic_note": "do not print this test value"}]),
            "in-order": (0, [order, new_receipt]),
            "reordered": (0, [new_receipt, order]),
        }
        first = owner.with_suffix(".receipt-first.json")
        first.write_bytes(canonical(original))
        paths = {"first": first}
        for name, (index, receipts) in variants.items():
            report = revised(original, lambda data: data["readings"][index]["snapshot"].update(receipts=receipts))
            paths[name] = owner.with_suffix(f".{name}.json")
            paths[name].write_bytes(canonical(report))
        unavailable = revised(original, lambda data: data["readings"][0].update(snapshot=None, error="TARGET_ABSENT"))
        paths["unavailable"] = owner.with_suffix(".receipt-unavailable.json")
        paths["unavailable"].write_bytes(canonical(unavailable))

        for left, right, locale, expected in (
            ("first", "without-order", "en-US", (f"Receipt only in report A · {order_id}",)),
            ("without-order", "first", "zh-CN", (f"仅报告 B 有此收据 · {order_id}",)),
            ("first", "order-amount", "en-US",
             (f"Receipt fields differ · {order_id}", "Refund amount (minor units) 2500 → 2499")),
            ("first", "config-fields", "zh-CN",
             (f"同编号收据的字段不同 · {config_id}", '配置版本 "release-v2" → "release-v1"', "效果次数 1 → 2")),
            ("first", "replacement", "en-US",
             (f"Receipt only in report A · {order_id}", f"Receipt only in report B · {replacement_id}")),
            ("first", "duplicated", "en-US", ("Receipt IDs are missing or repeated. Review the saved receipt records.",)),
            ("first", "other-field", "en-US", ("Other receipt fields differ. Review the saved receipt records.",)),
            ("in-order", "reordered", "en-US", ("Receipt order differs in the saved reports.",)),
            ("first", "unavailable", "en-US", ("Comparison unavailable",)),
        ):
            with self.subTest(first=left, second=right, locale=locale):
                checked = self.run_file_verifier(paths[left], "--compare", paths[right], "--summary", locale)
                self.assertEqual((checked.returncode, checked.stderr), (0, b""))
                output = checked.stdout.decode("utf-8")
                for clue in expected:
                    self.assertIn(clue, output)
                self.assertNotIn("do not print this test value", output)
                self.assertNotIn("replacement\nreceipt", output)
                if right in {"duplicated", "unavailable"}:
                    self.assertNotIn(order_id, output)
                    self.assertNotIn("Receipt only in report", output)

    def test_file_comparison_explains_business_state_fields(self):
        owner, ident = session()
        original = read_owner(owner, ident)["report"]
        order = original["readings"][0]["snapshot"]["order"]
        config = original["readings"][1]["snapshot"]["config"]
        receipt = original["readings"][0]["snapshot"]["receipts"][0]
        variants = {
            "amount": (0, {"order": order | {"refunded_minor": 2499}}),
            "count": (1, {"config": config | {"effect_count": 2}}),
            "both": (0, {"order": order | {"refunded_minor": 2498},
                         "receipts": [receipt | {"amount_minor": 2499}]}),
            "missing": (0, {"order": {key: value for key, value in order.items() if key != "refunded_minor"}}),
            "zero": (0, {"order": order | {"refunded_minor": 0}}),
            "extra": (0, {"order": order | {"synthetic_note": "example value omitted from state summary"}}),
        }
        reports = {
            "first": original,
            "unavailable": revised(original, lambda data: data["readings"][0].update(snapshot=None, error="TARGET_ABSENT")),
        }
        for name, (index, change) in variants.items():
            reports[name] = revised(original, lambda data: data["readings"][index]["snapshot"].update(change))
        paths = {name: owner.with_suffix(f".state-{name}.json") for name in reports}
        for name, path in paths.items():
            path.write_bytes(canonical(reports[name]))

        for left, right, locale, expected in (
            ("first", "amount", "en-US",
             ("Business state fields differ", "Amount refunded (minor units) 2500 → 2499")),
            ("amount", "first", "zh-CN", ("业务状态字段不同", "已退款金额（最小货币单位） 2499 → 2500")),
            ("first", "count", "zh-CN", ("业务状态字段不同", "效果次数 1 → 2")),
            ("first", "both", "en-US",
             ("Business state fields differ", "Amount refunded (minor units) 2500 → 2498",
              "Receipt fields differ", "Refund amount (minor units) 2500 → 2499")),
            ("missing", "zero", "en-US", ("Amount refunded (minor units) Unknown → 0",)),
            ("first", "extra", "en-US", ("Other business state fields differ. Review the saved state.",)),
            ("first", "unavailable", "en-US", ("Comparison unavailable",)),
        ):
            with self.subTest(first=left, second=right, locale=locale):
                checked = self.run_file_verifier(paths[left], "--compare", paths[right], "--summary", locale)
                self.assertEqual((checked.returncode, checked.stderr), (0, b""))
                output = checked.stdout.decode("utf-8")
                for clue in expected:
                    self.assertIn(clue, output)
                self.assertNotIn("example value omitted from state summary", output)
                if right == "unavailable":
                    self.assertNotIn("Business state fields differ", output)

    def test_current_readback_can_differ_from_execution_round(self):
        owner, ident = session()
        original = read_owner(owner, ident)["report"]
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
        anchor = sha256(witness).hexdigest()
        original_files = owner_hashes(owner)
        self.assertEqual(original["session"], record)
        self.assertEqual(original["readings"][0]["snapshot"], record["rounds"][0]["after"])
        self.assertEqual(self.verify_report(original)["assessment"]["domains"][0]["gaps"], [])
        for issue, effect, gaps, current, differences in (
            ("initial", "NO_EFFECT_OBSERVED", [READBACK_DIFFERS], 'Status "PAID" · Revision 0 · Receipts 0',
             "Business state · Receipt records"),
            ("receipt", "STATE_RECEIPT_MISMATCH", ["EFFECT_EVIDENCE_INCOMPLETE", READBACK_DIFFERS],
             'Status "REFUNDED" · Revision 1 · Receipts 0', "Receipt records"),
            ("changed_receipt", "STATE_RECEIPT_MISMATCH", ["EFFECT_EVIDENCE_INCOMPLETE", READBACK_DIFFERS],
             'Status "REFUNDED" · Revision 1 · Receipts 1', "Receipt records"),
            ("absent", "UNCONFIRMED", ["TARGET_ABSENT"], "Readback unavailable", None),
            ("unreadable", "UNCONFIRMED", ["TARGET_UNREADABLE"], "Readback unavailable", None),
            ("other_operation", "UNCONFIRMED", ["AUTHORITY_OPERATION"], "Readback unavailable", None),
        ):
            with self.subTest(issue=issue):
                copy = ROOT / "tests" / uuid4().hex / owner.name
                shutil.copytree(owner, copy)
                target = copy / ident / "order.sqlite"
                if issue in {"initial", "absent"}:
                    target.rename(target.with_suffix(".retained"))
                    if issue == "initial":
                        OrderPort(target, record["candidates"][0])
                elif issue == "unreadable":
                    target.write_bytes(b"synthetic unreadable database")
                else:
                    with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True)) as db, db:
                        if issue == "other_operation":
                            db.execute("UPDATE receipts SET operation=?", ("synthetic-other-operation",))
                        elif issue == "changed_receipt":
                            receipt = record["rounds"][0]["after"]["receipts"][0] | {"amount_minor": 2499}
                            db.execute("UPDATE receipts SET payload=?", (canonical(receipt),))
                        else:
                            db.execute("DELETE FROM receipts")
                before = owner_hashes(copy)
                mtimes = {path: (copy / path).stat().st_mtime_ns for path in before}
                with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("strategy on read")) as policy,
                      patch.object(AgentProduct, "save", side_effect=AssertionError("write on read")) as save,
                      patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql):
                    with AgentProduct(copy).open(readonly=True) as app:
                        saved, exported = app.lookup("id", ident)
                        report = app.investigate(saved)
                    summary = self.verify_report(report)["assessment"]
                    self.assertEqual(exported, witness)
                    self.assertEqual(verifier.verify(exported, anchor)["status"], "VERIFIED_ANCHORED")
                    self.assertTrue(sql.call_args_list)
                    self.assertTrue(all(c.args[0].endswith("?mode=ro") and c.kwargs == {"uri": True}
                                        for c in sql.call_args_list))
                    policy.assert_not_called()
                    save.assert_not_called()
                self.assertEqual(report["session"], record)
                order = summary["domains"][0]
                self.assertEqual(order["effect"], effect)
                self.assertEqual(order["gaps"], gaps)
                self.assertEqual(summary["domains"][1], original["summary"]["domains"][1])
                self.assertEqual(summary["recorded_status"], "COMPLETED")
                self.assertEqual(summary["task_completion"], "REQUIRES_SUCCESS_WITNESS")
                self.assertEqual(summary["next"], "VERIFY_ORIGINAL_WITNESS")
                artifact = copy.parent / "saved investigation.json"
                artifact.write_bytes(canonical(report))
                english = self.file_summary(artifact, "en-US")
                lines = english.splitlines()
                start = next(i for i, line in enumerate(lines) if line.endswith(order["operation"]))
                self.assertEqual(lines[start + 2], '  Execution readback · Status "REFUNDED" · Revision 1 · Receipts 1')
                self.assertEqual(lines[start + 3], f"  Saved investigation readback · {current}")
                if differences:
                    self.assertEqual(lines[start + 4], f"  Readback differences · {differences}")
                else:
                    self.assertNotIn("Readback differences", english)
                if issue == "changed_receipt":
                    original_file = owner.with_suffix(".investigation.json")
                    original_file.write_bytes(canonical(original))
                    paired = self.run_file_verifier(original_file, "--compare", artifact)
                    self.assertEqual((paired.returncode, paired.stderr), (0, b""))
                    comparison = json.loads(paired.stdout)["domains"][0]
                    self.assertEqual((comparison["operation"], comparison["status"], comparison["changes"]),
                                     (order["operation"], "CHANGED", ["RECEIPTS"]))
                    self.assertEqual(comparison["first"]["readback"], comparison["second"]["readback"])
                    compared = self.run_file_verifier(original_file, "--compare", artifact, "--summary", "en-US")
                    self.assertEqual((compared.returncode, compared.stderr), (0, b""))
                    human = compared.stdout.decode("utf-8")
                    self.assertIn("Reports A and B contain different report contents.", human)
                    self.assertIn("Differences between saved readbacks · Receipt records", human)
                if issue == "initial":
                    for text, expected in (
                        (self.file_summary(artifact, "zh-CN"),
                         ("本次读回未发现变化", "请对照两个时点", "按操作编号只读核对", "查清前暂停再次写入",
                          '调查报告读回 · 状态 "PAID" · 修订号 0 · 收据数 0')),
                        (english, ("No change observed in this readback", "Compare the two records",
                                   "read-only using the operation ID", "Pause further writes")),
                    ):
                        for clue in (*expected, READBACK_DIFFERS, order["operation"], "VERIFY_ORIGINAL_WITNESS"):
                            self.assertIn(clue, text)
                self.assertEqual(owner_hashes(copy), before)
                self.assertEqual(mtimes, {path: (copy / path).stat().st_mtime_ns for path in before})
                if issue in {"initial", "absent"}:
                    tampered = deepcopy(report)
                    flags = tampered["summary"]["domains"][0]["gaps"]
                    if issue == "initial":
                        flags.remove(READBACK_DIFFERS)
                    else:
                        flags.append(READBACK_DIFFERS)
                    tampered.pop("content_sha256")
                    tampered["content_sha256"] = digest(tampered)
                    with self.assertRaisesRegex(ValueError, "^INVESTIGATION_SUMMARY$"):
                        verifier.verify(canonical(tampered))
        self.assertEqual(owner_hashes(owner), original_files)

    def test_readback_difference_requires_the_original_bound_feedback(self):
        owner, ident = session()
        report = read_owner(owner, ident)["report"]
        record = report["session"]
        order_reading = report["readings"][0]
        order_reading["snapshot"] = record["rounds"][0]["before"]
        self.assertEqual(summarize(record, report["readings"])["domains"][0]["gaps"], [READBACK_DIFFERS])
        sample = deepcopy(record)
        sample["events"] = [row for row in sample["events"] if row["kind"] != "VERIFIED_FEEDBACK"
                            or row["data"]["value"]["domain"] != "order"]
        self.assertEqual(summarize(sample, report["readings"])["domains"][0]["gaps"], [])

        for field, value in (("contract_sha256", "0" * 64), ("after_sha256", "0" * 64), ("session_id", "0" * 32)):
            with self.subTest(field=field):
                sample = deepcopy(report)
                row = sample["session"]["rounds"][0]
                feedback = row["feedback"]
                feedback["value"][field] = value
                feedback["sha256"] = digest(feedback["value"])
                event(sample, "VERIFIED_FEEDBACK").update(feedback)
                self.assertEqual(summarize(sample["session"], sample["readings"])["domains"][0]["gaps"], [])

    def test_closed_wal_ledger_refuses_readonly_open_and_lookup_before_sqlite(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)
        target = owner / "ledger.sqlite"
        with wal_fixture(target):
            before = owner_file_facts(owner)
            self.assertFalse(any(path.exists() for path in wal_sidecars(target)))
            app = AgentProduct(owner)
            with patch.object(sqlite3, "connect", side_effect=AssertionError("WAL ledger connection")) as connect:
                with self.assertRaisesRegex(sqlite3.OperationalError, "^SQLITE_WAL_UNSUPPORTED$"):
                    with app.open(readonly=True):
                        self.fail("WAL ledger admitted")
                for field, value in (("id", ident), ("request", record["request_id"])):
                    with self.assertRaisesRegex(sqlite3.OperationalError, "^SQLITE_WAL_UNSUPPORTED$"):
                        app.lookup(field, value)
                connect.assert_not_called()
            self.assertEqual(verifier.verify(witness)["status"], "CONTENT_CHECKED_LOCAL")
            self.assertEqual(owner_file_facts(owner), before)

    def test_writer_rejects_wal_ledger_before_recovery(self):
        owner, ident, _ = interrupt("AGENT_REPLAN", "after")
        original = read_owner(owner, ident)
        self.assertEqual(original["report"]["session"]["status"], "RUNNING")
        self.assertEqual(len(original["sqlite"]["order"]["receipts"]), 1)
        self.assertIsNone(original["sqlite"]["ops"])
        self.assertIsNone(original["witness_sha256"])
        for keep_sidecars in (False, True):
            with self.subTest(keep_sidecars=keep_sidecars):
                copy = ROOT / "tests" / uuid4().hex / owner.name
                shutil.copytree(owner, copy)
                ledger = copy / "ledger.sqlite"
                with wal_fixture(ledger, keep_sidecars=keep_sidecars):
                    self.assertEqual([path.is_file() for path in wal_sidecars(ledger)], [keep_sidecars] * 2)
                    before = owner_file_facts(copy)
                    app = AgentProduct(copy)
                    with (patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect,
                          patch.object(AgentPolicy, "propose", side_effect=AssertionError("policy replay")) as propose):
                        with self.assertRaisesRegex(sqlite3.OperationalError, "^SQLITE_WAL_UNSUPPORTED$"):
                            with app.open():
                                self.fail("WAL ledger writer was yielded")
                        self.assertFalse(app.writable)
                        connect.assert_not_called()
                        propose.assert_not_called()
                    self.assertEqual(owner_file_facts(copy), before)

    def test_wal_target_keeps_investigation_unconfirmed_without_a_connection(self):
        owner, ident = session()
        original = read_owner(owner, ident)["report"]
        with AgentProduct(owner).open(readonly=True) as app:
            record, witness = app.lookup("id", ident)

        for index, domain, keep_sidecars in ((0, "order", False), (1, "ops", True)):
            with self.subTest(domain=domain):
                copy = ROOT / "tests" / uuid4().hex / owner.name
                shutil.copytree(owner, copy)
                target = copy / ident / f"{domain}.sqlite"
                # The writer is fixture setup only. For the second case it stays open so WAL/SHM remain present.
                with wal_fixture(target, keep_sidecars=keep_sidecars):
                    self.assertEqual([path.is_file() for path in wal_sidecars(target)], [keep_sidecars] * 2)
                    before = owner_file_facts(copy)
                    target_uri = target.as_uri() + "?mode=ro"
                    with (patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql,
                          patch.object(AgentPolicy, "propose", side_effect=AssertionError("strategy on read")) as policy,
                          patch.object(AgentProduct, "save", side_effect=AssertionError("write on read")) as save):
                        with AgentProduct(copy).open(readonly=True) as app:
                            saved, exported = app.lookup("id", ident)
                            report = app.investigate(saved)
                        summary = self.verify_report(report)["assessment"]
                        self.assertTrue(sql.call_args_list)
                        self.assertTrue(all(c.args[0] != target_uri and c.args[0].endswith("?mode=ro")
                                            and c.kwargs == {"uri": True} for c in sql.call_args_list))
                        policy.assert_not_called()
                        save.assert_not_called()
                    self.assertEqual(saved, record)
                    self.assertEqual(exported, witness)
                    self.assertEqual(verifier.verify(exported, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")
                    self.assertEqual(report["readings"][index]["error"], "SQLITE_WAL_UNSUPPORTED")
                    self.assertIsNone(report["readings"][index]["snapshot"])
                    gap = summary["domains"][index]
                    self.assertEqual((gap["effect"], gap["gaps"]), ("UNCONFIRMED", ["SQLITE_WAL_UNSUPPORTED"]))
                    self.assertEqual(summary["domains"][1 - index], original["summary"]["domains"][1 - index])
                    self.assertEqual((summary["recorded_status"], summary["task_completion"], summary["next"]),
                                     ("COMPLETED", "REQUIRES_SUCCESS_WITNESS", "VERIFY_ORIGINAL_WITNESS"))
                    self.assertEqual(owner_file_facts(copy), before)

    def test_malformed_sqlite_header_keeps_unreadable_behavior(self):
        owner, ident = session()
        path = owner / ident / "order.sqlite"
        prefix = path.read_bytes()[:100]
        for header in (b"invalid" + prefix[7:18] + b"\x02\x02" + prefix[20:],
                       prefix[:18] + b"\x02\x02",
                       prefix[:18] + b"\x01\x02" + prefix[20:]):
            with self.subTest(header=header[:20]):
                path.write_bytes(header)
                before = owner_file_facts(owner)
                with AgentProduct(owner).open(readonly=True) as app:
                    report = app.investigate(app.lookup("id", ident)[0])
                summary = self.verify_report(report)["assessment"]
                self.assertEqual(summary["domains"][0]["gaps"], ["TARGET_UNREADABLE"])
                self.assertEqual(owner_file_facts(owner), before)

    def test_confirmed_config_effect_without_intent_is_diagnosed_and_verified(self):
        owner, ident = session(policy=RaiseAtStep(2))
        initial = read_owner(owner, ident)["report"]
        initial_ops = self.verify_report(initial)["assessment"]["domains"][1]
        self.assertEqual(initial_ops["effect"], "UNCONFIRMED")
        self.assertEqual(initial_ops["gaps"], ["TARGET_ABSENT", "NO_PERSISTED_BEFORE"])
        record = initial["session"]
        self.assertEqual(record["status"], "STOPPED")

        # Commit once in the fixture, outside the original session and the read-only phases.
        port = OpsPort(owner / ident / "ops.sqlite", record["candidates"][1])
        unchanged = read_owner(owner, ident)["report"]
        empty_ops = self.verify_report(unchanged)["assessment"]["domains"][1]
        self.assertEqual(empty_ops["effect"], "NO_EFFECT_OBSERVED")
        self.assertEqual(empty_ops["gaps"], ["NO_PERSISTED_BEFORE"])
        port.write_once()

        timestamps = {path: (owner / path).stat().st_mtime_ns for path in owner_hashes(owner)}
        with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("read-only strategy")) as policy,
              patch.object(AgentProduct, "save", side_effect=AssertionError("read-only save")) as save,
              patch.object(OpsPort, "write_once", side_effect=AssertionError("read-only write")) as write,
              patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql):
            observed = read_owner(owner, ident)
            report = observed["report"]
            summary = self.verify_report(report)["assessment"]
            self.assertTrue(sql.call_args_list)
            self.assertTrue(all(call.args[0].endswith("?mode=ro") and call.kwargs == {"uri": True}
                                for call in sql.call_args_list))
            policy.assert_not_called()
            save.assert_not_called()
            write.assert_not_called()
        self.assertEqual(timestamps, {path: (owner / path).stat().st_mtime_ns for path in owner_hashes(owner)})
        self.assertEqual(report["session"], record)
        self.assertEqual(len(record["rounds"]), 1)
        self.assertEqual(report["readings"][0]["snapshot"], record["rounds"][0]["after"])
        self.assertIsNone(observed["witness_sha256"])
        order, ops = summary["domains"]
        self.assertEqual(order, initial["summary"]["domains"][0])
        self.assertNotIn(UNRECORDED_COMMIT, order["gaps"])
        self.assertEqual(ops["effect"], "COMMITTED")
        self.assertFalse(ops["write_intent"])
        self.assertEqual(ops["gaps"], ["NO_PERSISTED_BEFORE", UNRECORDED_COMMIT])
        self.assertEqual(summary["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertEqual(summary["task_completion"], "NOT_ESTABLISHED")

        artifact = owner.with_suffix(".investigation.json")
        artifact.write_bytes(canonical(report))
        for locale, expected in (
            ("zh-CN", ("原会话缺少对应的写入发起记录", "按操作编号对照收据和可信的执行记录", "查清前暂停再次写入",
                       "原会话事件 · Agent 提议 无对应记录 · Controller 判定 无对应记录 · 写入登记 无对应记录")),
            ("en-US", ("no matching record of starting the write", "Compare the receipt with trusted execution records",
                       "Pause further writes", "Original session events · Agent proposal No matching record · "
                       "Controller decision No matching record · Write intent No matching record")),
        ):
            text = self.file_summary(artifact, locale)
            for clue in (*expected, ops["operation"], UNRECORDED_COMMIT, "MANUAL_REVIEW_NO_REPLAY", "NOT_ESTABLISHED"):
                self.assertIn(clue, text)

        for original, should_report in ((report, True), (initial, False), (unchanged, False)):
            with self.subTest(effect=original["summary"]["domains"][1]["effect"]):
                tampered = deepcopy(original)
                gaps = tampered["summary"]["domains"][1]["gaps"]
                if should_report:
                    gaps.remove(UNRECORDED_COMMIT)
                else:
                    gaps.append(UNRECORDED_COMMIT)
                tampered.pop("content_sha256")
                tampered["content_sha256"] = digest(tampered)
                with self.assertRaisesRegex(ValueError, "^INVESTIGATION_SUMMARY$"):
                    verifier.verify(canonical(tampered))

    def test_unconfirmed_config_readback_does_not_report_unrecorded_commit(self):
        owner, ident = session(policy=RaiseAtStep(2))
        initial = read_owner(owner, ident)["report"]
        target = owner / ident / "ops.sqlite"
        port = OpsPort(target, initial["session"]["candidates"][1])
        with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("UPDATE state SET payload=? WHERE id=1", (canonical(port.updated()),))
        mismatched = read_owner(owner, ident)["report"]
        ops = self.verify_report(mismatched)["assessment"]["domains"][1]
        self.assertEqual(ops["effect"], "STATE_RECEIPT_MISMATCH")
        self.assertEqual(ops["gaps"], ["EFFECT_EVIDENCE_INCOMPLETE", "NO_PERSISTED_BEFORE"])

        target.write_bytes(b"synthetic unreadable configuration database")
        with AgentProduct(owner).open(readonly=True) as app:
            unreadable = app.investigate(app.lookup("id", ident)[0])
        ops = self.verify_report(unreadable)["assessment"]["domains"][1]
        self.assertEqual(ops["effect"], "UNCONFIRMED")
        self.assertEqual(ops["gaps"], ["TARGET_UNREADABLE", "NO_PERSISTED_BEFORE"])

    def test_execution_stops_when_its_receipt_is_unconfirmed(self):
        read = OrderPort.read

        def without_receipt(port):
            return read(port) | {"receipts": []}

        with patch.object(OrderPort, "read", without_receipt):
            owner, ident = session()
        report = read_owner(owner, ident)["report"]
        self.assertEqual(report["session"]["status"], "RECONCILE_REQUIRED")
        self.assertEqual(event(report, "EXECUTION_STOPPED")["reason"], "EFFECT_UNCONFIRMED")
        self.assertEqual(report["session"]["rounds"][0]["after"]["receipts"], [])
        order = self.verify_report(report)["assessment"]["domains"][0]
        self.assertEqual(order["effect"], "COMMITTED")
        self.assertNotIn(READBACK_DIFFERS, order["gaps"])
        self.assertEqual(report["summary"]["task_completion"], "NOT_ESTABLISHED")
        self.assertEqual(report["readings"][1]["error"], "TARGET_ABSENT")
        artifact = owner.with_suffix(".investigation.json")
        artifact.write_bytes(canonical(report))
        lines = self.file_summary(artifact, "en-US").splitlines()
        start = next(i for i, line in enumerate(lines) if line.endswith(order["operation"]))
        self.assertEqual(lines[start + 2], "  Execution readback · No verified readback recorded")
        self.assertEqual(lines[start + 3], '  Saved investigation readback · Status "REFUNDED" · Revision 1 · Receipts 1')

    def test_http_investigation_rejects_unverified_session_before_business_reads(self):
        owner, ident, _ = interrupt("VERIFIED_FEEDBACK", "after")
        record = corrupt_recovery_prefix(owner, ident)
        before = owner_file_facts(owner)
        with (AgentProduct(owner).open(readonly=True) as app, gateway_get(app) as get,
              patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect,
              patch.object(app, "investigate", wraps=app.investigate) as generate):
            self.assertEqual(get("/investigation/" + ident),
                             (409, b'{"error":"SESSION_READBACK_UNCONFIRMED"}', None))
            connect.assert_called_once_with((owner / "ledger.sqlite").as_uri() + "?mode=ro", uri=True)
            generate.assert_not_called()
            self.assertEqual(get("/session/" + ident), (200, canonical(record), None))
            self.assertEqual(get("/request/" + record["request_id"]), (200, canonical(record), None))
        self.assertEqual(owner_file_facts(owner), before)

    def test_http_investigation_matches_cli_even_when_current_target_is_unreadable(self):
        owner, ident = session()
        with AgentProduct(owner).open(readonly=True) as app, gateway_get(app) as get:
            _, witness = app.lookup("id", ident)
            witness_sha256 = sha256(witness).hexdigest()
            route = "/investigation/" + ident
            databases = ["ledger.sqlite", f"{ident}/ops.sqlite"]
            for degraded in (False, True):
                with self.subTest(degraded=degraded):
                    if degraded:
                        (owner / ident / "order.sqlite").write_bytes(b"synthetic unreadable business target")
                    before = owner_file_facts(owner)
                    expected = self.assert_investigation(
                        owner, "--session", ident,
                        databases=databases if degraded else [*databases, f"{ident}/order.sqlite"],
                    )
                    anchor = sha256(expected).hexdigest()
                    self.assertEqual(get(route), (200, expected, anchor))
                    order = verifier.verify(expected, anchor)["assessment"]["domains"][0]
                    self.assertEqual(order["effect"], "UNCONFIRMED" if degraded else "COMMITTED")
                    if degraded:
                        self.assertIn("TARGET_UNREADABLE", order["gaps"])
                    self.assertEqual(get("/witness/" + ident), (200, witness, witness_sha256))
                    self.assertEqual(owner_file_facts(owner), before)
            with patch.object(app, "investigate", side_effect=ValueError("synthetic report failure")):
                self.assertEqual(get(route), (503, b'{"error":"READBACK_UNAVAILABLE"}', None))

    def test_historical_investigation_conflict_preserves_session_and_witness_reads(self):
        older_source = sources() | {"competition_agent_investigation.py": "0" * 64}
        with patch.object(competition_agent_session, "sources", return_value=older_source):
            owner, ident = session()
        before = owner_hashes(owner)
        route = "/investigation/" + ident
        with (AgentProduct(owner).open(readonly=True) as app,
              patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql,
              patch.object(AgentPolicy, "propose", side_effect=AssertionError("strategy on read")) as propose,
              patch.object(AgentProduct, "save", side_effect=AssertionError("write on read")) as save,
              gateway_get(app) as get):
            old, witness = app.lookup("id", ident)
            self.assertEqual(old["source"], older_source)
            self.assertIsNotNone(witness)
            sql.reset_mock()
            with self.assertRaisesRegex(ValueError, "^INVESTIGATION_SOURCE_MISMATCH$"):
                app.investigate(old)
            sql.assert_not_called()

            self.assertEqual(get(route), (409, b'{"error":"INVESTIGATION_SOURCE_MISMATCH"}', None))
            self.assertEqual(get(route, authenticated=False)[0], 403)
            self.assertEqual(get("/investigation/" + "0" * 32)[0], 404)
            self.assertEqual(get("/session/" + ident), (200, canonical(old), None))
            self.assertEqual(get("/request/" + old["request_id"]), (200, canonical(old), None))
            self.assertEqual(get("/witness/" + ident), (200, witness, sha256(witness).hexdigest()))
            self.assertTrue(sql.call_args_list)
            self.assertTrue(all(c.args[0].endswith("/ledger.sqlite?mode=ro") and c.kwargs == {"uri": True}
                                for c in sql.call_args_list))
            propose.assert_not_called()
            save.assert_not_called()
        self.assertEqual(owner_hashes(owner), before)

    def test_old_schema_and_different_source_are_explicitly_rejected(self):
        owner, ident = session(feedback_view=lambda _: None)
        report = read_owner(owner, ident)["report"]
        self.verify_report(report)
        self.reject(report, "INVESTIGATION_LEGACY_SCHEMA",
                    lambda x: x.update(schema="runproof-agent-investigation/v1"))
        self.reject(report, "INVESTIGATION_SOURCE_MISMATCH",
                    lambda x: x["session"]["source"].update({"competition_agent_verify.py": "0" * 64}))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--child":
        checkpoint_child(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
    elif len(sys.argv) == 4 and sys.argv[1] == "--read":
        print(canonical(read_owner(Path(sys.argv[2]), sys.argv[3])).decode("ascii"))
    elif len(sys.argv) == 3 and sys.argv[1] == "--capture":
        capture(Path(sys.argv[2]).resolve())
    else:
        unittest.main()
