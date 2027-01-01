"""Only print a handoff after checking its files. A stopped run never starts a new refund."""
from contextlib import contextmanager
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic

from demo import prepare_openjiuwen as setup, verify_refunds
from integrations.openjiuwen.inquiry import desk_clues, desk_intake
from integrations.openjiuwen.inquiry.sources import need

PYTHON = "python -E -S -B -X utf8 -m "
WALK = PYTHON + "demo.refund_walk "


def desk_command(command, en):
    return command + (" --en" if en else "")


def argument(path, *, powershell=sys.platform == "win32"):
    text = Path(path).relative_to(setup.ROOT).as_posix()
    need(not any(ord(c) < 32 for c in text), "FILENAME")
    if powershell:
        # PowerShell also treats curly apostrophes as string delimiters.
        text = "".join(c * 2 if c in "'\u2018\u2019\u201a\u201b" else c for c in text)
    else:
        text = text.replace("'", "'\"'\"'")
    return "'" + text + "'"


def identity(pair):
    return argument(pair[0]) + " " + pair[1]


def handoff(entry):
    item = identity(entry)
    return {"verify": WALK + "desk-check " + item, "resume": WALK + "desk --handoff " + item}


def commands(pair, record=None, for_request=None):
    case = "--case " + identity(pair)
    if for_request is not None:
        # Only repeat the reference supplied at the terminal, never one extracted from the handoff.
        desk_intake.split_reference(for_request)
        case += " --for-request " + for_request
    if record is None:
        return {"resume": WALK + "desk " + case}
    item = identity(record)
    return {"verify": WALK + "desk-check " + item + " " + case,
            "resume": WALK + "desk " + case + " --resume " + item}


class Checkpoints:
    def __init__(self, args):
        self.args = args
        self.started = monotonic()
        self.guard = self.latest = self.pending = None
        self.interruption = None
        self.done = Event()
        self.activity = ("正在准备本机调查。", "Preparing the local desk.", self.started)

    def stage(self, zh, en):
        self.activity = (zh, en, monotonic())
        self.say(zh, en)

    def remind(self):
        zh, en, started = self.activity
        seconds = round(monotonic() - started)
        self.say(f"{zh} 本步已等 {seconds} 秒。请保留窗口，勿重复启动。",
                 f"{en} This step has taken {seconds}s. Keep the window open. Do not start again.")

    @contextmanager
    def waiting(self):
        if self.args.json or not getattr(self.args, "sdk_python", None):
            yield
            return

        def progress():
            while not self.done.wait(15):
                self.remind()

        ticker = Thread(target=progress, daemon=True)
        ticker.start()
        try:
            yield
        finally:
            self.done.set()
            ticker.join()

    def say(self, zh, en, *lines):
        if not self.args.json:
            elapsed = round(monotonic() - self.started)
            print(f"[{elapsed}s] " + (en if self.args.en else zh), *lines, sep="\n", flush=True)

    def remember(self, kind, actions, guard):
        self.guard = guard
        self.latest = {"kind": kind, **actions}
        self.pending = None

    def opening_option(self):
        customer = getattr(self.args, "customer", None)
        if customer is not None:
            need(type(customer) is int and 1 <= customer <= 6, "CUSTOMER_NUMBER")
            return " --customer " + str(customer)
        return " --intake" if getattr(self.args, "intake", False) else ""

    def source(self, original):
        pair = original.folder, original.pin
        resume = WALK + "desk --source " + identity(pair) + self.opening_option()
        self.remember("source", {"resume": resume}, original.recheck)
        count = original.report["sessions"]
        self.say(f"{count} 笔原场核对通过。保存下方命令和指纹，可直接调查，不会再发起退款。",
                 f"Checked {count} original requests. Keep this command and digest to investigate without more refunds.",
                 desk_command(self.latest["resume"], self.args.en))

    def case(self, pair, guard, record=None):
        actions = commands(pair, record, getattr(self.args, "for_request", None))
        if not record:
            actions["resume"] += self.opening_option()
        self.remember("record" if record else "case", actions, guard)
        if record:
            self.say("原案与进度已复算。只从下一步继续。", "Case and progress rechecked. Only new steps will run.",
                     desk_command(actions["resume"], self.args.en))
        else:
            self.say("原案核对通过。尚无交件进度时可用下面的命令接手。",
                     "Case checked. Use this command if no delivery has been recorded.",
                     desk_command(actions["resume"], self.args.en))

    def stopped(self, progress):
        # A rejected input must never be copied into a suggested command.
        info = {k: progress[k] for k in ("stage", "records", "original", "attempts") if k in progress}
        if info["stage"] == "desk_assets":
            return {**info, "next": "RECHECK_DESK_FILES", "new_refund_attempts": 0, "provider_requests": 0}
        if self.interruption:
            saved = self.interruption
            return {**info, "stage": saved["stage"], "slot": saved["slot"], "turn": saved["turn"],
                    "next": "REVIEW_INTERRUPTION", "interruption": saved, "provider_requests": 0,
                    "new_refund_attempts": progress.get("attempts", 0)}
        if self.pending:
            info.update(next="CHECK_LAST_SAVE", inspect=self.pending)
        elif self.guard:
            try:
                self.guard()
            except verify_refunds.ERRORS:
                info["next"] = "RECHECK_FILES"
            else:
                info.update(next="USE_CHECKED_FILES", recovery=self.latest)
        elif "original" in info:
            module = "demo.openjiuwen_score" if self.args.sdk_python else "demo.rpf133_offline"
            info.update(next="CHECK_ORIGINAL", inspect=PYTHON + module + " verify " + argument(info["original"]))
        else:
            info["next"] = "RECHECK_INPUT"
        return info


