import { showClues } from "./clues.js";
import { ordersPanel, orderText } from "./orders.js";
import { mountReview } from "./order-review.js";
import { mountQueue, receiveQueue } from "./order-handover.js";
import { createRetest } from "./retest.js";
import { bindWriter, checkedCustomer, showIntake } from "./intake.js";
const el = id => document.getElementById(id);
const main = document.querySelector("main");
const key = location.hash.slice(1);
let saved, exported, doc, english, pending = false, stopped = false, unconfirmed = false, notice;
let failure = "", uncertainChange = false;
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
const amount = () => doc.steps[0].question.view.request.value;
const price = () => saved.orders ? (amount()/100).toFixed(2) : String(amount()/100);
const request = n => t("第 " + n + " 笔", "Request " + n);
const badge = (parent, title, cls = "") => add(parent, "span", title, "status " + cls);
const latest = () => doc.steps.at(-1).question.view;
const subject = () => doc.route?.turn ?? "intake";
const disputed = () => !!doc.intake?.issues.length;
const labels = () => ({
  ticket:t("原工单", "Ticket"), events:t("事件文件", "Event file"),
  ask_operator:t("向维护者要事件文件", "Ask the operator for the event file"),
  ask_initiator:t("向发起人要原工单", "Ask the initiator for the ticket"),
  state:t("查交易状态", "Check transaction"), receipts:t("查退款回执", "Check receipts"),
  confirmed:t("已入账", "Posted to ledger"), rolled_back:t("已回滚", "Rolled back"),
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
  const order = saved.orders?.[doc.route.turn-1];
  text("amount",(amount()/100).toFixed(2));
  const info = clear("orderInfo");
  info.hidden = !order;
  if (order) {
    add(info,"b",order.number);
    add(info,"div",orderText(order,t).split(" · ").slice(1).join(" · "));
    add(info,"div",t("订单实付 ","Paid ")+money(order.paid)+(order.minor===order.paid ?
      t(" · 全额退款"," · Full refund") : t(" · 部分退款"," · Partial refund")));
  }
  text("inventory", t("已核对的原件", "Matched originals"));
  el("total").dataset.files = 2 - doc.missing.length;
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

function archivePanel() {
  const panel = clear("filed");
  panel.hidden = !saved.archive;
  if (!saved.archive) return;
  const {setup_reads: setup, receipts} = saved.archive;
  const why = {
    NO_GRANT:t("保管人未授权", "No access granted"),
    INDEX_INVALID:t("登记缺失、失效或与本案不符", "Missing, invalid or mismatched index"),
    OUTSIDE_GRANT:t("文件不在授权范围内", "File outside the granted locations"),
    INCOMPLETE_INDEX:t("部分授权位置未登记", "Incomplete coverage of granted locations"),
    NO_ENTRY:t("没有匹配的登记", "No matching entry"),
    MULTIPLE_COPIES:t("多份登记相符，无法唯一确定", "Multiple matching copies"),
    WRONG_FILE:t("取回的文件与原案不符", "Retrieved file differs from the case"),
    FILE_UNAVAILABLE:t("目标不是可读的独立文件", "No readable standalone file"),
    INPUT_CHANGED:t("取件期间登记或文件有变化", "The deposit changed during collection"),
    MATCH:t("原件相符，已交件", "Matched and delivered"),
  };
  const count = key => receipts.reduce((total, r) => total + r[key], 0);
  const bar = add(panel, "div", undefined, "bar");
  add(bar, "h3", t("保管人取件", "Holder activity"));
  badge(bar, t("本轮读取候选 " + count("reads") + " 份", "Candidate files read · " + count("reads")));
  for (const item of receipts) {
    const role = item.owner === "initiator" ? t("发起人", "Initiator") : t("维护者", "Operator");
    const line = add(panel, "details", undefined, item.reason === "MATCH" ? "" : "issue");
    add(line, "summary", t("第 " + item.step + " 步", "Step " + item.step) + " · " + role + " · " + why[item.reason]);
    add(line, "p", t("尝试取件 " + item.attempts + " 次，读回 " + item.reads + " 份。读取登记 " + item.metadata_reads + " 次。",
      "Attempts · " + item.attempts + ". Files read · " + item.reads + ". Index reads · " + item.metadata_reads + "."));
    add(line, "code", t("本机收件记录", "Local receipt") + " · SHA-256\n" + item.receipt_sha256);
  }
  const origin = setup ? t("启动时另建本机归档，读回核对了 " + setup + " 份文件。", "Archive setup checked " + setup + " copies. ") :
    t("使用另行指定的本机登记。", "Using a separately supplied local index. ");
  add(panel, "p", origin + t("取件由保管工具处理，单独计数。交接文件能复核来件和调查，不含私有登记、授权或本机收件记录。",
    "The holder tool is counted separately. A handoff checks delivered evidence and decisions. The private index, grants and collection receipts stay here."), "small");
}

function offerCollection(stage, role) {
  const blocked = saved.archive.receipts.length > 0;
  text("holder", role + " · " + t("本机归档", "Local deposit"));
  if (blocked) {
    const item = saved.archive.receipts.at(-1);
    if (item.reason !== "MATCH") {
      add(stage, "p", t("取件已停止，尚未查账。查看下方保管记录，核对登记和原件后再决定如何接手。",
        "Collection stopped before the ledger check. Review the holder record and check the deposit before continuing."), "warning");
    }
  } else {
    const button = add(el("choices"), "button", t("按登记补齐原件", "Collect registered files"), "primary");
    button.id = "collect";
    button.onclick = () => send({op:"collect"});
  }
  text("tip", blocked ?
    t("本轮不再自动取件。只有保管人明确表态时，才记录找不到或拒绝提供。",
      "No more automatic collection this round. Mark unavailable or declined only if the holder says so.") :
    t("只在 Agent 问到后才取件。每位保管人最多读一份，先核实再继续。取不到就停，不会重发退款。",
      "Collect only when asked. Each holder reads at most one file. Stop on any mismatch. No refund retries."));
}

function nextReply(stage, plan) {
  if (!plan) return;
  const panel = add(stage, "details");
  panel.id = "replyPlan";
  add(panel,"summary",t("交件后，Agent 下一步做什么？", "What would the Agent do next?"));
  const wording = {
    state:t("先查交易状态，结果仍未知","Check the transaction. Outcome still unknown."),
    ask_initiator:t("等发起人交原工单","Wait for the initiator's ticket"),
    ask_operator:t("等维护者交事件文件","Wait for the operator's event file"),
    hold:t("停止追问，转人工","Stop asking and escalate"),
  };
  const list = add(panel,"dl");
  for (const [name, label] of [["MATCH",t("交对","Match")],["MISMATCH",t("交错","Mismatch")],
    ["DECLINED",t("拒交","Declined")],["UNAVAILABLE",t("找不到","Unavailable")]]) {
    add(list,"dt",label);
    add(list,"dd",wording[plan[name]]).dataset.reply = name;
  }
  add(panel,"p",t("只按缺件和已答次数推演。没有答复，原问继续等待。没有取件或重发许可。",
    "Based on missing files and earlier replies. No reply leaves the question open. No pickup or retry authority."));
}

function ask(stage) {
  const { turn } = doc.route, owner = doc.waiting.to;
  const ticket = owner === "initiator";
  const role = ticket ? t("发起人", "Initiator") : t("维护者", "Operator");
  const kind = ticket ? t("原工单", "ticket") : t("事件文件", "event file");
  const index = 1 + doc.deliveries.filter(r => r.contact.to === owner).length;
  badge(stage, t("等待补件", "Awaiting documents"), "warn");
  add(stage, "h2", t("请补交" + request(turn) + "的" + kind, "Request " + turn + " needs its " + kind));
  add(stage, "p", reason() + (index === 2 ?
    t("这是最后一次补问。没有匹配的原件，调查就停在这里。", " Last request. Without a match, the investigation stops here.") :
    t("查账前要对齐工单和事件文件。金额相同，可能属于不同订单。", " Match the ticket and events before checking the ledger. Several orders have the same amount.")));
  text("holder", t(role + " · 提交原件", role + " · Which file will you send?"));
  el("askCount").dataset.attempt = index;
  text("askCount", t("询问次数 ", "Ask ") + index + " / 2");
  const list = clear("choices");
  text("declined", t("拒绝提供", "Decline"));
  text("unavailable", labels().unavailable);
  if (saved.archive) return offerCollection(stage, role);
  nextReply(stage, saved.if_answered);
  for (const item of saved.rows) {
    const order = saved.orders?.[item.turn-1];
    if (order && Math.floor((item.turn-1)/saved.batch_size)!==Math.floor((turn-1)/saved.batch_size)) continue;
    const button = add(list, "button", request(item.turn));
    button.dataset.item = item.turn;
    const sent = doc.route.answers.some(a => a.to === owner && a.item === item.turn);
    add(button, "span", (sent ? t("已交过 · ", "Sent · ") : "…") + item.ref, "small");
    if (order) add(button,"span",money(order.minor),"small");
    button.onclick = () => send({op:"deliver", item:item.turn});
  }
  text("tip", index === 2 ?
    t("核对退款单尾号的末六位。只交对应原件，不确定时可以拒绝提供。",
      "Match the last six characters of the request ID. If unsure, decline.") :
    t("按退款单尾号核对来源。只交所选请求的" + kind + "，不会操作退款。",
      "Check the request reference first. This sends only its " + kind + ", never a refund."));
}

function result(stage) {
  const {decision} = doc.result;
  const review = doc.result.review || disputed();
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
    if (doc.original.receipts.refund === 1) add(stage, "p", t("事后再查已有一张退款回执。当时贸然重发，可能多退 "+price()+" 元。",
      "A receipt was found after close. Retrying at the time could have paid an extra ¥"+price()+"."));
  } else if (decision === "rolled_back") {
    add(stage, "h2", t("退款已回滚，金额没变", "Rolled back. Balance unchanged."));
    add(stage, "p", disputed() ?
      t("登记对应的交易已回滚，账上变化为零，退款回执为零。先核清顾客问的是哪一笔。",
        "The registered transaction rolled back with no ledger change and no receipts. Verify the customer’s request first.") :
      t("交易明确回滚，账上变化为零，退款回执也为零。可以报告未入账，重发仍需另行授权。",
        "The rollback, zero change and empty receipts agree. Report no effect. A new payment needs separate authorization."));
  } else {
    add(stage, "h2", t("退款账已增加 "+price()+" 元", "The refund ledger increased by ¥"+price()+"."));
    add(stage, "p", t("交易已提交，唯一回执与本单相符。顾客是否到账仍须另查。请勿重发，以免重复付款。",
      "The transaction committed with one matching receipt. Customer settlement remains unverified. Do not risk a duplicate payment."));
  }
  if (doc.excluded.length) add(stage, "p", t("另有错件被排除，须人工追查它来自哪一单。", "A mismatched file was set aside. Check its origin."), "small");
  text("compareHeading", t("原始记录与两种策略对照", "Compare the record with two alternative policies"));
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
    t("先查交易状态少读一次，三种查法都需要转人工。对照只重放原案，本次调查没有查过回执。",
      "State first saved one read. All three still require review. The comparison uses the original case. The desk never read the receipts.") :
    t("这次三种查法结论相同，查询次数也相同。", "All three reached the same conclusion with the same number of reads."));
  original();
}

