"""Generate disposable offline evidence for the browser handoff checks."""

from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from unittest.mock import patch


def file_facts(directory, *, locked=None):
    return {
        path.relative_to(directory): (None if path == locked else sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        for path in directory.rglob("*") if path.is_file()
    }


def save_configuration_variants(scratch, current):
    from runtime.runproof_runtime.effectwitness.competition_agent_investigation import summarize
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest

    for name, count, is_receipt in (
        ("state-count", 2, False), ("receipt-count", 2, True),
        ("missing-count", None, False), ("zero-count", 0, False),
    ):
        report = deepcopy(current)
        snapshot = report["readings"][1]["snapshot"]
        row = snapshot["receipts"][0] if is_receipt else snapshot["config"]
        assert row["effect_count"] == 1
        if count is None:
            del row["effect_count"]
        else:
            row["effect_count"] = count
        report["summary"] = summarize(report["session"], report["readings"])
        del report["content_sha256"]
        report["content_sha256"] = digest(report)
        with (scratch / f"{name}.json").open("xb") as saved:
            saved.write(canonical(report))


def generate(scratch, counts=False):
    from runtime.runproof_runtime.effectwitness import product_local_session
    from runtime.runproof_runtime.effectwitness.competition_agent import MODE
    from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical
    from runtime.runproof_runtime.effectwitness.product_local_ports import OpsPort

    owner = scratch / "owner"
    ops_write = OpsPort.write_once

    def lose_reply(port):
        ops_write(port)
        raise OSError("synthetic reply loss after configuration commit")

    with (patch.object(product_local_session, "ROOT", scratch),
          patch("socket.socket", side_effect=AssertionError("the fixture runs offline"))):
        AgentProduct.initialize(owner)
        with AgentProduct(owner).open() as writer, patch.object(OpsPort, "write_once", lose_reply):
            session = writer.create({"mode": MODE, "request_id": "rpf209-offline-handoff"})
        assert (session["status"], session["provider_reservations"]) == ("RECONCILE_REQUIRED", 0)
        before = file_facts(owner)
        database = owner / session["session_id"] / "ops.sqlite"
        retained = scratch / "retained fixture database.sqlite"
        with AgentProduct(owner).open(readonly=True) as reader:
            capability = reader.capability()
            database.rename(retained)
            try:
                database.write_bytes(b"synthetic configuration database is temporarily unreadable")
                original = reader.investigate(session)
            finally:
                retained.replace(database)
            current = reader.investigate(session)
        assert file_facts(owner) == before
    assert original["session"] == current["session"] == session
    assert [d["effect"] for d in original["summary"]["domains"]] == ["COMMITTED", "UNCONFIRMED"]
    assert original["summary"]["domains"][1]["gaps"] == ["TARGET_UNREADABLE"]
    assert [d["effect"] for d in current["summary"]["domains"]] == ["COMMITTED", "COMMITTED"]
    assert original["summary"]["next"] == current["summary"]["next"] == "MANUAL_REVIEW_NO_REPLAY"
    for name, report in (("original", original), ("current", current)):
        with (scratch / f"{name}.json").open("xb") as saved:
            saved.write(canonical(report))
    if counts:
        save_configuration_variants(scratch, current)
    print(json.dumps(capability))


def save_receipt_variants(scratch, report):
    from runtime.runproof_runtime.effectwitness.competition_agent_investigation import summarize
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest

    def save(name, variant):
        variant["summary"] = summarize(variant["session"], variant["readings"])
        del variant["content_sha256"]
        variant["content_sha256"] = digest(variant)
        with (scratch / f"{name}.json").open("xb") as saved:
            saved.write(canonical(variant))

    original = report["readings"][0]["snapshot"]["receipts"][0]["receipt_id"]
    for name, receipt_id in (("shared-receipt", original), ("multiline-receipt", "--reviewer’s 'receipt'\n follow-up")):
        variant = deepcopy(report)
        variant["readings"][1]["snapshot"]["receipts"][0]["receipt_id"] = receipt_id
        save(name, variant)

    changed = deepcopy(report)
    changed["readings"][1]["snapshot"]["config"].update(release="release-v3", revision=2)
    save("changed-version", changed)

    refund = deepcopy(report)
    snapshot = refund["readings"][0]["snapshot"]
    snapshot["order"]["refunded_minor"] = 2498
    snapshot["receipts"][0].update(amount_minor=2499, order_id="PRIVATE-other", status="OTHER", committed_revision=7)
    save("changed-refund", refund)

    conflict = deepcopy(report)
    receipts = conflict["readings"][0]["snapshot"]["receipts"]
    receipts.extend([dict(receipts[0]), receipts[0] | {"receipt_id": "extra"},
                     receipts[0] | {"order_id": "PRIVATE-other"}, receipts[0] | {"receipt_id": ""}])
    save("receipt-conflict", conflict)


def generate_completed(scratch, *, review=False, focus=False, scope=False):
    from runtime.runproof_runtime.effectwitness import product_local_session
    from runtime.runproof_runtime.effectwitness.competition_agent import MODE
    from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

    capabilities = {}
    with (patch.object(product_local_session, "ROOT", scratch),
          patch("socket.socket", side_effect=AssertionError("the fixture runs offline"))):
        for name in (("sender", "other", "absent") if scope else ("sender", "other")):
            owner = scratch / name
            AgentProduct.initialize(owner)
            with AgentProduct(owner).open() as writer:
                session = writer.create({"mode": MODE, "request_id": f"rpf212-{name}"})
                witness = writer.lookup("id", session["session_id"])[1]
            assert (session["status"], session["provider_reservations"]) == ("COMPLETED", 0)
            before = file_facts(owner)
            with AgentProduct(owner).open(readonly=True) as reader:
                capabilities[name] = reader.capability()
                report = reader.investigate(session)
                assert [item["effect"] for item in report["summary"]["domains"]] == ["COMMITTED", "COMMITTED"]
                if name == "sender":
                    database = owner / session["session_id"] / "ops.sqlite"
                    retained = scratch / "retained completed fixture.sqlite"
                    database.rename(retained)
                    try:
                        database.write_bytes(b"synthetic unreadable database during the next readback")
                        refreshed = reader.investigate(session)
                    finally:
                        retained.replace(database)
                    assert refreshed["session"] == report["session"] == session
                    assert [item["effect"] for item in refreshed["summary"]["domains"]] == ["COMMITTED", "UNCONFIRMED"]
                    with (scratch / "refreshed-report.json").open("xb") as saved:
                        saved.write(canonical(refreshed))
                    if focus:
                        save_receipt_variants(scratch, report)
            if name == "sender" and review:
                with AgentProduct(owner).open(readonly=True) as restored:
                    assert restored.investigate(session) == report
                copy = scratch / "receipt conflict owner" / owner.name
                shutil.copytree(owner, copy)
                database = copy / session["session_id"] / "ops.sqlite"
                operation = report["summary"]["domains"][1]["operation"]
                with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as db, db:
                    assert db.execute("DELETE FROM receipts WHERE operation=?", (operation,)).rowcount == 1
                saved_facts = file_facts(copy)
                with AgentProduct(copy).open(readonly=True) as reader:
                    conflicted = reader.investigate(reader.lookup("id", session["session_id"])[0])
                assert conflicted["summary"]["domains"][1]["effect"] == "STATE_RECEIPT_MISMATCH"
                assert conflicted["readings"][1]["snapshot"]["receipts"] == []
                assert file_facts(copy) == saved_facts
                with (scratch / "conflict-report.json").open("xb") as saved:
                    saved.write(canonical(conflicted))
            assert file_facts(owner) == before
            for filename, payload in ((f"{name}-report.json", canonical(report)), (f"{name}-witness.json", witness)):
                with (scratch / filename).open("xb") as saved:
                    saved.write(payload)
        if scope:
            from integrations.openjiuwen.session_scope import from_ledgers
            facts = file_facts(scratch)
            rows = from_ledgers([(scratch / name, info["instance"]) for name, info in capabilities.items()])
            assert file_facts(scratch) == facts
            with (scratch / "scope.json").open("xb") as saved:
                saved.write(canonical(rows) + b"\n")
    print(json.dumps(capabilities))


def serve_admission_race(scratch):
    from threading import Thread
    from runtime.runproof_runtime.effectwitness import product_local_session
    from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical
    from runtime.runproof_runtime.effectwitness.product_local_gateway import server_for

    owner = scratch / "race-owner"
    lock = owner / "writer.lock"
    with patch.object(product_local_session, "ROOT", scratch):
        AgentProduct.initialize(owner)
        with AgentProduct(owner).open() as product, server_for(product, "a" * 64, port=0) as gateway:
            worker = Thread(target=gateway.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
            worker.start()
            before = None
            try:
                idle = product.capability()
                assert (idle["remaining"], idle["latest"], idle["provider_reservations"]) == (1, None, 0)
                print(json.dumps({"port": gateway.server_port, "owner": idle["instance"]}), flush=True)
                for line in sys.stdin:
                    assert line.strip() == "snapshot" and before is None
                    before = file_facts(owner, locked=lock)
                    current = product.capability()
                    latest = current["latest"]
                    assert latest and (current["remaining"], current["provider_reservations"]) == (0, 0)
                    session, witness = product.lookup("id", latest)
                    assert session["owner_id"] == idle["instance"] and session["status"] == "COMPLETED" and witness
                    report = product.investigate(session)
                    assert [item["effect"] for item in report["summary"]["domains"]] == ["COMMITTED", "COMMITTED"]
                    receipts = [reading["snapshot"]["receipts"] for reading in report["readings"]]
                    assert [len(items) for items in receipts] == [1, 1]
                    assert [items[0]["operation_id"] for items in receipts] == [latest + "-order", latest + "-ops"]
                    for name, content in (("race-report", canonical(report)), ("race-witness", witness)):
                        with (scratch / f"{name}.json").open("xb") as saved:
                            saved.write(content)
                    print(json.dumps({"session": latest, "request": session["request_id"], "owner": session["owner_id"],
                                      "receipts": [len(items) for items in receipts],
                                      "provider": session["provider_reservations"]}), flush=True)
            finally:
                gateway.shutdown()
                worker.join(timeout=5)
                assert not worker.is_alive()
            if before is not None:
                assert file_facts(owner, locked=lock) == before
                print(json.dumps({"unchanged": True}), flush=True)


if __name__ == "__main__":
    workspace = Path.cwd().resolve(strict=True)
    scratch = Path(sys.argv[1]).resolve(strict=True)
    assert scratch.parent.parent == (workspace / ".local").resolve(strict=True)
    assert scratch.parent.name in ("rpf-209", "rpf-212", "rpf-226", "rpf-259", "rpf-260", "rpf-261", "rpf-265",
                                   "rpf-328", "rpf-346", "rpf-351", "rpf-361", "rpf-372", "rpf-389", "rpf-405", "rpf-429",
                                   "rpf-431", "rpf-433", "rpf-554", "rpf-576", "rpf-578", "rpf-579", "rpf-580",
                                   "rpf-581", "rpf-582", "rpf-583", "rpf-584", "rpf-585", "rpf-586", "rpf-587",
                                   "rpf-588", "rpf-590", "rpf-591", "rpf-592", "rpf-593", "rpf-594", "rpf-595", "rpf-596", "rpf-597", "rpf-598", "rpf-599", "rpf-600", "rpf-601", "rpf-602",
                                   "rpf-604", "rpf-625", "rpf-637", "rpf-664", "rpf-666") and scratch.name.startswith("handoff-")
    sys.path.insert(0, str(workspace))
    if sys.argv[2:] in (["completed"], ["completed-review"], ["completed-focus"], ["completed-scope"]):
        generate_completed(scratch, review=sys.argv[2] == "completed-review",
                           focus=sys.argv[2] in ("completed-focus", "completed-scope"), scope=sys.argv[2] == "completed-scope")
    elif sys.argv[2:] == ["race"]:
        serve_admission_race(scratch)
    else:
        assert sys.argv[2:] in ([], ["counts"])
        generate(scratch, counts=sys.argv[2:] == ["counts"])
