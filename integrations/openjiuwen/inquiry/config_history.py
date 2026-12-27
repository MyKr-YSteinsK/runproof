"""Rebuild ConfigCenter ticket revisions from the original bytes, in registration order."""
from dataclasses import dataclass
from hashlib import sha256

from integrations.config_center import save_evidence as evidence
from .sources import canonical, need, read_bytes


def registered(entries):
    return [{"revision": i, "sha256": entry["origin"]["snapshot_sha256"]}
            for i, entry in enumerate(entries, 1)
            if entry["origin"] and entry["origin"]["kind"] == "config"
            and entry["origin"]["snapshot_sha256"] is not None]


class Conflict(ValueError):
    """Bound originals were read successfully, but they do not agree."""

    def __init__(self, issue, version=None):
        super().__init__(issue["reason"])
        self.issue = issue
        self.version = version

    def result(self):
        result = {"status": "NEEDS_REVIEW", **self.issue, "writes_authorized": False}
        if self.version is not None:
            result["version"] = self.version
        return result


def _key(raw):
    need(type(raw) is bytes and 0 < len(raw) <= evidence.MAX_ARTIFACT_BYTES, "FILE_SIZE")
    return sha256(raw).hexdigest()


def _snapshot(raw):
    # A file containing JSON null is not an absence of a file.
    if raw is None:
        return None, None
    pin = _key(raw)
    shot = evidence._parse_file(raw)
    need(type(shot) is dict, "MALFORMED_EVIDENCE")
    return shot, pin


@dataclass(frozen=True)
class Originals:
    intent: bytes
    snapshot: bytes | None
    previous: tuple[bytes, ...] = ()

    @classmethod
    def read(cls, intent, snapshot, previous):
        def capture(path, expected):
            return evidence._pinned_bytes(path, expected, read_bytes=read_bytes)
        return cls(capture(*intent), capture(*snapshot) if snapshot else None,
                   tuple(read_bytes(path, evidence.MAX_ARTIFACT_BYTES) for path in previous))

    def project(self):
        from .imports import _config_source

        pin = _key(self.intent)
        return _config_source(evidence._parse_file(self.intent), pin, *_snapshot(self.snapshot))

    def recheck(self, entries):
        """Never reopen a path. An old ticket vouches for positions and pins, not their contents."""
        from .imports import _config_source

        intent_pin = _key(self.intent)
        intent = evidence._parse_file(self.intent)
        prior = registered(entries[:-1])
        required = {row["sha256"] for row in prior}
        need(len(self.previous) >= len(required), "PRIOR_SNAPSHOT_REQUIRED")
        need(len(self.previous) == len(required) == len(prior), "UNEXPECTED_SNAPSHOT")
        files = {_key(raw): raw for raw in self.previous}
        need(files.keys() == required, "PRIOR_SNAPSHOT_MISMATCH")
        checks, observations = evidence.ReadbackChecks(), []
        for i, item in enumerate(entries, 1):
            origin = item["origin"]
            need(origin and origin["kind"] == "config" and origin["intent_sha256"] == intent_pin,
                 "ORIGINALS_DIFFER")
            raw = self.snapshot if i == len(entries) else files.get(origin["snapshot_sha256"])
            shot, pin = _snapshot(raw)
            need(pin == origin["snapshot_sha256"], "ORIGINALS_DIFFER")
            source, expected = _config_source(intent, intent_pin, shot, pin)
            need(origin == expected and canonical(source) == canonical(item["source"]), "ORIGINALS_DIFFER")
            result = evidence.inspect_save(intent, shot)
            if prior:
                need(result["reason"] not in ("TARGET_MISMATCH", "ORIGINAL_REQUEST_MISMATCH"), "ORIGINALS_DIFFER")
                checks.observe(i, result, shot)
                if checks.issues:
                    issue = checks.issues[0]
                    version = (checks.conflict_versions.get((i, issue["against"]))
                               if issue["reason"] == "VERSION_CONTENT_CONFLICT" else None)
                    raise Conflict(issue, version)
            version = result["currentVersion"]
            observations.append({"revision": i, "reason": result["reason"], "status": result["status"],
                                 "current_version": str(version) if version is not None else None,
                                 "settings": evidence.snapshot_settings(intent, result, shot)})
        return observations
