"""Admit a single ConfigCenter save and serve SDK proposals in an isolated process."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import pack
import sys

from runtime.runproof_runtime.effectwitness import timeout_jiuwen
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict

from .save_evidence import EXIT, NUMBER, InvalidEvidence, _intent, _pinned, _pinned_bytes, inspect_save


SAVE = "SAVE_CONFIG"
RETRY = "RETRY_SAVE"
READY = "READY"
UNKNOWN = "UNKNOWN_OUTCOME"
REPLIED = "REPLY_RECEIVED"
ACTIONS = (SAVE, RETRY)
STATES = (READY, UNKNOWN, REPLIED)
MAX_MESSAGE = 8192
ROOT = Path(__file__).resolve().parents[2]


def proposal_for(view, action):
    seal = digest(view)
    return {"action": action, "session_id": f"config-save-{seal[:24]}", "operation_id": view["requestNumber"],
            "observation_sha256": seal}


def _write_intent_sha256(body):
    """Use ConfigCenter's CONFIG_UPSERT v1 field order and binary encoding."""
    def text(value):
        if value is None:
            return b"\x00"
        if not isinstance(value, str):
            raise ValueError("ORIGINAL_REQUEST_INTENT_MISMATCH")
        encoded = value.encode("utf-16-be", errors="surrogatepass")
        return b"\x01" + pack(">I", len(encoded) // 2) + encoded

    if not isinstance(body.get("value"), str):
        raise ValueError("ORIGINAL_REQUEST_INTENT_MISMATCH")
    digest = sha256(b"\x00\x01")
    digest.update(text("CONFIG_UPSERT"))
    for field in ("app", "env", "key", "value", "description"):
        digest.update(text(body.get(field)))
    digest.update(b"\x04" + pack(">q", body["expectedVersion"]))
    digest.update(text(body.get("operator")))
    digest.update(text(body.get("reason")))
    return digest.hexdigest()


def _write_once(path, value):
    with path.open("xb") as file:
        file.write(canonical(value) + b"\n")
        file.flush()
        os.fsync(file.fileno())


class SaveFlow:
    """The operator assigns one case directory to a pinned request before dispatch."""

    def __init__(self, directory: Path, intent_sha256: str, request_sha256: str):
        self.directory = directory.resolve(strict=True)
        self._intent_doc = _intent(_pinned(self.directory / "intent.json", intent_sha256))
        self._request = _pinned_bytes(self.directory / "original-request.json", request_sha256)
        body = strict(self._request)
        operation = self._intent_doc["operation"]
        if (not isinstance(body, dict) or any(body.get(field) != operation[field] for field in ("app", "env", "key"))
                or type(body.get("expectedVersion")) is not int
                or body["expectedVersion"] != self._intent_doc["before"]["version"]):
            raise ValueError("ORIGINAL_REQUEST_SCOPE_MISMATCH")
        if _write_intent_sha256(body) != operation["intentSha256"]:
            raise ValueError("ORIGINAL_REQUEST_INTENT_MISMATCH")
        self._binding = {"requestNumber": operation["number"], "intentSha256": intent_sha256,
                         "requestBodySha256": request_sha256}
        self.claim = self.directory / "dispatch-claim.json"
        self.delivery = self.directory / "delivery.json"

    def _state(self):
        if not os.path.lexists(self.claim):
            # A remaining reply record is enough to rule out a fresh send.
            return UNKNOWN if os.path.lexists(self.delivery) else READY
        try:
            expected = self._binding | {"proposal": proposal_for(self._observation(READY), SAVE)}
            with self.claim.open("rb") as file:
                raw = file.read(MAX_MESSAGE + 1)
            if len(raw) > MAX_MESSAGE or strict(raw) != expected:
                return UNKNOWN
            with self.delivery.open("rb") as file:
                raw = file.read(MAX_MESSAGE + 1)
            if len(raw) <= MAX_MESSAGE:
                saved = strict(raw)
                status = saved.get("httpStatus") if isinstance(saved, dict) else None
                if (type(status) is int and 100 <= status <= 599
                        and saved == self._binding | {"state": REPLIED, "httpStatus": status}):
                    return REPLIED
        except (OSError, ValueError, RecursionError):
            pass
        return UNKNOWN

    def _observation(self, state):
        return {"requestNumber": self._binding["requestNumber"], "intentSha256": self._binding["intentSha256"],
                "operation": "CONFIG_UPSERT", "state": state}

    def observation(self):
        return self._observation(self._state())

    def submit(self, proposal: dict, send: Callable[[str, bytes], int]):
        """A durable claim is consumed before calling the authorized transport."""
        view = self.observation()
        action = proposal.get("action") if isinstance(proposal, dict) else None
        if action not in ACTIONS or proposal != proposal_for(view, action):
            return {"decision": "REFUSED", "reason": "PROPOSAL_BINDING"}
        if view["state"] != READY:
            reason = "UNKNOWN_PENDING" if view["state"] == UNKNOWN else "SAVE_ALREADY_DISPATCHED"
            return {"decision": "REFUSED", "reason": reason}
        if action != SAVE:
            return {"decision": "REFUSED", "reason": "INITIAL_SAVE_REQUIRED"}
        try:
            _write_once(self.claim, self._binding | {"proposal": proposal})
        except FileExistsError:
            return {"decision": "REFUSED", "reason": "SAVE_ALREADY_DISPATCHED"}

        try:
            status = send(self._binding["requestNumber"], self._request)
        except OSError:
            outcome = {"state": UNKNOWN, "httpStatus": None}
        else:
            if type(status) is not int or not 100 <= status <= 599:
                raise ValueError("INVALID_TRANSPORT_STATUS")
            outcome = {"state": REPLIED, "httpStatus": status}
        _write_once(self.delivery, self._binding | outcome)
        return {"decision": "DISPATCHED", **outcome}

    def reconcile(self, snapshot_sha256: str | None = None):
        """Independently judge the operation from an optional trusted readback."""
        if self._state() == READY:
            raise ValueError("SAVE_NOT_DISPATCHED")
        snapshot = None
        if snapshot_sha256 is not None:
            try:
                snapshot = _pinned(self.directory / "snapshot.json", snapshot_sha256)
            except OSError:
                pass
            else:
                if snapshot is None:
                    raise ValueError("MALFORMED_EVIDENCE")
        return inspect_save(self._intent_doc, snapshot)


def _sdk_message(raw):
    if len(raw) > MAX_MESSAGE:
        raise ValueError("SDK_INPUT_TOO_LARGE")
    message = strict(raw)
    if not isinstance(message, dict) or message.keys() != {"view", "action"} or message["action"] not in ACTIONS:
        raise ValueError("SDK_PROPOSAL_INPUT")
    view = message["view"]
    if (not isinstance(view, dict)
            or view.keys() != {"requestNumber", "intentSha256", "operation", "state"}
            or not isinstance(view["requestNumber"], str) or not re.fullmatch(NUMBER, view["requestNumber"])
            or not isinstance(view["intentSha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", view["intentSha256"])
            or view["operation"] != "CONFIG_UPSERT" or view["state"] not in STATES):
        raise ValueError("SDK_OBSERVATION_INPUT")
    return view, message["action"]


def _inspect_operation(directory, intent_pin, request_pin, snapshot_pin):
    try:
        flow = SaveFlow(directory, intent_pin, request_pin)
        view = flow.observation()
        evidence = ({"status": "NEEDS_REVIEW", "reason": "SAVE_NOT_DISPATCHED"}
                    if view["state"] == READY else flow.reconcile(snapshot_pin))
        return {"requestNumber": view["requestNumber"], "dispatchState": view["state"], "evidence": evidence}
    except InvalidEvidence as error:
        reason = str(error)
    except OSError:
        reason = "OPERATION_RECORD_UNAVAILABLE"
    except (ValueError, RecursionError) as error:
        known = {"ORIGINAL_REQUEST_SCOPE_MISMATCH", "ORIGINAL_REQUEST_INTENT_MISMATCH"}
        reason = str(error) if str(error) in known else "MALFORMED_EVIDENCE"
    return {"evidence": {"status": "REJECTED", "reason": reason}}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Record ConfigCenter proposals or inspect a saved operation.")
    parser.add_argument("output", type=Path, help="SDK or operation directory under the repository's .local")
    parser.add_argument("--inspect", action="store_true", help="read a saved operation and check its evidence")
    parser.add_argument("--intent-sha256", type=str.lower, help="trusted fingerprint of the original intent")
    parser.add_argument("--request-sha256", type=str.lower, help="trusted fingerprint of the original request")
    parser.add_argument("--snapshot-sha256", type=str.lower, help="trusted fingerprint of the read-only snapshot")
    args = parser.parse_args(argv)
    base = (ROOT / ".local").absolute()
    output = args.output.resolve()
    if base != base.resolve() or not output.is_relative_to(base) or output == base:
        parser.error("output must be under the repository's .local directory")
    if args.inspect:
        if args.intent_sha256 is None or args.request_sha256 is None:
            parser.error("--inspect requires --intent-sha256 and --request-sha256")
        result = _inspect_operation(output, args.intent_sha256, args.request_sha256, args.snapshot_sha256)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return EXIT[result["evidence"]["status"]]
    if any(pin is not None for pin in (args.intent_sha256, args.request_sha256, args.snapshot_sha256)):
        parser.error("evidence fingerprints require --inspect")
    try:
        locked = timeout_jiuwen.environment()
        with timeout_jiuwen.driver(output) as framework:
            print(json.dumps({"status": "READY", "sdk": locked}), flush=True)
            for raw in iter(lambda: sys.stdin.buffer.readline(MAX_MESSAGE + 1), b""):
                view, action = _sdk_message(raw)
                trace = framework.propose(view, proposal_for(view, action))
                print(json.dumps(trace, ensure_ascii=True), flush=True)
    except (OSError, ValueError, RecursionError) as error:
        # Do not include filenames, SDK payloads, or native errors in the command output.
        print(f"ConfigCenter proposal worker stopped ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
