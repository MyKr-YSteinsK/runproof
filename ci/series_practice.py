"""Build the public three-handoff exercise using the regular offline verifiers."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ci.test_config_center_save_evidence import observations
from integrations.config_center.save_evidence import ROLLBACK_KIND, inspect_save
from integrations.config_center.save_handoff import handoff_text, verified_handoff
from integrations.openjiuwen import batch_handoff, batch_report, investigate_series, review_batch, series_kit
from integrations.openjiuwen.manual_receipt import receipt_bytes
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


EXERCISE = Path(__file__).resolve().parents[1] / "web/src/features/effectwitness/seriesPractice.json"
TOOL = "inspect_config_save"
ROUNDS = (
    (("CHECKOUT-71", "saved"), ("BANNER-72", "missing"), ("INVOICE-73", "saved"),
     ("ALERTS-74", "missing"), ("CATALOG-75", "saved")),
    (("INVOICE-73", "missing"), ("BANNER-72", "supplement"), ("CHECKOUT-71", "missing"),
     ("ALERTS-74", "missing"), ("CATALOG-75", "saved")),
    (("CATALOG-75", "missing"), ("CHECKOUT-71", "rolled"), ("BANNER-72", "saved"), ("INVOICE-73", "saved")),
)
RECEIPTS = ((0, ("BANNER-72",)), (0, ("BANNER-72", "ALERTS-74")), (1, ("ALERTS-74",)))


def _write(path, raw):
    with path.open("xb") as output:
        output.write(raw)
    return sha256(raw).hexdigest()


def _registration(directory, request, outcome):
    directory.mkdir()
    intent, saved = observations()
    for document in (intent, saved):
        document["operation"].update(number=request, key=request.partition("-")[0].lower(),
                                     intentSha256=sha256(request.encode()).hexdigest())
    rolled = saved | dict(receipt=None, originalHistory=None, current=intent["before"], historyCount=0,
                          namespaceRevision=0, rollback=dict(kind=ROLLBACK_KIND, httpStatus=500, serverLogSha256="d" * 64))
    snapshot = {"saved": saved, "rolled": rolled, "missing": None, "supplement": None}[outcome]
    pins = {"intent.json": _write(directory / "intent.json", canonical(intent))}
    if snapshot:
        pins["snapshot.json"] = _write(directory / "snapshot.json", canonical(snapshot))
    note = verified_handoff(inspect_save(intent, snapshot), 1, pins["intent.json"], pins.get("snapshot.json"))
    pins["handoff.txt"] = _write(directory / "handoff.txt", handoff_text(note).encode("ascii"))
    args = ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--request-id=" + request,
            "--config-handoff-sha256", pins["handoff.txt"]]
    if outcome == "supplement":
        name = "additional-snapshot.json"
        pins[name] = _write(directory / name, canonical(saved))
        args.extend(["--config-additional-snapshot-sha256", pins[name]])
    # A received registration is only input data. It has no command, environment or local path.
    entry = dict(enabled=True, transport="stdio", name="runproof-config-save", cwd="synthetic", args=args)
    pins["entry.json"] = _write(directory / "entry.json", canonical(entry))
    return pins


def _batch(directory, rows):
    directory.mkdir()
    owners = [directory / f"case-{n:02d}" for n in range(1, len(rows) + 1)]
    cases = [_registration(owner, *row) for owner, row in zip(owners, rows, strict=True)]
    entries = [(owner / "entry.json", pins["entry.json"]) for owner, pins in zip(owners, cases, strict=True)]
    selected = review_batch.read_selections(entries, owners)
    report = batch_report.report_bytes(entries, review_batch.summarize(review_batch.inspect_selections(selected)))
    index = {"schema": batch_handoff.SCHEMA, "cases": cases, "report_sha256": _write(directory / "review.json", report)}
    return directory, _write(directory / "index.json", canonical(index) + b"\n")


def generate(scratch):
    handoffs = [_batch(scratch / f"batch-{i}", rows) for i, rows in enumerate(ROUNDS)]
    verified = investigate_series.read_series(handoffs)
    receipts = []
    for i, (batch, names) in enumerate(RECEIPTS):
        receipt = scratch / f"receipt-{i}.json"
        raw = receipt_bytes(verified[batch][0], [(TOOL, request) for request in names])
        receipts.append((receipt, _write(receipt, raw)))
    findings = investigate_series.investigate(verified, receipts)
    dossier = investigate_series.dossier_bytes(investigate_series.select_case(findings, None))
    return series_kit.bundle(investigate_series.ROOT, handoffs, receipts, dossier)


def reproduce(local):
    with TemporaryDirectory(dir=local) as scratch:
        return generate(Path(scratch))
