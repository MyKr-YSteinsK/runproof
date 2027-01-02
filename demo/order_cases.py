"""Frozen synthetic ConfigCenter saves for comparing the order of read-only queries."""
from copy import deepcopy

from demo import config_save_fixture as fixture
from integrations.config_center import save_evidence as evidence
from integrations.openjiuwen.inquiry.sources import digest


def cases():
    # Independent, illustrative prior batches. These counts never use the evaluated saves.
    priors = {"A": dict(n=40, current=19, receipt=4), "B": dict(n=40, current=3, receipt=17)}
    later = dict(current=fixture.state(3, *fixture.LATER["note"]), historyCount=2, namespaceRevision=3)
    restored = dict(current=fixture.state(4, *fixture.START), historyCount=3, namespaceRevision=4)
    rollback = dict(kind=evidence.ROLLBACK_KIND, httpStatus=500, serverLogSha256=digest("order-rollback"))
    # Expectations are fixed independently of both the selector and the save verifier.
    trials = [
        ("A", "hold", dict(current=None)),
        ("B", "hold", dict(receipt=None)),
        ("A", "confirmed", later),
        ("B", "hold", dict(originalHistory=fixture.state(2, *fixture.LATER["value"]))),
        ("A", "hold", later | dict(receipt=None)),  # opposite of A's usual gap
        ("B", "hold", later | dict(current=None)),  # opposite of B's usual gap
        ("A", "rolled_back", dict(rollback=rollback, receipt=None, current=fixture.state(1, *fixture.START),
                                  originalHistory=None, historyCount=0, namespaceRevision=1)),
        ("B", "confirmed", {}),
        ("A", "hold", restored | dict(current=None)),
        ("B", "hold", restored | dict(receipt=None)),
        ("A", "hold", dict(current=None, originalHistory=None, historyCount=0)),
        ("B", "hold", dict(target=fixture.inputs("f" * 32)[0]["target"])),
        ("A", "hold", dict(current=None, receipt=None)),
        ("B", "hold", dict(receipt=None, current=fixture.state(1, *fixture.START),
                           originalHistory=None, historyCount=0, namespaceRevision=1)),
        ("A", "hold", dict(current=None, historyCount=4, namespaceRevision=5)),
        ("B", "hold", dict(receipt=None, current=fixture.state(3, *fixture.GOAL),
                           historyCount=2, namespaceRevision=3)),
    ]
    rows = []
    for number, (source, expected, patch) in enumerate(trials, 1):
        intent, _ = fixture.inputs(digest(["config-order-v1", number])[:32])
        snapshot = dict(schema=evidence.SNAPSHOT, target=intent["target"], operation=intent["operation"],
                        current=intent["desired"], originalHistory=intent["desired"], historyCount=1,
                        namespaceRevision=2, receipt=dict(status="MATCHING_RECEIPT", result=intent["desired"]))
        rows.append(dict(id=number, source=source, prior=priors[source].copy(), intent=intent,
                         snapshot={k: deepcopy(v) for k, v in (snapshot | patch).items()}, expected=expected))
    return rows
