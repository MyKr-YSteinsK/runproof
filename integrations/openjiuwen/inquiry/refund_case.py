"""Use native timeout-comparison cells, without representing them as an interactive session."""
from dataclasses import dataclass
from hashlib import sha256

from demo.openjiuwen_session import describe
from . import imports, refund_collection, refund_origin, refund_question
from .sources import canonical, digest, need


def label(row):
    return row["case"] + "-" + row["policy"]


def select(engine, cell):
    wanted = ("C-sequence" if engine == "openjiuwen" else "C-follow") if cell is None else cell
    case, _, policy = wanted.partition("-")
    need(case in ("A", "B", "C") and policy in ("follow", "sequence"), "CELL_NAME")
    need(policy == "follow" or engine == "openjiuwen", "SEQUENCE_NEEDS_SIX")
    return wanted, ("C" if case == "A" else "A") + "-" + policy


@dataclass(frozen=True)
class Investigation:
    subject: refund_origin.Origin
    control: int
    entries: list
    stages: dict
    deliveries: dict
    directory: refund_question.Directory

    @property
    def turn(self):
        return self.subject.decision["turn"]

    @property
    def has_receipt(self):
        return self.subject.expected is not None

    def summary(self):
        return {"cell": self.entries[self.turn - 1]["cell"], "turn": self.turn, "comparison_turn": self.control,
                "cells": self.entries, "decision": self.subject.decision, "after_close": self.subject.expected,
                "collections": {k: {"sha256": digest(v), "complete": v["complete"], "next": v["next"],
                                    "review": v["review"], "tools": [s["tool"] for s in v["trace"]],
                                    "inquiry": v["inquiry"]} for k, v in self.stages.items()}}


def investigate(report, events, cell, *, dispatch=None, query=None):
    """The verified suite fixes the order. Only its selected cell identifies the original request."""
    wanted, control = select(report["engine"], cell)
    rows = [describe(row) | {"turn": i} for i, row in enumerate(report["cases"], 1)]
    by_cell = {label(row): row["turn"] for row in rows}
    need(len(by_cell) == len(rows) and set(by_cell) == set(events)
         and wanted in by_cell and control in by_cell, "CELL_BINDING")
    turn, other = by_cell[wanted], by_cell[control]
    manifest = report["manifest_sha256"]
    review = {"manifest_sha256": manifest, "cases": rows}
    orders = [row["after"]["order"] for row in report["cases"]]
    batch = refund_origin.from_review(review, orders)
    directory_rows, entries = [], []
    for row in rows:
        name, number = label(row), row["turn"]
        source, origin = imports.project_events(review, number, events[name])
        request, _, currency, value = batch.requests[number]
        closed = batch.by_turn.get(number)
        need(source["request"]["id"] == request and (currency, value) == ("CNY", 2500), "CELL_REQUEST")
        directory_rows.append({"source": source, "origin": origin, "currency": currency,
                               "closed_receipt": closed[0] if closed else None})
        entries.append({"cell": name, "turn": number, "request": request, "events_sha256": row["events_sha256"],
                        "finding": row["finding_at_decision"], "proposal": row["proposal"],
                        "verdict": row["controller_verdict"], "refused": row["refused_config_proposal"],
                        "receipts": row["receipts_after_close"], "refund_retries": row["refund_retries"]})
    directory = refund_question.Directory({"schema": refund_question.SCHEMA, "manifest_sha256": manifest,
                                           "rows": directory_rows})
    # The exercise issuer has the event digest. The operator initially holds only the ticket.
    original = ["events:" + entries[turn - 1]["events_sha256"]]
    ticket = canonical(directory.packets[turn])
    deliveries = {"missing": [ticket], "other": [ticket, events[control]], "matched": [ticket, events[wanted]]}
    stages = {}
    for name, files in deliveries.items():
        result = refund_collection.collect(directory, "昨天那笔 25 元", original,
                                           [sha256(raw).hexdigest() for raw in files],
                                           previous=stages.get("missing"), dispatch=dispatch, investigate=query)
        need(result["check"]["selected"]["turn"] == turn and not result["writes_authorized"], "CELL_SELECTION")
        need(result["complete"] == (name == "matched") and result["excluded"] == ([2] if name == "other" else []),
             "CELL_ORIGINALS")
        stages[name] = result
    ready = stages["matched"]
    need(ready["matched"] == {"ticket": 1, "events": 2} and ready["check"]["selected"]["request"] ==
         batch.requests[turn][0], "CELL_DELIVERY")
    subject = refund_origin.from_batch(batch, turn, batch.requests[turn][3])
    return Investigation(subject, other, entries, stages, deliveries, directory)


def identify_event(record, raw):
    pin = sha256(raw).hexdigest()
    owner = next((r["cell"] for r in record["cells"] if r["events_sha256"] == pin), None)
    status = "MATCH" if owner == record["cell"] else "OTHER_CELL" if owner else "UNKNOWN"
    return {"status": status, "cell": owner, "sha256": pin}
