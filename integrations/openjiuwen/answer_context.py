"""Offline participant for one context comparison. Receives anonymous messages only, never a case path."""
import argparse
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from importlib import metadata
from pathlib import Path
import re
import sys

from . import answer_questions
from .inquiry import refund_context as protocol
from .inquiry.sources import canonical, digest, need, strict


def check_version(engine):
    if engine in ("langgraph", "pydantic-ai"):
        try:
            actual = metadata.version("pydantic-ai-slim" if engine == "pydantic-ai" else engine)
        except metadata.PackageNotFoundError:
            raise ValueError(engine.upper().replace("-", "_") + "_SDK_NOT_FOUND") from None
        need(actual == protocol.VERSIONS[engine], "CONTEXT_SDK_VERSION")


def answer(packet, engine, rule, run=None):
    """The exchange ticket is opaque to the workflow. Only history and current question go in."""
    need(engine in answer_questions.ENGINES and rule in protocol.RULES, "CONTEXT_PARTICIPANT")
    data = deepcopy(protocol.validate(packet))
    raw, version = answer_questions.dispatch(
        data, canonical(data), lambda messages: protocol.propose(messages, rule), engine, run)
    need(version == protocol.VERSIONS.get(engine), "CONTEXT_SDK_VERSION")
    result = protocol.receipt(packet, strict(raw), engine, rule)
    protocol.check(packet, result)
    return result


def exchange(reader, writer, engine, rule, audit_dir):
    need((engine == "openjiuwen") == (audit_dir is not None), "CHECK_AUDIT_DIR")
    seen, run = set(), None
    with ExitStack() as stack:
        while raw := reader.readline(protocol.MAX_FRAME + 1):
            packet = protocol.line(raw, "prompt", protocol.MAX_FRAME)
            protocol.validate(packet)
            ticket = packet["ticket"]
            need(ticket not in seen and len(seen) < protocol.MAX_CALLS, "CONTEXT_SEQUENCE")
            if not seen:
                check_version(engine)
                if engine == "openjiuwen":
                    from .review_batch import readonly_runner
                    run = stack.enter_context(readonly_runner(audit_dir))
            seen.add(ticket)
            result = answer(packet, engine, rule, run)
            output = canonical({"reply": result, "reply_sha256": digest(result)}) + b"\n"
            need(len(output) <= 4096, "CONTEXT_REPLY_SIZE")
            writer.write(output)
            writer.flush()
    need(seen, "CONTEXT_NO_REQUEST")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--engine", action=answer_questions.Once, choices=answer_questions.ENGINES, required=True)
    parser.add_argument("--rule", action=answer_questions.Once, choices=protocol.RULES, required=True)
    parser.add_argument("--audit-dir", action=answer_questions.Once, type=Path,
                        help="new directory under .local, required only for openJiuwen")
    args = parser.parse_args(argv)
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    try:
        # SDK diagnostics and the private audit must never be interpreted as a reply.
        with redirect_stdout(sys.stderr):
            exchange(reader, writer, args.engine, args.rule, args.audit_dir)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        code = str(error) if type(error) is ValueError and re.fullmatch("[A-Z0-9_]{2,72}", str(error)) else (
            "INTERRUPTED" if isinstance(error, KeyboardInterrupt) else "CONTEXT_PARTICIPANT_STOPPED")
        print(code, file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
