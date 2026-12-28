"""Give the published reader one anonymous queue. Keep all business evidence in the host."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from community.openjiuwen import review_refunds as io
from community.openjiuwen.examples import review_positions as reader
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files, refund_versions as versions
from integrations.openjiuwen.inquiry.sources import canonical, need, strict


def prepare(via):
    """Check the tools before a new synthetic run. Never run a program named by a receipt."""
    script = Path(reader.__file__)
    archive = script.parents[1] / "packages" / reader.ARCHIVE
    need(archive.is_file(), "QUERY_PACKAGE_MISSING")
    package = reader.file_bytes(archive, reader.PACKAGE, 2 << 20)
    sdk = None
    if via != "offline":
        sdk = setup.layout(setup.ROOT)["python"]
        refund_case.source.check_sdk(sdk)
    return sdk, {script.name: script.read_bytes(), reader.ARCHIVE: package}


def ask(queue, data, tools, via):
    """Run a clean Python process with the same seven public inputs as the separate workflow."""
    sdk, inputs = tools
    target = queue["positions_sha256"]
    request = {"input/" + name: data[queue["folder"] + "/" + name] for name in (reader.INDEX, *reader.NAMES)}
    need(queue["calls"] <= 160, "QUERY_LIMIT")
    expected = "mcp-stdio" if via == "mcp" else via
    command = [sdk or sys.executable, "-I", "-B", "-X", "utf8"]
    if not sdk:
        command.append("-S")
    command.extend(["review_positions.py", "input", target, reader.ARCHIVE, "--out", "result.json"])
    if sdk:
        command.append("--" + via)
    with TemporaryDirectory(dir=refund_case.source.six.REHEARSAL_ROOT, prefix="refund-query-") as tmp:
        room = Path(tmp)
        (room / "input").mkdir()
        for name, raw in {**inputs, **request}.items():
            io.write_new(room / name, raw)
        versions.verify_tree(room, {**inputs, **request})
        env = {**setup.child_env(), "TEMP": tmp, "TMP": tmp, "TMPDIR": tmp}
        try:
            child = subprocess.run(command, cwd=room, env=env, timeout=180, capture_output=True,
                                   stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("QUERY_TIMEOUT") from exc
        need(child.returncode == (2 if queue["items"] else 0), "QUERY_FAILED")
        receipt = files.read(room / "result.json", reader.LIMIT)
        need(receipt == reader.encode(reader.result(target, queue, expected)), "QUERY_MISMATCH")
        expected_status = {"status": "POSITIONS_SAVED", "receipt_sha256": reader.pin(receipt),
                           "positions_sha256": target, "transport": expected, "differences": len(queue["items"]),
                           "writes_authorized": False}
        need(canonical(strict(child.stdout)) == canonical(expected_status), "QUERY_MISMATCH")
        versions.verify_tree(room, {**inputs, **request, "result.json": receipt})
        return receipt
