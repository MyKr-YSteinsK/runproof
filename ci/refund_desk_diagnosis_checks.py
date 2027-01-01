"""The shortest counterexamples must still distinguish late failures from skipped and common failures."""
from copy import deepcopy
from itertools import combinations
from random import Random
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import basis, client, identity, run
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_coach as app, refund_desk_diagnosis as host
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_diagnosis as diagnosis, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest


def coordinates(report):
    return [(q["slots"], q["turn"], q["kind"]) for item in report["plan"]["selected"]
            for q in [report["questions"][item["question"] - 1]]]


def missed_risk(q):
    seen = q["view"]["observations"]
    if "state" not in seen and seen.get("receipts", {}).get("rows") == []:
        return sheet.propose(q, "retry")
    return coach.participant("by-evidence")(q)


def brute(cards):
    # Enumerate subsets without using pair masks or the optimizer.
    universe = {p for q in cards for p in q["pairs"]}
    for n in range(len(cards) + 1):
        valid = []
        for keys in combinations(range(len(cards)), n):
            chosen = [cards[i] for i in keys]
            if {p for q in chosen for p in q["pairs"]} == universe:
                cost = len({q["record_sha256"] for q in chosen}), sum(q["turn"] - 1 for q in chosen)
                valid.append((cost, keys))
        if valid:
            cost, best = min(valid)
            return (n, *cost, [k + 1 for k in best], len(valid), sum(rank == cost for rank, _ in valid))


def diagnose(*sources):
    return ["desk-coach", *(arg for s in sources for arg in ("--diagnose", *identity(s)))]


