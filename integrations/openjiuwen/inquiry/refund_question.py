"""Source-aware intake for synthetic refunds. A clue may challenge a match, never make one."""
from hashlib import sha256
import re
import unicodedata

from . import ticket
from .samples import sample
from .sources import PIN, canonical, digest, fields, need, validate

SCHEMA = "runproof-refund-directory/v1"
LIMIT = 128 * 1024
REQUEST = r"R-(?:[A-F0-9]{20}|[A-F0-9]{8})"
RECEIPT = REQUEST.replace("R-", "T-")
PROOF = re.compile(rf"{REQUEST}|(?:ticket|events):[a-f0-9]{{64}}")
MENTION = re.compile(rf"(?<![A-Z0-9_-])({REQUEST}|{RECEIPT})(?![A-Z0-9_-])")
UNIT = r"(?:元|块|YUAN\b|CNY\b|RMB\b)"
PRICE = re.compile(rf"(?:(?<![A-Z])(?:CNY|RMB|¥)\s*([+-]?[0-9.,]+)|"
                   rf"(?<![A-Z0-9.,+-])([+-]?[0-9.,]+)\s*{UNIT})", re.ASCII)
MIXED_CURRENCY = re.compile(r"\b(?:USD|EUR|JPY|GBP|CAD|HKD|TWD)\b|美元|美金|港元|港币|日元|欧元|英镑|台币|[$€£]", re.ASCII)
QUESTIONS = {
    "ASK_INITIATOR": ("请发起人提供原请求代号、原工单指纹或事件指纹。请从发起记录取值，别抄待查表。",
                      "Ask the initiator for the request alias, ticket digest or event digest from their own records."),
    "RECHECK_SCOPE": ("请与发起人核对批次、币种、金额和原始登记。请勿换成金额相近的请求。",
                      "Check the batch, currency, amount and original references with the initiator."),
    "CONFLICT": ("发起方的登记指向不同请求。请找回原件，核实冲突后再查。",
                 "The supplied references identify different requests. Reconcile the originals first."),
}


def example():
    """Illustration only. No synthetic event digest masquerading as an executed session."""
    rows = []
    for case, seed in (("success", 4), ("outage", 13), ("rollback", 22)):
        doc = sample(case, seed)
        ref = sample("success", seed)["receipts"][0]["ref"]
        if case == "outage":
            doc["receipts"] = None
        rows.append({"source": doc, "origin": None, "currency": "CNY",
                     "closed_receipt": None if case == "rollback" else ref})
    return {"schema": SCHEMA, "manifest_sha256": None, "rows": rows}


def check_row(row, manifest, turn):
    fields(row, "source", "origin", "currency", "closed_receipt")
    source, origin, receipt = validate(row["source"]), row["origin"], row["closed_receipt"]
    request = source["request"]
    need(request["kind"] == "refund" and re.fullmatch(REQUEST, request["id"])
         and re.fullmatch("[A-Z]{3}", row["currency"]) and source["original_sha256"] is None, "REFUND_ROW")
    if manifest is None:
        need(origin is None, "PRACTICE_ONLY")
    else:
        need(origin and origin["manifest_sha256"] == manifest and origin["turn"] == turn, "ORIGIN_BINDING")
    if receipt is not None:
        need(re.fullmatch(RECEIPT, receipt), "RECEIPT_ALIAS")
    # This projection only accepts the three kinds exported by a checked synthetic session.
    state, rows = source["state"], source["receipts"]
    if state is None:
        need(rows is None and receipt is not None, "READBACK_SCOPE")
    else:
        need(all(request[key] == state[key] for key in ("id", "target")), "REQUEST_BINDING")
        if state["transaction"] == "committed":
            expected = {key: request[key] for key in ("id", "target", "value")}
            need(receipt is not None and rows == [dict(expected, ref=receipt)]
                 and state["current"] == state["before"] + request["value"], "BOOKING")
        else:
            need(state["transaction"] == "rolled_back" and receipt is None and rows == []
                 and state["current"] == state["before"], "ROLLBACK")
    return ticket.issue(source, origin=origin)


def clues(note):
    """A deliberately narrow amount/alias extractor. It does not interpret dates or commands."""
    need(type(note) is str and note.strip() and len(note) <= 500
         and all(c in "\n\r\t" or c.isprintable() or unicodedata.category(c) == "Zs" for c in note), "NOTE")
    text = unicodedata.normalize("NFKC", note).upper()
    ids = list(dict.fromkeys(MENTION.findall(text)))
    amounts = {None} if MIXED_CURRENCY.search(text) else set()
    for pair in PRICE.findall(MENTION.sub(" ", text)):
        # NFKC turns a Chinese clause separator before a price into a leading comma.
        # Keep interior commas so a malformed amount is never reduced to the trailing digits.
        token = (pair[0] or pair[1]).lstrip(",").rstrip(".,")
        if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", token):
            amounts.add(None)
            continue
        units, _, fen = token.partition(".")
        amounts.add(int(units) * 100 + int(fen.ljust(2, "0")) or None)
    value = next(iter(amounts)) if len(amounts) == 1 else None
    return ([x for x in ids if x.startswith("R-")], [x for x in ids if x.startswith("T-")],
            value, bool(amounts) and value is None)


