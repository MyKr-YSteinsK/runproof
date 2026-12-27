"""Use copies of the synthetic case/session that the existing fixtures have already sealed."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ci import test_timeout_experiment as sessions
from community.openjiuwen import evidence
from demo import refund_relay as cli
from integrations.openjiuwen.inquiry.sources import strict


def bind(test, original, scope):
    root = Path(test.enterContext(TemporaryDirectory(prefix="relay "))).resolve()
    local = root / ".local"
    path = copytree(original, local / scope / "received")
    test.enterContext(patch.object(cli.storage, "ROOT", root))
    test.enterContext(patch.object(sessions.product_local_session, "ROOT", local / "agent"))
    return local, path


def call(code, *args):
    captured = StringIO()
    with redirect_stdout(captured):
        status = cli.main([*map(str, args), "--json"])
    result = strict(captured.getvalue().encode())
    if (status != code or result["writes_authorized"] is not False or result["provider_requests"] != 0
            or result["refund_attempts"] != 0):
        raise AssertionError((code, status, result))
    return result


def prior(result):
    return ["--prior", result["folder"], result["relay_sha256"]]


def supplied(folder, request, path):
    raw = evidence.manifest(request["reference"], [1])
    folder.mkdir()
    (folder / "reply.json").write_bytes(raw)
    (folder / "original-01.bin").write_bytes(path.read_bytes())
    return ["--parcel", folder, evidence.digest(raw)]
