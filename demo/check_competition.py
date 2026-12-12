"""Independently check the saved competition scenarios from one command."""

import argparse
from pathlib import Path
import re
import sqlite3
import sys

from demo import config_save_comparison, openjiuwen_score
from integrations.config_center.save_evidence import SUMMARY
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


REFUND_SUMMARY = {
    "zh-CN": "退款超时 · {sessions} 个会话，Controller 拦下 {refused_config_proposals} 次错误配置提议，退款重试 {refund_retries} 次。",
    "en-US": "Refund timeout · {sessions} sessions, {refused_config_proposals} refused configuration proposals, "
             "{refund_retries} refund retries.",
}


def verify_scenarios(folder, expected_report, config=None):
    try:
        refund = openjiuwen_score.verify_folder(folder, expected_report)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError) as error:
        reason = str(error)
        if not isinstance(error, ValueError) or not re.fullmatch(r"[A-Z_0-9]+", reason):
            reason = "UNREADABLE_EVIDENCE"
        return {"status": "REJECTED", "failed_scenario": "openjiuwen",
                "openjiuwen": {"status": "REJECTED", "reason": reason}}
    result = {"status": "COMPETITION_SCENARIOS_CHECKED", "openjiuwen": refund}
    if config is not None:
        result["configcenter"] = config_save_comparison.verify_folder(*config)
        if result["configcenter"]["status"] == "REJECTED":
            result.update(status="REJECTED", failed_scenario="configcenter")
    return result


def print_summary(result, locale):
    if result["openjiuwen"]["status"] == "OPENJIUWEN_FOLDER_CHECKED":
        print(REFUND_SUMMARY[locale].format(**result["openjiuwen"]), file=sys.stderr)
    config = result.get("configcenter")
    if config is not None and config["status"] == "CONFIGCENTER_COMPARISON_CHECKED":
        for row in config["cases"]:
            message = SUMMARY[locale][row["status"]]
            if row["status"] == "NEEDS_REVIEW":
                prefix = "转人工复核。" if locale == "zh-CN" else "Human review required. "
                message = prefix + message
            print(f"ConfigCenter · {row['requestNumber']} · {message}", file=sys.stderr)
    if result["status"] == "REJECTED":
        scene = result["failed_scenario"]
        label = {"openjiuwen": "openJiuwen", "configcenter": "ConfigCenter", "replay": "Replay"}[scene]
        problem = result[scene]["reason"]
        message = f"{label} 证据未通过复核（{problem}）。请核对原件与可信摘要。"
        if locale == "en-US":
            message = f"{label} evidence verification failed ({problem}). Check the originals and trusted digest."
        print(message, file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="openJiuwen rehearsal directory with both pages and its original run")
    parser.add_argument("--expect-report-sha256", required=True, help="trusted content SHA-256 of the openJiuwen report")
    parser.add_argument("--config", type=Path, help="received comparison directory for the optional ConfigCenter scenario")
    parser.add_argument("--expect-config-index-sha256", help="trusted byte SHA-256 of ConfigCenter comparison.json")
    parser.add_argument("--summary", choices=tuple(REFUND_SUMMARY), help="print verified dispositions to stderr")
    replay = parser.add_mutually_exclusive_group()
    replay.add_argument("--save-replay", type=Path, help="write a new offline decision replay under .local")
    replay.add_argument("--verify-replay", type=Path, help="recompute and compare an existing offline replay")
    replay.add_argument("--save-questions", type=Path, help="save only the observations known at decision time under .local")
    replay.add_argument("--check-questions", nargs=2, metavar=("FILE", "SHA256"),
                        help="check the received questions against both original scenarios")
    parser.add_argument("--advice", nargs=2, metavar=("FILE", "SHA256"),
                        help="compare a saved reply against the verified questions (2 for differences, 3 for invalid input)")
    args = parser.parse_args(argv)
    if args.advice and not args.check_questions:
        parser.error("--advice requires --check-questions FILE SHA256")
    if (args.config is None) != (args.expect_config_index_sha256 is None):
        parser.error("--config and --expect-config-index-sha256 must be supplied together")
    config = None if args.config is None else (args.config, args.expect_config_index_sha256)
    replay_path = args.save_replay or args.verify_replay
    packet = args.save_questions or args.check_questions
    if (replay_path or packet) and config is None:
        parser.error("a decision replay requires both verified scenarios")
    result = verify_scenarios(args.folder, args.expect_report_sha256, config)
    if packet:
        from demo import decision_questions

        try:
            outcome = decision_questions.handle(result, args)
        except (OSError, ValueError) as error:
            reason = str(error) if isinstance(error, ValueError) and re.fullmatch(r"[A-Z_0-9]+", str(error)) else "PACKET_UNAVAILABLE"
            outcome = {"status": "REJECTED", "reason": reason}
        if args.summary and outcome["status"] == "ADVICE_REVIEWED":
            matches = (f"{outcome['matched']} / 6 项符合当时的证据，复盘不授权写入。"
                       if args.summary == "zh-CN" else f"{outcome['matched']} / 6 supported at decision time. No write authority.")
            print(matches, file=sys.stderr)
        elif args.summary:
            print(("六题文件" if args.summary == "zh-CN" else "Question file"), outcome["status"],
                  outcome.get("reason", outcome.get("sha256")), file=sys.stderr)
        print(canonical(outcome).decode())
        if outcome["status"] == "REJECTED":
            return 3
        return 2 if outcome.get("differences") else 0
    if replay_path and result["status"] == "COMPETITION_SCENARIOS_CHECKED":
        from demo import decision_replay

        try:
            result["replay"] = decision_replay.handle(result, replay_path, [args.folder, args.config],
                                                      check=args.verify_replay is not None)
        except (OSError, ValueError) as error:
            reason = str(error) if isinstance(error, ValueError) else "REPLAY_UNAVAILABLE"
            result.update(status="REJECTED", failed_scenario="replay", replay={"status": "REJECTED", "reason": reason})
    if args.summary:
        print_summary(result, args.summary)
    print(canonical(result).decode())
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
