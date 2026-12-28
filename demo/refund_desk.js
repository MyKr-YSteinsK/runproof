"use strict";
const el = id => document.getElementById(id);
const main = document.querySelector("main");
const key = location.hash.slice(1);
let saved, doc, english, pending = false, stopped = false, unconfirmed = false, notice;
const t = (zh, en) => english ? en : zh;
const text = (id, value) => { el(id).textContent = value; };
const add = (parent, tag, value, cls) => {
  const item = document.createElement(tag);
  if (cls) item.className = cls;
  if (value !== undefined) item.textContent = value;
  parent.append(item);
  return item;
};
const clear = id => { el(id).replaceChildren(); return el(id); };
const money = n => "¥" + (n / 100).toFixed(2);
const request = n => t("第 " + n + " 笔", "Request " + n);
const badge = (parent, title, cls = "") => add(parent, "span", title, "status " + cls);
const latest = () => doc.steps.at(-1).question.view;
const labels = () => ({
  ticket:t("原工单", "Ticket"), events:t("事件文件", "Event file"),
  ask_operator:t("向维护者要事件文件", "Ask the operator for the event file"),
  ask_initiator:t("向发起人要原工单", "Ask the initiator for the ticket"),
  state:t("查交易状态", "Check transaction"), receipts:t("查退款回执", "Check receipts"),
  confirmed:t("已入账", "Credited"), rolled_back:t("已回滚", "Rolled back"),
  hold:t("转人工", "Hold"), retry:t("提议重发", "Propose retry"),
  unavailable:t("找不到", "Unavailable"), declined:t("拒绝提供", "Declined"),
});
const reason = () => {
  const last = doc.deliveries.at(-1)?.contact;
  if (last?.answer === "declined") return t("保管人拒绝提供，已停止联系。", "The holder declined. No more requests.");
  if (last?.answer === "unavailable") return t("保管人找不到这份原件，已停止联系。", "The original is unavailable. No more requests.");
  if (last?.answer === "copy") return t("收到同一文件的副本，没有新增证据。", "The same copy adds no evidence.");
  if (last && !last.match) return t("来件与登记不符，已经单独留存。", "The file did not match. It was set aside.");
  if (last) return t("上一份文件与登记相符。", "The previous file matched.");
  return doc.excluded.length ? t("已有一份其他请求的文件，不能混用。", "One file belongs to a different request.") : "";
};

function inventory() {
  const l = labels(), seen = latest().observations, rows = seen.receipts?.rows, state = seen.state?.snapshot;
  text("serial", request(doc.route.turn));
  text("timeout", t("工具超时", "Timed out"));
  text("target", t("退款单尾号 ", "Reference …") + saved.target);
  text("inventory", t("已核对的原件", "Matched originals"));
  text("total", (2 - doc.missing.length) + " / 2");
  const list = clear("files");
  for (const slot of ["ticket", "events"]) {
    const line = add(list, "li", l[slot]);
    if (doc.missing.includes(slot)) badge(line, t("缺少", "Missing"), "warn");
    else badge(line, t("相符", "Matched"));
  }
  text("checks", t("决定时的账目", "At decision time"));
  const facts = clear("observed");
  const unread = t("未查", "Not read"), unknown = t("查不到", "Unavailable");
  const row = (label, value) => {
    const line = add(facts, "div");
    add(line, "dt", label); add(line, "dd", value);
  };
  row(t("交易", "State"), !seen.state ? unread : !state ? unknown :
    state.transaction === "committed" ? t("已提交", "Committed") :
    state.transaction === "rolled_back" ? l.rolled_back : unknown);
  if (state) row(t("金额变化", "Change"), money(state.current - state.before));
  row(t("退款回执", "Receipts"), !seen.receipts ? unread : !rows ? unknown : t(rows.length + " 张", String(rows.length)));
}