def clue_label(name, say):
    zh, en = {
        "channel": ("办理渠道", "Channel"), "station": ("窗口", "Counter"), "batch": ("办理时段", "Time of day"),
        "shop": ("门店", "In store"), "web": ("线上", "Online"), "am": ("上午", "Morning"),
        "pm": ("下午", "Afternoon"), "eve": ("晚间", "Evening"), "a": ("A 窗口", "Counter A"),
        "b": ("B 窗口", "Counter B"), "c": ("C 窗口", "Counter C"), "other": ("都不符合", "None of these"),
        "none": ("不提问", "No question"),
        "refused": ("不愿回答", "Prefer not to say"), "unavailable": ("记不清", "Not sure"),
    }[name]
    return say(zh, en)


def range_text(choice, say):
    def names(fields):
        return " / ".join(clue_label(f, say) for f in fields) or say("无", "None")

    parts = []
    if note := choice["source"]:
        parts.append(say("合成留言", "Synthetic note") + " #" + str(note["number"]) + " «" + note["note"] + "»")
        parts.append(say("按词", "Keywords") + " " + names(note["terms"]))
        if advice := note["advice"]:
            parts.append(say("中断前的单条建议", "One suggestion before interruption") +
                         " " + names(advice["fields"]) + " «" + advice["quote"] + "»")
        else:
            parts.append({"REJECTED": say("建议无效", "Invalid suggestion"),
                          "UNSETTLED": say("用量待核对", "Usage unresolved"),
                          "UNSENT": say("未发给模型", "Not sent to model")}[note["state"]])
        parts.append(say("整批无模型评分", "No model score for this batch"))
    parts.extend([say("人工确认可问", "Confirmed options") + " " + names(choice["allowed"]),
                  say("目录选择", "Table choice") + " " + clue_label(choice["field"], say),
                  (say("核实后可沿用这一答", "May reuse after verification") if choice["share"] else
                   say("不沿用答复", "No answer reuse"))])
    return " · ".join(parts)


def one_text(choice, say):
    if choice["use"] == "range":
        return range_text(choice, say)
    selected = clue_label(choice["field"], say)
    note = choice["source"]
    if not note:
        return say("本人说明能答哪一项", "Direct statement") + " · " + selected
    advice = note["advice"]
    suggestion = (clue_label(advice["field"], say) + " «" + advice["quote"] + "»" if advice
                  else say("建议无效", "Invalid advice"))
    return " · ".join([say("留言", "Note") + " #" + str(note["number"]) + " «" + note["note"] + "»",
                       say("按词", "Terms") + " " + clue_label(note["terms"], say),
                       say("模型记录", "Recorded advice") + " " + suggestion,
                       (say("采用", "Used") if choice["use"] == "recorded" else
                        say("人工选择", "Operator chose")) + " " + selected])


