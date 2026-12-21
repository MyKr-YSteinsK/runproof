"""Check five assets including both connector versions. --run executes trusted examples."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
SIZES = {"blind-review": 13, "callback-audit": 5, "retry-audit": 7,
         "retry-review-1.0.0": 16, "retry-review-1.0.1": 18, "skill-preflight-1.0.0": 6}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unpack(base):
    lines = (ROOT / "SHA256SUMS").read_text("ascii").splitlines()
    pins = {name: digest for digest, name in (line.split() for line in lines)}
    names = {f"runproof-{slug}.zip" for slug in SIZES}
    require(len(lines) == len(names) and set(pins) == names, "unexpected checksum list")
    require({p.name for p in (ROOT / "packages").iterdir()} == names, "unexpected package set")
    for slug, size in SIZES.items():
        path = ROOT / "packages" / f"runproof-{slug}.zip"
        name = path.stem.removesuffix("-1.0.0").removesuffix("-1.0.1")
        with path.open("rb") as stream:
            require(sha256(stream.read()).hexdigest() == pins[path.name], f"digest mismatch: {path.name}")
            stream.seek(0)
            with ZipFile(stream) as bundle:
                files = bundle.namelist()
                require(len(files) == len(set(files)) == size, f"file count: {name}")
                prefix = f"{path.stem}/{name}/"
                for entry in files:
                    require(entry.startswith(prefix) or entry in (path.stem + "/plugin.yaml", path.stem + "/icon.png"),
                            "unexpected package entry")
                    require(not any(p in {"", ".", "..", "proof", ".local", "__pycache__"} for p in entry.split("/"))
                            and not any(c in entry for c in "\\:"), "unexpected path")
                    require(bundle.getinfo(entry).file_size < 1_000_000, "unexpected file size")
                bundle.extractall(base)
        folder = base / path.stem / name
        require("Apache License" in (folder / "LICENSE").read_text("utf-8"), name)
        source = ROOT / name
        if source.is_dir():
            for item in folder.rglob("*"):
                if item.is_file():
                    require(item.read_bytes() == (source / item.relative_to(folder)).read_bytes(), item.name)
        print(f"{path.name}: {size} files")


def run(folder, script, *args, code=0, stdlib=True, messages=()):
    flags = ["-E" if script == "-m" else "-I", "-B", "-X", "utf8"] + (["-S"] if stdlib else [])
    proc = subprocess.run([sys.executable, *flags, script, *args], cwd=folder,
                          capture_output=True, timeout=30)
    require(proc.returncode == code, f"{script}: expected {code}, got {proc.returncode}")
    for message in messages:
        require(message.encode("utf-8") in proc.stderr, f"{script}: missing summary text {message}")
    return json.loads(proc.stdout.splitlines()[-1])


def callback_examples(callbacks, case):
    sample = callbacks / "examples/callbacks.csv"
    raw = sample.read_bytes()
    script = "scripts/audit.py"
    report = run(callbacks, script, sample, code=2)
    require(report["sha256"] == sha256(raw).hexdigest() and report["review_events"] == 3, "callback summary")
    require([row["flags"] for row in report["events"]] == [
        [], ["MULTIPLE_RECEIPTS"], ["REUSED_RECEIPT", "PAYLOAD_CHANGED", "UNKNOWN"], ["REUSED_RECEIPT"]
    ], "callback reasons")
    require(report["events"][2]["payload_groups"] == [[5], [6]] and report["shared_receipts"] == [[6, 7]],
            "payload and receipt evidence")
    require(sample.read_bytes() == raw and not report["writes_authorized"], "callback side effect")

    header = b"source,event,payload,receipt\n"
    case.write_bytes(header + b"A,E,P,R\nB,E,X,R\nA,E,P,R\n")
    clean = run(callbacks, script, case)
    require(clean["review_events"] == 0 and clean["events"][0]["receipt_groups"] == [[1, 3]]
            and not clean["shared_receipts"] and not clean["writes_authorized"], "source isolation")

    # Same event positions and flags, different rows to reconcile.
    for ids, groups, unknown, shared in [
        ("R?SRR", [[1, 5], [3]], [2], [1, 4, 5]),
        ("SR?RS", [[1, 5], [2]], [3], [2, 4]),
    ]:
        data = header + "".join(f"tenant,{e},payload,{r}\n" for e, r in zip("EEEFE", ids)).encode()
        case.write_bytes(data)
        result = run(callbacks, script, case, code=2)
        first = result["events"][0]
        require(first["rows"] == [1, 2, 3, 5] and first["receipt_groups"] == groups
                and first["unknown_rows"] == unknown and result["shared_receipts"] == [shared],
                "wrong callback positions")
        require(not result["writes_authorized"] and "tenant" not in json.dumps(result), "callback disclosure")
        for locale, text in [("zh-CN", "凭证未确认行 "), ("en-US", "Unconfirmed receipt rows ")]:
            require(run(callbacks, script, case, "--summary", locale, code=2,
                        messages=[text + str(unknown[0])]) == result, "summary changed report")
        require(case.read_bytes() == data, "changed callback file")

    case.write_bytes(header + b"A,E,P,?\nA,E,P,?\n")
    unresolved = run(callbacks, script, case, code=2)
    require(unresolved["events"][0]["unknown_rows"] == [1, 2] and not unresolved["shared_receipts"]
            and not unresolved["events"][0]["receipt_groups"], "unknown treated as receipt")
    case.write_bytes(header + b"".join(f"A,E{i},P,R\n".encode() for i in range(4096)))
    many = run(callbacks, script, case, code=2)
    require(many["review_events"] == 4096 and many["shared_receipts"] == [list(range(1, 4097))]
            and len(json.dumps(many)) < 1_000_000, "shared receipt must be reported once")
    for invalid in [header, header + b"A,E,P\n", header + b"A,=X,P,R\n", header + b"A,E,P,R\n"*4097]:
        case.write_bytes(invalid)
        require(run(callbacks, script, case, code=3)["status"] == "INVALID", "bad input")


def callback_comparisons(folder, base):
    script = "scripts/audit.py"
    old = folder / "examples/callbacks.csv"
    new = folder / "examples/supplemented.csv"
    result = run(folder, script, "--compare", old, new, code=2)
    event = result["events"][2]
    require(result["status"] == "COMPARED" and result["filled_rows"] == [5]
            and result["previous_review_events"] == result["review_events"] == 3
            and event["cleared_flags"] == ["UNKNOWN"] and event["added_flags"] == ["MULTIPLE_RECEIPTS"]
            and event["persisting_flags"] == ["REUSED_RECEIPT", "PAYLOAD_CHANGED"], "same total, new risk")
    for locale, messages in [("zh-CN", ["补入凭证的行 5", "新增疑点", "仍有疑点"]),
                             ("en-US", ["Receipt supplied at rows 5", "New", "Still present"])]:
        require(run(folder, script, "--compare", old, new, "--summary", locale,
                    messages=messages, code=2) == result, "comparison summary changed JSON")
    require(run(folder, script, "--compare", new, old, code=3)["row"] == 5, "reverse supplement")

    before, after = base / "before.csv", base / "after.csv"
    raw = b"source,event,payload,receipt\nshop,E,P,R\nshop,E,P,?\nshop,F,Q,S\nother,F,Q,R\n"
    before.write_bytes(raw)

    def compare(data, code):
        after.write_bytes(data)
        report = run(folder, script, "--compare", before, after, code=code)
        require(not report["writes_authorized"] and "shop" not in json.dumps(report), "unsafe comparison")
        require(before.read_bytes() == raw and after.read_bytes() == data, "changed comparison inputs")
        return report

    same = compare(raw.replace(b"?", b"R"), 0)
    require(same["before_sha256"] == sha256(raw).hexdigest()
            and same["after_sha256"] == sha256(after.read_bytes()).hexdigest()
            and same["review_events"] == 0 and not same["shared_receipts"], "clean supplement")
    require(compare(raw, 2)["filled_rows"] == [], "unchanged file")
    normalized = compare(b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n"), 2)
    require(normalized["before_sha256"] != normalized["after_sha256"]
            and normalized["filled_rows"] == [], "CSV formatting is not a receipt")
    shared = compare(raw.replace(b"?", b"S"), 2)
    require(shared["shared_receipts"] == [[2, 3]] and shared["review_events"] == 2
            and shared["events"][1]["added_flags"] == ["REUSED_RECEIPT"], "untouched event affected")
    for data, reason in [
        (raw.replace(b"shop,E,P,?\n", b""), "ROW_COUNT_CHANGED"),
        (raw + b"shop,F,Q,S\n", "ROW_COUNT_CHANGED"),
        (raw.replace(b"shop,E,P,?\nshop,F,Q,S", b"shop,F,Q,S\nshop,E,P,?"), "NOTIFICATION_CHANGED"),
        (raw.replace(b"?", b"R").replace(b"F,Q,S", b"F,Q,T"), "KNOWN_RECEIPT_CHANGED"),
        (raw.replace(b"shop,F", b"shop,G"), "NOTIFICATION_CHANGED"),
        (raw.replace(b"P,?", b"X,R"), "NOTIFICATION_CHANGED"),
        (raw.replace(b"shop", b"other"), "NOTIFICATION_CHANGED"),
        (raw.replace(b"P,R", b"P,T"), "KNOWN_RECEIPT_CHANGED"),
        (raw.replace(b"P,R", b"P,?"), "KNOWN_RECEIPT_CHANGED"),
    ]:
        bad = compare(data, 3)
        require(bad["status"] == "INCOMPATIBLE" and bad["reason"] == reason
                and "events" not in bad and "filled_rows" not in bad, "false resolution")
    require(compare(raw + b"invalid\n", 3)["status"] == "INVALID", "malformed supplement")

    raw += b"shop,E,P,?\n"
    before.write_bytes(raw)
    partial = compare(raw.replace(b"?", b"R", 1), 2)
    require(partial["filled_rows"] == [2] and partial["events"][0]["unknown_rows"] == [5]
            and partial["events"][0]["persisting_flags"] == ["UNKNOWN"], "partial supplement")


def examples(base):
    def asset(name):
        slug = "runproof-" + name
        return base / (slug + ("-1.0.0" if name + "-1.0.0" in SIZES else "")) / slug

    votes = run(asset("retry-audit"), "scripts/example.py", code=2)
    require(votes["status"] == "ADVICE_AUDITED" and votes["counts"]["majority_retry"] == 1, "votes")
    blind = run(asset("blind-review"), "scripts/example.py")
    require(blind["fixed_policies"]["stale"]["did_not_hold"] == 3, "blind")
    queue = run(asset("retry-review"), "server.py", "--example", "--check")
    require(queue["counts"]["any_retry"] == 2 and not queue["writes_authorized"], "queue")
    hub = base / "runproof-retry-review-1.0.1" / "runproof-retry-review"
    manifest = json.loads((hub / "manifest.json").read_bytes())
    config = json.loads((hub / "mcp.json").read_bytes())["mcpServers"][hub.name]
    require(manifest["version"] == "1.0.1" and manifest["id"] == hub.name and
            manifest["integration"] == {"type": "stdio-mcp", "file": "mcp.json"}, "Hub manifest")
    require(config == {"command": "python", "args": [
        "-I", "-B", "-X", "utf8", "-m", "runproof_retry_review", "--example"
    ]}, "Hub launch arguments")
    module = hub / "runproof_retry_review"
    for subdir in ("examples", "review_core"):
        for original in (asset("retry-review") / subdir).iterdir():
            require((module / subdir / original.name).read_bytes() == original.read_bytes(), original.name)
    args = ["-m", "runproof_retry_review", "--example", "--check"]
    require(run(hub, *args) == queue, "connector versions disagree")
    report_file = module / "examples/report.json"
    saved = report_file.read_bytes()
    try:
        report_file.write_bytes(saved + b" ")
        rejected = run(hub, *args, code=3)
        require(rejected["status"] == "REJECTED" and rejected["reason"] == "DIGEST_MISMATCH"
                and not rejected["writes_authorized"], "modified audit")
    finally:
        report_file.write_bytes(saved)

    callback_examples(asset("callback-audit"), base / "synthetic.csv")
    callback_comparisons(asset("callback-audit"), base)

    skill = asset("skill-preflight") / "skills/check-skill-folder"
    def check(folder, code):
        return run(skill, "scripts/check.py", folder, code=code, stdlib=False)

    for name in ["retry-audit", "callback-audit", "blind-review"]:
        result = check(asset(name), 0)
        require(result["type"] == ("SWARM" if name == "blind-review" else "SKILL"), "Skill type")
    for index, (name, extra, code) in enumerate([
        ("MySkill", "", 2), ("a_b", "", 2), ("valid-name", "roles: [{id: a}]", 2),
        ("valid-name", "kind: swarm-skill\nroles: [{id: a}, {id: a}]", 2),
        ("valid-name", "kind: swarm-skill\nroles: [{id: a}]", 2),
        ("valid-name", "name: second", 3), ("valid-name", "roles: [", 3),
        ("valid-name", "kind: swarm-skill\nroles: [{id: a}, {id: b}]", 0),
    ]):
        folder = base / str(index) / name
        folder.mkdir(parents=True)
        text = f"---\nname: {name}\ndescription: Check\n{extra}\n---\nCompare.\n"
        doc = folder / "SKILL.md"
        doc.write_bytes(text.encode())
        require(bool(check(folder, code)["issues"]) == bool(code), f"case {index}")
        require(doc.read_bytes() == text.encode(), "changed input")
    require(check(base, 3)["type"] == "UNKNOWN", "missing entry")
    print("Five examples and negative controls passed. No live service or publication tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="also run examples (requires PyYAML 6.x)")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="RunProof demo ") as tmp:
        unpack(Path(tmp))
        if args.run:
            examples(Path(tmp))
