"""A portable pair of contradictory configuration observations, never a real save."""
from integrations.config_center import save_evidence as evidence

from . import imports, roster, shift
from .sources import digest


def originals(label="SETTING-1"):
    target = {"id": digest("example")[:32], "sourceCommit": digest("synthetic")[:40], "jarSha256": digest("example")}
    operation = {"kind": "CONFIG_UPSERT", "app": "demo", "env": "offline", "key": "locale",
                 "number": label, "intentSha256": digest(label)}
    before, desired = ({"version": n, "settingsSha256": digest([label, n])} for n in (1, 2))
    base = {"operation": operation, "target": target}
    intent = {**base, "schema": evidence.INTENT, "before": before, "desired": desired}
    saved = {**base, "schema": evidence.SNAPSHOT, "current": desired, "originalHistory": desired, "historyCount": 1,
             "namespaceRevision": 1, "receipt": {"status": "MATCHING_RECEIPT", "result": desired}}
    rollback = {**base, "schema": evidence.SNAPSHOT, "current": before, "originalHistory": None, "historyCount": 0,
                "namespaceRevision": 0, "receipt": None,
                "rollback": {"kind": evidence.ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": digest("rollback")}}
    return intent, saved, rollback


def exercise():
    intent, saved, rollback = originals()
    other, foreign, _ = originals("SETTING-2")

    def observation(key, snapshot):
        return imports._config_source(key, digest(key), snapshot, digest(snapshot))

    inventory, groups = roster.assemble([observation(intent, saved), observation(intent, rollback)])
    one, two = (shift.send([packet])[0] for packet in groups[0]["packets"])
    empty = shift.receive(two["register"], digest(two["register"]), [])[0]
    outside = roster.assemble([observation(other, foreign)])[1][0]
    return inventory, {"saved": one, "rollback": two, "missing": empty, "other": outside}