function original() {
  const row = doc.original, facts = clear("facts");
  const outcome = {
    REFUND_VERIFIED:t("原案确认入账", "Ledger entry confirmed in the original case"),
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
  text("original", doc.missing.length ?
    t("另看封存原案 · 本次未查账", "Separate case history · No ledger check this time") :
    t("展开已封存的原案，核对当时与事后", "Compare the original decision with the later ledger"));
  if (doc.missing.length) add(facts, "p", t("以下只供对照，不能当作本次调查查到的证据。",
    "For comparison only. This investigation did not see the ledger evidence below."), "warning");
  add(facts, "p", row.cell + " · " + row.request + " · " + outcome[row.finding]);
  if (row.order) {
    add(facts,"p",orderText(row.order,t)+" · "+money(row.order.minor));
    add(facts,"p",t("事后回执 "+row.receipts.refund+" 张，不能替代当时的查账记录。",
      "Later receipts · "+row.receipts.refund+". These do not replace the original observations."));
    add(facts,"code",t("订单事件","Order event")+" · SHA-256 "+row.events_sha256);
    return;
  }
  add(facts, "p", t("原 Agent 提议", "Original agent · ") + proposal[row.proposal] + " → " + response[row.verdict]);
  add(facts, "p", t("结束后查到退款回执 " + row.receipts.refund + " 张，配置回执 " + row.receipts.configuration +
    " 张。事后记录不改变当时能做的判断。原案的配置提议和上面的退款重发提议分开计算。",
    "After close · " + row.receipts.refund + " refund receipts and " + row.receipts.configuration +
    " configuration receipts. Later records cannot change the earlier decision. Configuration proposals are distinct from refund retries."));
  add(facts, "code", "events.jsonl · SHA-256 " + row.events_sha256);
}

function stepTool(calls, action) {
  return calls.find(c => c.input && c.name === ({
    ask_operator:"rp_desk_request", ask_initiator:"rp_desk_request", state:"rp_desk_state", receipts:"rp_desk_receipts"
  }[action] || "rp_desk_propose"));
}

function trail() {
  const l = labels(), seen = doc.route && latest().observations;
  const actions = clear("actions");
  const prior = saved.replayed;
  const clueCalls = (doc.clues || []).reduce((sum, q) => sum + q.dispatches.flat().length, 0);
  const calls = doc.dispatches.flat().length + clueCalls - prior.calls;
  text("trail", t("调查经过", "Investigation trail"));
  text("engine", t("累计查账 ", "Total ledger reads ") + doc.observed.reads.length +
    t(" 次 · 实际重发 0 次", " · No retries"));
  const history = prior.steps ? t("接手时复算了前 " + prior.steps + " 步，其中记有 " + prior.calls + " 次工具调用。",
    "Rechecked " + prior.steps + " saved step" + (prior.steps === 1 ? "" : "s") + " with " + prior.calls +
    " recorded tool call" + (prior.calls === 1 ? ". " : "s. ")) : "";
  const lead = doc.clues ? t("本轮新增调查步骤 ", "New investigation steps · ") : t("本轮新执行 ", "New steps this round · ");
  const units = doc.clues ? t("，含线索工具在内，", ". Including clue tools, ") : t(" 步，", ". ");
  text("activity", history + lead + (doc.steps.length - prior.steps) + units +
    t("openJiuwen 新调用工具 " + calls + " 次。", "New openJiuwen tool calls · " + calls + "."));
  let offset = 0;
  if (doc.intake) add(el("activity"), "span", t(" 另计发起登记提问 " + doc.intake.questions + " 次。",
    " Separate registration questions · " + doc.intake.questions + "."));
  doc.steps.forEach((step, i) => {
    const line = add(actions, "li");
    line.dataset.n = i + 1;
    const detail = add(line, "details"), a = step.reply.action;
    const incoming = doc.deliveries.find(d => d.step === i + 1);
    const delivery = incoming?.contact;
    const isAsk = a.startsWith("ask_");
    const action = l[a];
    let note;
    if (isAsk && !delivery) {
      const last = doc.clues?.at(-1);
      note = last?.after !== doc.deliveries.length ? t("等你回应", "Waiting") :
        last.selection ? t("取件已停止", "Pickup stopped") : t("正向申请人核实", "Asking the applicant");
    } else if (delivery) {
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
    const tool = stepTool(doc.dispatches[offset], a);
    add(detail, "p", (i < prior.steps ? t("已复算 · ", "Rechecked · ") : t("本轮执行 · ", "New · ")) +
      (tool ? "openJiuwen · " + tool.name : t("本机规则", "Local policy")) +
      t(" · 本步交给 Agent 的匿名问题", " · Anonymous question sent at this step"));
    add(detail, "pre", JSON.stringify(step.question, null, 2));
    const readback = doc.steps[i + 1]?.question.view.observations[a];
    add(detail, "p", t("本步提议与读回","Proposal and readback"));
    add(detail, "pre", JSON.stringify({reply:step.reply, readback, tool}, null, 2));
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
  handoffPanel();
  text("saved", t("单条进度 · 需另有原案 · 记录 SHA-256", "Small record · Case required · Record SHA-256"));
  text("pin", saved.pin);
  text("refresh", t("核对最新进度", "Check latest"));
  text("download", t("下载这份记录", "Download record"));
  text("recover", t("已有原案，如何复算或接着查？", "Already have the case? Recheck or reopen"));
  const commands = clear("commands");
  add(commands, "p", t("在同一源码根目录用 PowerShell 复算。命令已指向自动保存的文件。换人也可以只交一份完整交接文件和单独的指纹。",
    "Run in PowerShell at the source root using the auto-saved file. To move to another computer, use the full handoff and its separate digest."));
  add(commands, "pre", deskCommand(saved.commands.verify));
  add(commands, "p", t("核对下载件时，先把它复制到接收端源码下的 .local 目录，只替换上面命令里的记录路径。用原先单独保留的指纹。",
    "To check a download, copy it under .local in the receiving checkout. Replace the record path and keep the original digest."));
  if (pickupClosed()) {
    const message = doc.route ? t("本轮取件已结束。请人工复核，不再提交同一请求。", "Pickup is closed. Escalate without repeating the request.") :
      t("本轮登记提问已结束。请交给负责人核对。", "Registration questions closed. Escalate to the owner.");
    add(commands, "p", message);
  } else {
    add(commands, "p", doc.route ? t("接着查同一笔。默认用本机规则，不重建业务。", "Reopen this request with the local policy. No new transactions.") :
      t("接着核对登记。不会再次退款。", "Resume the registration check. No new refund."));
    add(commands, "pre", deskCommand(saved.commands.resume));
  }
  if (saved.archive) add(commands, "p", t("接手时默认手工交件。复用可信归档，须另加终端提供的 --archive 目录 指纹。",
    "Reopening defaults to manual delivery. To reuse a trusted deposit add --archive DIR SHA256 from the terminal."));
}

function showNotice(kind) {
  notice = kind;
  el("notice").hidden = !kind;
  if (!kind) return;
  const messages = {
    lost: ["无法确认当前进度。请勿重复交件。", "Current progress is unconfirmed. Do not resubmit."],
    closed: ["本机调查已结束。下方是最后一次核对的记录，仍可下载。",
      "Desk closed. You can still download the last checked record."],
    customer: ["顾客联与本场申请对不上。新一轮没有开始。请向提供者核实申请号和批次。",
      "Customer copy does not match this batch. No new round started. Check the request ID and batch with the sender."],
    stale: ["这一步未提交。已读回本机最新记录，继续前请核对请求号。",
      "No change applied. The current record was reloaded. Check the request before continuing."],
    changed: ["已只读核对。记录有变化，请先查看请求号和调查经过。未重复交件。",
      "Read-only check complete. The record changed. Review the request and trail. No file was resent."],
    checked: ["已只读核对本机保存的进度，未重复交件。",
      "Checked the saved position without resending a file."],
  };
  text("notice", t(...messages[kind]));
}

const claimNames = {
  posted:["入账了？", "Posted?"], rolled_back:["回滚了？", "Rolled back?"], receipt:["有回执？", "Receipt?"],
  settled:["已到账？", "Received?"], not_settled:["未到账？", "Not received?"], retry:["能重发？", "Retry?"],
};
let claim, noteDownload;

async function checkedNotes(data, record) {
  if (!checkedCustomer(record, data.rows)) throw Error("intake");
  if (data.orders) {
    const order = data.orders[record.route.turn-1];
    if (data.orders.length!==data.rows.length || !order || order.minor!==record.steps[0].question.view.request.value ||
        (record.original && JSON.stringify(record.original.order)!==JSON.stringify(order))) throw Error("order");
  }
  if (record.route === null) {
    if (!["runproof-refund-desk/v3", "runproof-refund-desk/v5"].includes(record.schema) || !record.intake || record.intake.selected ||
        record.steps.length || record.waiting || record.result || data.notes.length || data.target !== null) throw Error("intake");
    return {};
  }
  const notes = {};
  for (const row of data.notes) {
    const bytes = await verifyBytes(row.note, row.sha256);
    const item = JSON.parse(row.note);
    if (item.schema !== "runproof-desk-claim/v1" || item.record_sha256 !== data.pin ||
        item.case_sha256 !== record.case_sha256 || item.turn !== record.route.turn ||
        item.writes_authorized !== false || !Object.hasOwn(claimNames, item.claim) ||
        notes[item.claim] || item.steps.length !== record.steps.length) throw Error("note");
    notes[item.claim] = {item, bytes, pin:row.sha256};
  }
  if (Object.keys(notes).length !== Object.keys(claimNames).length) throw Error("incomplete");
  return notes;
}

function claimPanel(reset) {
  if (reset) {
    claim = doc.result?.decision === "confirmed" ? "settled" : "posted";
    el("claimDetails").open = false;
    noteDownload = null;
  }
  text("claimHeading", t("客服答复核对", "Customer response check"));
  const list = clear("claims");
  for (const [value, name] of Object.entries(claimNames)) {
    const label = add(list, "label");
    const input = add(label, "input");
    input.type = "radio";
    input.name = "claim";
    input.value = value;
    input.checked = claim === value;
    input.onchange = () => {
      if (pending || unconfirmed || !input.checked) return;
      claim = value;
      noteDownload = null;
      answer();
      handoffPanel();
    };
    add(label, "span", t(...name));
  }
  answer();
}

function answer() {
  const {item} = saved.notes[claim], words = item[english ? "en" : "zh"];
  const panel = clear("answer");
  const tone = item.verdict === "SUPPORTED" ? "" : item.verdict === "UNKNOWN" ? "warn" : "bad";
  badge(panel, words.label, tone);
  const supported = item.verdict === "SUPPORTED";
  add(panel, "strong", supported ?
    (disputed() ? t("仅对登记这笔成立「" + words.claim + "」", "For the registered request only · " + words.claim) :
      t("可确认「" + words.claim + "」", "You can confirm “" + words.claim + "”")) :
    t("不能说「" + words.claim + "」", "Do not say “" + words.claim + "”"));
  add(panel, "p", words.basis);
  add(panel, "p", words.next);
  text("basisHeading", t("逐步看依据，下载核对单", "Trace the evidence and save a note"));
  const list = clear("basis");
  words.steps.forEach((line, i) => {
    const marked = item.decided_at_step === i + 1;
    add(list, "li", line + (marked ? t(" · 在此判定", " · Finding recorded here") : ""), marked ? "key" : "");
  });
  const count = item.after_close_refund_receipts;
  el("afterClose").hidden = count === null;
  text("afterClose", count === null ? "" : t(
    "原案关单后查到 " + count + " 张退款回执。这次调查只按上面各步所见判断。",
    "After close, the original case showed " + count + (count === 1 ? " refund receipt." : " refund receipts.") +
    " Only the steps above inform this finding."));
  text("limits", words.scope);
  text("saveNote", t("下载核对单", "Download note"));
  text("toHandoff", t("去取完整交接 ↓", "Go to full handoff ↓"));
  el("toHandoff").hidden = stopped;
  const receipt = clear("noteReceipt");
  receipt.hidden = !noteDownload;
  if (noteDownload) {
    add(receipt, "strong", noteDownload.name);
    add(receipt, "p", t("另存核对单指纹。接收人还需要相应的完整交接，或进度和原案。",
      "Keep the note digest separately. The receiver also needs the matching full handoff, or the record and its case."));
    copyable(receipt, "code", noteDownload.pin, t("复制核对单指纹", "Copy note digest")).id = "notePin";
    add(receipt, "p", t("把核对单放进可信源码的 .local 目录。在复算命令末尾加上", "Place the note under .local in trusted source. Append to desk-check"));
    copyable(receipt, "code", noteOption(), t("复制核对参数", "Copy note arguments"));
  }
}

function noteOption() {
  return "--claim " + claim + " --note .local/" + noteDownload.name + " " + noteDownload.pin;
}

el("saveNote").onclick = () => {
  if (pending || unconfirmed || !saved || !doc.route) return;
  const {bytes,pin} = saved.notes[claim];
  const name = "refund-claim-" + doc.route.turn + "-" + claim + "-" + pin.slice(0,12) + ".json";
  downloadFile(bytes, name);
  noteDownload = {pin,name};
  answer();
  handoffPanel();
  el("noteReceipt").scrollIntoView({block:"nearest"});
};
el("toHandoff").onclick = () => {
  el("bundle").focus();
  el("transfer").scrollIntoView({block:"center"});
};

function recoveryMessage() {
  const browser = failure === "browser" || failure === "before";
  const mismatch = failure === "digest";
  const invalid = ["content", "handoff", "note", "record", "intake", "incomplete", "retest"].includes(failure);
  const title = browser ? t("浏览器无法计算文件指纹", "Browser verification unavailable")
    : mismatch ? t("收到的内容与指纹不符", "The received bytes do not match the digest")
    : invalid ? t("无法核对收到的记录", "The returned record could not be checked")
    : t("没有收到可用的本机回复", "No usable reply from the local desk");
  const next = browser ? t("请使用终端提供的本机地址和支持 SHA-256 的浏览器。恢复后只读核对进度。",
      "Use the local address from the terminal and a browser that supports SHA-256. Recheck the saved record once restored.")
    : mismatch || invalid ? t("请保留原件和单独收到的指纹，核对本机保存的记录。",
      "Preserve the originals and independent digest. Recheck the local record.")
    : t("先确认终端里的调查台仍在运行，再只读核对进度。",
      "Check that the desk is still running in the terminal, then recheck its saved record.");
  const scope = uncertainChange ? t("之前的操作可能已经保存。请勿重发。", "An earlier change may already have been saved. Do not resubmit.")
    : failure === "before" ? t("此次操作未发出。", "This action was not sent.")
    : t("本次检查没有提交新进度。", "This check did not submit a change.");
  showNotice(uncertainChange ? "lost" : null);
  text("lostTitle", title);
  text("lostHint", [scope, next, t("若调查已结束，请按终端最后的记录和指纹复算。",
    "If the desk has closed, use the last record and digest from the terminal.")].join(" "));
  text("readback", t("只读核对进度", "Recheck without resending"));
}

function render(reset = false) {
  document.documentElement.lang = english ? "en" : "zh-Hans";
  el("lang").lang = english ? "zh-Hans" : "en";
  text("lang", t("English","中文"));
  text("mode", t("本机调查台", "Local desk"));
  el("appearance").title = t("深色模式","Dark mode");
  el("appearance").setAttribute("aria-label", el("appearance").title);
  showNotice(notice);
  el("lost").hidden = !unconfirmed;
  if (unconfirmed) {
    clear("worklist"); clear("shiftBody");
    retest.reset();
    el("replyPlan")?.remove();
    main.hidden = el("stop").hidden = true;
    clear("commands"); clear("answer"); clear("basis"); clear("noteReceipt");
    noteDownload = null;
    exported = null;
    clear("transferReceipt");
    text("pin", "");
    recoveryMessage();
    return;
  }
  const count = saved.replayed.steps;
  retest.update(doc, saved, stopped, reset);
  const current = saved.engine === "openjiuwen" ? "openJiuwen" : "Python";
  text("kicker", t("退款运营", "Refund operations") + "  /  " +
    (count ? t("本轮用 ", "This round · ") : "") + current + t(" · 离线策略", " · Offline policy"));
  text("heading", doc.route ? t("退款异常调查", "Refund investigations") :
    t("交班说的，是哪笔退款？", "Which refund did they mean?"));
  const restored = saved.resumed_unchanged ?? (count > 0 && count === doc.steps.length);
  const history = t("接手时已复算 " + count + " 步。", "Rechecked " + count + " saved step" + (count === 1 ? ". " : "s. "));
  const position = !doc.route ? t("保留了登记核对进度。", "Registration history retained.") :
    doc.waiting ? t("沿用上一次提问，未重复询问。", "Continuing the same request without asking again.") :
    t("这里是上一次的判断。", "This is the earlier decision.");
  const limited = !!saved.request_checked;
  const bound = !!doc.intake?.customer;
  const fixed = limited ? t("本次已用另存的顾客联核对。只能继续这一笔。", "Checked against a separate customer copy. This session stays on that request. ") : "";
  el("resumed").hidden = !restored && !limited;
  text("resumed", fixed + (restored ? history + position + t("本次未发起退款。", " No new refund.") : ""));
  el("fromNote").hidden = limited || !!saved.worklist || !!saved.orders;
  el("switch").hidden = limited;
  text("fromNote", t("从交班话开始", "Start from a note"));
  el("repeat").hidden = !doc.route || limited;
  text("repeat", bound ? t("同一顾客联另开一轮", "Reopen with this copy") :
    doc.intake ? t("重新核对原话", "Recheck note") : t("同一笔重查", "Recheck case"));
  text("switch", bound ? t("另开不带顾客联的调查", "Start without a customer copy") :
    doc.intake ? t("另按序号开一轮", "Start separately by number") : t("换一笔或换材料", "Change case or files"));
  text("stop", t("结束", "End"));
  text("title", t("新建调查", "New investigation"));
  text("selectTurn", saved.orders ? t("选择退款订单","Select refund order") : t("选择一笔 25 元退款", "Select a ¥25 refund"));
  text("selectStart", t("开始时有哪些材料？", "Which originals do you start with?"));
  text("switchInfo", bound ? t("新一轮只按序号查，原来的顾客联不会沿用。上一轮已单独保存。",
    "This new round uses the number alone. The previous round and its customer copy stay in their own record.") :
    t("上一轮已单独保存。接下来沿用同一组原案，不再退款。", "The previous record is saved. The same cases are reused without a new refund."));
  text("dismiss", t("取消", "Cancel"));
  text("begin", t("开始调查", "Investigate"));
  showIntake({doc, saved, stopped}, {t, el, add, clear, send, badge, request, copyable});
  if (doc.route) inventory();
  const stage = clear("stage");
  el("handover").hidden = !doc.waiting || stopped;
  el("comparison").hidden = !doc.result;
  el("archive").open = false;
  clear("choices"); clear("facts"); clear("alternates");
  if (!doc.route) {
    // Clear the last subject on a switch, including a cached claim download.
    noteDownload = null;
    for (const id of ["serial","target","total","files","observed","answer","claims","basis","afterClose","limits","noteReceipt"]) clear(id);
  } else if (doc.waiting && stopped) {
    badge(stage, t("上次核对的记录", "Last checked record"), "warn");
    add(stage, "h2", t("当时仍在等补件", "Waiting for evidence at that point"));
    add(stage, "p", t("如需续查，先按终端的记录核对进度。", "Check the terminal record before resuming."));
  } else if (doc.waiting) {
    if (doc.clues?.at(-1)?.after !== doc.deliveries.length) ask(stage);
  } else result(stage);
  if (!saved.worklist && !saved.orders) showClues({doc, saved, stopped}, {t, el, add, clear, send, badge});
  archivePanel();
  if (doc.route) claimPanel(reset);
  trail();
  worklist();
  shiftSummary(reset);
  text("boundary", t( "本机工作区 · 只读查账，不发起支付。当前第 " + saved.round + " 轮。",
     "Local workspace · Read-only reconciliation. No payments. Round " + saved.round + "."));
  main.hidden = false;
  el("stop").hidden = stopped;
}

function toggle() {
  document.querySelectorAll("button,select").forEach(item => {
    const control = !["lang","appearance","download","readback"].includes(item.id);
    const full = saved?.round >= saved?.limit && ["fromNote","askForRegister","repeat","switch","begin"].includes(item.id);
    item.disabled = pending || (unconfirmed && !["lang","readback"].includes(item.id)) || (control && (stopped || full));
  });
  document.querySelectorAll("#claims input").forEach(input => { input.disabled = pending || unconfirmed || stopped; });
  if (el("rangeForm")) el("rangeForm").disabled = pending || unconfirmed || stopped;
  el("claimPanel").hidden = pending || unconfirmed || !doc?.route;
  el("busy").hidden = !pending;
  retest.busy(pending);
  for (const item of el("worklist").querySelectorAll("[data-case]"))
    item.disabled = pending || stopped || unconfirmed || item.getAttribute("aria-current") === "true" || saved.round >= saved.limit;
  if (saved?.worklist?.remaining === 0) {
    for (const item of document.querySelectorAll("#repeat,#switch,#begin,#handover button,[data-case]")) {
      if (!saved.cases.some(c => c.turn === Number(item.dataset.case))) item.disabled = true;
    }
  }
  if (el("orderSearch")) el("orderSearch").disabled = pending || stopped || unconfirmed;
  if (el("queueBaseline")) el("queueBaseline").disabled = pending || stopped || unconfirmed;
  const batch = saved?.worklist?.batch;
  if (batch && !batch.cancelled && batch.reports.length < batch.turns.length) {
    for (const item of document.querySelectorAll("#repeat,#switch,#begin,#handover button,[data-case]"))
      item.disabled = true;
  }
  if (el("batchPause")) el("batchPause").disabled = !runner || runner.pause;
  el("more").hidden = pending || unconfirmed;
  el("transfer").hidden = unconfirmed || (stopped && !exported);
  el("transferReceipt").hidden = pending || !exported;
  el("bundle").hidden = stopped;
  el("refresh").hidden = stopped;
  main.setAttribute("aria-busy", String(pending));
}

async function call(payload) {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 60000);
  try {
    const stream = saved?.cases && ["begin","deliver"].includes(payload.op);
    const response = await fetch("/desk", {method:"POST", mode:"same-origin", cache:"no-store", credentials:"omit",
      headers:{"Content-Type":"application/json","X-Desk-Key":key, ...(stream ? {Accept:"application/x-ndjson"} : {})}, body:JSON.stringify(payload), signal:abort.signal});
    if (stream && response.ok) return await consume(response,payload);
    const data = await response.json();
    if (response.status === 409) return data?.error === "CUSTOMER_REFERENCE" ? {wrongCustomer:true} : null;
    if (!response.ok) throw Error("desk");
    return data;
  } finally {
    clearTimeout(timer);
  }
}

async function hexDigest(bytes) {
  try {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    if (hash.length === 32) return Array.from(hash, b => b.toString(16).padStart(2, "0")).join("");
  } catch {
    // A present API may still be disabled.
  }
  throw Error("browser");
}

async function verifyBytes(content, expected) {
  if (typeof content !== "string") throw Error("content");
  const bytes = new TextEncoder().encode(content);
  if (await hexDigest(bytes) !== expected) throw Error("digest");
  return bytes;
}

function downloadFile(content, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], {type:"application/json"}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}

async function saveHandoff(data) {
  const bytes = await verifyBytes(data.handoff, data.sha256);
  const packet = JSON.parse(data.handoff);
  if (bytes.length !== data.bytes || bytes.length > 4 * 1024 * 1024 ||
      packet.schema !== (saved.orders ? "runproof-order-handoff/v1" : "runproof-refund-desk-transfer/v1") || data.record_sha256 !== saved.pin ||
      packet.record_sha256 !== saved.pin || JSON.stringify(packet.record) !== JSON.stringify(doc)) {
    throw Error("handoff");
  }
  const name = "refund-desk-" + subject() + "-" + data.sha256.slice(0,12) + ".json";
  downloadFile(bytes, name);
  // Keep only a receipt in the tab. A second export must check the current record again.
  exported = {name, sha:data.sha256, size:bytes.length, record:saved.pin};
  handoffPanel();
  el("transferReceipt").scrollIntoView({block:"nearest"});
}

function copyable(parent, tag, value, title) {
  const field = add(parent, tag, value);
  const button = add(parent, "button", title, "copy");
  button.type = "button";
  button.onclick = async () => {
    // Only copy on request. Restricted browser profiles can still select the exact bytes.
    try {
      await navigator.clipboard.writeText(value);
      button.textContent = t("已复制", "Copied");
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(field);
      button.textContent = t("已选中，请手动复制", "Selected · Copy manually");
    }
  };
  return field;
}

function pickupClosed() {
  if (doc.intake && !doc.route) return !doc.intake.question_sha256;
  const status = doc.clues?.at(-1)?.selection?.status;
  return status === "WRONG_FILE" || status === "SKIPPED";
}

function deskCommand(command) {
  return command + t("", " --en");
}

function handoffPanel() {
  if (exported && exported.record !== saved.pin) exported = null;
  text("transferTitle", t("接手人没有原案？", "No case folder at the other end?"));
  text("transferScope", t("完整交接包含全部 " + saved.rows.length + " 笔退款原件和本轮进度。只交给可信的复核人。",
    "Includes all " + saved.rows.length + " refund requests and this round’s record. Share only with a trusted reviewer."));
  text("bundle", t("下载完整交接", "Download full handoff"));
  const receipt = clear("transferReceipt");
  receipt.hidden = !exported;
  if (!exported) return;
  const {name, sha, size} = exported;
  add(receipt, "strong", t("请确认已下载 · ", "Check your downloads · ") + name + " · " + size + " B");
  add(receipt, "p", t("单独保留交接文件的 SHA-256，通过另一条可信渠道交给复核人。它只核对内容。签发人身份和是否有更新还需另查。",
    "Pass this SHA-256 separately over a trusted channel. It checks these bytes, not the author or whether a newer copy exists."));
  copyable(receipt, "code", sha, t("复制交接指纹", "Copy handoff digest")).id = "handoffPin";
  const prefix = "python -E -S -B -X utf8 -m demo.refund_walk ";
  const pair = ".local/" + name + " " + sha;
  const command = args => deskCommand(prefix + args);
  add(receipt, "p", t("接收人把文件放进可信源码的 .local 目录。先复算。若下载时改了名字，请相应修改路径。",
    "Place the file under .local in trusted source. Check it first. Adjust the path if the browser renamed it."));
  copyable(receipt, "pre", command("desk-check " + pair), t("复制复算命令", "Copy check command"));
  retest.attach(receipt, command, pair);
  if (doc.intake?.customer || saved.request_checked) {
    add(receipt, "p", t("要核准顾客问的申请，请在复算和接手命令后加 --for-request 申请号@批次指纹。用开场前另存的顾客联，勿从文件抄取。",
      "To compare the intended request, append --for-request REQUEST@BATCH when checking or reopening. Use a separate copy kept before registration."));
  }
  if (noteDownload) {
    add(receipt, "p", t("连同所选核对单复算。退出码 2 也可能表示说法未获支持。",
      "Check the selected note too. Exit 2 can also mean the claim is unsupported."));
    copyable(receipt, "pre", command("desk-check " + pair + " " + noteOption()),
      t("复制带核对单的命令", "Copy check with note")).id = "withNote";
  }
  add(receipt, "p", t("退出码 2 表示文件核对通过，仍需补件或人工复核。退出码 3 表示核对失败，请停手。确认是这一笔后再接手。",
    "Exit 2 means the files checked out but work remains. Exit 3 means verification failed. Stop there. Confirm the request before reopening."));
  if (doc.clues?.[0]?.one) {
    const study = add(receipt, "details");
    const range = doc.clues[0].one.use === "range";
    add(study, "summary", t("用这批原件比较四种提问方法", "Compare four ways to ask on this case"));
    add(study, "p", t("复查首份工单的定位过程。24 条历史留言逐笔复用，不会修改调查、联网或重发退款。",
      "Replay 24 synthetic notes per request to find the first ticket. Offline. No changes or refund retries."));
    if (range) add(study, "p", t("含全部 8 种可答范围。模型采集中断，本组只比较离线方法。",
      "Covers all 8 permission sets. Model collection stopped. Offline methods only."));
    copyable(study, "pre", command("desk-study " + pair + (range ? " --question-range" : "")),
      t("复制提问对照命令", "Copy comparison command")).id = "studyCommand";
  }
  if (pickupClosed()) {
    add(receipt, "p", doc.route ?
      t("本次取件已结束，请人工核准。这份文件可以复算，不能继续提交答复。",
        "This pickup is closed. Escalate for review. You can verify this handoff, but no further answers are accepted.") :
      t("登记未核准，请人工复核。不能继续提交答复。", "Registration unresolved. Escalate without submitting more replies."));
  } else {
    copyable(receipt, "pre", command("desk --handoff " + pair), t("复制接手命令", "Copy reopen command"));
  }
}

let runner = null;
async function investigate(turns, index) {
  if (runner || pending || stopped || unconfirmed) return;
  runner = {pause:false};
  worklist();
  try {
    for (; index < turns.length && !runner.pause; index++) {
      const ok = await send({op:"batch", turns, index, revision:saved.worklist.revision});
      if (!ok) break;
    }
  } finally {
    runner = null;
    if (!unconfirmed) worklist();
    toggle();
  }
}

function worklist() {
  const panel = clear("worklist");
  panel.hidden = !saved.cases || stopped;
  if (panel.hidden) return;
  const title = add(panel,"div",undefined,"bar");
  add(title,"h2",t("退款工单","Refund cases")).id = "workTitle";
  add(title,"span",saved.worklist ? t("已保存到本机","Saved locally") :
    t("本次会话 · 切换保留进度","Session · Progress saved on switch"),"small");
  if (saved.orders) {
    ordersPanel(panel,saved,doc.route.turn,{add,t,money,send,investigate,runner});
    if (saved.worklist && !runner) mountQueue(panel,saved,doc.route.turn,{add,t,money,send,copyable,deskCommand});
    if (saved.worklist && !runner) mountReview(panel,saved,doc.route.turn,{add,t,money,send});
    if (saved.worklist) savedHistory(panel,saved.worklist);
    return;
  }
  const list = add(panel,"div",undefined,"caseList");
  for (const row of saved.rows) {
    const item = saved.cases.find(r => r.turn === row.turn);
    const current = row.turn === doc.route.turn;
    const b = add(list,"button");
    b.type = "button";
    b.dataset.case = row.turn;
    b.setAttribute("aria-current",String(current));
    add(b,"b",String(row.turn).padStart(2,"0"));
    add(b,"small","…" + row.ref);
    const state = !item ? t("待调查","Open") : !item.decision ? t("待补件","Waiting for files") :
      item.decision === "hold" ? t("转人工","Escalate") : labels()[item.decision];
    const note = item?.excluded ? t(" · 错件待查"," · Trace mismatch") :
      item?.decision === "confirmed" ? t(" · 待核到账"," · Check settlement") : "";
    add(b,"span",state + note).dataset.state = item?.review || item?.excluded ? "review" : item?.decision ? "ready" : "pending";
    if (!current) b.onclick = () => send(item ? {op:"resume",turn:row.turn,pin:item.pin} :
      {op:"begin",turn:row.turn,start:"ticket"});
  }
  if (saved.worklist) savedHistory(panel, saved.worklist);
}

function savedHistory(panel, {history, resume, remaining}) {
  if (!remaining) add(panel,"p",t("工单簿已满。可切换查看或导出交接文件，在新工单簿继续。",
    "Worklist full. Review cases or export a handoff to continue in a new worklist."),"status warn");
  const details = add(panel,"details",undefined,"caseHistory");
  const count = history.length;
  add(details,"summary",t("本单处理记录 · " + count + "  /  下次打开全部工单",
    "Case history · " + count + "  /  Reopen all cases"));
  const log = add(details,"ol");
  for (const item of history.slice().reverse()) {
    const row = add(log,"li");
    add(row,"b",item.decision ? labels()[item.decision] : t("待补件","Waiting for files"));
    add(row,"span",t("交件 " + item.deliveries + " · 排除 " + item.excluded + " · 查账 " + item.reads,
      "Submitted " + item.deliveries + " · Excluded " + item.excluded + " · Reads " + item.reads));
    const pin = add(row,"code",item.pin.slice(0,12));
    pin.title = item.pin;
  }
  add(details,"p",t("结束后，在项目目录运行以下命令即可回到最后处理的工单。单笔交接文件只包含一笔调查进度。",
    "After closing, run this from the project folder to return to the last case. A handoff carries one case’s progress."));
  copyable(details,"pre",deskCommand(resume),t("复制重开命令","Copy reopen command")).id = "workResume";
}

function shiftSummary(reset) {
  const panel = el("shiftSummary"), body = clear("shiftBody");
  panel.hidden = !doc.route || !doc.result;
  if (reset) panel.open = false;
  if (panel.hidden) return;
  text("shiftLabel",t("交班摘要","Handover summary"));
  const word = name => saved.notes[name].item[t("zh","en")];
  const lines = [t("退款调查","Refund investigation") + " · …" + saved.target,
    el("stage").querySelector("h2").textContent,
    ...[...el("observed").children].map(row=>row.firstChild.textContent + "  " + row.lastChild.textContent),
    t("重发权限 · ","Retry authority · ") + word("retry").label + " · " + word("retry").next];
  if (saved.orders) lines.splice(1,0,orderText(doc.original.order,t)+" · "+money(amount()));
  if (doc.result.decision === "confirmed") lines.push(word("settled").next);
  if (doc.excluded.length) lines.push(t("待办 · 追查被排除的错件来源","Trace the excluded file to its source."));
  if (disputed()) lines.push(t("先核对顾客所指的退款。","Confirm which refund the customer meant."));
  lines.push(t("本机调查记录 SHA-256","Local record SHA-256") + " " + saved.pin);
  copyable(body,"p",lines.join("\n"),t("复制交班摘要","Copy summary")).id = "shiftText";
  add(body,"p",t("供内部交班。独立核验请另附完整交接和对应指纹。","For internal use. Attach the full handoff and its separate digest for independent verification."),"small");
}

async function consume(response, command) {
  const check = ok => { if (!ok) throw Error("stream"); };
  check(response.headers.get("Content-Type")?.startsWith("application/x-ndjson"));
  const reader = response.body.getReader(), decode = new TextDecoder("utf-8",{fatal:true});
  const offset = command.op === "begin" ? 0 : doc.steps.length;
  const actions = [];
  let buffer = "", end;
  function line(raw) {
    const event = JSON.parse(raw);
    check(!end);
    if (event.saved || event.rejected) {
      check(Object.keys(event).length === 1);
      end = event;
      return;
    }
    check(Object.keys(event).length === 2 && event.step === offset + actions.length + 1 &&
      event.step <= 7 && typeof event.action === "string" && Object.hasOwn(labels(),event.action));
    actions.push(event.action);
    text("liveStep",t("Agent 提议 · ","Agent proposal · ") + event.step + " · " + labels()[event.action] +
      t(" · 正在核验"," · Checking"));
  }
  for (;;) {
    const {done,value} = await reader.read();
    buffer += decode.decode(value,{stream:!done});
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const row of lines) line(row);
    if (done) break;
  }
  check(!buffer && end);
  if (end.rejected && !actions.length) return null;
  const data = end.saved;
  check(actions.length && data);
  await verifyBytes(data.record,data.pin);
  const next = JSON.parse(data.record);
  check(next.case_sha256 === doc.case_sha256 && next.steps.length === offset + actions.length &&
    actions.every((action,i) => next.steps[i+offset].reply.action === action));
  if (command.op === "begin") {
    check(data.round === saved.round + 1 && next.route.turn === command.turn && next.route.start === command.start);
  } else {
    check(data.round === saved.round && next.route.nonce === doc.route.nonce &&
      next.route.turn === doc.route.turn && next.route.answers.at(-1)?.item === command.item &&
      JSON.stringify(next.steps.slice(0,offset)) === JSON.stringify(doc.steps));
  }
  return data;
}
function showProgress(op) {
  const message = op === "sync" ? t("正在只读核对进度", "Reading the saved record")
    : op === "mark" ? t("正在保存复核进度","Saving follow-up progress")
    : op === "queue" ? t("正在核对整簿交班记录","Checking saved shift records")
    : op === "retest" ? t("正在复测这份调查", "Replaying this investigation")
    : op === "handoff" ? t("正在复核交接文件", "Checking the handoff")
    : op === "stop" ? t("正在关闭本机调查台", "Closing the local desk")
    : t("正在处理这一步，请勿重复操作", "Processing this step. Do not resubmit");
  const started = performance.now();
  text("busy", message + "…");
  el("busy").classList.toggle("transient", Boolean(saved));
  const clock = add(el("busy"), "span", "");
  clock.setAttribute("aria-hidden", "true");
  add(el("busy"),"span").id = "liveStep";
  return setInterval(() => {
    clock.textContent = " · " + Math.floor((performance.now() - started) / 1000) + " s";
  }, 1000);
}

async function send(command) {
  if (pending || stopped || (unconfirmed && command.op !== "sync")) return;
  pending = true;
  if (saved && !["stop","sync","retest","queue","mark"].includes(command.op)) {
    exported = null;
    handoffPanel();
  }
  toggle();
  showNotice(null);
  const clock = showProgress(command.op);
  let sent = false;
  let change = false;
  try {
    // Test a known digest before sending anything that can advance a saved record.
    if (await hexDigest(new Uint8Array()) !== "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855") {
      throw Error("browser");
    }
    const expect = saved?.archive?.action_pin ?? saved?.pin;
    sent = true;
    change = !["sync", "handoff", "retest", "queue"].includes(command.op);
    let data = await call(command.op === "sync" ? command : {...command, expect});
    const wrongCustomer = data?.wrongCustomer === true;
    const conflict = data === null || wrongCustomer;
    if (conflict) {
      change = false;
      retest.reset();
      data = await call({op:"sync"});
    } else if (command.op === "queue") {
      await receiveQueue(data,saved,command.previous,verifyBytes,downloadFile);
      worklist();
      el(command.previous ? "queueChanges" : "queueCode").scrollIntoView({block:"nearest"});
      return;
    } else if (command.op === "retest") {
      await retest.receive(data, command);
      handoffPanel();
      return;
    } else if (command.op === "handoff") {
      await saveHandoff(data);
      return;
    }
    if (data.stopped && command.op === "stop") {
      stopped = true;
      showNotice("closed");
      render();
      return;
    }
    await verifyBytes(data.record, data.pin);
    const prev = saved;
    const recovering = unconfirmed;
    const next = JSON.parse(data.record);
    if (!conflict && command.op === "mark") {
      const row=data.review_rows.find(r=>r.turn===command.turn);
      const prior=saved.review_rows.find(r=>r.turn===command.turn);
      const clear=command.state==="clear";
      if (data.pin!==expect || data.worklist.revision!==command.revision+1 ||
          data.queue_positions!==saved.queue_positions || !prior ||
          data.cases.find(c=>c.turn===command.turn)?.pin!==command.pin ||
          (clear && !prior.actions.length ? !!row :
            row?.state!==(clear ? "unread" : command.state) || row.position!==prior.position)) throw Error("record");
    }
    if (!conflict && ["batch","cancel_batch"].includes(command.op)) {
      const b = data.worklist?.batch;
      const cancel = command.op === "cancel_batch";
      if (!b || data.worklist.revision !== command.revision+1 || b.cancelled !== cancel ||
          JSON.stringify(b.turns) !== JSON.stringify(command.turns) ||
          b.reports.length !== command.index + (cancel ? 0 : 1) || next.case_sha256 !== doc.case_sha256 ||
          JSON.stringify(b.reports.slice(0,command.index)) !== JSON.stringify(command.index ? saved.worklist.batch.reports : []) ||
          (cancel ? data.pin !== expect : next.route?.turn !== command.turns[command.index] ||
            next.route.start !== "both" || !next.result || b.reports.at(-1).pin !== data.pin ||
            b.reports.at(-1).decision !== next.result.decision)) throw Error("record");
    }
    if (!conflict && command.op === "resume" && (data.pin !== command.pin ||
        next.route?.turn !== command.turn || next.case_sha256 !== doc.case_sha256)) throw Error("record");
    data.notes = await checkedNotes(data, next);
    doc = next;
    saved = data;
    failure = "";
    uncertainChange = false;
    unconfirmed = false;
    english ??= saved.en;
    render(recovering || prev?.pin !== saved.pin);
    if (conflict || (command.op === "sync" && (recovering || prev))) {
      showNotice(wrongCustomer ? "customer" : conflict ? "stale" : prev && prev.pin !== saved.pin ? "changed" : "checked");
      el("notice").scrollIntoView({block:"nearest"});
    } else if (command.op === "mark") {
      const target=el("review-"+command.turn)?.querySelector(".reviewState") || el("reviewToggle");
      target.focus({preventScroll:true});
      target.scrollIntoView({block:"nearest"});
    } else if (prev && !["batch","cancel_batch"].includes(command.op)) {
      el("focus").focus({preventScroll:true});
      if (el("focus").getBoundingClientRect().top < 0) main.scrollIntoView({block:"start"});
    }
    return !conflict;
  } catch (error) {
    // A failed recheck must not erase an earlier uncertain submission.
    uncertainChange ||= change;
    failure = !sent ? "before" : error?.message;
    unconfirmed = true;
    render();
  } finally {
    clearInterval(clock);
    pending = false;
    toggle();
    if (unconfirmed) el("readback").focus();
    else if (stopped) el("notice").scrollIntoView({block:"nearest"});
  }
}

const retest = createRetest({t, el, add, clear, send, labels, request, money, hexDigest, verifyBytes,
  downloadFile, copyable, deskCommand, handoffPanel});
el("appearance").onclick = () => {
  const dark = document.documentElement.toggleAttribute("data-dark");
  el("labMount").toggleAttribute("data-dark",dark);
  el("appearance").setAttribute("aria-pressed",String(dark));
};
el("lang").onclick = () => {
  english = !english;
  if (saved || unconfirmed) { render(); toggle(); }
};
el("readback").onclick = el("refresh").onclick = () => send({op:"sync"});
bindWriter({t, el, add, send, rows:() => saved.rows, request});
el("repeat").onclick = () => {
  if (!doc.intake) return send({op:"begin", turn:doc.route.turn, start:doc.route.start});
  const {note, customer} = doc.intake;
  const again = {op:"intake", note};
  if (customer) again.customer = customer.kind === "sample" ? customer.turn : customer.reference;
  send(again);
};
el("switch").onclick = () => {
  const selection = clear("turn");
  selection.required = !doc.route;
  if (!doc.route) add(selection, "option", t("另选一笔", "Choose a request")).value = "";
  for (const item of saved.rows) {
    const order = saved.orders?.[item.turn-1];
    add(selection, "option", (order ? order.number+" · "+money(order.minor) : request(item.turn)) + " · …" + item.ref).value = item.turn;
  }
  selection.value = doc.route?.turn ?? "";
  const start = clear("start");
  for (const [id, name] of [
    ["ticket",t("只有原工单", "Ticket only")], ["events",t("只有事件文件", "Event file only")],
    ["none",t("两份都缺", "Neither")], ["both",t("两份都在", "Both")],
    ["other",t("原工单与另一笔的事件文件", "Ticket and another order’s events")],
  ]) add(start, "option", name).value = id;
  start.value = doc.route?.start ?? "none";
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
el("bundle").onclick = () => send({op:"handoff"});
el("download").onclick = () => {
  if (pending || unconfirmed || !saved) return;
  downloadFile(saved.record, "refund-" + subject() + "-" + saved.pin.slice(0,12) + ".json");
};
send({op:"sync"});
