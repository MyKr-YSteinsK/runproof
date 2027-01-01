// Render the checked desk snapshot. All decisions and original-file reads stay with the controller.
import { oneChoice, oneReceipt } from "./one.js";

function vocabulary(t) {
  return {
    channel:t("办理渠道", "Channel"), station:t("窗口", "Counter"), batch:t("办理时段", "Time of day"),
    web:t("线上", "Online"), shop:t("门店", "In store"), a:t("A 窗口", "Counter A"),
    b:t("B 窗口", "Counter B"), c:t("C 窗口", "Counter C"),
    am:t("上午", "Morning"), pm:t("下午", "Afternoon"), eve:t("晚间", "Evening"),
    other:t("都不符合", "None of these"), none:t("不提问", "No question"),
    refused:t("不愿回答", "Prefer not to say"), unavailable:t("记不清", "Not sure"),
    initiator:t("工单发起人", "Ticket owner"), operator:t("事件文件维护者", "Event file owner")
  };
}

function action(parent, title, command, {add, send}) {
  const button = add(parent, "button", title);
  button.type = "button";
  button.onclick = () => send(command);
  return button;
}

function routes(parent, {doc, saved}, ui) {
  const {t, add} = ui;
  parent.hidden = false;
  const label = add(parent, "div");
  const actions = add(parent, "div", undefined, "actions");
  if (saved.can_reuse) {
    add(label, "strong", t("第一份已核对。现在换了保管人。", "First file verified. The next holder has a different index."));
    add(label, "p", t("沿用答复时重新找位置，仍要验文件。", "Reuse answers to locate a file, then check its contents."), "small");
    action(actions, t("沿用这次答复", "Reuse this answer"), {op:"reuse"}, ui).id = "clueReuse";
  } else {
    const single = doc.clues?.[0]?.one;
    if (single) {
      add(label, "strong", single.share === false ?
        t("未获准沿用。请保管人另行核对原件。", "No permission to reuse. Check the next original separately.") :
        t("本轮不能再问。请核对原件。", "No further questions. Check the original."));
      return;
    }
    add(label, "strong", t("有几份同名文件？", "Several files with the same name?"));
    add(label, "p", t("先问申请人，最多两问。能定位到一份时才取件核对。",
      "Ask up to two questions. Open a file only if one position remains."), "small");
  }
  if (!doc.clues?.[0]?.one) {
    const label = saved.can_reuse ? t("重新问", "Ask again") : t("按办理线索找", "Ask the applicant");
    action(actions, label, {op:"clues"}, ui).id = "clueStart";
  }
  if (saved.question_options) oneChoice(parent, saved, ui);
}