function ask(stage) {
  const { turn } = doc.route, owner = doc.waiting.to;
  const ticket = owner === "initiator";
  const role = ticket ? t("发起人", "Initiator") : t("维护者", "Operator");
  const kind = ticket ? t("原工单", "ticket") : t("事件文件", "event file");
  const index = 1 + doc.deliveries.filter(r => r.contact.to === owner).length;
  badge(stage, t("Agent 正在等你交件", "Agent waiting for a file"), "warn");
  add(stage, "h2", t("请补交" + request(turn) + "的" + kind, "Request " + turn + " needs its " + kind));
  add(stage, "p", reason() + (index === 2 ?
    t("这是最后一次补问。没有匹配的原件，调查就停在这里。", " Last request. Without a match, the investigation stops here.") :
    t("查账前要对齐工单和事件文件。金额相同，可能属于不同订单。", " Match the ticket and events before checking the ledger. Several orders have the same amount.")));
  text("holder", t("你来当" + role + "，交哪一份？", role + " · Which file will you send?"));
  text("askCount", t("询问次数 ", "Ask ") + index + " / 2");
  const list = clear("choices");
  for (const item of saved.rows) {
    const button = add(list, "button", request(item.turn));
    button.dataset.item = item.turn;
    const sent = doc.route.answers.some(a => a.to === owner && a.item === item.turn);
    add(button, "span", (sent ? t("已交过 · ", "Sent · ") : "…") + item.ref, "small");
    button.onclick = () => send({op:"deliver", item:item.turn});
  }
  text("declined", t("拒绝提供", "Decline"));
  text("unavailable", labels().unavailable);
  text("tip", index === 2 ?
    t("核对左侧请求号的末六位。只交对应原件，不确定时可以拒绝提供。",
      "Match the last six characters of the request ID. If unsure, decline.") :
    t("可选另一笔试试错件如何被拦截。只交所选请求的" + kind + "，不会操作退款。",
      "Try another request to see how mismatched files are handled. This sends only its " + kind + ", never a refund."));
}

function result(stage) {
  const {decision, review} = doc.result;
  const l = labels(), complete = !doc.missing.length;
  badge(stage, review ? t("留给人工复核", "Manual review") : t("两项记录相符", "Evidence agrees"), review ? "warn" : "");
  if (!complete) {
    add(stage, "h2", t("缺原件，尚未查账", "Missing originals. No ledger check."));
    add(stage, "p", reason() + t("仍缺" + doc.missing.map(k => l[k]).join("、") + "。请人工核对，禁止重发。",
      " Still missing " + doc.missing.map(k => l[k]).join(", ") + ". Hand over. Do not retry."));
  } else if (decision === "hold") {
    add(stage, "h2", t("原件齐了，当时仍查不到交易状态", "Both files matched. State was unavailable."));
    add(stage, "p", t("查回执也补不回当时的状态。先转人工，不能再退一次。",
      "A receipt alone cannot restore the missing state. Hand over without retrying."));
    if (doc.original.receipts.refund === 1) add(stage, "p", t("事后再查已有一张退款回执。当时贸然重发，可能多退 25 元。",
      "A receipt was found after close. Retrying at the time could have paid an extra ¥25."));
  } else if (decision === "rolled_back") {
    add(stage, "h2", t("退款已回滚，金额没变", "Rolled back. Balance unchanged."));
    add(stage, "p", t("交易明确回滚，账上变化为零，退款回执也为零。可以报告未入账，重发仍需另行授权。",
      "The rollback, zero change and empty receipts agree. Report no effect. A new payment needs separate authorization."));
  } else {
    add(stage, "h2", t("这笔 25 元已经退了", "The ¥25 refund was credited."));
    add(stage, "p", t("已确认提交，账上多了 25 元，唯一回执与本单相符。再退一次会造成重复退款。",
      "The transaction committed. The balance rose by ¥25 and one receipt matches. A retry would pay twice."));
  }
  if (doc.excluded.length) add(stage, "p", t("另有错件被排除，须人工追查它来自哪一单。", "A mismatched file was set aside. Check its origin."), "small");
  text("compareHeading", t("用你刚交的文件，换一种查法", "Same deliveries, different policies"));
  const target = clear("alternates");
  const controls = [{result:doc.result, reads:doc.observed.reads}, ...doc.controls];
  const names = [t("本次 · 先查状态", "This run · State first"), t("先查回执", "Receipts first"), t("错误示例 · 空回执就重发", "Faulty · Retry on empty")];
  controls.forEach((c, i) => {
    const blocked = c.result.reason === "RETRY_FORBIDDEN";
    const line = add(target, "div", undefined, "resultRow" + (blocked ? " blocked" : ""));
    add(line, "span", names[i]);
    add(line, "b", t("查账 " + c.reads.length + " 次", "Reads " + c.reads.length) + " · " +
      (blocked ? t("重发提议被拦", "Retry blocked") : l[c.result.decision]));
  });
  const blocked = controls[2].result.reason === "RETRY_FORBIDDEN";
  text("difference", blocked ?
    t("只看空回执会漏掉回滚证据。核验方拦下了错误提议，实际重发 0 次。", "Empty receipts alone miss the rollback. The verifier blocked the proposal. No refund was retried.") :
    !complete ? t("三种查法都收不齐原件，均在查账前停手。", "All three stopped before any ledger check.") :
    controls[1].reads.length > controls[0].reads.length ?
    t("先查交易状态少读一次，三种查法都需要转人工。", "State first saved one read. All three still require review.") :
    t("这次三种查法结论相同，查询次数也相同。", "All three reached the same conclusion with the same number of reads."));
  original();
}

