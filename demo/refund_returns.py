"""Check anonymous position receipts against the two complete, independently replayed submissions."""
from pathlib import Path
from types import SimpleNamespace

from community.openjiuwen import refund_positions as positions, review_refunds as io
from community.openjiuwen.examples import review_positions as reader
from demo import refund_case, refund_relay_files as files, refund_versions as versions, refund_versions_view as view
from demo.refund_consult import BOUNDARY
from integrations.openjiuwen.inquiry.refund_versions import SIDES
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need


def commands(modes):
    p = modes.add_parser("review-positions", allow_abbrev=False,
                         help="return checked risk positions to the original routes and locate unlisted review work")
    refund_case.display_options(p)
    p.add_argument("--case", action="append", required=True, nargs=2, metavar=("CASE", "SHA256"))
    p.add_argument("--versions", action=io.Once, required=True, nargs=2, metavar=("COMPARISON", "SHA256"))
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--receipt", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="one returned file per available source, in any order")
    source.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="verify a saved review against the originals")
    p.add_argument("--out", action=io.Once, type=Path, help="new folder under .local")


def _inputs(args, dest):
    if args.check:
        # No filename or direction comes from the supplied summary.
        raw = files.read(dest / "review.json", versions.LIMIT)
        need(reader.pin(raw) == args.check[1], "WRONG_REVIEW")
        names = {p.name for p in dest.iterdir()}
        return [files.read(dest / f"receipt-{i}.json", reader.LIMIT) for i in (1, 2)
                if f"receipt-{i}.json" in names]
    saved = []
    for path, checksum in args.receipt:
        raw = files.read(path, reader.LIMIT)
        need(reader.pin(raw) == checksum, "WRONG_RECEIPT")
        saved.append(raw)
    return saved


def pages(comparison, data, sides, received):
    """Build the identical review for a separate recipient or the local one-command flow."""
    review, output = positions.receive(comparison, received)
    output["index.html"] = view.render(comparison, sides, review)
    need(len(output["index.html"]) <= 2 * versions.LIMIT, "REVIEW_LIMIT")
    for slot in SIDES:
        name = slot + "/index.html"
        output[name] = data[name]
    return review, output


def execute(args):
    need(not (args.check and args.out), "NO_OUTPUT_ON_CHECK")
    need(1 <= len(args.case) <= 2 and len(args.receipt or []) <= 2, "SOURCE_COUNT")
    for pair in [*args.case, args.versions, args.check, *(args.receipt or [])]:
        need(not pair or PIN.fullmatch(pair[1]), "CHECK_DIGEST")
    sources = [path for path, _ in [*args.case, args.versions]]
    dest = files.directory(args.check[0]) if args.check else files.destination(args.out, sources)
    received = _inputs(args, dest)
    verify = SimpleNamespace(case=args.case, check=args.versions, out=None, left=None, right=None,
                             full=False, practice=False, every_step=False, json=args.json, en=args.en,
                             fresh_tools=args.fresh_tools)
    _, comparison, data, sides, tools, unchanged = versions.reconstruct(
        verify, precheck=lambda report: positions.match(report, received))
    review, output = pages(comparison, data, sides, received)
    receipt = canonical(review)

    def recheck():
        unchanged()
        need(_inputs(args, dest) == received, "RECEIPT_CHANGED")

    if args.check:
        need(reader.pin(receipt) == args.check[1], "REVIEW_MISMATCH")
    else:
        recheck()
        dest.mkdir()
        for name, raw in output.items():
            (dest / name).parent.mkdir(exist_ok=True)
            io.write_new(dest / name, raw)
        versions.verify_tree(dest, output)
        recheck()
        io.write_new(dest / "review.json", receipt)
    versions.verify_tree(dest, {**output, "review.json": receipt})
    recheck()
    return {**BOUNDARY, "status": "REVIEW_VERIFIED" if args.check else "REVIEW_SAVED",
            "folder": str(dest), "html": str(dest / "index.html"), "review_sha256": digest(review),
            "review": True, "transport_verified": False, "recomputed": bool(args.check), "tools": tools,
            **{k: review[k] for k in ("versions_sha256", "groups", "summary", "state", "follow_up")}}


def show(result, say):
    if result["status"] == "RELAY_STOPPED":
        print(result["status"], result["reason"])
        say("请核对原案、两版对照和每个来源单独交回的文件与指纹。不要重发退款。",
            "Check both versions, the cases and the separate receipt and digest per source. Do not retry.")
        return
    print(result["status"])
    s = result["summary"]
    for group in result["groups"]:
        name = group["source"]
        if group["received"]:
            n = group["differences"]
            say(f"{name} 已核对，{n} 组建议与对照不同。", f"{name} checked. Advice differs on {n} routes.")
        else:
            say(f"{name} 未交回，请单独索取该来源的查询结果。", f"{name} missing. Request that source's receipt.")
    say(f'已收部分有 {s["retry_proposals"]} 条重发建议，涉及 {s["retry_routes"]} 组。实际重发 0 次。',
        f'{s["retry_proposals"]} retry proposals across {s["retry_routes"]} returned routes. No refund repeated.')
    say(f'原案共 {s["needs_review"]} 组需人工复核。已收清单内 {s["flagged_review"]} 组，清单外 {s["other_review"]} 组，'
        f'未收部分另有 {s["pending_review"]} 组。',
        f'{s["needs_review"]} need review. Listed {s["flagged_review"]}, unlisted {s["other_review"]}, '
        f'awaiting receipts {s["pending_review"]}.')
    print(Path(result["html"]).as_uri())
    say("复核目录和独立保留的指纹", "Review folder and digest to keep separately")
    print(result["folder"], result["review_sha256"], sep="\n")
