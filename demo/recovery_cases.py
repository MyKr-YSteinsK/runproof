"""Held-out, synthetic ConfigCenter saves for the one-read recovery comparison."""
from copy import deepcopy

from demo import config_save_fixture as fixture
from integrations.config_center import save_evidence as evidence, save_flow
from integrations.openjiuwen.inquiry.sources import digest


def cases():
    priors = {"A": dict(n=40, current=19, receipt=4), "B": dict(n=40, current=3, receipt=17)}
    # Within each rollback pair the current and receipt observations are identical.
    # A null original in an observed history differs from history not yet queried.
    trials = [
        ("A", 5, "rollback", "rolled_back"),
        ("A", 5, "rollback_with_commit", "hold"),
        ("B", 11, "rollback_with_other_value", "hold"),
        ("B", 11, "rollback", "rolled_back"),
        ("A", 27, "rollback", "rolled_back"),
        ("A", 27, "rollback_with_wrong_version", "hold"),
        ("B", 8, "committed", "confirmed"),
        ("B", 8, "no_original", "hold"),
        ("A", 8, "wrong_version", "hold"),
        ("B", 14, "foreign_request", "hold"),
        ("B", 19, "receipt_missing", "hold"),
        ("A", 33, "current_missing", "hold"),
    ]
    rows = []
    for number, (source, version, condition, expected) in enumerate(trials, 1):
        intent, body = fixture.inputs(digest(["config-recovery-v1", number])[:32])
        body["expectedVersion"] = version
        intent["operation"]["intentSha256"] = save_flow._write_intent_sha256(body)
        intent["before"]["version"] = version
        desired = intent["desired"]
        desired["version"] = version + 1
        snapshot = dict(schema=evidence.SNAPSHOT, target=intent["target"], operation=intent["operation"],
                        current=desired, originalHistory=desired, historyCount=version, namespaceRevision=version + 1,
                        receipt=dict(status="MATCHING_RECEIPT", result=desired))
        if condition.startswith("rollback"):
            marker = dict(kind=evidence.ROLLBACK_KIND, httpStatus=500,
                          serverLogSha256=digest(["rollback-marker", number]))
            snapshot.update(rollback=marker, receipt=None, current=intent["before"], namespaceRevision=version)
        if condition in ("rollback", "no_original"):
            snapshot.update(originalHistory=None, historyCount=version - 1)
        elif condition == "rollback_with_other_value":
            snapshot["originalHistory"] = fixture.state(version + 1, *fixture.LATER["value"])
        elif condition in ("rollback_with_wrong_version", "wrong_version"):
            snapshot["originalHistory"] = fixture.state(version + 2, *fixture.GOAL)
        elif condition == "foreign_request":
            snapshot["operation"] = intent["operation"] | {"number": "BANNER-" + "b" * 32}
        elif condition == "receipt_missing":
            snapshot["receipt"] = None
        elif condition == "current_missing":
            snapshot["current"] = None
        rows.append(dict(id=number, source=source, prior=priors[source].copy(), intent=intent,
                         snapshot={k: deepcopy(v) for k, v in snapshot.items()}, expected=expected))
    return rows
