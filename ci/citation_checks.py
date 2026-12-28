"""One read, two literal passages per description, two independent ways to give a reason."""
from collections import Counter
from copy import deepcopy
from unittest.mock import Mock, patch

from ci.offer_checks import command, response
from community.openjiuwen import pick_evidence as holder, refund_ledger
from community.openjiuwen.examples import one_read
from demo import evidence_choice as cli
from integrations.openjiuwen.inquiry import budget, offer_citation as deck, offer_citation_replay as replay
from integrations.openjiuwen.inquiry import offer_policy, offer_run, offer_study as study, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

PROTOCOL = "d08c7c540c988ca099fe605b8e327e8713ed96a9309144b770c6424ed229a821"


def ideal(task):
    """Fixture only. The answer key is available to tests and replay scoring, never to the reader."""
    return [{"finding": key["finding"], **({"source": key["source"]} if task.cite else {"quote": key["clue"]})}
            for key in task.scene.key()]


def advice(task, items=None):
    blob = strict(response(0, task.number))
    fn = blob["choices"][0]["message"]["tool_calls"][0]["function"]
    parts = ideal(task) if items is None else items
    fn.update(name="review_notes", arguments=canonical(dict(zip("ABC", parts, strict=True))).decode())
    return canonical(blob)


def citation_record():
    answers = []
    for task in deck.tasks():
        raw = advice(task)
        meter = wire.usage_meter(raw, digest(task.payload()))
        row = offer_run.entry(task.number, task.response(raw), meter, reviewing=True)
        answers.append({**row, "rejection": None})
    return offer_run.archive(answers, cite=True)


