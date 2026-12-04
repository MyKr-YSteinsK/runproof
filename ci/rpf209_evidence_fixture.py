"""Generate two same-session reports in one disposable, offline reference owner."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch


def file_facts(directory):
    return {
        path.relative_to(directory): (sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        for path in directory.rglob("*") if path.is_file()
    }


def generate(workspace, scratch):
    assert scratch.parent == (workspace / ".local/rpf-209").resolve(strict=True)
    assert scratch.name.startswith("handoff-")
    sys.path.insert(0, str(workspace))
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
    print(json.dumps(capability))


if __name__ == "__main__":
    generate(Path.cwd().resolve(strict=True), Path(sys.argv[1]).resolve(strict=True))
