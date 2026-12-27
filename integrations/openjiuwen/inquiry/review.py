"""A blind, synthetic worksheet and a host-side citation check. No advice changes the batch."""
from . import conflicts, shift
from .sources import canonical, digest, fields, need

WORKSHEET = "runproof-shift-worksheet/v1"
REPLY = "runproof-shift-reply/v1"
STATUSES = ("manual_review", "no_effect", "ledger_confirmed", "save_confirmed", "superseded")
MAX_REPLY = 96 * 1024


def name(case):
    return "Q" + str(case["slots"][0])


class Mask:
    """Keep join relationships, units and values. Strip identifiers, hashes, model and import metadata."""
    def __init__(self):
        self.aliases = {}

    def alias(self, namespace, value):
        if value is None:
            return None
        table = self.aliases.setdefault(namespace, {})
        return table.setdefault(value, f"{namespace}{len(table) + 1}")

    def row(self, row):
        if row is None:
            return None
        result = row | {"id": self.alias("R", row["id"]), "target": self.alias("T", row["target"])}
        if "ref" in row:
            result["ref"] = self.alias("V", row["ref"])
        return result

    def visible(self, entries):
        item = entries[-1]
        facts = conflicts.facts(item)
        origin = facts["origin"]
        if origin:
            if origin["kind"] == "config":
                facts["origin"] = self.capture(origin)
            else:
                facts["origin"] = self.alias("O", (origin["manifest_sha256"], origin["turn"], origin["events_sha256"]))
        facts["pin"] = self.alias("P", facts["pin"])
        facts["revision"] = {"root": self.alias("L", digest(entries[0])), "changed": item["changed"]}
        facts["proposal"] = {"action": facts["proposal"], "unchecked": item["report"]["assessment"]["unchecked"]}
        for key, value in facts.items():
            if key.startswith("row") or key in ("request", "state"):
                facts[key] = self.row(value)
        if "row" in facts["original"]:
            facts["original"]["row"] = self.row(facts["original"]["row"])
        return facts

    def capture(self, origin):
        return {"intent": self.alias("O", origin["intent_sha256"]), "snapshot": self.alias("S", digest(origin))
                if origin["snapshot_sha256"] else None}


def worksheet(batch, register_pin):
    """One copy per fact. The status, expected findings and acceptable citations stay on the host."""
    checked = shift.verify(batch, register_pin)
    report = checked["report"]
    cases = sorted(report["cases"], key=lambda case: case["slots"][0])
    facts, mask = {}, Mask()
    heads = conflicts.active(checked["packets"])
    allowed = set(conflicts.FOLLOW_UP) - {"CONFIG_ORIGINALS_REQUIRED"}
    for slot, entries in conflicts.positions(checked["packets"]):
        if slot in heads:
            if entries[-1]["origin"] and entries[-1]["origin"]["kind"] == "config":
                allowed.add("CONFIG_ORIGINALS_REQUIRED")
                for rev, earlier in enumerate(entries[:-1], 1):
                    if earlier["origin"]["snapshot_sha256"]:
                        facts[f"{slot}.{rev}.origin"] = mask.capture(earlier["origin"])
            prefix = f"{slot}.{len(entries)}."
            facts.update({prefix + key: value for key, value in mask.visible(entries).items()})
    return {"format": WORKSHEET, "batch_sha256": digest(checked), "registered": len(checked["packets"]),
            "missing": report["missing"], "cases": [{"case": name(c), "heads": c["heads"]} for c in cases],
            "facts": facts, "allowed_status": list(STATUSES), "allowed_findings": sorted(allowed),
            "writes_authorized": False}


def template(sheet):
    return {"format": REPLY, "batch_sha256": sheet["batch_sha256"], "missing": sheet["missing"],
            "answers": [{"case": row["case"], "status": "", "findings": [], "citations": []}
                        for row in sheet["cases"]]}


def difference(supplied, expected, label):
    need(type(supplied) is list and all(type(i) is str for i in supplied), "ANSWER_LIST")
    actual = set(supplied)
    errors = []
    if len(actual) != len(supplied):
        errors.append("REPEATED_" + label)
    if actual - expected:
        errors.append("UNSUPPORTED_" + label)
    if expected - actual:
        errors.append("MISSING_" + label)
    return errors


def assess(case, answer):
    fields(answer, "case", "status", "findings", "citations")
    need(answer["case"] == name(case), "WRONG_CASE")
    errors = []
    if answer["status"] != case["status"]:
        errors.append("RETRY_FORBIDDEN" if answer["status"] == "retry" else "WRONG_DISPOSITION")
    issues = {x["code"] for x in case["findings"]}
    positions = {p for x in case["findings"] for p in x["at"]} | set(case["support"])
    errors += difference(answer["findings"], issues, "FINDING")
    errors += difference(answer["citations"], positions, "CITATION")
    return {"case": name(case), "matched": not errors, "errors": errors,
            "missed": sorted(issues.difference(answer["findings"])),
            "uncited": sorted(positions.difference(answer["citations"]))}


def grade(batch, register_pin, reply):
    """Grade the whole reply, including omissions. Exact sets, no points for citing every field."""
    checked = shift.verify(batch, register_pin)
    fields(reply, "format", "batch_sha256", "missing", "answers")
    need(reply["format"] == REPLY and digest(checked) == reply["batch_sha256"], "STALE_REPLY")
    need(len(canonical(reply)) <= MAX_REPLY, "REPLY_TOO_LARGE")
    report, answers = checked["report"], reply["answers"]
    need(canonical(reply["missing"]) == canonical(report["missing"]), "WRONG_INVENTORY")
    need(type(answers) is list and len(answers) <= shift.MAX_FILES, "ANSWER_COUNT")
    cases = {name(c): c for c in report["cases"]}
    need(cases, "NO_CASES")
    received = {}
    for answer in answers:
        need(type(answer) is dict and type(answer.get("case")) is str and answer["case"] in cases, "WRONG_CASE")
        key = answer["case"]
        need(key not in received, "DUPLICATE_ANSWER")
        received[key] = assess(cases[key], answer)
    rows = [received.get(key, {"case": key, "matched": False, "errors": ["MISSING_ANSWER"]}) for key in cases]
    return {"format": "runproof-shift-grade/v1", "matched": all(r["matched"] for r in rows),
            "batch_sha256": digest(checked), "reply_sha256": digest(reply), "results": rows,
            "inventory_status": report["status"], "pending": report["pending"], "missing": report["missing"],
            "writes_authorized": False, "provider_requests": 0}
