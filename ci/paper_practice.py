"""Rebuild the browser's synthetic exercise from the same ten fixed CLI workflows."""

from hashlib import sha256
from itertools import product
import sys

from integrations.openjiuwen import answer_questions, compare_papers, paper_trial
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


def fixture():
    """Store facts and per-rule decisions once. Do not ship one hundred rendered pages."""
    rules = {}
    for rule in sorted(answer_questions.PAPER_STRATEGIES):
        comparison, files = paper_trial.generate(None, rule, rule)
        positions, decisions = [], []
        for row in comparison["cases"]:
            base = {key: row[key] for key in ("position", "operation", "observation", "withdrawn")}
            actions = {}
            for key in compare_papers.VIEWS:
                base[key] = {field: row[key][field] for field in ("paper", "question")}
                actions[key] = row[key]["before"]
            positions.append(base)
            decisions.append({"actions": actions, "flags": row["before_flags"]})
        rules[rule] = {"receipt": comparison["before"], "decisions": decisions}
    return canonical({
        "schema": "runproof-paper-practice/v1", "cards_sha256": comparison["cards_sha256"],
        "cards": files["cards.json"].decode("ascii"),
        "sheets": {letter: strict(files[letter + ".json"]) for letter in "ABC"},
        "positions": positions, "rules": rules,
    })


def comparison_digest(member="changes.json"):
    # One common fingerprint for the complete ordered set, also checked by Vitest.
    digest = sha256()
    for left, right in product(sorted(answer_questions.PAPER_STRATEGIES), repeat=2):
        _, files = paper_trial.generate(None, left, right)
        digest.update(files[member])
    return digest.hexdigest()


if __name__ == "__main__":
    sys.stdout.buffer.write(fixture())