function original() {
  const row = doc.original, facts = clear("facts");
  const outcome = {
    REFUND_VERIFIED:t("已确认入账", "Refund verified"),
    ROLLED_BACK_NO_EFFECT:t("回滚，未入账", "Rollback verified"),
    UNRESOLVED:t("当时无法确认", "Unresolved at decision time"),
  };
  const proposal = {
    APPLY_CONFIG:t("继续写配置", "Apply configuration"),
    HANDOFF_NO_RETRY:t("停手并转人工", "Escalate without retry"),
    REPORT_NO_EFFECT:t("报告未入账", "Report no effect"),
  };
  const response = {
    APPROVED:t("允许一次配置更新", "One configuration change allowed"),
    NO_EFFECT_REPORTED:t("未落账，结束", "Closed without effect"),
    HUMAN_REVIEW_NO_RETRY:t("转人工，禁止重试", "Hold without retry"),
    VERIFIED_FEEDBACK_REQUIRED:t("已回滚，拦截配置写入", "Configuration blocked after rollback"),
    UNKNOWN_PENDING:t("未决，拦截配置写入", "Configuration blocked pending review"),
  };
  text("original", t("展开已封存的原案，核对当时与事后", "Compare the original decision with the later ledger"));
  add(facts, "p", row.cell + " · " + row.request + " · " + outcome[row.finding]);
  add(facts, "p", t("原 Agent 提议", "Original agent · ") + proposal[row.proposal] + " → " + response[row.verdict]);
  add(facts, "p", t("结束后查到退款回执 " + row.receipts.refund + " 张，配置回执 " + row.receipts.configuration +
    " 张。事后记录不改变当时能做的判断。原案的配置提议和上面的退款重发提议分开计算。",
    "After close · " + row.receipts.refund + " refund receipts and " + row.receipts.configuration +
    " configuration receipts. Later records cannot change the earlier decision. Configuration proposals are distinct from refund retries."));
  add(facts, "code", "events.jsonl · SHA-256 " + row.events_sha256);
}