class Directory:
    """Private issuer-side material. Never send the index, notes or late receipts to the Agent."""
    def __init__(self, doc, *, practice=False):
        fields(doc, "schema", "manifest_sha256", "rows")
        rows, manifest = doc["rows"], doc["manifest_sha256"]
        need(doc["schema"] == SCHEMA and type(rows) is list and 1 <= len(rows) <= 36
             and len(canonical(doc)) <= LIMIT, "DIRECTORY")
        if practice:
            need(canonical(doc) == canonical(example()), "PRACTICE_ONLY")
        else:
            need(type(manifest) is str and PIN.fullmatch(manifest), "SESSION_REQUIRED")
        self.packets, self.by_key, self.owners = {}, {}, {}
        self.amounts = {}
        self.pin, self.manifest = digest(doc), manifest
        for n, row in enumerate(rows, 1):
            packet = check_row(row, manifest, n)
            self.packets[n] = packet
            request = row["source"]["request"]
            self.amounts[n] = (row["currency"], request["value"])
            keys = [request["id"], "ticket:" + digest(packet)]
            if manifest:
                keys.append("events:" + row["origin"]["events_sha256"])
            for key in keys:
                need(key not in self.by_key, "AMBIGUOUS_REFERENCE")
                self.by_key[key] = n
            ref = row["closed_receipt"]
            if ref:
                need(ref not in self.owners, "AMBIGUOUS_RECEIPT")
                self.owners[ref] = n

    def consult(self, note, originals, suggestion=None):
        need(type(originals) is list and len(originals) <= 3
             and all(type(x) is str and PROOF.fullmatch(x) for x in originals), "ORIGINAL_REFERENCE")
        need(len(set(originals)) == len(originals), "DUPLICATE_REFERENCE")
        need(suggestion is None or type(suggestion) is str and re.fullmatch(REQUEST, suggestion), "SUGGESTION")
        requests, receipts, amount, ambiguous = clues(note)
        count = None if amount is None else sum(row == ("CNY", amount) for row in self.amounts.values())
        proposed = suggestion or next(iter(requests), None)
        check = {"schema": "runproof-refund-question/v1", "directory_sha256": self.pin,
                 "manifest_sha256": self.manifest, "batch_size": len(self.packets),
                 "input_sha256": digest([self.pin, sha256(note.encode()).hexdigest(), originals, suggestion]),
                 "cny_minor": amount, "amount_matches": count, "unclear_amount": ambiguous,
                 "request_mentions": len(requests), "receipt_mentions": len(receipts),
                 "proposal": "AGENT" if suggestion else "NOTE" if proposed else "NONE",
                 "proposal_check": "UNVERIFIED" if proposed else "NONE",
                 "repeated_claim_only": len(originals) == 1 and
                 (originals[0] in requests or originals[0] == suggestion),
                 "original_count": len(originals), "selected": None, "review": True,
                 "issuer_verified": False, "provider_requests": 0, "writes_authorized": False}
        # The proposal is absent from this selection. Never prefer a known key over an unknown one.
        resolved = {self.by_key.get(key) for key in originals}
        if not originals:
            action = "RECHECK_SCOPE" if count == 0 else "ASK_INITIATOR"
        elif None in resolved:
            action = "RECHECK_SCOPE"
        elif len(resolved) != 1:
            action = "CONFLICT"
        else:
            turn = resolved.pop()
            packet = self.packets[turn]
            entry = packet["entries"][0]
            request_id = entry["source"]["request"]["id"]
            currency, minor = self.amounts[turn]
            if proposed:
                check["proposal_check"] = "AGREES" if proposed == request_id else "DISAGREES"
            flags = []
            if ambiguous or amount is not None and (currency, minor) != ("CNY", amount):
                flags.append("AMOUNT")
            if any(key != request_id for key in requests):
                flags.append("REQUEST")
            if suggestion and suggestion != request_id:
                flags.append("PROPOSAL")
            if any(ref not in self.owners for ref in receipts):
                flags.append("UNKNOWN_RECEIPT")
            if any(self.owners.get(ref, turn) != turn for ref in receipts):
                flags.append("OTHER_RECEIPT")
            assessment = entry["report"]["assessment"]
            selected = {"turn": turn, "request": request_id, "currency": currency, "minor": minor,
                        "ticket_sha256": digest(packet), "decision": assessment["decision"],
                        "after_close": turn in self.owners.values(), "discrepancies": flags}
            return check | {"status": "LOCATED", "selected": selected,
                            "review": assessment["review"] or bool(flags)}, packet
        return check | {"status": action, "question": list(QUESTIONS[action])}, None


def answer(check, packet, agent=None):
    """Keep the original ticket byte-identical even when a separate SDK trace is available."""
    if agent is not None:
        from .policy import FIXTURE
        need(packet is not None and type(agent) is dict and agent.get("engine") == FIXTURE, "AGENT_SCOPE")
        entry = packet["entries"][0]
        ticket.replay(entry["source"], agent, set())
        need(agent["assessment"] == entry["report"]["assessment"], "AGENT_DISAGREEMENT")
    return {"check": check, "ticket": canonical(packet).decode("ascii") if packet else None, "agent": agent}
