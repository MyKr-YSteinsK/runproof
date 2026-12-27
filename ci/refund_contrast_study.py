"""Compare policy changes to custody changes, then re-answer only questions with a shared prefix."""
import argparse
from collections import Counter
from itertools import combinations
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from ci import refund_consult_study as study
from demo import verify_refunds
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_contrast as contrast
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need, strict

CLIENT = Path(__file__).resolve().parents[1] / "community/openjiuwen/examples/refund_consult.mjs"


def participant(node, prompt):
    """The trusted example gets one fresh public question on stdin. No private reports or command line from inputs."""
    frame = canonical({"prompt": prompt, "prompt_sha256": digest(prompt)}) + b"\n"
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "LANG") if k in os.environ}
    result = subprocess.run([node, CLIENT, "--stdio"], input=frame, env=env, capture_output=True, timeout=20)
    need(result.returncode == 0 and 0 < len(result.stdout) <= 4096, "CLIENT")
    item = strict(result.stdout)
    fields(item, "reply", "reply_sha256")
    need(digest(item["reply"]) == item["reply_sha256"], "CLIENT_RESPONSE")
    return item["reply"]


def compare(a, b):
    report, prompt = contrast.compare(a, b, uuid4().hex)
    first = report["first"]
    row = {"first": first["kind"] if first else "same", "step": first["step"] if first else None,
           "same_record": report["same"]["record"], "same_relay": report["same"]["relay"],
           "same_decision": report["same"]["decision"],
           "decisions": [report[k]["result"]["decision"] for k in contrast.SIDES]}
    return row, report, prompt


def cases(pair, node, views):
    rows, variants = [], []
    for i, condition in enumerate(study.CONDITIONS, 1):
        problem = study.problem(pair, condition)
        nonce = uuid4().hex
        group = study.controls(problem, nonce)
        other = consult.Consultation(problem, nonce)
        while not other.outcome:
            other.answer(participant(node, other.prompt()))
        variants.append(other)
        group["separate-node"] = other
        for (x, left), (y, right) in combinations(group.items(), 2):
            row, report, prompt = compare(left, right)
            row.update(axis="policy", condition=i, policies=[x, y])
            if prompt:
                views.add(digest(contrast.visible(prompt["view"])))
                reply = contrast.assess(report, prompt, participant(node, prompt))
                row["reanswer"] = reply["action"]
                row["match"] = reply["matches"]
                # A fresh session in the opposite order must preserve the question and the action.
                _, swapped, question = compare(right, left)
                need(contrast.visible(question["view"]) == contrast.visible(prompt["view"]), "QUESTION")
                reverse = contrast.assess(swapped, question, participant(node, question))
                need(reverse["action"] == reply["action"] and
                     reverse["matches"] == [("left" if side == "right" else "right") for side in reply["matches"]],
                     "POSITION_EFFECT")
            rows.append(row)
    for (i, x), (j, y) in combinations(enumerate(variants, 1), 2):
        row, _, _ = compare(x, y)
        rows.append(dict(row, axis="custody", conditions=[i, j]))
    return rows


def totals(rows):
    return {"pairs": len(rows), "first": Counter(r["first"] for r in rows),
            "different_decisions": sum(not r["same_decision"] for r in rows),
            "same_bytes": sum(r["same_record"] for r in rows),
            "hidden_by_relay_and_decision": sum(r["first"] != "same" and r["same_relay"] and r["same_decision"]
                                                for r in rows),
            "reanswers": Counter(r["reanswer"] for r in rows if "reanswer" in r)}


def run(sources, node):
    need(node.is_absolute() and node.name.lower() in ("node", "node.exe") and node.is_file(), "NODE")
    inputs, pins = study.verify_pairs(sources)
    views, rows = set(), []
    for source in inputs:
        for cell in sorted(source.events):
            batch = cases(study.source_pair(source, cell), node, views)
            rows.extend(dict(r, source=source.engine, cell=cell) for r in batch)
    for source in inputs:
        source.recheck()
    return {"sources": pins, "conditions": study.CONDITIONS, "conditions_sha256": digest(study.CONDITIONS),
            "views_without_labels": len(views), "rows": rows, "refund_attempts": 0, "writes_authorized": False,
            "provider_requests": 0, "summary": {axis: totals([r for r in rows if r["axis"] == axis])
                                               for axis in ("policy", "custody")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", nargs=2, action="append", required=True, metavar=("FOLDER", "SHA256"))
    parser.add_argument("--node", required=True, type=Path, help="absolute path to trusted Node.js 24")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.source, args.node)
        if not args.details:
            result.pop("rows")
        print(canonical(result).decode())
    except (*verify_refunds.ERRORS, subprocess.SubprocessError):
        print("Check the two source digests, the original comparisons and the separate Node.js client.")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