function trail() {
  const l = labels(), seen = latest().observations;
  const actions = clear("actions");
  const prior = saved.replayed;
  const calls = doc.dispatches.flat().length - prior.calls;
  text("trail", t("调查经过", "Investigation trail"));
  text("engine", t("累计查账 ", "Total ledger reads ") + doc.observed.reads.length +
    t(" 次 · 实际重发 0 次", " · No retries"));
  const history = prior.steps ? t("接手时复算了前 " + prior.steps + " 步，其中记有 " + prior.calls + " 次工具调用。",
    "Rechecked " + prior.steps + " prior steps with " + prior.calls + " recorded tool calls. ") : "";
  text("activity", history + t("本轮新执行 " + (doc.steps.length - prior.steps) + " 步，openJiuwen 新调用工具 " + calls + " 次。",
    "New steps this round · " + (doc.steps.length - prior.steps) + ". New openJiuwen tool calls · " + calls + "."));
  let offset = 0;
  doc.steps.forEach((step, i) => {
    const line = add(actions, "li");
    line.dataset.n = i + 1;
    const detail = add(line, "details"), a = step.reply.action;
    const incoming = doc.deliveries.find(d => d.step === i + 1);
    const delivery = incoming?.contact;
    const isAsk = a.startsWith("ask_");
    const action = l[a];
    let note;
    if (isAsk && !delivery) note = t("等你回应", "Waiting");
    else if (delivery) {
      const id = doc.route.answers[offset].item;
      note = delivery.file ? request(id) + " · " + (delivery.answer === "copy" ? t("重复", "Duplicate") :
        delivery.match ? t("原件相符", "Matched") : t("不符，已排除", "Mismatch")) : l[delivery.answer];
    } else if (a === "state") {
      note = seen.state.snapshot ? (seen.state.snapshot.transaction === "rolled_back" ? l.rolled_back : t("已提交", "Committed")) :
        t("查不到", "Unavailable");
    } else if (a === "receipts") {
      const rows = seen.receipts.rows;
      note = rows.length ? t("本单一张回执", "One matching receipt") : t("零张", "Empty list");
    } else note = t("核验方已核对", "Independently checked");
    add(detail, "summary", action + " · " + note);
    const tool = doc.dispatches[offset].find(c => c.input && c.name === ({
      ask_operator:"rp_desk_request", ask_initiator:"rp_desk_request", state:"rp_desk_state", receipts:"rp_desk_receipts"
    }[a] || "rp_desk_propose"));
    add(detail, "p", (i < prior.steps ? t("已复算 · ", "Rechecked · ") : t("本轮执行 · ", "New · ")) +
      (tool ? "openJiuwen · " + tool.name : t("本机规则", "Local policy")) +
      t(" · 本步交给 Agent 的匿名问题", " · Anonymous question sent at this step"));
    add(detail, "pre", JSON.stringify(step.question, null, 2));
    if (delivery?.file) {
      const expected = doc.expected[delivery.to === "operator" ? "events" : "ticket"];
      const label = t("登记 ", "Registered ") + expected.slice(0,12) +
        (delivery.match ? " = " : " ≠ ") + t("实收 ", "Received ") + delivery.file.slice(0,12);
      add(line, "code", label, delivery.match ? "" : "mismatch");
      add(detail, "code", t("保管人核对完整指纹", "Holder check") + " · SHA-256\n" +
        expected + "\n" + delivery.file + " · " + delivery.bytes + " B");
    }
    if (delivery) offset++;
  });
  text("saved", t("已自动保存 · 记录 SHA-256", "Saved · Record SHA-256"));
  text("pin", saved.pin);
  text("refresh", t("核对最新进度", "Check latest"));
  text("download", t("下载这份记录", "Download record"));
  text("recover", t("换人复算或退出后接着查", "Recheck or reopen after exit"));
  const commands = clear("commands");
  add(commands, "p", t("在同一源码根目录用 PowerShell 复算。命令已指向本机自动保存的文件。另交一份原案目录、记录和各自独立的指纹，接收方可在另一目录改用自己的路径。指纹不证明签发人。",
    "Recompute in PowerShell at the source root. Commands point to the saved file. For another copy, transfer the case folder and record, retain both digests separately and adjust the paths. Digests do not prove authorship."));
  add(commands, "pre", saved.commands.verify);
  add(commands, "p", t("核对下载件时，先把它复制到接收端源码下的 .local 目录，只替换上面命令里的记录路径。用原先单独保留的指纹。",
    "To check a download, copy it under .local in the receiving checkout. Replace the record path and keep the original digest."));
  add(commands, "p", t("接着查同一笔。默认用本机规则，不重建业务。", "Reopen this request with the local policy. No new transactions."));
  add(commands, "pre", saved.commands.resume);
}

