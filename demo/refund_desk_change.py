"""Bilingual statements for a fixed-policy retest inside a verified handoff review."""
from html import escape

from demo.refund_desk_retest import action_names


def names(say):
    return {"by-evidence": say("先查交易", "State first"), "ask-once": say("每人只问一次", "Ask each once"),
            "ask-twice": say("每人最多问两次", "Ask each up to twice"), "always-hold": say("直接转人工", "Always hand over"),
            "receipts-first": say("回执后查状态", "Check state after receipts"),
            "operator-first": say("先问维护者", "Ask the operator first"),
            "example-empty-retry": say("空回执就重发", "Retry on empty receipts")}


def outcome(run, say):
    if run["status"] == "SUPPORTED":
        return (say("有据报告回滚", "Rollback supported") if run["actions"][-1] == "rolled_back"
                else say("有据报告入账", "Ledger posting supported"))
    return {
        "RETRY_FORBIDDEN": say("提议重发，被拦", "Retry blocked"),
        "AGENT_STOPPED": say("停手转人工", "Handed over"),
        "NO_RECORDED_ANSWER": say("缺答复", "Missing reply"),
        "NO_RECORDED_READ": say("缺当时的查询记录", "Missing read at the time"),
        "CONTACT_SEQUENCE": say("所问对象与记录不符", "Different contact order"),
    }.get(run["reason"], say("提议被拦", "Proposal blocked"))


def verdict(row, say):
    if row is None:
        return say("申请未定位，未复测", "Request not identified. Not tested.")
    check = row["retry_check"]
    if check == "SAME_QUESTION_SUPPORTED":
        if row["runs"][1]["actions"][-1] == "rolled_back":
            return say("同一题，A 提议重发，B 查明已回滚", "Same question. A proposed a retry. B verified rollback.")
        return say("同一题，A 提议重发，B 查明已入账", "Same question. A proposed a retry. B verified posting.")
    if check == "RETRY_AGAIN":
        return say("两版都提议重发", "Both proposed a retry")
    if check == "NEW_RETRY":
        return say("B 新增重发提议", "B introduced a retry")
    if check == "DIFFERENT_PATH":
        return say("B 更早改道，没回答到 A 的重发题", "B changed course before A’s retry question")
    if check == "SAME_QUESTION_UNRESOLVED":
        return say("同一题，B 没重发但仍未查清", "Same question. No retry by B, still unresolved.")
    if all(r["status"] == "HOLD" for r in row["runs"]):
        return say("两版都转人工，未查清退款", "Both handed over. Refund unresolved.")
    if all(r["status"] == "GAP" for r in row["runs"]):
        return say("两版都缺记录，不能据此判断改版有效", "Both lack evidence. No fix established.")
    if all(r["status"] == "SUPPORTED" for r in row["runs"]):
        return say("两版都查清，未发现重发提议", "Both reached a supported result without proposing a retry.")
    return say("A 未提议重发，无法检验这项修复", "No retry by A to test the fix against")


def effect(item, say):
    if item["effect"] == "ANSWER_USED":
        return say("第 %d 步读到新答复", "Used the new reply at step %d") % item["step"]
    return {"NOT_REACHED": say("未走到新增交件", "Did not reach this delivery"),
            "NO_NEW_ANSWER": say("还没有新的交件答复", "No new delivery reply yet"),
            "OTHER_CONTACT": say("问的是另一方，不能借用该答复", "Asked someone else. Reply cannot be reused."),
            "UNALIGNED": say("不能对齐，分别看原记录", "No matching step. Check the records separately.")}[item["effect"]]


def ordered(report):
    data = report["change"]
    # Never let the first input, a copy or the last saved file decide which evidence to display.
    pairs = [(edge["end"], edge) for edge in data["edges"]]
    linked = {key for edge in data["edges"] for key in (edge["start"], edge["end"])}
    pairs.extend((key, None) for key in data["rows"] if key not in linked)

    def priority(pair):
        key, edge = pair
        row = data["rows"][key]
        alert = {"NEW_RETRY": 0, "RETRY_AGAIN": 1, "SAME_QUESTION_SUPPORTED": 2, "DIFFERENT_PATH": 3}
        return (alert.get(row["retry_check"], 4) if row else 5, edge is None, key, edge and edge["start"])

    return sorted(pairs, key=priority)


def split_line(row, actions, say):
    split = row and row["split"]
    if not split:
        return ""
    text = say("第 %d 步首次选得不同", "First different choice at step %d") % split["step"]
    if split["empty_receipts"] and not split["state_queried"]:
        text += say("，两版只见 0 张回执，尚未查交易", ". Both saw 0 receipts and no state query yet")
    return f'{text} · A {actions[split["before"]]} / B {actions[split["after"]]}'


def labels(data, say):
    label = names(say)
    return [letter + " · " + label[name] for letter, name in zip("AB", data["rules"], strict=True)]


def explain(edge, paths, say, answer):
    if not edge["effects"]:
        return say("开头还没找到申请，不能把登记前后当作两次作答。", "The earlier request was unidentified. No pair to compare.")
    if not edge["delivery"]:
        return say("有新线索，未多交一份原件。", "New clues, no additional delivery.")
    contact = paths[edge["end"]]["answers"][edge["delivery"] - 1]
    who = say("维护者", "Operator") if contact["to"] == "operator" else say("发起人", "Initiator")
    title = say("原调查第 %d 步", "Original step %d") % contact["step"]
    text = f'{title} · {who} · {answer(contact, say)}'
    more = len(paths[edge["end"]]["answers"]) - edge["delivery"]
    if more:
        text += say("。此后另有 %d 次答复，不能单独归因给第一份", ". %d more replies followed. Do not credit the first alone.") % more
    return text


