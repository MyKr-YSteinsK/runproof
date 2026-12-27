"""Collect two exact originals without letting an attachment decide the target."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from community.openjiuwen import review_refunds as io
from demo.refund_collection_view import render
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_collection as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, read_bytes
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain


MAX_BYTES = 256 * 1024


def read(path):
    return read_bytes(_plain(path.absolute()), MAX_BYTES)


def package(report, files, *, embed_originals=False):
    # Only hand on the exact originals that actually arrived. No reconstructed substitutes.
    matched = {desk.FILES[role]: files[index - 1] for role, index in report["matched"].items()}
    page = render(report, originals=matched if embed_originals else None)
    return matched | {"index.html": page, "collection.json": canonical(report)}


def verify(folder, expected, report, files, *, embed_originals=False):
    io.check_folder(_plain(folder.absolute()))
    raw = read(folder / "collection.json")
    need(sha256(raw).hexdigest() == expected, "WRONG_COLLECTION")
    need(raw == canonical(report), "COLLECTION_MISMATCH")
    wanted = package(report, files, embed_originals=embed_originals)
    need(set(p.name for p in folder.iterdir()) == set(wanted), "COLLECTION_FILES")
    for name, data in wanted.items():
        need(read(folder / name) == data, "COLLECTION_CHANGED")


def run(args, directory, out, recheck_session):
    paths = args.item + args.add
    need(len(paths) <= desk.MAX_FILES, "ITEMS")
    need(bool(args.prior) == bool(args.add or args.reply_original), "PREVIOUS_REQUIRED")
    first = args.original or []
    originals = [*first, *args.reply_original]
    files = list(map(read, paths))
    pins = [sha256(raw).hexdigest() for raw in files]
    previous = None
    if args.prior:
        prior, expected = Path(args.prior[0]), args.prior[1]
        if out:
            need(not out.resolve().is_relative_to(prior.resolve()), "OUTPUT_INSIDE_INPUT")
        previous = desk.collect(directory, args.note, first, pins[:len(args.item)])
        verify(prior, expected, previous, files)

    def recheck():
        recheck_session()
        for path, data in zip(paths, files, strict=True):
            need(read(path) == data, "ITEM_CHANGED")
        if previous is not None:
            verify(prior, expected, previous, files)

    sdk = getattr(args, "sdk_python", None)
    # Only start a worker after the host has checked the registration and the entire reply.
    bridge = None
    with ExitStack() as stack:
        def dispatch(inventory):
            nonlocal bridge
            recheck()
            out.mkdir(parents=True)
            bridge = stack.enter_context(native.session(sdk, out / "framework"))
            return native.run_session(bridge, inventory, collection=True)

        def investigate(source):
            need(bridge is not None, "MISSING_INVENTORY")
            return bridge.run(source)

        report = desk.collect(directory, args.note, originals, pins, previous=previous,
                              dispatch=dispatch if sdk else None, investigate=investigate if sdk else None)
    use_sdk = bridge is not None
    if out:
        items = package(report, files)
        recheck()
        if not use_sdk:
            out.mkdir(parents=True)
        folder = out / "collection"
        folder.mkdir()
        for name, data in items.items():
            io.write_new(folder / name, data)
    else:
        folder = args.folder
        verify(folder, args.expect_collection_sha256, report, files)
        recheck()
    result = {k: report[k] for k in ("review", "complete", "next", "registration_issues", "previous_sha256",
                                      "matched", "excluded", "missing", "expected", "writes_authorized",
                                      "provider_requests", "issuer_verified")}
    result |= {"status": "REVIEW_REQUIRED" if report["review"] else "CHECKED",
               "selection": report["check"]["status"], "selected": report["check"]["selected"],
               "folder": str(folder), "html": str(folder / "index.html"), "collection_sha256": digest(report),
               "recomputed": out is None, "sdk_tools": [s["tool"] for s in report["trace"]] if use_sdk else [],
               "sdk_inquiry": report["inquiry"] if use_sdk else []}
    if out:
        io.write_new(out / "run.json", canonical(result))
    return result