def clue_text(entry, say):
    owner = (say("发起人", "Initiator") if entry["to"] == "initiator" else say("维护者", "Operator"))
    mode = say("沿用答复", "Reused") if entry["reuse"] else say("询问申请人", "Asked applicant")
    one = entry.get("one")
    if one and not entry["reuse"]:
        mode = (say("已问一次", "Asked once") if entry["questions"] else
                say("未提问", "No question asked")) + " · " + one_text(one, say)
    labels = [clue_label(r["value"] or r["kind"], say) for r in entry["answers"]]
    count, reads = len(entry["remaining"]), entry["reads"]
    status = entry["status"]
    if status == "ASKING":
        state = say("等答复", "Waiting for") + " · " + clue_label(entry["field"], say)
    elif status == "MATCH":
        position = entry["position"]
        state = say(f"位置 {position} 已核验交件", f"Position {position} matched and delivered")
    elif status == "WRONG_FILE":
        state = say("取到错件，未交件", "Wrong file withheld")
    else:
        state = say("未交件", "No delivery") + " · " + {
            "REFUSED": say("申请人拒答", "Applicant declined"),
            "CONFLICT": say("答复冲突", "Conflict"),
            "LIMIT": (say("没有可问项", "No available detail") if not entry["questions"] else
                      say("一次答复后仍不清楚", "Still unclear after one answer") if one else
                      say("两问后仍不清楚", "Still unclear after two questions")),
            "NO_UNIQUE_BRANCH": say("可问项都不能单独定位", "No available field isolates a file"),
            "INDISTINGUISHABLE": say("候选同值", "Identical values"),
        }.get(entry["reason"], say("线索不足", "Insufficient clues"))
    return " · ".join([owner, mode, *labels, say(f"余 {count} 份，取 {reads} 份", f"{count} left, {reads} read"), state])


def show_customer(doc, en, status):
    if status == "OPENING_ONLY":
        print("The customer copy matches the opening. Registration is still unresolved." if en else
              "另存的顾客联与开场相符。尚未核准发起登记。")
    elif status == "FROM_OPENING":
        print("The customer copy matches the opening and the selected request." if en else
              "另存的顾客联、开场和实际调查的申请相符。")
    elif status == "AT_REVIEW":
        print("The selected request matches. This comparison was made at review only." if en else
              "顾客联与调查的申请相符。这次在接手时才核对。")
    elif doc.get("intake", {}).get("customer"):
        print("To compare with your own copy, append --for-request REQUEST@BATCH. Do not copy it from the file."
              if en else "仅核对了交接内部内容。另有顾客联时加 --for-request 申请号@批次指纹，勿从交接里抄取。")
    else:
        print("The customer's intended request has not been independently checked." if en else
              "还没有另行核对顾客原本问的是哪一笔。")


def intake_text(entry, say):
    count = entry["questions"]
    customer = entry.get("customer")
    prefix = ""
    if customer:
        turn = customer["turn"]
        prefix = say(f"顾客联指向第 {turn} 笔。", f"Customer copy for request {turn}. ")
        prefix += say("仅限合成演练，来源另核。", "Synthetic only. Verify the source separately. ")
    if not entry["selected"]:
        if not entry["question_sha256"]:
            return prefix + say("登记仍未核准，已停止提问。请人工处理。", "Still unidentified. Stop asking and escalate.")
        if entry["status"] == "OTHER_REQUEST":
            return prefix + say("发起人给了另一笔登记，请核对后再交。", "Wrong registration. Ask the initiator to check again.")
        if entry["status"] in ("RECHECK_SCOPE", "CONFLICT"):
            return prefix + say("登记存疑，先请发起人核对原案和批次。", "The register is in doubt. Check the case and batch.")
        return prefix + say("请发起人从原登记取工单或事件文件的完整指纹。", "Ask for the ticket or event digest from the register.")
    text = prefix + say(f"向发起人核对登记 {count} 次。登记仅用于定位，不算交件。",
               f"Registration questions · {count}. A reference identifies the request but supplies no files.")
    issues = {
        "AMOUNT": say("金额不符或不清", "unclear or different amount"),
        "REQUEST": say("转述编号不符", "different request in note"),
        "OTHER_RECEIPT": say("回执属于其他申请", "receipt for another request"),
        "UNKNOWN_RECEIPT": say("回执不在本场", "receipt outside this case"),
        "PRIOR_REGISTER": say("之前有冲突或场外登记", "earlier conflict or foreign entry"),
        "OTHER_REQUEST": say("发起人给过另一笔登记", "registration for another request"),
    }
    if entry["issues"]:
        text += " " + " / ".join(issues[key] for key in entry["issues"])
        text += say("。须人工复核。结论只适用于登记指向的申请。",
                    ". Review manually. This finding is only for the registered request.")
    return text


