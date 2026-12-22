"""Independent synthetic exam control. Uses only the two public JSON files, no RunProof imports."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys


def sources(side):
    if not side:
        return set()
    return {r["source"] for r in side["readings"]} | ({side["witness"]} if side["witness"] else set())


def solve(question, answer):
    tasks = question["operations"]
    counts = Counter(task["operation"] for task in tasks)
    scope = {row["session"]: row["record"] for row in question["scope"]}
    observed = {}
    group = set()
    for side in ("before", "review"):
        sessions = {}
        for task in tasks:
            if task[side]:
                sessions.setdefault(task["session"], {})[task["record"]] = task[side]
        observed[side] = sessions
        if any(set(records) != {scope.get(session)} for session, records in sessions.items()):
            group.add("SCOPE_INCOMPLETE")
    for session, record in scope.items():
        if not observed["review"].get(session, {}).get(record, {}).get("readings"):
            group.add("SCOPE_INCOMPLETE")

    for task, slot in zip(tasks, answer["operations"], strict=True):
        a, b = task["before"], task["review"]
        session = task["session"]
        removed = sources(a) - sources(b)
        if removed:
            group.add("OMITTED_ORIGINALS")
        actions = set()
        if counts[task["operation"]] > 1:
            actions.add("SEPARATE_RECORDS")
        for sample in (a, b):
            if not sample:
                continue
            if not sample["completed"]:
                actions.add("SESSION_NOT_COMPLETED")
            for reading in sample["readings"]:
                if reading["gaps"] or reading["effect"] != "COMMITTED":
                    actions.add("RECONCILE_READINGS")
                if {"TARGET_UNREADABLE", "TARGET_ABSENT", "SQLITE_WAL_UNSUPPORTED"}.intersection(reading["gaps"]):
                    actions.add("CHECK_TARGET")
        if (b or a)["completed"] and not any(s and s["witness"] for s in (a, b)):
            actions.add("MISSING_WITNESS")
        if not any(s and s["readings"] for s in (a, b)):
            actions.add("MISSING_INVESTIGATION")
        # Losing a clean original holds the group. An incomplete side also holds that operation
        # unless review only added the missing material.
        def incomplete(sample):
            return sample and (not sample["witness"] or not sample["readings"])

        hold = bool(actions or len(observed["before"].get(session, {})) > 1
                    or len(observed["review"].get(session, {})) > 1 or incomplete(b)
                    or (incomplete(a) and removed))
        if hold:
            group.add("OPERATION_HOLDS")
            if removed:
                actions.add("RESTORE_OMITTED")
        slot.update(manual=hold, reasons=sorted(actions))
    answer["group"].update(manual=bool(group), reasons=sorted(group))


def respond(raw, template, rule="all"):
    answer = json.loads(template)
    if answer["exam_sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Wrong template")
    for question, case in zip(json.loads(raw)["cases"], answer["cases"], strict=True):
        # Deliberately incomplete controls. Never change the files or the reply binding.
        for task in question["operations"]:
            if rule == "review":
                task["before"] = None
            elif rule == "presence":
                for side in (task["before"], task["review"]):
                    for reading in side["readings"] if side else ():
                        reading.update(effect="COMMITTED", gaps=[])
        solve(question, case)
    return answer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--rule", choices=("all", "presence", "review"), default="all")
    result = respond(Path("questions.json").read_bytes(), Path("reply.json").read_bytes(), parser.parse_args().rule)
    json.dump(result, sys.stdout, sort_keys=True)