// Explain the actual plan, including the next field on each branch, without consulting the applicant's cue.
function explanation(box, catalog, step, {add, t, names}) {
  const why = add(box, "details");
  why.id = "clueWhy";
  add(why, "summary", t("为什么问" + names[step.field] + "？", "Why ask about " + names[step.field].toLowerCase() + "?"));
  add(why, "p", t("假设每个候选都是要找的那一份，分别试算。先看问完能分清几份，再看最坏剩几份，最后比各条路线的总问数。",
    "Try each candidate as the target. Compare files identified within budget, then the largest group left, then questions summed over all routes."), "small");
  const total = step.remaining.length;
  for (const plan of step.options) {
    const chosen = plan.field === step.field;
    const line = add(why, "div", undefined, "question-score" + (chosen ? " chosen" : ""));
    const name = add(line, "strong", names[plan.field]);
    if (chosen) add(name, "span", t("本次", "Chosen"));
    const meter = add(line, "meter");
    meter.max = total;
    meter.value = plan.separable;
    meter.setAttribute("aria-label", names[plan.field] + t("能分清的份数", " · identifiable files"));
    add(line, "span", plan.separable + " / " + total + t(" 份", " files"));
    add(line, "small", t("最多剩 " + plan.largest + " 份 · 合计 " + plan.questions + " 问",
      "Up to " + plan.largest + " left · " + plan.questions + " questions in total"));
  }
  const chosen = step.options.find(p => p.field === step.field);
  const tie = step.options.some(p => p.field !== chosen.field && p.separable === chosen.separable &&
    p.largest === chosen.largest && p.questions === chosen.questions);
  if (tie) add(why, "p", t("三项都相同，按目录顺序先问" + names[chosen.field] + "。",
    "All three scores tie. The index lists " + names[chosen.field].toLowerCase() + " first."), "small");
  add(why, "h4", t("这一步答完后", "After this answer"));
  const column = catalog.fields.indexOf(step.field);
  const outcomes = add(why, "ul", undefined, "question-paths");
  for (const [index, group] of chosen.groups.entries()) {
    const answer = names[catalog.rows[group[0] - 1][column]];
    const follow = chosen.follow[index];
    const next = group.length === 1 ? t("核对唯一候选", "Verify one candidate") :
      follow ? t("再问", "Then ask about ") + names[follow] : t("仍无法定位", "Still ambiguous");
    const row = add(outcomes, "li");
    add(row, "strong", answer);
    add(row, "span", group.length + t(" 份", " files") + " → " + next);
  }
  add(why, "p", t("位置只在这位保管人的目录内有效，不能当作退款编号。",
    "Positions are local to this holder. They are not request numbers."), "small");
  const shelf = add(why, "div", undefined, "clueShelf");
  catalog.rows.forEach((values, index) => {
    const active = step.remaining.includes(index + 1);
    const item = add(shelf, "div", undefined, active ? "possible" : "excluded");
    add(item, "strong", t("位置 ", "Position ") + (index + 1) + (active ? "" : t(" · 已排除", " · Excluded")));
    add(item, "span", values.map(v => names[v] ?? "—").join(" · "));
  });
}

function ask(box, stage, entry, saved, ui) {
  const {t, add, badge, names} = ui;
  const catalog = entry.public;
  const step = entry.steps.at(-1);
  const prompts = {
    channel:t("在哪里办理的？", "Where was this handled?"),
    station:t("在哪个窗口办理？", "Which counter?"),
    batch:t("什么时候办的？", "What time of day?")
  };
  const count = (catalog.answers.length + 1) + " / " + catalog.limit;
  badge(stage, names[entry.to] + " · " + count + t(" · 尚未取件", " · No file opened"));
  add(stage, "h2", prompts[step.field]);
  add(stage, "p", t("还剩 " + step.remaining.length + " 份候选。请按申请人知道的情况答复。",
    step.remaining.length + " candidates remain. Answer only what you know."));
  const cue = add(box, "div", undefined, "cue");
  cue.id = "clueCue";
  add(cue, "span", t("你扮演申请人 · 模拟信息", "Your role · Applicant in this exercise"), "small");
  const details = ["channel", "station", "batch"].map(k => saved.applicant[k]).filter(Boolean);
  add(cue, "strong", details.map(k => names[k]).join(" · ") || t("这一项无法确认", "No confirmed detail"));
  if (entry.one?.use === "range") {
    const scope = entry.one.share && ui.anotherHolder ?
      t("第一份原件通过后，第二位保管人才可沿用本次答复。", "The second holder may reuse this answer only after the first file is verified.") :
      t("这次答复仅用于本次取件。", "Your answer is for this pickup only.");
    add(box, "p", scope, "question-scope").id = "clueReplyScope";
  }
  const column = catalog.fields.indexOf(step.field);
  const options = new Set(step.remaining.map(p => catalog.rows[p - 1][column]));
  const sendAnswer = (group, id, kind) => {
    const reply = {op:"answer", question_sha256:step.question_sha256, kind, value:kind === "value" ? id : null};
    action(group, names[id], reply, ui).dataset.clue = id;
  };
  const answers = add(box, "div", undefined, "actions clueValues");
  for (const id of options) sendAnswer(answers, id, "value");
  const others = add(box, "div", undefined, "actions");
  sendAnswer(others, "other", "value");
  for (const id of ["unavailable", "refused"]) sendAnswer(others, id, id);
  explanation(box, catalog, step, ui);
}