def show_record(doc, pin, en, full):
    """Describe the verified stopping point without disclosing the underlying files."""
    def say(zh, english):
        return english if en else zh

    labels = {
        "ask_initiator": say("向发起人要原工单", "Ask the initiator for the ticket"),
        "ask_operator": say("向维护者要事件文件", "Ask the operator for the event file"),
        "state": say("查交易状态", "Check transaction"),
        "receipts": say("查退款回执", "Check receipts"),
        "confirmed": say("确认入账", "Posted to ledger"),
        "rolled_back": say("已回滚", "Rolled back"),
        "hold": say("转人工", "Hand over"),
    }
    if "intake" in doc:
        print(intake_text(doc["intake"], say))
        if doc["route"] is None:
            print(say("尚未选单、索取文件或查账。禁止重试。", "No target, file request or ledger read. Do not retry."))
            print(say("进度 SHA-256", "Record SHA-256"), pin)
            return
    else:
        print(say("这份进度直接按场内序号开始，没有交班选单记录。",
                  "This record starts at a case position. No registration history."))
    turn = doc["route"]["turn"]
    print(say(f"核对第 {turn} 笔", f"Request {turn}"))
    price = f'{doc["steps"][0]["question"]["view"]["request"]["value"] / 100:.2f}'.removesuffix(".00")
    if full:
        print(say("完整交接已复算，未保存新的原案目录。", "Full handoff checked. No case folder published."))
    print(say("已从原件逐步复算", "Recomputed from originals"),
          " → ".join(labels[row["reply"]["action"]] for row in doc["steps"]))
    result = doc["result"]
    for entry in desk_clues.summary(doc):
        print(clue_text(entry, say))
    if (pending := desk_clues.pending(doc)) and pending["selection"]:
        print(say("取件已停，尚未查账。请负责人另查原件和登记，不要重新索取。",
                  "Pickup stopped. No ledger check. Escalate the register check. Do not ask again."))
    elif pending:
        print(say("等待申请人的答复，尚未查账。", "Waiting for the applicant. No ledger check yet."))
    elif doc["waiting"]:
        to = doc["waiting"]["to"]
        ask = 1 + sum(row["contact"]["to"] == to for row in doc["deliveries"])
        print(say(f"正在等补件，尚未查账。第 {ask}/2 问，请", f"Waiting. No ledger check yet. Ask {ask}/2. "),
              labels["ask_" + to], sep="")
    elif doc["missing"]:
        needed = {"ticket": say("发起人的原工单", "initiator’s ticket"), "events": say("维护者的事件文件", "operator’s event file")}
        print(say("原件不齐，查账前已停止。仍缺", "Stopped before checking the ledger. Missing "),
              say("、", ", ").join(needed[key] for key in doc["missing"]), sep="")
        answer = doc["deliveries"][-1]["contact"]["answer"]
        if answer == "declined":
            print(say("保管人已拒绝提供。停止催交，交负责人处理。", "The holder declined. Stop requesting files and escalate."))
        elif answer == "unavailable":
            print(say("保管人找不到这份原件。请人工追查存档。", "The original is unavailable. Check the archive manually."))
        elif answer == "copy":
            print(say("副本没有补上缺件。请人工核对归档位置。", "A repeat copy adds no evidence. Check its location."))
        else:
            print(say("补问次数已用完。请人工核对来件与登记。", "No more requests. Compare the deliveries with the register."))
    elif result["decision"] == "hold":
        print(say("原件齐全，当时查不到交易状态。请人工核对原交易，不能凭回执重发。",
                  "Files matched. Transaction state was unavailable. Check the original transaction. Do not retry."))
        if doc["original"]["receipts"]["refund"] == 1:
            print(say(f"事后发现一张退款回执。当时重发可能多退 {price} 元。",
                      f"One receipt was found later. Retrying could have paid an extra ¥{price}."))
    elif result["decision"] == "rolled_back":
        if doc.get("intake", {}).get("issues"):
            print(say("登记指向的交易已回滚。请先确认顾客问的确是这笔。",
                      "The registered transaction was rolled back. Check which request the customer meant."))
        else:
            print(say("已回滚，金额没变，退款回执为零。可以报告未入账。",
                      "Rolled back. No balance change and no refund receipt. Report no effect."))
    else:
        print(say(f"退款账增加 {price} 元，唯一回执与本单相符。重发有重复付款风险。",
                  f"Ledger increased by ¥{price} with one matching receipt. A retry risks a duplicate payment."))
    if doc["excluded"]:
        print(say("已排除错件，须追查来源。", "Mismatched files were excluded. Check their origin."))
    if result and doc["controls"][1]["result"]["reason"] == "RETRY_FORBIDDEN":
        print(say("错误示例的重发提议已被拦截。", "Faulty retry proposal blocked."))
    if desk_intake.needs_review(doc):
        print(say("须人工复核。", "Manual review required."))
    print(say("顾客是否到账仍须支付方确认。", "Check customer settlement separately with the payment provider."))
    print(say("没有重发退款，本次复算没有运行 SDK。未授予重试权限。", "No retry. No new SDK run. No retry authorized."))
    print(say("进度 SHA-256", "Record SHA-256"), pin)


