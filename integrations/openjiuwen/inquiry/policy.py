"""A proposal is never an instruction to write. Each model turn sees only completed reads."""
from copy import deepcopy

from .sources import DECISIONS, READS, digest, need, read, validate, verdict

PROFILE = "runproof-inquiry/v1"
DEEPSEEK = "openjiuwen/deepseek-flash"
INDEXED = "openjiuwen/deepseek-flash+row-index"
FIXTURE = "openjiuwen/scripted"
RULE = "fixed-order"
ADAPTIVE = "short-circuit"
ENGINES = (RULE, ADAPTIVE, FIXTURE, DEEPSEEK, INDEXED)


def decide(doc, seen, proposal):
    check = verdict(doc)
    required = ["state", "receipts"]
    if doc["original_sha256"]:
        required.append("original")
    missing = [k for k in required if k not in seen]
    if proposal == "retry":
        reason = "RETRY_FORBIDDEN"
    elif proposal == "hold":
        reason = "AGENT_STOPPED"
    elif missing:
        reason = "INCOMPLETE_INQUIRY"
    elif check["finding"] != proposal:
        reason = "UNSUPPORTED_PROPOSAL"
    else:
        reason = "EVIDENCE_MATCHED"
    decision = proposal if reason == "EVIDENCE_MATCHED" else "hold"
    return {"decision": decision, "reason": reason, "unchecked": missing, "authority": check,
            "writes_authorized": False, "review": decision == "hold"}


class Inquiry:
    """Only the host has the envelope. The SDK gets the request and the named tool results."""
    def __init__(self, doc):
        self.doc = validate(deepcopy(doc))
        self.seen = {}
        self.steps = []
        self.proposal = None

    def view(self):
        return {"request": deepcopy(self.doc["request"]), "observations": deepcopy(self.seen)}

    def take(self, action, *, meter=None):
        need(self.proposal is None and len(self.steps) < 4, "INQUIRY_FINISHED")
        need(action in (*READS, *DECISIONS), "UNKNOWN_ACTION")
        step = {"action": action, "input_sha256": digest(self.view()), "model": meter}
        if action in READS:
            need(action not in self.seen, "DUPLICATE_READ")
            output = read(self.doc, action)
            self.seen[action] = output
        else:
            self.proposal = action
            output = {"recorded": action, "writes_authorized": False}
        self.steps.append(step | {"result": output})
        return deepcopy(output)

    def report(self, engine):
        need(engine in ENGINES and self.proposal is not None, "INCOMPLETE_TRACE")
        return {"schema": PROFILE, "source_sha256": digest(self.doc), "request": self.doc["request"],
                "engine": engine, "steps": self.steps, "proposal": self.proposal,
                "assessment": decide(self.doc, self.seen, self.proposal)}


def rule(doc, engine=RULE):
    """Fixed-order control reads all three sources. The stronger control can stop early."""
    need(engine in (RULE, ADAPTIVE), "RULE_ENGINE")
    trial = Inquiry(doc)
    state = trial.take("state")["snapshot"]
    if engine == ADAPTIVE and (not state or state["transaction"] == "unknown"):
        trial.take("hold")
    else:
        receipts = trial.take("receipts")
        if engine == RULE or receipts["original_required"]:
            trial.take("original")
        # Compute only from the observations the control actually requested.
        view = trial.view()
        visible = {"request": view["request"], "schema": doc["schema"], "state": state,
                   "receipts": receipts["rows"], "original_sha256": None, "original": None}
        file = trial.seen.get("original", {})
        if receipts["original_required"] and file.get("file") != "matched":
            trial.take("hold")
        else:
            if file.get("file") == "matched":
                visible["original"] = {"export": "VISIBLE", "receipt": file["row"]}
                visible["original_sha256"] = digest(visible["original"])
            trial.take(verdict(visible)["finding"])
    return trial.report(engine)