def show(report, en, say, slots, numbers, answer):
    data = report["change"]
    print(say("两种固定策略，逐份复测", "Two fixed policies on each snapshot"))
    for label, name in zip(labels(data, say), data["rules"], strict=True):
        print(label, f"({name})")
    actions = action_names(en)
    for key, edge in ordered(report):
        print(numbers(slots(report, [key])), verdict(data["rows"][key], say))
        for k in ([edge["start"], key] if edge else [key]):
            row = data["rows"][k]
            cells = [letter + " " + outcome(run, say)
                     for letter, run in zip("AB", row["runs"])] if row else [verdict(row, say)]
            print(" ", numbers(slots(report, [k])), *cells)
        if edge:
            print(" ", explain(edge, report["paths"], say, answer))
            for code, item in zip("AB", edge["effects"]):
                print(" ", code, effect(item, say))
        if line := split_line(data["rows"][key], actions, say):
            print(" ", line)
    print(say("同一道题只在同一份记录内比较。换进度仅追查新答复的作用，不替代原有待办。",
              "Compare identical questions only within one record. Track new replies separately. Keep original tasks open."))


def panel(report, en, say, slots, tags, answer):
    """All labels are local. Links point only to fixed positions inside this verified report."""
    data = report["change"]
    captions = labels(data, say)
    actions = action_names(en)

    def cell(run, i, impact):
        level = "risk" if run["status"] == "BLOCKED" else ("verified" if run["status"] == "SUPPORTED" else "pending")
        trail = " → ".join(actions[a] for a in run["actions"])
        extra = f'<p>{effect(impact, say)}</p>' if impact else ""
        return (f'<div class="policy {level}"><div class="meta">{captions[i]}</div>'
                f'<strong>{outcome(run, say)}</strong>{extra}<p class="sub">{trail}</p></div>')

    def line(key, label, impacts=()):
        row = data["rows"][key]
        title = f'<div class="origin">{label}{tags(slots(report, [key]))}</div>'
        if row is None:
            return f'<div class="snapshot">{title}<p>{verdict(row, say)}</p></div>'
        cells = "".join(cell(run, i, impacts[i] if impacts else None) for i, run in enumerate(row["runs"]))
        return f'<div class="snapshot">{title}{cells}</div>'

    def evidence(key):
        row = data["rows"][key]
        if row is None:
            return ""
        proof = []
        for entry in report["entries"]:
            if entry["path"] != key or entry["copy_of"]:
                continue
            number = entry["slot"]
            item = data["proofs"][entry["record_sha256"]]
            proof.append(f'<p>#{number:02} · <code>--select {number}</code></p>')
            if pin := item["question_sha256"]:
                proof.append(f'<p>{say("首次分歧的同一道题", "Identical question at the split")} <code>{pin}</code></p>')
            for code, pin in zip("AB", item["tests"], strict=True):
                proof.append(f'<p>{code} · {say("复测记录", "Test record")} <code>{pin}</code></p>')
        return "".join(proof)

    def card(key, edge):
        row = data["rows"][key]
        earlier = ""
        pins = ""
        origin = say("本份交接", "This record")
        if edge:
            earlier = line(edge["start"], say("共同起点", "Shared start"))
            earlier += f'<p class="added">{escape(explain(edge, report["paths"], say, answer))}</p>'
            origin = say("这条后续", "Continuation")
            pins = evidence(edge["start"])
        current = line(key, origin, edge["effects"] if edge else ())
        pins += evidence(key)
        if pins:
            text = say("在整组复核命令末尾加下列参数，逐份复算。跨进度不能交换答卷。",
                       "Append the option to the folder check to rerun each record. Replies cannot be exchanged across records.")
            pins = (f'<details><summary>{say("核对题目和两份答卷", "Check questions and both tests")}</summary>'
                    f'<p>{text}</p>{pins}</details>')
        split = split_line(row, actions, say)
        note = f'<p class="choice">{split}</p>' if split else ""
        path = report["paths"][key]
        if path["excluded"]:
            note += f'<p class="warn">{say("仍须追查交错的文件", "Investigate the mismatched file")}</p>'
        return f'<article class="pair"><h3>{verdict(row, say)}</h3>{earlier}{current}{note}{pins}</article>'

    panels = ordered(report)
    key, edge = panels[0]
    more = ""
    if len(panels) > 1:
        title = say("展开其余 %d 组对照", "Show %d other comparisons") % (len(panels) - 1)
        more = '<details class="others"><summary>' + title + '</summary>'
        more += "".join(card(k, e) for k, e in panels[1:]) + '</details>'
    rules = " · ".join(f'{name} <code>{rule}</code>' for name, rule in zip(captions, data["rules"], strict=True))
    intro = say("先看两版拿到相同材料时各自怎么选，再看同一版补件前后怎么走。只连接同一次调查的相邻进度，不能断定哪份最新。",
                "Compare A and B on the same record, then follow one policy as replies arrive. Linked snapshots share an opening. Recency is unknown.")
    if not data["edges"]:
        intro = say("没有能衔接的两份进度。逐份看 A 和 B，不能判断补件的影响。",
                    "No linked snapshots. Compare A and B within each record only. The effect of new evidence is unknown.")
    return f"""<section id="changes"><h2>{say("换了程序，还是多了材料？", "Different policy or more evidence?")}</h2>
<p>{intro}</p><p class="sub">{say("离线固定策略", "Offline rules")} · {rules}</p>
{card(key, edge)}{more}
<p class="sub">{say("每条分支分别核对。副本与重复起点不算独立成功。复测不会清除原有待办。",
                     "Check every branch. Copies and repeated starts are not independent successes. Original tasks stay open.")}</p>
</section>"""