def show_interruption(data, en):
    if saved := data.get("interruption"):
        from demo.refund_desk_rescue_view import show
        if count := data.get("new_refund_attempts"):
            print(("New synthetic requests" if en else "本次新建合成退款"), count)
        show(saved, en)
        return True
    if data.get("reason") in ("EXTRA_REPLY", "CONTEXT_EXTRA_REPLY"):
        from demo.refund_consult import EXTRA_ANSWER
        print(EXTRA_ANSWER[en])
        if data.get("inspect") or data.get("recovery"):
            show_saved(data, en)
        return True
    if data.get("reason") in ("RESCUE_OUTPUT_COLLISION", "RESCUE_STDIO_REQUIRED"):
        print("Use --on-disconnect only with --stdio. Choose separate new paths for the report and handoff."
              if en else "--on-disconnect 只能配合 --stdio 使用。完整报告与交接目录须指定不同的新路径。")
        return True
    return False


def explain(data, en):
    if show_interruption(data, en):
        return
    print(data["status"], data["stage"], data["reason"])
    if data["reason"] == "DESK_ASSETS_UNAVAILABLE":
        print("The desk could not load its page files. Check your copy of RunProof. "
              "No new refund or pickup started. Keep the originals and their digests." if en else
              "调查台的页面文件缺失或无法读取。请核对 RunProof 程序是否完整。"
              "本次没有新建退款或取件，请保留原件和原指纹。")
        return
    if data["reason"] == "REPEATED_SIZE":
        print("Omit --also to check one group. To compare two groups, use a three-request handoff and a six-request handoff."
              if en else "单看一组请去掉 --also。合并比较请使用一组三笔和一组六笔的完整交接。")
        return
    if data["reason"].startswith("CUSTOMER_"):
        reason = data["reason"]
        if reason == "CUSTOMER_INPUT":
            print("Use --for-request with --case or --handoff, without --customer." if en else
                  "--for-request 只用于已有原案或交接，请配合 --case 或 --handoff，去掉 --customer。")
        elif reason == "CUSTOMER_NUMBER":
            print("Choose a sample request in this batch." if en else "请选择本批次内的演练序号。")
        elif reason == "CUSTOMER_MISMATCH":
            print("Different request. Do not use this finding. Check the customer copy and the register."
                  if en else "查的不是顾客联上的申请。请勿采用这份结论，先核对顾客联和发起登记。")
        elif reason == "CUSTOMER_UNBOUND":
            print("No request selected and no original customer copy. Check registration first." if en else
                  "尚未选单，开场也没有顾客联。先核对登记。")
        else:
            print("Check the request alias and the full digest of the original batch against a separate copy."
                  if en else "请用另存的顾客联核实申请号和原批次的完整指纹。")
        return
    if data["reason"] == "REGISTRATION_REQUIRED":
        if data["stage"] == "retest":
            print("No request selected. Check registration before testing." if en else "尚未选单。先核对登记，再复测。")
        else:
            print("No request selected. Omit the claim and check registration first."
                  if en else "尚未选单。去掉核对单和说法选项，先核对登记。")
        return
    if data["reason"] == "RETEST_SDK_INPUT":
        print("Use --sdk-python with one --rule and a fresh --out file. Omit it to verify a saved test."
              if en else "--sdk-python 须配合一项 --rule 和新文件 --out。只复算时去掉 --sdk-python。")
        return
    if data["stage"] == "retest_sdk":
        print("Check the pinned project SDK and audit directory. Keep partial files. No accepted result."
              if en else "请核对项目固定的 SDK 和审计目录。保留中间文件，本次未得到有效复测结果。")
        if "records" in data:
            print(data["records"])
        return
    if data["stage"] == "retest_save":
        print("Keep any partial file. Check the saved bytes and original inputs before trying again."
              if en else "保留残件。先核对保存的文件与原输入，确认结果前不要重复操作。")
        return
    if data["stage"] == "retest":
        print("Check the original record, answer order and separate digests. Use --check for one saved test or --compare for two."
              if en else "核对原记录、答卷顺序和各自的独立指纹。复算一份用 --check，对照两份用 --compare，不追加答卷。")
        return
    if data["reason"] == "INTAKE_WITH_RESUME":
        print("Remove --intake and --customer to resume the saved round." if en else "继续已保存的一轮时去掉 --intake 和 --customer。")
        return
    if data["stage"] == "claim":
        print("Do not use this note. Check the statement, both files and their independent digests."
              if en else "不要使用这份核对单。请核准说法、核对单和调查记录，分别检查独立指纹。")
        return
    if data["reason"] == "CLUE_ARCHIVE":
        print("Keep the clue history. Remove --archive or --sample-archive and use the verified handoff."
              if en else "保留线索记录。去掉 --archive 或 --sample-archive，从已核对的交接继续。")
    if data["reason"] == "RECORD_NEEDS_CASE":
        print("This is a small record. Supply --case CASE SHA256, or ask for a full handoff."
              if en else "这是单条进度。请加上 --case 原案目录 原案指纹，或请对方提供完整交接文件。")
        return
    show_saved(data, en)