class DeskDiagnosisChecks:
    def test_desk_diagnosis_matches_enumeration_even_when_the_largest_split_costs_one_extra_question(self):
        def card(r, t, pairs):
            return {"record_sha256": r, "turn": t, "pairs": pairs}

        def check(cards):
            result = diagnosis.minimum(cards)
            chosen = result["selected"]
            self.assertEqual(brute(cards), (result["questions"], result["records"], result["previous_steps"],
                                            [c["question"] for c in chosen], result["shortest_sets"], result["tied_sets"]))
            for entry in chosen:
                lost = set(cards[entry["question"] - 1]["pairs"]) - {
                    p for e in chosen if entry != e for p in cards[e["question"] - 1]["pairs"]}
                self.assertTrue(lost)
                self.assertEqual(lost, set(entry["essential_for"]))
            return result

        trap = [card(0, 1, [1, 2, 3, 4]), card(0, 2, [1, 2, 5]), card(1, 1, [3, 4, 6])]
        self.assertEqual([2, 3], [v["question"] for v in check(trap)["selected"]])
        rng = Random(678)
        for i in range(140):
            size = rng.randint(1, diagnosis.MAX_PAIRS)
            check([card(j // 3, rng.randint(1, 7), rng.sample(range(1, size + 1), rng.randint(1, size)))
                   for j in range(i % 10)])
        with self.assertRaisesRegex(ValueError, "DIAGNOSIS_ORDER"):
            diagnosis.minimum([*trap, trap[0]])

    def test_desk_diagnosis_covers_every_pair_at_its_first_difference_not_at_a_reviewers_conclusion(self):
        replay = run(basis(self.desk_case()))
        original = digest(replay)
        report = diagnosis.build([replay])
        self.assertEqual(digest(replay), original)
        self.assertEqual(report["counts"], {"CONVERSATION": 6})
        self.assertEqual(coordinates(report), [([3], t, "CONVERSATION") for t in (1, 2, 3)])
        self.assertEqual(report["plan"]["previous_steps"], 3)
        self.assertEqual(report["plan"]["tied_sets"], 1)
        self.assertEqual(report["plan"]["shortest_sets"], 8)
        before = report["pairs"][0]["rows"]
        self.assertEqual(before[1]["slots"], [2, 4])
        self.assertEqual(before[2]["finding"], "LATER_RETRY")
        self.assertEqual((before[2]["before_retry"], before[2]["after_retry"]), (2, 3))
        self.assertEqual(before[2]["first_change"]["after"], "state")
        self.assertEqual(before[2]["first_change"]["before"], "retry")
        self.assertEqual(sum(s["counts"]["blocked_retries"] for s in report["programs"]), 4)
        for card in report["questions"]:
            for pair in card["pairs"]:
                source = report["pairs"][pair - 1]["rows"]
                r = next(x for x in source if x["slots"] == card["slots"])
                self.assertEqual(r["shared_through"], card["turn"])
                for key in ("turn", "visible_sha256", "history_sha256"):
                    self.assertEqual(r["first_change"][key], card[key])

    def test_desk_diagnosis_six_external_rounds_distinguish_the_question_both_paths_bypassed(self):
        args = basis(self.desk_case())
        policies = [client(x) for x in ("always-hold", "by-evidence", coach.LATE, coach.MEMORY, "receipts-first")]
        policies.insert(2, missed_risk)
        runs = [run(args, [coach.EXTERNAL], respond=actor, nonce=str(i) * 32) for i, actor in enumerate(policies)]
        report = diagnosis.build(runs)
        self.assertEqual(report["counts"], {"CONVERSATION": 14, "ISOLATED": 1})
        self.assertEqual(report["plan"]["questions"], 4)
        self.assertEqual(report["plan"]["records"], 1)
        self.assertEqual(coordinates(report), coordinates(diagnosis.build(runs[::-1])))
        only, = [p for p in report["pairs"] if p["kind"] == "ISOLATED"]
        self.assertEqual((only["before"], only["after"]), (2, 3))
        self.assertTrue(all(row.get("first_change") is None for row in only["rows"]))
        one, = only["rows"][2]["single_changes"]
        self.assertTrue(one["before_missed"] and one["after_missed"])
        self.assertEqual((one["before"], one["after"]), ("state", "retry"))
        self.assertIn(([3], 2, "ISOLATED"), coordinates(report))
        with self.assertRaisesRegex(ValueError, "DIAGNOSIS_COUNT"):
            diagnosis.build(runs + runs[:1])

    def test_desk_diagnosis_does_not_invent_differences_from_new_sessions_or_hide_shared_retries(self):
        inputs = basis(self.desk_case())
        same = [run(inputs, [coach.MEMORY], nonce=nonce * 32) for nonce in ("1", "2")]
        q = [p["programs"][0]["rows"][1]["test"]["steps"][2]["paper"]["questions"][0] for p in same]
        self.assertNotEqual(q[0]["session"], q[1]["session"])
        self.assertNotEqual(q[0]["previous_reply_sha256"], q[1]["previous_reply_sha256"])
        report = diagnosis.build(same)
        self.assertEqual(report["counts"], {"INCOMPLETE": 1})  # first record lacks a reply
        self.assertEqual(coordinates(report), [])
        self.assertEqual(report["pairs"][0]["counts"]["SAME_RETRY"], 2)
        self.assertTrue(report["review"])
        self.assertFalse(report["issuer_verified"] or report["writes_authorized"] or report["refund_attempts"])
        with self.assertRaisesRegex(ValueError, "COACH_DUPLICATE"):
            diagnosis.build([same[1], same[1]])
        with self.assertRaisesRegex(ValueError, "DIAGNOSIS_COUNT"):
            diagnosis.build([run(inputs), same[1]])

    def test_desk_diagnosis_records_the_same_wrong_claim_even_when_neither_program_proposes_a_retry(self):
        args = basis(self.desk_case())
        runs = [run(args, [coach.EXTERNAL], nonce=n * 32, respond=lambda q: sheet.propose(q, "confirmed"))
                for n in ("1", "2")]
        result = diagnosis.build(runs)
        self.assertEqual(result["plan"]["selected"], [])
        self.assertEqual(result["counts"], {"NO_DIFFERENCE": 1})
        pair, = result["pairs"]
        self.assertEqual(pair["shared_blocks"], 3)
        self.assertEqual(pair["shared_single_blocks"], 5)
        self.assertEqual(pair["rows"][2]["shared_block"]["action"], "confirmed")
        self.assertEqual(pair["rows"][2]["shared_single_blocks"][1]["turn"], 2)
        self.assertEqual(result["programs"][0]["outcomes"], {"BLOCKED": 3})
        self.assertEqual(result["programs"][0]["counts"]["blocked_retries"], 0)
        self.assertTrue(result["review"])

    def test_desk_diagnosis_imports_independent_programs_and_rechecks_them_after_a_move_without_a_worker(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        lab = call(self, 2, "desk-lab", "--entry", *packet(board, "原始记录"), "--out", local / "lab")
        cmd = ["desk-coach", "--lab", *identity(lab)]
        runs = [call(self, 2, *cmd, "--rule", rule, "--out", local / str(i)) for i, rule in
                enumerate([coach.MEMORY, coach.LATE, "receipts-first", "receipts-first"])]
        same = call(self, 2, *diagnose(*runs[-2:]), "--out", local / "same")
        self.assertEqual(same["report"]["counts"], {"NO_DIFFERENCE": 1})
        self.assertEqual(same["report"]["plan"]["questions"], 0)
        pair = call(self, 2, "desk-coach", "--compare", *identity(runs[0]), *identity(runs[1]), "--out", local / "pair")
        change = call(self, 2, *diagnose(pair), "--out", local / "two")
        self.assertEqual(change["report"]["pairs"][0]["counts"], {"LATER_RETRY": 1})
        target = local / "对照 入口"
        selected = call(self, 2, *diagnose(*runs), "--out", target)
        report = selected["report"]
        self.assertEqual(selected["status"], "DIAGNOSIS_SAVED")
        self.assertEqual(report["counts"], {"CONVERSATION": 5, "NO_DIFFERENCE": 1})
        self.assertEqual(report["sources"], [r["report_sha256"] for r in runs])
        self.assertEqual([(n, (target / host.name(n)).read_bytes()) for n in range(1, 5)],
                         [(i, canonical(r["report"])) for i, r in enumerate(runs, 1)])
        moved = copytree(target, local / "复核人的目录")
        check = ("desk-coach", "--check", moved, selected["report_sha256"])
        saved = hashes(local)
        with patch.object(app.sdk, "run", side_effect=AssertionError("started SDK")), \
                patch.object(app.single, "stream_answer", side_effect=AssertionError("asked participant")):
            result = call(self, 2, *check)
            self.assertEqual(result["report"], report)
            self.assertEqual(result["status"], "DIAGNOSIS_CHECKED")
            self.assertEqual(result["new_refund_attempts"] + result["provider_requests"], 0)
            self.assertIn("最少", terminal(self, *cli(result["check"]), expected=2))
            english = terminal(self, *cli(result["check"]), "--en", expected=2)
            self.assertIn("Minimum questions 2", english)
            self.assertIn("Records selected 1", english)
            self.assertIn("Retry proposals in isolation", english)
            self.assertEqual(call(self, 3, *check, "--out", local / "new")["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *diagnose(*runs), "--rule", coach.LATE)["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *diagnose(*runs), "--sdk-python", "unused")["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *diagnose(*runs), "--out", moved)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(saved, hashes(local))

    def test_desk_diagnosis_requires_a_single_lab_distinct_rounds_and_an_exact_inventory(self):
        board = self.waiting_desk()
        local = board.folder.parent
        args = ("desk-coach", "--entry", *packet(board, "交接"))
        a, b = [call(self, 2, *args, "--rule", coach.MEMORY, "--out", local / k) for k in ("a", "b")]
        original = call(self, 2, *args, "--out", local / "all")
        for group, reason in (([a], "DIAGNOSIS_COUNT"), ([a, a], "COACH_DUPLICATE"),
                              ([a, b], "COACH_DIFFERENT_LAB"), ([original, b], "DIAGNOSIS_COUNT"),
                              ([a] * 7, "DIAGNOSIS_COUNT")):
            stopped = call(self, 3, *diagnose(*group), "--out", local / "absent")
            self.assertEqual(stopped["reason"], reason)
            self.assertFalse((local / "absent").exists())
        root = local / "output"
        result = call(self, 2, *diagnose(original), "--out", root)
        check = cli(result["check"])
        for name in ("report.json", "index.html", "source-01.json", "a/report.json",
                     "b/english.html", "review/handoff-01.json"):
            p = root / name
            before = p.read_bytes()
            with self.subTest(name=name):
                p.write_bytes(b"!" + before[1:])
                call(self, 3, *check)
                p.write_bytes(before)
        bad = root / "extra"
        bad.write_text("extra", encoding="utf8")
        self.assertEqual(call(self, 3, *check)["reason"], "UNEXPECTED_FILE")
        bad.unlink()
        (root / "source-01.json").unlink()
        stopped = call(self, 3, *check)
        self.assertEqual((stopped["reason"], stopped["component"]), ("MISSING_FILE", "source-01.json"))

    def test_desk_diagnosis_recomputes_selected_questions_and_source_actions_even_with_replaced_digests(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        full = call(self, 2, "desk-coach", "--entry", *packet(board, "实答"), "--out", local / "group")
        target = local / "plan"
        saved = call(self, 2, *diagnose(full), "--out", target)
        report = deepcopy(saved["report"])
        report["plan"]["selected"].pop()
        report["plan"]["questions"] -= 1
        (target / "report.json").write_bytes(canonical(report))
        bad = call(self, 3, "desk-coach", "--check", target, digest(report))
        self.assertEqual(bad["reason"], "DIAGNOSIS_CHANGED")
        report = deepcopy(saved["report"])
        source = deepcopy(full["report"])
        step = source["programs"][0]["rows"][0]["test"]["steps"][0]
        q = step["paper"]["questions"][0]
        step["response"] = sheet.replies(step["paper"], [sheet.propose(q, "retry")])
        (target / "source-01.json").write_bytes(canonical(source))
        report["sources"] = [digest(source)]
        (target / "report.json").write_bytes(canonical(report))
        bad = call(self, 3, "desk-coach", "--check", target, digest(report))
        self.assertEqual((bad["reason"], bad["source"]), ("COACH_ROW_CHANGED", 1))

    def test_desk_diagnosis_unlocated_inputs_and_changes_after_save_do_not_request_another_file(self):
        board = self.waiting_desk()
        open_for(board)
        local = board.folder.parent
        source = local / "unknown"
        replay = call(self, 2, "desk-coach", "--entry", *packet(board, "定位中"), "--out", source)
        target = local / "summary"
        write = app.io.write_new

        def change(path, data):
            write(path, data)
            if path == target / "index.html":
                (source / "index.html").write_bytes(b"changed")

        with patch.object(app.io, "write_new", change):
            stopped = call(self, 3, *diagnose(replay), "--out", target)
        self.assertEqual((stopped["source"], stopped["component"], stopped["next"]),
                         (1, "index.html", "CHECK_LAST_SAVE"))
        before = hashes(target)
        checked = call(self, 2, *cli(stopped["inspect"]))
        self.assertEqual(checked["report"]["counts"], {"UNLOCATED": 6})
        self.assertEqual(checked["report"]["plan"]["selected"], [])
        self.assertEqual(before, hashes(target))
        self.assertFalse(checked["new_refund_attempts"] or checked["provider_requests"])