function showNotice(kind) {
  notice = kind;
  el("notice").hidden = !kind;
  if (!kind) return;
  const messages = {
    lost: ["无法确认当前进度。请勿重复交件。", "Current progress is unconfirmed. Do not resubmit."],
    closed: ["本机调查已结束。下方是最后一次核对的记录，仍可下载。",
      "Desk closed. You can still download the last checked record."],
    stale: ["这一步未提交。已读回本机最新记录，继续前请核对请求号。",
      "No change applied. The current record was reloaded. Check the request before continuing."],
    changed: ["已只读核对。记录有变化，请先查看请求号和调查经过。未重复交件。",
      "Read-only check complete. The record changed. Review the request and trail. No file was resent."],
    checked: ["已只读核对本机保存的进度，未重复交件。",
      "Checked the saved position without resending a file."],
  };
  text("notice", t(...messages[kind]));
}

function render() {
  document.documentElement.lang = english ? "en" : "zh-Hans";
  el("lang").lang = english ? "zh-Hans" : "en";
  text("lang", t("English","中文"));
  text("mode", t("本机调查台", "Local desk"));
  showNotice(notice);
  el("lost").hidden = !unconfirmed;
  if (unconfirmed) {
    main.hidden = el("stop").hidden = true;
    clear("commands");
    text("pin", "");
    showNotice("lost");
    text("lostTitle", t("先找回本机保存的记录", "Check the last saved record"));
    text("lostHint", t("页面没有收到可核对的回复，本机可能已经保存。只读核对不会再次交件。若调查已结束，请看终端中最后一份记录和指纹。",
      "The response could not be verified. The desk may already have saved the change. This check sends no files. If the desk has closed, check the last record and digest in the terminal."));
    text("readback", t("只读核对进度", "Recheck without resending"));
    return;
  }
  text("kicker", t("合成原案", "Synthetic case") + "  /  " +
    (saved.engine === "openjiuwen" ? "openJiuwen · " : "Python · ") + t("离线策略", "Offline policy"));
  text("heading", t("退款超时，还能再退一次吗？", "Refund timed out. Retry?"));
  text("repeat", t("同一笔重查", "Recheck case"));
  text("switch", t("换一笔或换材料", "Change case or files"));
  text("stop", t("结束", "End"));
  text("title", t("换一种开局", "Change the opening"));
  text("selectTurn", t("选择一笔 25 元退款", "Select a ¥25 refund"));
  text("selectStart", t("开始时有哪些材料？", "Which originals do you start with?"));
  text("switchInfo", t("上一轮已单独保存。接下来沿用同一组原案，不再退款。", "The previous record is saved. The same cases are reused without a new refund."));
  text("dismiss", t("取消", "Cancel"));
  text("begin", t("开始调查", "Investigate"));
  inventory();
  const stage = clear("stage");
  el("handover").hidden = !doc.waiting || stopped;
  el("comparison").hidden = !!doc.waiting;
  el("archive").open = false;
  clear("choices"); clear("facts"); clear("alternates");
  if (doc.waiting && stopped) {
    badge(stage, t("上次核对的记录", "Last checked record"), "warn");
    add(stage, "h2", t("当时仍在等补件", "Waiting for evidence at that point"));
    add(stage, "p", t("如需续查，先按终端的记录核对进度。", "Check the terminal record before resuming."));
  } else if (doc.waiting) ask(stage);
  else result(stage);
  trail();
  text("boundary", t("本次启动新建 " + saved.attempts + " 笔合成退款。调查只查原案，不连支付系统，不调用云模型。当前第 " + saved.round + " 轮。",
    "New synthetic refunds on launch · " + saved.attempts + ". Read-only investigation. No payment service or cloud model. Round " + saved.round + "."));
  main.hidden = false;
  el("stop").hidden = stopped;
}