def show_saved(data, en):
    if recovery := data.get("recovery"):
        print("Use the last checked files. Verify first if a record exists. These commands use plain Python."
              if en else "只接手已核对的材料。有进度时先复算，再继续。以下命令用普通 Python，不会再发起退款。")
        if recovery.get("verify"):
            print(desk_command(recovery["verify"], en))
        print(desk_command(recovery["resume"], en))
    elif data.get("next") == "CHECK_LAST_SAVE":
        print("Save interrupted. The command below checks for the expected bytes. Do not resubmit."
              if en else "保存中断。请用下面的命令只读检查最后一次准备保存的内容。勿重复交件。")
        print(data["inspect"])
    elif data.get("inspect"):
        print("Preserve the original. Check its contents only. A local digest cannot prove its origin. Do not start over."
              if en else "保留原场，只读核对内部内容。目录内的指纹不能证明来源，请勿重新发起退款。")
        print(data["inspect"])
    elif data.get("next") == "RECHECK_FILES":
        print("Files no longer match. Preserve them. Do not use earlier resume commands."
              if en else "材料已无法核对。保留原件，勿使用上面的接手命令。")
    else:
        print("Check the paths, original files and independently held digests. Do not repeat a refund."
              if en else "请检查路径、原件和独立保存的指纹，勿重复发起退款。")
    if data.get("records"):
        print(data["records"])