function hold(box, stage, entry, {t, add, badge}) {
  badge(stage, t("停止取件", "Pickup stopped"), "warn");
  const reasons = {
    REFUSED:t("申请人不愿回答", "The applicant declined to answer"),
    CONFLICT:t("答复与候选不符", "No candidate matches the answer"),
    LIMIT:t("提问次数已用完，仍无法定位", "No questions left to identify the file"),
    NO_UNIQUE_BRANCH:t("允许问的项目无法定位到一份", "The permitted questions cannot isolate a file"),
    INDISTINGUISHABLE:t("现有信息无法区分候选", "The candidates cannot be distinguished")
  };
  const mismatch = entry.selection.status === "WRONG_FILE";
  add(stage, "h2", mismatch ? t("原件指纹不符", "File digest mismatch") :
    reasons[entry.steps.at(-1).reason] ?? t("需要人工核对", "Manual review required"));
  add(box, "p", mismatch ?
    t("没有交出这份文件。请保留记录，向保管人核对来源。", "File withheld. Keep this record and check its origin.") :
    t("没有打开候选文件。申请人没有提供足够信息，不代表保管人拒交。请保留现场，转人工核对。",
      "No candidate opened. An inconclusive answer does not establish that the holder refused. Refer for review."), "cue");
}

function history(log, doc, ui) {
  const {add, t, names} = ui;
  log.hidden = !doc.clues?.length;
  if (log.hidden) return;
  add(log, "h3", t("线索与取件", "Questions and file checks"));
  for (const entry of doc.clues) {
    const {selection, steps, reuse, one} = entry;
    const card = add(log, "article", undefined, "clueReceipt");
    const count = steps.filter(s => s.action === "ask").length;
    const asked = reuse ? t("沿用答复，未重问", "Reused without asking again") :
      t("已问 " + count + " 次", "Questions asked · " + count);
    add(card, "strong", names[entry.to] + " · " + asked);
    const matched = selection?.status === "MATCH";
    const opened = selection?.reads ?? 0;
    const position = steps.at(-1).position;
    const result = matched ? t("已交给第 " + doc.route.turn + " 笔", "Delivered to request " + doc.route.turn) :
      !selection ? t("等待答复", "Awaiting reply") :
      opened ? t("未交件", "Withheld") : t("没有取件", "No pickup");
    const where = opened ? t("只取位置 ", "Opened position ") + position + " · " : "";
    add(card, "p", where + result + t(" · 打开份数 ", " · Files opened · ") + opened, matched ? "match" : "");
    const detail = add(card, "details");
    add(detail, "summary", t("查看问题、答复和指纹", "Inspect questions, replies and digests"));
    if (one) oneReceipt(detail, one, ui);
    for (const [i, step] of steps.entries()) {
      if (step.action !== "ask") continue;
      const reply = entry.public.answers[i];
      const value = reply ? names[reply.value ?? reply.kind] : t("未答", "No answer");
      add(detail, "p", names[step.field] + " · " + value + t(" · 问题指纹", " · Question digest"));
      add(detail, "code", step.question_sha256);
    }
    if (reuse) {
      add(detail, "p", t("沿用的答复记录", "Source of reused answers"));
      add(detail, "code", entry.source_sha256);
    }
    if (matched) {
      add(detail, "p", t("相符原件 SHA-256", "Verified file SHA-256"));
      add(detail, "code", selection.matched_sha256);
    }
  }
}

export function showClues({doc, saved, stopped}, controls) {
  const {clear, el, t} = controls;
  const start = clear("clueRoute");
  const box = clear("clueBox");
  start.hidden = box.hidden = true;
  const ui = {...controls, names:vocabulary(t), anotherHolder:doc.missing?.length > 1};
  history(clear("clueLog"), doc, ui);
  if (!doc.waiting || stopped || saved.archive) return;
  const current = doc.clues?.at(-1);
  if (current?.after !== doc.deliveries.length) {
    routes(start, {doc, saved}, ui);
    return;
  }
  el("handover").hidden = true;
  box.hidden = false;
  if (current.selection) hold(box, el("stage"), current, ui);
  else ask(box, el("stage"), current, saved, ui);
}
