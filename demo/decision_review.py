"""Produce an inspectable HTML copy and recheck it as bytes, without executing its content."""

from base64 import b64decode, b64encode
from binascii import Error as InvalidBase64
from hashlib import sha256
from pathlib import Path

from demo import decision_questions as packets, decision_versions
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


LIMIT = 256 * 1024
ATTACHMENTS = b"<!--runproof-advice-v1:"
VERSION_LIMIT = 320 * 1024  # Three 64 KiB originals after base64, plus the report.
VERSIONS = b"<!--runproof-version-advice-v1:"


def originals(page):
    # Decode only the bounded answer files. Discard all claims in the received page.
    if page.count(ATTACHMENTS) + page.count(VERSIONS) != 1:
        raise ValueError("REVIEW_ATTACHMENTS")
    marker = VERSIONS if VERSIONS in page else ATTACHMENTS
    encoded, end, _ = page.split(marker, 1)[1].partition(b"-->")
    files = encoded.split(b",")
    counts = (2, 3) if marker == VERSIONS else (1, 2)
    if not end or len(files) not in counts:
        raise ValueError("REVIEW_ATTACHMENTS")
    try:
        replies = [b64decode(value, validate=True) for value in files]
    except InvalidBase64:
        raise ValueError("REVIEW_ATTACHMENTS") from None
    if any(not raw or len(raw) > packets.LIMIT for raw in replies):
        raise ValueError("REVIEW_ATTACHMENTS")
    return replies


def render(checked, assessment, replies):
    facts = {"report": assessment, "refund": checked["openjiuwen"]["report_sha256"],
             "config": checked["configcenter"]["comparison_sha256"]}
    source = canonical(facts).decode("ascii").replace("<", "\\u003c")
    versioned = assessment["status"] == decision_versions.STATUS
    tag = VERSIONS if versioned else ATTACHMENTS
    attachments = tag + b",".join(b64encode(raw) for raw in replies) + b"-->"
    filename = "decision_versions.html" if versioned else "decision_review.html"
    template = Path(__file__).with_name(filename).read_text(encoding="utf-8")
    return (template.replace("<!--assessment-->", source)
            .replace("/* wording */", packets.wording())
            .replace("<!--attachments-->", attachments.decode("ascii")).encode("utf-8"))


def handle(checked, args, replies=None, *, versioned=False):
    roots = [args.folder, args.config]
    if args.verify_review:
        received = packets.read_pinned(*args.verify_review, suffix=".html", limit=VERSION_LIMIT)
        versioned = VERSIONS in received
        if not versioned and len(received) > LIMIT:
            raise ValueError("PACKET_TOO_LARGE")
        replies = originals(received)
    result = decision_versions.compare(checked, replies) if versioned else packets.assess(checked, replies)
    page = render(checked, result, replies)
    if args.verify_review:
        if page != received:
            raise ValueError("REVIEW_CONTENT_MISMATCH")
        receipt = {"status": "VERIFIED_BY_RECOMPUTATION", "bytes": len(page), "sha256": sha256(page).hexdigest()}
    else:
        receipt = packets.deliver(page, roots, save=args.save_review, suffix=".html",
                                  limit=VERSION_LIMIT if versioned else LIMIT)
    if args.recover_advice:
        number, target = args.recover_advice
        if number not in ("1", "2", "3") or int(number) > len(replies):
            raise ValueError("ADVICE_NUMBER_UNAVAILABLE")
        reply = replies[int(number) - 1]
        result["recovered"] = packets.deliver(reply, roots, save=target) | {"number": int(number)}
    return result | {"review": receipt}
