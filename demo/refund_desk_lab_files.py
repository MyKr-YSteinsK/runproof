"""Rebuild three independently pinned inputs, then bind their bytes into one movable folder."""
from dataclasses import dataclass
import os

from community.openjiuwen import review_refunds as io
from demo import refund_desk_bench as host, refund_desk_retest as single
from demo import refund_desk_review as group, refund_relay_files as files, refund_transfer as transfer
from integrations.openjiuwen.inquiry import desk_bench as bench, desk_probe as probe, desk_retest as trial
from integrations.openjiuwen.inquiry import desk_review as review, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need

ROLES = ("review", "a", "b")


def checked_css():
    return group.view.style() + group.view.style("refund_desk_bench.css")


def inputs(paths, pins, progress):
    """Only look at explicit folders or the immediate children of one bounded inbox."""
    need(1 <= len(paths) <= 3, "LAB_FOLDERS")
    need(len(set(pins)) == 3 and all(PIN.fullmatch(p) for p in pins), "LAB_PINS")
    if len(paths) == 1:
        progress.update(stage="match", position=1)
        inbox = files.directory(paths[0])
        if not any(os.path.lexists(inbox / name) for name in ("review.json", "report.json")):
            paths = []
            for child in inbox.iterdir():
                need(len(paths) < 3, "LAB_FOLDERS")
                paths.append(child)
    found = {}
    for n, folder in enumerate(paths, 1):
        progress.update(stage="match", position=n)
        path = files.directory(folder)
        is_review = os.path.lexists(path / "review.json")
        filename = "review.json" if is_review else "report.json"
        identity = transfer.sha(files.read(path / filename, bench.LIMIT))
        need(identity in pins, "LAB_UNKNOWN_DIGEST")
        role = ROLES[pins.index(identity)]
        need(is_review == (role == "review"), "LAB_ROLE")
        need(role not in found, "LAB_DUPLICATE")
        found[role] = (path, identity)
    progress.pop("position", None)
    for role in ROLES:
        progress["side"] = role
        need(role in found, "LAB_MISSING_INPUT")
    progress.pop("side")
    return found


@dataclass(frozen=True)
class Materials:
    source: dict
    items: list
    entries: list
    a: dict
    b: dict
    guards: tuple

    def check(self):
        for guard in self.guards:
            guard()

    def snapshots(self):
        policies = self.source["schema"] == group.change.SCHEMA
        css = group.view.style() + (group.view.style("refund_desk_change.css") if policies else "")
        source = group.render(self.source, css)
        for n, (path, pin) in enumerate(self.entries, 1):
            raw = files.read(path, transfer.LIMIT)
            need(transfer.sha(raw) == pin, "TRANSFER_CHANGED")
            source[group.name(n)] = raw
        return {"review": source, "a": host.render(self.source, self.a, None, checked_css()),
                "b": host.render(self.source, self.b, self.a, checked_css())}


def receive(pairs, progress):
    progress.update(stage="original", side="review")
    _, entries, items, _, source, check_source = group.verify_saved(pairs["review"], progress)
    progress.update(stage="reference", side="a")
    _, a, check_a = host.receive(pairs["a"], source, items, None, checked_css(), progress)
    progress.update(stage="candidate", side="b")
    _, b, check_b = host.receive(pairs["b"], source, items, a, checked_css(), progress)
    progress.pop("side", None)
    return Materials(source, items, entries, a, b, (check_source, check_a, check_b))


def controls(source, items, a, progress):
    """Compare two real public streams. A hidden fault must make no difference along B's path."""
    def collect(fault):
        def answer(doc, scope, slot):
            return single.participate(doc, lambda paper: probe.control(paper, fault=fault),
                                      lambda: None, scope=scope)
        return bench.assemble(source, items, rule=None, progress=progress, before=a, collect=answer)

    guarded = collect(False)
    latent = collect(True)
    need(canonical(guarded) == canonical(latent), "LAB_CONTROLS_DIVERGED")
    return guarded


def examples(source, items, entries, guard, progress):
    a = bench.assemble(source, items, rule=trial.FAULTY, progress=progress,
                       collect=lambda doc, scope, slot: trial.run(doc, rule=trial.FAULTY, scope=scope))
    b = controls(source, items, a, progress)
    return Materials(source, items, entries, a, b, (guard,))


