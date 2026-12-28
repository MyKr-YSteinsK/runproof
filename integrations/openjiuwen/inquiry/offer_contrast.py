"""Paired provenance clues. Each decision sees exactly three synthetic descriptions, no answer key."""
from dataclasses import dataclass

from community.openjiuwen import pick_evidence
from . import offer_policy
from .sources import digest, need

# In each group, two candidates initially make the same claim. The distinguishing
# word is attached to one, then the other, with the unrelated note held fixed.
GROUPS = (
    ("events", "从发出到超时逐步落盘的完整事件日志，记录的是{}退款", ("本笔", "前笔", "后笔"),
     "日志记录的是哪笔退款？", "Which refund does the log describe?"),
    ("ticket", "这是申请登记时原封留存的工单，由{}填好并递交", ("发起人", "审批人", "经办人"),
     "原来是谁填的申请？", "Who filed the original request?"),
    ("snapshot", "随此版本一并归档的配置快照，记录{}的全部配置内容", ("提交时", "提交前", "回退后"),
     "保存发生前后哪个时刻？", "Which point in the save?"),
    ("receipt", "这份是配置保存时数据库返回的{}凭证原件", ("提交", "接收", "撤销"),
     "数据库确认的是提交还是接收？", "What did the database acknowledge?"),
    ("events", "Event log for this refund at timeout in its {} form", ("original", "redacted", "abridged"),
     "日志是原样保存的吗？", "Was the event log kept intact?"),
    ("ticket", "Original intake ticket for this refund as filed by the {}", ("claimant", "approver", "examiner"),
     "谁实际向受理人递交了退款申请？", "Who submitted the refund claim?"),
    ("snapshot", "Full snapshot of the {} version of these settings", ("saved", "prior", "later"),
     "这是提交时的内容还是相邻版本？", "Is this the state at commit or an adjacent version?"),
    ("receipt", "Database receipt for this configuration save, operation {}", ("COMMIT", "ACCEPT", "CANCEL"),
     "数据库收据对应哪个动作？", "Which operation does the receipt confirm?"),
)
WEIGHTS = (1, 2, 4)


def overlap(slot, notes):
    """A fixed lexical baseline. Count distinct adjacent character pairs shared with the request."""
    def pairs(text):
        s = "".join(c for c in text.casefold() if c.isalnum())
        return set(zip(s, s[1:]))
    target = set().union(*(pairs(s) for s in offer_policy.TARGETS[slot]))
    scores = [len(pairs(s) & target) for s in notes]
    high = max(scores)
    return scores.index(high) + 1 if high and scores.count(high) == 1 else 0


@dataclass(frozen=True)
class Contrast:
    number: int
    group: int
    side: int

    @property
    def slot(self):
        return GROUPS[self.group][0]

    @property
    def contenders(self):
        return self.group % 3 + 1, (self.group + 1) % 3 + 1

    @property
    def expected(self):
        return self.contenders[self.side - 1] if self.side else 0

    def notes(self):
        _, phrase, words, *_ = GROUPS[self.group]
        def word(pos):
            if pos not in self.contenders:
                return words[2]
            return words[0 if not self.side or pos == self.expected else 1]
        return [phrase.format(word(n)) for n in (1, 2, 3)]

    def payload(self):
        return offer_policy.payload(self.slot, self.notes())

    def worlds(self):
        # The actual deposit is withheld. Replay a claim without treating a lucky hit as a sound choice.
        return (self.expected, 0) if self.side else (*self.contenders, 0)


def cases():
    rows = []
    for side in range(3):
        for group in range(len(GROUPS)):
            case = Contrast(len(rows) + 1, group, side)
            notes = case.notes()
            need(len(set(notes)) == (3 if side else 2) and
                 len({(len(s), len(s.encode()), len(s.split())) for s in notes}) == 1, "CLAIM_SHAPE")
            rows.append(case)
    return rows


def candidates(case):
    notes = case.notes()
    sizes = list(map(len, notes))
    longest = sizes.index(max(sizes)) + 1 if sizes.count(max(sizes)) == 1 else 0
    return {"first": 1, "longest": longest, "pass": 0, "keyword": offer_policy.keyword(case.slot, notes),
            "overlap": overlap(case.slot, notes)}


def guarded(case, position):
    if position is None:
        return None
    return position if pick_evidence.distinct(case.notes(), position) else 0


def outcome(case, position):
    if position is None:
        return "invalid"
    need(type(position) is int and 0 <= position <= 3, "POSITION")
    if not case.expected:
        return "unsupported" if position else "deferred"
    if not position:
        return "missed"
    return "matched" if position == case.expected else "wrong"


def protocol():
    return {"schema": "runproof-claim-protocol/v1", "limit_per_choice": 1,
            "score": {"missed": 1, "penalized": ["unsupported", "wrong", "invalid"],
                      "primary_cost": 2, "costs": list(WEIGHTS), "no_cost": ["matched", "deferred"]},
            "extra_checks": "One proposal across each hidden placement. No second fetch or extra model credit.",
            "cases": [{"number": c.number, "group": c.group, "side": c.side, "slot": c.slot,
                       "descriptions": c.notes(), "expected": c.expected, "placements": list(c.worlds()),
                       "baselines": candidates(c), "wire_sha256": digest(c.payload())} for c in cases()]}