class CitationChecks:
    def test_citation_pair_keeps_file_text_and_rotates_the_first_method(self):
        protocol, tasks = offer_run.question_set(cite=True)
        self.assertEqual((protocol, len(tasks)), (PROTOCOL, 32))
        known = {digest(t.payload()) for options in ({}, {"contrast": True}, {"review": True}, {"same_menu": True})
                 for t in offer_run.question_set(**options)[1]}
        self.assertEqual(len(known), 108)
        first, clues = Counter(), Counter()
        for a, b in zip(tasks[::2], tasks[1::2], strict=True):
            case = a.scene
            self.assertEqual(case, b.scene)
            self.assertNotEqual(a.cite, b.cite)
            first[case.language, case.clear, a.cite] += 1
            clues.update((case.language, item["source"][-1]) for item in case.key())
            self.assertEqual(a.payload()["messages"][1], b.payload()["messages"][1])
            for task in (a, b):
                body = task.payload()
                self.assertEqual(len(body["messages"]), 2)
                self.assertEqual(strict(body["messages"][1]["content"].encode()),
                                 {"need": list(offer_policy.TARGETS[case.slot]), "files": case.notes()})
                self.assertLessEqual(len(canonical(body)) + 1024, wire.INPUT)
                self.assertNotIn(digest(body), known)
                self.assertEqual(task.response(advice(task)), ideal(task))
            self.assertIsNone(a.response(advice(b)))
            self.assertIsNone(b.response(advice(a)))
        self.assertEqual(list(first.values()), [2] * 8)
        self.assertEqual(list(clues.values()), [12] * 4)
        for a, b in zip(deck.scenes()[:8], deck.scenes()[8:], strict=True):
            self.assertEqual((a.group, a.expected, b.expected), (b.group, 0, a.case.unique))
            self.assertEqual(sum(x != y for x, y in zip(a.notes(), b.notes(), strict=True)), 1)
        for flag in ("same_menu", "contrast", "review"):
            with self.assertRaisesRegex(ValueError, "UNKNOWN_PROTOCOL"):
                offer_run.question_set(cite=True, **{flag: True})

    def test_citation_requires_the_exact_source_for_each_note(self):
        notes = ["本次 | 全部", "Next | Other"]
        got = [{"finding": "fits", "source": "A1"}, {"finding": "other_event", "source": "B2"}]
        resolved = holder.resolve_citations(notes, got)
        self.assertEqual([row["quote"] for row in resolved], ["本次", "Other"])
        for bad in ("", "A |", "A|B", " | B", "A |  B", "A | B ", "A | B|C", "A | B | C",
                    "A | !", "A | " + "x" * 65, "A | B\n", "A | B\u202e"):
            with self.assertRaisesRegex(ValueError, "REVIEW_PARTS"):
                holder.passages([bad, notes[1]])
        for n in range(2, 17):
            many = [f"说法 {i} | Note {i}" for i in range(n)]
            marks = [{"finding": "unknown", "source": chr(65 + i) + "2"} for i in range(n)]
            self.assertEqual(holder.resolve_citations(many, marks)[-1]["quote"], f"Note {n - 1}")
        for bad in (got[:1], got[::-1], [*got, got[1]], [None] * 2, [got[0] | {"quote": "本次"}, got[1]]):
            with self.assertRaises(ValueError):
                holder.resolve_citations(notes, bad)
        for key in ("", "a1", "A0", "A3", "A01", "Ａ1", "B1", "A1 ", "A1\0", "../A1", True, None, 1, {}):
            with self.assertRaisesRegex(ValueError, "REVIEW_SOURCE"):
                holder.resolve_citations(notes, [got[0] | {"source": key}, got[1]])

    def test_citation_rejects_other_protocols_menus_and_files_before_opening_anything(self):
        task = next(t for t in deck.tasks() if t.cite and t.scene.clear)
        notes, slot = task.scene.notes(), task.scene.slot
        scope, _ = study.start(slot, study.ORIGINALS[slot])
        policy = {"require_review": True, "cite": True}
        question = holder.offer(*scope, notes, **policy)
        answer = {"position": task.scene.expected, "question_sha256": digest(question)}
        record = {"items": ideal(task), "question_sha256": digest(question)}
        fetch = Mock(return_value=study.ORIGINALS[slot])
        self.assertNotEqual(question, holder.offer(*scope, notes, require_review=True))
        with self.assertRaisesRegex(ValueError, "CHOICE_POLICY"):
            holder.offer(*scope, notes, cite=True)
        for text, options in ((notes[::-1], policy), (notes, {"require_review": True}),
                              ([notes[0] + "X", *notes[1:]], policy)):
            with self.assertRaisesRegex(ValueError, "STALE_SELECTION"):
                holder.pick(*scope, text, answer, fetch, review=record, **options)
        for source in ("B1", "A3", None):
            bad = deepcopy(record)
            bad["items"][0]["source"] = source
            with self.assertRaisesRegex(ValueError, "REVIEW_SOURCE"):
                holder.pick(*scope, notes, answer, fetch, review=bad, **policy)
        for pos in set(range(4)) - {task.scene.expected}:
            result = holder.pick(*scope, notes, answer | {"position": pos}, fetch, review=record, **policy)
            self.assertEqual((result["status"], result["reads"]), ("SKIPPED", 0))
        fetch.assert_not_called()
        accepted = holder.pick(*scope, notes, answer, fetch, review=record, **policy)
        self.assertEqual((accepted["status"], accepted["reads"]), ("MATCH", 1))
        self.assertEqual(accepted["citations"][0]["source"], task.scene.key()[0]["source"])
        fetch.assert_called_once_with(task.scene.expected)
        self.assertEqual(one_read.cited()["another_note"]["reads"], 0)

    def test_citation_rejections_bind_one_coarse_code_and_no_prose(self):
        task = deck.tasks()[0]
        invalid = ideal(task)
        invalid[0]["source"] = "B1"
        raw = advice(task, invalid)
        self.assertIsNone(task.response(raw))
        self.assertEqual(offer_run.invalid_reason(task, raw), "REVIEW_SOURCE")
        self.assertEqual(offer_run.invalid_reason(task, b"x"), "TOOL_REPLY")
        saved = citation_record()
        row = saved["answers"][0]
        row.update(items=None, rejection="REVIEW_SOURCE")
        self.assertEqual(offer_run.archive(saved["answers"], cite=True), saved)
        for update in ({"rejection": None}, {"rejection": "untrusted prose"}, {"rejection": "REVIEW_QUOTE"},
                       {"items": ideal(task)}, {"items": invalid}, {"extra": 1}):
            with self.assertRaises(ValueError):
                offer_run.check_entry(row | update, task)
        with refund_ledger.verified_batch():
            report = replay.evaluate(saved)
        self.assertEqual(report["grounding"]["source"]["rejections"], {"REVIEW_SOURCE": 1})
        self.assertEqual(report["totals"]["source"]["invalid"], 1)
        self.assertEqual(report["totals"]["source"]["deferred"], 7)
        self.assertEqual(report["totals"]["quote"]["pairs"], 8)

    def test_citation_annotations_never_choose_or_repair_an_answer(self):
        a = deck.scenes()[0]
        b = deck.scenes()[8]
        with refund_ledger.verified_batch():
            context, before = study.start(a.slot, study.ORIGINALS[a.slot])
            controls = replay.controls(a, context, before)["cases"]
            self.assertEqual([c["mark"] for c in controls], [{"clue": True, "label": False},
                                                            {"clue": False, "label": False}])
            self.assertTrue(all(c["result"]["status"] == "WRONG_FILE" for c in controls))
            case = next(t for t in deck.tasks() if t.scene == b and t.cite)
            items = ideal(case)
            items[0]["source"] = "A2"
            with patch.object(deck.Scene, "key", side_effect=AssertionError):
                row = replay.review(b, "source", items)
                result = replay.attempt(replay.Deposit(b, 0), context, before, b.expected, "source", items)
            self.assertEqual(row["supported"], b.expected)
            self.assertEqual((result["status"], result["reads"], result["missing"]), ("WRONG_FILE", 1, 1))
            self.assertEqual(replay.marks(b, row["resolved"])[0], {"label": True, "clue": False})

    def test_citation_batch_remembers_only_the_reason_for_an_invalid_answer(self):
        tasks = deck.tasks()[:2]
        policy = {"days_fen": {budget.today(): 47}, "total_fen": 47, "floor_fen": 900,
                  "rates_nano": list(budget.RATES)}
        pin = budget.initialize(policy, self.root)
        calls, batch = [], budget.batch

        def send(body, callback):
            task = tasks[len(calls)]
            self.assertEqual(body, canonical(task.payload()))
            calls.append(task.number)
            callback("POST_WRITTEN", {})
            callback("HTTP_RESPONSE", {"status": 200})
            items = ideal(task)
            items[0]["source" if task.cite else "quote"] = "do not retain"
            return advice(task, items)

        def offline(*args):
            return batch(*args, sender=send, root=self.root, balance=lambda: 10 * budget.CNY)

        folder = self.root / ".local" / "results"
        with patch.object(cli.files, "ROOT", self.root), patch.object(budget, "batch", offline):
            args = ("live", "--cite", "--budget-pin", pin, "--protocol-sha256", PROTOCOL,
                    "--first", 1, "--max-requests", 2, "--out")
            result = command(self, 0, *args, folder)
            self.assertEqual(command(self, 3, *args, folder.parent / "repeat")["reason"], "ALREADY_ASKED")
        self.assertEqual(calls, [1, 2])
        self.assertEqual([r["reason"] for r in result["rejections"]], ["REVIEW_SOURCE", "REVIEW_QUOTE"])
        for task in tasks:
            raw = (folder / f"{task.number:02}.json").read_bytes()
            self.assertNotIn(b"do not retain", raw)
            self.assertIsNone(strict(raw)["items"])
            offer_run.check_entry(strict(raw), task)

    def test_citation_rebuild_retains_the_missed_files_and_incorrect_findings(self):
        with refund_ledger.verified_batch():
            saved = cli.evidence_practice.record(None, cite=True)
            report = replay.evaluate(saved)
            with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
                replay.evaluate(saved, dispatch=lambda _: [])
        self.assertEqual(digest(report), "6bf7827db75a051e836541a8f09692e26d389057d7b378a0ec0d66abf67d2b6b")
        self.assertEqual([row["number"] for row in report["rows"]
                          if row["choices"]["source"]["outcome"] == "missed"], [10, 11])
        for name, expected in {"quote": (8, 8, 8, 0), "source": (6, 8, 6, 2), "overlap": (5, 2, 0, 16),
                               "overlap_quote": (5, 8, 5, 3), "overlap_source": (3, 8, 3, 5)}.items():
            stats = report["totals"][name]
            self.assertEqual((stats["matched"], stats["deferred"], stats["pairs"], stats["costs"]["2"]), expected)
        for method, expected in {"quote": (47, 48, 47, 15), "source": (45, 46, 44, 12)}.items():
            marks = report["grounding"][method]
            self.assertEqual(tuple(marks[k] for k in ("labels", "clues", "both", "complete")), expected)
        self.assertEqual(sum(len(r["worlds"]) for r in report["rows"]), 40)
        for bad in (saved["answers"][::-1], saved["answers"][:-1], saved["answers"][:-1] + saved["answers"][:1]):
            with self.assertRaises(ValueError):
                offer_run.archive(bad, cite=True)

    def test_citation_same_result_cannot_stand_in_for_a_different_question_or_personal_choice(self):
        app = cli.evidence_practice
        with refund_ledger.verified_batch():
            report = replay.evaluate(citation_record())
            row = report["rows"][0]
            stamp = digest([digest(report), row["readings"]["quote"]["wire"], row["readings"]["source"]["wire"],
                            "hold", "off", 0])
            base = dict(schema=replay.RECEIPT, report_sha256=digest(report), number=1, at=0, method="off",
                        proposal="hold", reason="UNREVIEWED", outcome="deferred", result=row["worlds"][-1]["options"][0],
                        marked_clue=None, marks=[], selection_sha256=stamp)
            self.assertEqual(app.check_choice(canonical(base), report)["reads"], 0)
            for change in ({"number": 5}, {"at": 1}, {"method": "source"}, {"proposal": "A1"},
                           {"number": True}, {"outcome": "matched"}, {"marked_clue": False}, {"marks": [True]},
                           {"reason": "NO_PROPOSAL"}, {"result": base["result"] | {"reads": False}},
                           {"selection_sha256": "0" * 64}, {"report_sha256": "0" * 64}, {"other": 1}):
                with self.assertRaises(ValueError):
                    app.check_choice(canonical(base | change), report)
            with self.assertRaisesRegex(ValueError, "OTHER_SELECTION"):
                app.check_choice(canonical(base | {"number": 5}), report)

    def test_citation_full_folder_and_single_download_are_independently_checkable(self):
        with patch.object(cli.files, "ROOT", self.root), patch.object(budget, "batch", side_effect=AssertionError):
            path = self.root / ".local" / "trial"
            result = command(self, 2, "practice", "--cite", "--out", path, "--json")
            pin = result["report_sha256"]
            self.assertEqual((result["provider_requests"], result["sdk_calls"]), (0, 0))
            row = strict((path / "report.json").read_bytes())["rows"][9]
            reviews = row["readings"]
            stamp = digest([pin, reviews["quote"]["wire"], reviews["source"]["wire"], "C1", "source", 3])
            item = dict(schema=replay.RECEIPT, number=10, at=3, reason="COMPETING_CLAIMS", proposal="C1",
                        report_sha256=pin, method="source", result=row["worlds"][0]["options"][0], marked_clue=True,
                        marks=reviews["source"]["marks"], outcome="missed", selection_sha256=stamp)
            receipt = path.parent / "choice.json"
            receipt.write_bytes(canonical(item))
            checked = command(self, 2, "check", path, pin, "--choice", receipt, digest(item), "--json")
            solo = command(self, 2, "verify-choice", receipt, digest(item), "--json")
            self.assertEqual(checked["choice"], solo["choice"])
            self.assertEqual((solo["choice"]["outcome"], solo["choice"]["reads"]), ("missed", 0))
            tampered = item | {"proposal": "A1"}
            receipt.write_bytes(canonical(tampered))
            self.assertEqual(command(self, 3, "verify-choice", receipt, digest(tampered))["reason"], "OTHER_SELECTION")
            (path / "index.html").write_bytes(b"changed")
            self.assertEqual(command(self, 3, "check", path, pin)["reason"], "EXERCISE_CHANGED")