def staged(args, target, scratch, progress, checkpoints):
    if args.collect:
        pairs = inputs(args.collect, args.pins, progress)
        for folder in args.collect:
            files.destination(target, [files.directory(folder)])
        data = receive(pairs, progress)

        def same_inbox():
            need(inputs(args.collect, args.pins, {}) == pairs, "LAB_INBOX_CHANGED")

        return Materials(data.source, data.items, data.entries, data.a, data.b, (*data.guards, same_inbox))
    if args.review:
        folder, entries, items, _, source, guard = group.verify_saved(args.review, progress)
        files.destination(target, [folder])
    else:
        if args.entry:
            entries = [args.entry]
        else:
            pair = (group.host.prepare(args, progress, checkpoints, None)[0] if args.new
                    else (files.directory(args.example_case[0]), args.example_case[1]))
            entries = group.example(pair, scratch, progress, checkpoints)
        items, _ = group.verify(entries, progress)
        source = group.desk_report(items, review.SCHEMA, None)

        def guard():
            group.unchanged(entries, progress)

    return examples(source, items, entries, guard, progress)


def inventory(folder, payload, progress):
    """Name only missing host components, never a name supplied by the received folder."""
    progress["stage"] = "inventory"
    names = set(payload) | set(ROLES)
    for child in files.directory(folder).iterdir():
        need(child.name in names, "UNEXPECTED_FILE")
        names.remove(child.name)
    if names:
        progress["component"] = min(names)
        raise ValueError("MISSING_FILE")
    progress["stage"] = "bundle"


def exact(folder, payload, progress):
    """Compare all bytes, including the view. Do not trust a page or a path from a received file."""
    inventory(folder, payload, progress)
    for name, content in payload.items():
        progress["component"] = name
        need(files.read(folder / name, len(content)) == content, "LAB_CHANGED")
    progress.pop("component", None)


def package(folder, data, payload, progress, checkpoints, command):
    progress["stage"] = "save"
    snapshots = data.snapshots()
    data.check()
    files.destination(folder, []).mkdir()
    checkpoints.pending = command
    for role, content in snapshots.items():
        dest = files.directory(folder) / role
        dest.mkdir()
        for name, raw in content.items():
            io.write_new(files.directory(dest) / name, raw)
    for name, raw in payload.items():
        io.write_new(files.directory(folder) / name, raw)
    for role, content in snapshots.items():
        progress["side"] = role
        group.exact(files.directory(folder) / role, [], content, {})
    progress.pop("side")
    exact(folder, payload, progress)
    data.check()
    checkpoints.pending = None


def restore(folder, inputs, examples, progress):
    """Resolve fixed role names only. A coach and a lab check the same three sources."""
    fields(inputs, *ROLES)
    pairs = {k: (folder / k, inputs[k]) for k in ROLES}
    data = receive(pairs, progress)
    progress["stage"] = "replay"
    if examples:
        need(data.a["rule"] == trial.FAULTY and
             canonical(controls(data.source, data.items, data.a, progress)) == canonical(data.b), "LAB_EXAMPLE")
    return data


def read(pair, progress, render):
    folder = files.directory(pair[0])
    progress.update(stage="bundle", side="bundle")
    saved = single.received((folder / "report.json", pair[1]), probe.LIMIT)
    need(saved["schema"] == probe.SCHEMA, "LAB_SCHEMA")
    data = restore(folder, saved["inputs"], saved["examples"], progress)
    response = None
    if saved["received"] is not None:
        progress["side"] = "answers"
        response = single.received((folder / "answers.json", saved["received"]["reply_sha256"]), sheet.MAX_ANSWERS)
    report, paper = probe.build(data.source, data.items, data.a, data.b, saved["round"],
                                examples=saved["examples"], response=response)
    need(canonical(saved) == canonical(report), "LAB_CHANGED")
    progress.pop("side", None)
    payload = render(data, report, paper, response)

    def guard():
        data.check()
        progress["side"] = "bundle"
        exact(folder, payload, progress)
        progress.pop("side")

    guard()
    return folder, data, report, paper, guard