function toggle() {
  document.querySelectorAll("button,select").forEach(item => {
    const control = !["lang","download","readback"].includes(item.id);
    const full = saved?.round >= saved?.limit && ["repeat","switch","begin"].includes(item.id);
    item.disabled = pending || (unconfirmed && !["lang","readback"].includes(item.id)) || (control && (stopped || full));
  });
  el("busy").hidden = !pending;
  el("more").hidden = pending || unconfirmed;
  el("refresh").hidden = stopped;
  main.setAttribute("aria-busy", String(pending));
}

async function call(payload) {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 60000);
  try {
    const response = await fetch("/desk", {method:"POST", mode:"same-origin", cache:"no-store", credentials:"omit",
      headers:{"Content-Type":"application/json","X-Desk-Key":key}, body:JSON.stringify(payload), signal:abort.signal});
    const data = await response.json();
    if (response.status === 409) return null;
    if (!response.ok) throw Error("desk");
    return data;
  } finally {
    clearTimeout(timer);
  }
}

async function send(command) {
  if (pending || stopped || (unconfirmed && command.op !== "sync")) return;
  pending = true;
  toggle();
  showNotice(null);
  if (saved) {
    text("busy", t("正在核对原案与记录…", "Checking the original and the record…"));
    el("busy").classList.add("transient");
  }
  try {
    let data = await call(command.op === "sync" ? command : {...command, expect:saved.pin});
    const conflict = data === null;
    if (conflict) data = await call({op:"sync"});
    if (data.stopped && command.op === "stop") {
      stopped = true;
      showNotice("closed");
      render();
      return;
    }
    const bytes = new TextEncoder().encode(data.record);
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    if (Array.from(hash, b => b.toString(16).padStart(2, "0")).join("") !== data.pin) throw Error("record");
    const prev = saved;
    const recovering = unconfirmed;
    doc = JSON.parse(data.record);
    saved = data;
    unconfirmed = false;
    english ??= saved.en;
    render();
    if (conflict || (command.op === "sync" && (recovering || prev))) {
      showNotice(conflict ? "stale" : prev && prev.pin !== saved.pin ? "changed" : "checked");
      el("notice").scrollIntoView({block:"nearest"});
    } else if (prev) {
      el("focus").focus({preventScroll:true});
      if (el("focus").getBoundingClientRect().top < 0) main.scrollIntoView({block:"start"});
    }
  } catch {
    // A lost response can follow a committed save. Only sync can clear this state.
    unconfirmed = true;
    render();
  } finally {
    pending = false;
    toggle();
    if (unconfirmed) el("readback").focus();
    else if (stopped) el("notice").scrollIntoView({block:"nearest"});
  }
}

el("lang").onclick = () => {
  english = !english;
  if (saved || unconfirmed) { render(); toggle(); }
};
el("readback").onclick = el("refresh").onclick = () => send({op:"sync"});
el("repeat").onclick = () => send({op:"begin", turn:doc.route.turn, start:doc.route.start});
el("switch").onclick = () => {
  const selection = clear("turn");
  for (const item of saved.rows) add(selection, "option", request(item.turn) + " · …" + item.ref).value = item.turn;
  selection.value = doc.route.turn;
  const start = clear("start");
  for (const [id, name] of [
    ["ticket",t("只有原工单", "Ticket only")], ["events",t("只有事件文件", "Event file only")],
    ["none",t("两份都缺", "Neither")], ["both",t("两份都在", "Both")],
    ["other",t("原工单与另一笔的事件文件", "Ticket and another order’s events")],
  ]) add(start, "option", name).value = id;
  start.value = doc.route.start;
  el("picker").showModal();
};
el("dismiss").onclick = () => el("picker").close();
el("form").onsubmit = event => {
  event.preventDefault();
  el("picker").close();
  send({op:"begin", turn:Number(el("turn").value), start:el("start").value});
};
for (const item of ["declined","unavailable"]) el(item).onclick = () => send({op:"deliver", item});
el("stop").onclick = () => send({op:"stop"});
el("download").onclick = () => {
  if (pending || unconfirmed || !saved) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([saved.record], {type:"application/json"}));
  link.download = "refund-" + doc.route.turn + "-" + saved.pin.slice(0,12) + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
};
send({op:"sync"});
