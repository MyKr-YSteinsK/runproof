"""Independently check the saved competition scenarios from one command."""

import argparse
from pathlib import Path
import re
import sqlite3
import sys

from demo import config_save_comparison, openjiuwen_score
from demo.openjiuwen_score import Once, REFUND_SUMMARY
from integrations.config_center.save_evidence import SUMMARY
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


def verify_scenarios(folder, expected_report, config=None, *, diagnose=False):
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
        result["configcenter"] = config_save_comparison.verify_folder(*config, diagnose=diagnose)
        if result["configcenter"]["status"] == "REJECTED":
            result.update(status="REJECTED", failed_scenario="configcenter")
    return result


def print_summary(result, locale):
    if result["openjiuwen"]["status"] == "OPENJIUWEN_FOLDER_CHECKED":
        openjiuwen_score.print_summary(result["openjiuwen"], locale, pinned=True)
    config = result.get("configcenter")
    if config is not None and config["status"] == "CONFIGCENTER_COMPARISON_CHECKED":
        for row in config["cases"]:
            message = SUMMARY[locale][row["status"]]
            if row["status"] == "NEEDS_REVIEW":
                prefix = "转人工复核。" if locale == "zh-CN" else "Human review required. "
                message = prefix + message
            print(f"ConfigCenter · {row['requestNumber']} · {message}", file=sys.stderr)
    if config is not None:
        config_save_comparison.print_diagnostics(config, locale)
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
    parser.add_argument("--expect-report-sha256", action=Once, required=True, help="trusted content SHA-256 of the openJiuwen report")
    parser.add_argument("--config", action=Once, type=Path, help="received comparison directory for the optional ConfigCenter scenario")
    parser.add_argument("--expect-config-index-sha256", action=Once, help="trusted byte SHA-256 of ConfigCenter comparison.json")
    parser.add_argument("--summary", action=Once, choices=tuple(REFUND_SUMMARY), help="print verified dispositions to stderr")
    replay = parser.add_mutually_exclusive_group()
    replay.add_argument("--diagnose", action="store_true",
                        help="check all registered ConfigCenter inputs and compare targets after verifying the refund")
    replay.add_argument("--save-replay", action=Once, type=Path, help="write a new offline decision replay under .local")
    replay.add_argument("--verify-replay", action=Once, type=Path, help="recompute and compare an existing offline replay")
    replay.add_argument("--save-questions", action=Once, type=Path, help="save only the observations known at decision time under .local")
    replay.add_argument("--check-questions", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                        help="check the received questions against both original scenarios")
    parser.add_argument("--advice", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="check one to three peer replies (one --advice per file, 2 for differences, 3 for invalid input)")
    parser.add_argument("--regression-from", action=Once, nargs=2, metavar=("HTML", "SHA256"),
                        help="score one new --advice against the same questions and trace errors from an ordered report")
    for role in ("baseline", "candidate", "retest"):
        parser.add_argument("--" + role, nargs=2, action=Once, metavar=("FILE", "SHA256"),
                            help=("apply a third reply to a verified version pair" if role == "retest"
                                  else f"{role} reply for a version comparison (baseline and candidate required)"))
    parser.add_argument("--save-review", type=Path, action=Once, help="write a new offline advice review under .local")
    replay.add_argument("--verify-review", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                        help="recompute an entire advice review from both original scenarios")
    parser.add_argument("--recover-advice", action=Once, nargs=2, metavar=("NUMBER", "FILE"),
                        help="after --verify-review, restore original 1, 2 or 3 to a new file under .local")
    args = parser.parse_args(argv)
    if args.regression_from and (len(args.advice or []) != 1 or args.save_review):
        parser.error("--regression-from requires one --advice and cannot write a review")
    appending = args.verify_review and args.retest
    if appending and args.recover_advice:
        parser.error("recover originals and add a retest in separate commands")
    if args.baseline or args.candidate or (args.retest and not appending):
        if not (args.baseline and args.candidate and args.check_questions) or args.advice:
            parser.error("use --baseline and --candidate with --check-questions, without --advice")
    if args.recover_advice and not args.verify_review:
        parser.error("--recover-advice requires --verify-review FILE SHA256")
    if args.save_review and not (args.advice or args.baseline or appending):
        parser.error("--save-review requires replies or a verified pair and --retest")
    if args.advice and len(args.advice) > 3:
        parser.error("provide at most three --advice files")
    if args.advice and not args.check_questions:
        parser.error("--advice requires --check-questions FILE SHA256")
    if (args.config is None) != (args.expect_config_index_sha256 is None):
        parser.error("--config and --expect-config-index-sha256 must be supplied together")
    config = None if args.config is None else (args.config, args.expect_config_index_sha256)
    if args.diagnose and config is None:
        parser.error("--diagnose requires --config and --expect-config-index-sha256")
    replay_path = args.save_replay or args.verify_replay
    packet = args.save_questions or args.check_questions or args.verify_review
    if (replay_path or packet) and config is None:
        parser.error("a decision replay requires both verified scenarios")
    result = verify_scenarios(args.folder, args.expect_report_sha256, config, diagnose=args.diagnose)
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
            if "regression" in outcome:
                from demo.decision_versions import regression_summary

                print(regression_summary(outcome, args.summary), file=sys.stderr)
        elif args.summary and outcome["status"] == "ADVICE_VERSIONS_COMPARED":
            from demo.decision_versions import summary

            print(summary(outcome, args.summary), file=sys.stderr)
        elif args.summary and outcome["status"] == decision_questions.PEERS:
            for line in decision_questions.peer_summary(outcome, args.summary):
                print(line, file=sys.stderr)
        elif args.summary and outcome["status"] == "ADVICE_COMPARED":
            shared, splits = outcome["shared_mistakes"], outcome["disagreements"]
            print(f"两份建议有 {splits} 处分歧，另有 {shared} 处相同错误。未核实来源身份。" if args.summary == "zh-CN"
                  else f"{splits} disagreements and {shared} shared mistakes. Sources not authenticated.", file=sys.stderr)
        elif args.summary:
            print(("六题文件" if args.summary == "zh-CN" else "Question file"), outcome["status"],
                  outcome.get("reason", outcome.get("sha256")), file=sys.stderr)
        if args.summary and "previous_review" in outcome:
            print("原页 SHA-256" if args.summary == "zh-CN" else "Original HTML SHA-256",
                  outcome["previous_review"]["sha256"], file=sys.stderr)
        if args.summary and "review" in outcome:
            print("HTML SHA-256", outcome["review"]["sha256"], file=sys.stderr)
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
        if result.get("failed_scenario") == "openjiuwen":
            openjiuwen_score.print_rejection(args.folder, result["openjiuwen"]["reason"], args.summary)
        else:
            print_summary(result, args.summary)
    print(canonical(result).decode())
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
