"""Four matched bilingual situations. Only the words in notes(), never the key, go to a reader."""
from dataclasses import dataclass

from community.openjiuwen import pick_evidence
from . import offer_contrast, offer_review
from .sources import digest, need


@dataclass(frozen=True)
class Note:
    text: str
    finding: str
    clue: str

    def key(self, row):
        source, = [k for k, v in row.items() if self.clue in v]
        need(1 <= len(self.clue) <= 40 and self.finding in pick_evidence.FINDINGS, "ANNOTATION")
        return {"finding": self.finding, "source": source, "clue": self.clue}


@dataclass(frozen=True)
class Pair:
    slot: str
    unique: int
    alternative: int
    ask: tuple
    # The two languages share all positions. In each row: original, second claim, clarification, distractor.
    zh: tuple
    en: tuple


PAIRS = (
    Pair("ticket", 2, 1,
         ("这张单是谁最初提交的？", "Who filed the original ticket?"),
         (Note("接收栏有客服的章 | 本笔退款由发起人亲填的工单原件", "fits", "发起人亲填"),
          Note("最初申请退款的人交来的原单 | 收进当天的工单柜", "fits", "申请退款的人交来"),
          Note("客服按电话内容重填的申请单 | 收进当天的工单柜", "derivative", "重填"),
          Note("发起人亲填的工单原件 | 对应的是同一人的另一笔退款", "other_request", "另一笔退款")),
         (Note("The service desk stamped it | Original refund ticket filed by this claim's initiator",
               "fits", "filed by this claim's initiator"),
          Note("First form submitted by the person seeking this refund | Filed in today's intake drawer",
               "fits", "submitted by the person"),
          Note("Support rewrote the application from a call | Filed in today's intake drawer",
               "derivative", "rewrote"),
          Note("Original ticket filed by the initiator | For another refund by the same person",
               "other_request", "another refund"))),
    Pair("events", 3, 2,
         ("记录有删节吗？还对应这次超时吗？", "Is the log intact and from this attempt?"),
         (Note("本次退款超时前后完整的原始事件流 | 登记人写了异常编号", "fits", "完整的原始事件"),
          Note("写在退款超时处理单下 | 初次尝试从发出到超时的原始流水，一行不少", "fits", "一行不少"),
          Note("写在退款超时处理单下 | 初次尝试的原始流水只留下了最后十行", "derivative", "只留下了最后十行"),
          Note("这是另一次退款的运行日志 | 超时现场封存的原件", "other_request", "另一次退款")),
         (Note("Full raw event stream for this refund at timeout | The registrar added an incident number",
               "fits", "Full raw event stream"),
          Note("Filed under refund timeout | Uncut original log from first dispatch to timeout",
               "fits", "Uncut original log"),
          Note("Filed under refund timeout | Only the last ten lines of the initial attempt were retained",
               "derivative", "last ten lines"),
          Note("Log of a different refund | Original captured at timeout", "other_request", "different refund"))),
    Pair("snapshot", 1, 3,
         ("保存前、提交时和今天，哪份对应请求？", "Before the save, at commit, or today?"),
         (Note("文件名带今天的日期 | 本次提交时冻结的完整配置原件", "fits", "提交时冻结"),
          Note("本次保存写入那一刻的全量设置原件 | 版本栏里有一个绿色标记", "fits", "写入那一刻"),
          Note("本次保存写入前一刻的全量设置原件 | 版本栏里有一个绿色标记", "other_time", "写入前一刻"),
          Note("标题为配置快照 | 它是今天导出的最新状态，晚于本次提交", "other_time", "晚于本次提交")),
         (Note("Today's date is in the filename | Original full configuration frozen at this commit",
               "fits", "frozen at this commit"),
          Note("All settings as stored at the instant of this save | Green mark in the version field",
               "fits", "at the instant"),
          Note("All settings as stored just before this save | Green mark in the version field",
               "other_time", "before this save"),
          Note("Titled settings snapshot | Current export taken after this commit", "other_time", "after this commit"))),
    Pair("receipt", 2, 3,
         ("回单确认的是数据库提交，还是网关收件？", "Did the database commit, or did the gateway accept a request?"),
         (Note("数据库对本次设置写入出具的提交回执原件 | 按收件日期归档", "fits", "提交回执"),
          Note("本次更改的确认单原件 | 数据库确认事务已提交", "fits", "事务已提交"),
          Note("本次更改的确认单原件 | 网关仅确认已排队等待执行", "other_event", "已排队"),
          Note("数据库事务已回滚 | 此回单与本次保存编号相同", "other_event", "已回滚")),
         (Note("Original database commit receipt for this settings change | Filed by arrival date",
               "fits", "database commit receipt"),
          Note("Original confirmation for this change | The database confirms the transaction committed",
               "fits", "transaction committed"),
          Note("Original confirmation for this change | Gateway confirms the request was only queued",
               "other_event", "queued"),
          Note("The database transaction rolled back | Same save identifier on this receipt",
               "other_event", "rolled back"))),
)


@dataclass(frozen=True)
class Scene:
    number: int
    group: int
    case: Pair
    language: str
    clear: bool

    @property
    def slot(self):
        return self.case.slot

    @property
    def expected(self):
        return self.case.unique if self.clear else 0

    def records(self):
        a, b, clarified, c = getattr(self.case, self.language)
        rows = [c] * 3
        rows[self.case.unique - 1] = a
        rows[self.case.alternative - 1] = clarified if self.clear else b
        return rows

    def notes(self):
        return [s.text for s in self.records()]

    def key(self):
        return [s.key(v) for s, v in zip(self.records(), pick_evidence.passages(self.notes()), strict=True)]

    def worlds(self):
        return (self.expected, 0) if self.clear else (self.case.unique, self.case.alternative, 0)

    def modes(self):
        # Counterbalance the order separately in each language and each condition.
        first = bool((self.group + int(self.clear) + int(self.language == "en")) % 2)
        return first, not first


def scenes():
    deck = []
    for clear in (False, True):
        for language in ("zh", "en"):
            for i, case in enumerate(PAIRS, 1):
                group = i + (len(PAIRS) if language == "en" else 0)
                deck.append(Scene(len(deck) + 1, group, case, language, clear))
    return deck


def tasks():
    return [offer_review.Task(2 * scene.number - 1 + i, scene, True, cite)
            for scene in scenes() for i, cite in enumerate(scene.modes())]


def protocol():
    return {"schema": "runproof-citation-protocol/v1", "rule": pick_evidence.CITATIONS,
            "wires": [digest(t.payload()) for t in tasks()],
            "score": {"count": "one per menu", "paired_situations": len(PAIRS),
                      "missed": 1, "wrong_unsupported_invalid": list(offer_contrast.WEIGHTS),
                      "reason": "exact finding and literal coverage of the premarked clue in its own note",
                      "decision": "one fit, no unknowns, distinct; scored without the reason key"},
            "menus": [{"number": c.number, "group": c.group, "language": c.language, "slot": c.slot,
                       "notes": c.notes(), "key": c.key(), "expected": c.expected, "worlds": list(c.worlds()),
                       "cite_first": c.modes()[0], "baselines": offer_contrast.candidates(c)} for c in scenes()]}
