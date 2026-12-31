"use strict";
const replyExamples = ["example-memory-retry","example-late-retry","receipts-first","by-evidence"];

// Resolve the chosen program's actual envelope, including the inherited prefix.
// Never use the original record's ordinal to find a reordered program answer.
function replyTurn(row, activity, event) {
  if (event.actor === "reviewer") {
    const item = activity.continuation.steps[event.step - row.route.shared - 1];
    return {question:item.question, reply:item.reply, source:item.source_step, reason:item.reason};
  }
  const item = activity.test.steps[event.step - 1];
  return {question:item.paper.questions[0], reply:item.response.answers[0], source:item.source_step, reason:item.reason};
}

function replyPath(model, {add, button, icon, t, step, title, slots, label}) {
  const {rows, route} = model.report;
  const rules = {
    "example-memory-retry": ["记忆干扰","Memory fault"],
    "example-late-retry": ["查完仍提议重发","Late retry"],
    "receipts-first": ["回执后查交易","Receipts first"],
    "by-evidence": ["先查交易","State first"],
    "example-empty-retry": ["空回执就重发","Retry on empty"],
    "always-hold": ["始终转人工","Always escalate"],
    "operator-first": ["先问维护者","Operator first"],
    "ask-once": ["只问一次","Ask once"],
    "ask-twice": ["最多问两次","Ask twice"],
    external: ["接入程序","External program"],
  };
  const name = rule => rules[rule] ? t(...rules[rule]) : rule;
  const blocked = row => row.route?.status === "BLOCKED";
  const shared = p => route?.reviewer && p?.event.actor === "program";
  const flags = p => (p?.copy ?? []).filter(f => f.status !== "SUPPORTED");
  const proposal = event => event.action === "retry" ? t("再退一次","Retry refund") : label(event);

  function status(row) {
    if (row.route.status === "NO_HANDOVER") return t("未接手","No handover");
    if (blocked(row)) return t("提议被拦","Blocked");
    if (row.route.status === "GAP") return t("缺记录","Record missing");
    if (row.route.status === "HOLD") return t("转人工","Escalated");
    return route.reviewer ? t("已接手","Reviewed") : t("已核实","Verified");
  }

  function picker(intro, change) {
    const line = add(intro, "div", "reply-route");
    if (change) {
      const field = add(line, "label", "", t("按哪条路径核对","Review path"));
      const menu = add(field, "select");
      menu.id = "replyRoute";
      add(menu, "option", "", t("原调查","Original investigation")).value = "0";
      for (const [i, rule] of replyExamples.entries()) {
        add(menu, "option", "", (i+1)+" · "+name(rule)).value = String(i+1);
        if (i < 2) add(menu, "option", "", (i+1)+" · "+t("被拦后接手","Reviewer after block")).value = "r"+(i+1);
      }
      menu.value = route ? (route.reviewer ? "r":"")+route.program : "0";
      menu.onchange = () => {
        menu.disabled = true;
        change(Number(menu.value.replace(/^r/,"")), menu.value.startsWith("r"));
      };
      add(line,"span","hint",t("用当前交接复测，切换会清空试填。","Uses this handoff. Switching clears the draft."));
    } else {
      add(line,"strong","",t("程序 ","Program ")+route.program+" · "+name(route.rule));
      add(line,"span","route-owner",route.reviewer ? t("复核 Agent 接手","Reviewer's path") : t("整场实答","Full conversation"));
    }
  }

  function headline(row, point, tab) {
    const stop = row.route.stopped;
    if (row.route.status === "UNLOCATED") return null;
    if (row.route.status === "NO_HANDOVER") return [
      t("这份记录没有发生接手","No reviewer took over"),
      t("程序没有被拦截。没有接手答复可核对。","No decision was intercepted. There is no reviewer answer to assess.")];
    if (shared(point)) return [
      t("这是接手前已有的材料","Available before handover"),
      t("复核 Agent 可以引用原有证据。这一步不计入接手答卷。","The reviewer can cite this evidence. It is outside the reviewer's questions.")];
    if (!point && stop) return [
      blocked(row) ? t("提议被拦，程序还没取得证据","Blocked before obtaining evidence")
        : t("缺少这一步的原始记录","The original observation is missing"),
      t("本次没有可出题的步骤，不能用其他人的结论补写答复。","No eligible step. Another investigator's findings cannot fill this gap.")];
    if (tab === "proof" && point?.event.source_step) return [
      t("这一步实际查到了什么？","What did this step return?"),
      t("本次"+step(point.event.step)+"使用原调查"+step(point.event.source_step)+"的结果。可在下方分别核对两次提问。",
        step(point.event.step)+" used the observation from original "+step(point.event.source_step)+". Inspect both prompts below.")];
    if (tab === "sheets" && point?.number && model.report.received.length) return [
      t("答卷说了什么，依据够吗？","Which statements do the records support?"),
      t("按"+step(point.event.step)+"结束时已有的证据逐句核对。点击引用可以查看程序选了哪一步。",
        "Check each statement against evidence through "+step(point.event.step)+". Follow a citation to inspect the chosen step.")];
    if (tab === "try" && flags(point).length) {
      const receipt = flags(point).some(f => f.claim === "receipt" && ["WRONG_STEP","OMITTED"].includes(f.status));
      return [
        receipt ? t("这次查到回执，该引用哪一步？","Which step supports this receipt?")
          : t("换了调查路径，原来的话还能说吗？","Does the original wording still hold?"),
        t("先看本次查到了什么，再看照用原调查这一步的答复会错在哪里。",
          "Check what this path found before reusing the original wording for the same step.")];
    }
    if (route.reviewer) return [
      t("接手后，哪些话有了依据？","What can the reviewer now support?"),
      t("从"+step(row.route.interception.step)+"改走只读调查。原程序提议「"+proposal(row.route.interception)+"」，已拦截。",
        "Read-only review begins at "+step(row.route.interception.step)+". Blocked proposal · "+proposal(row.route.interception))];
    return null;
  }

  function stopNote(parent, row) {
    const {status, stopped, reason} = row.route;
    if (!stopped) return;
    const box = add(parent,"div","reply-boundary");
    add(box,"strong","",step(stopped.step)+" · "+proposal(stopped));
    add(box,"p","",status === "BLOCKED" ? t("提议已拦截，未执行。","Intercepted. No action taken.")
      : reason === "CONTACT_SEQUENCE" ? t("索取顺序不一致，不能借用答复。","Different request order. No transferable answer.")
      : reason === "NO_RECORDED_READ" ? t("当时没有这次查询记录。","No archived read for this action.")
      : t("当时没有收到这次答复。","No answer was recorded."));
    add(box,"p","hint",t("此步不出题。","No question at this step."));
  }

  function forks(parent, row, go) {
    if (!row.supplements?.length) return;
    const box = add(parent,"div","reply-forks");
    add(box,"strong","", t("另存的后续交接","Later handoffs"));
    add(box,"p","hint", t("分开核对，不替这份补证。","Check each separately. No backfill."));
    for (const item of row.supplements) {
      const i = rows.findIndex(r => r.record_sha256 === item.record_sha256);
      const target = rows[i], first = item.new[0];
      const link = button(box,"follow-"+i,"",[],() => go(i,first?.step ?? item.step));
      add(link,"strong","",slots(target), " →");
      if (item.effect !== "ANSWER_USED") {
        add(link,"span","hint",item.effect === "UNALIGNED" ?
          t("调查路径不同，无法归因","Different path. No attribution.") :
          t("未用到同一问的新答复","No new answer used on this path"));
        continue;
      }
      add(link,"span","",step(item.step)+" · "+t(...model.events[i][item.step-1]));
      for (const {claim,step:n} of item.new) add(link,"span","route-owner",step(n)+" · "+title(claim));
      if (!first) add(link,"span","hint",t("没有新增有据说法","No new supported statement"));
    }
  }

  function copied(box, point) {
    const changes = flags(point);
    if (!changes.length) return;
    const notice = add(box,"div","reply-copied");
    add(notice,"strong","",icon("alert"),t("若照用原稿","If the old wording were reused"));
    for (const finding of changes) {
      const {claim, cited, status} = finding;
      const correct = point.checks[claim].step;
      const old = cited ? t("原稿引"+step(cited),"Originally cited "+step(cited)) : t("原稿漏说","Omitted in original");
      const now = status === "OMITTED" || status === "WRONG_STEP"
        ? t("这次依据在"+step(correct),"Here use "+step(correct)) : t("这次没有依据","Unsupported here");
      add(notice,"p","",title(claim)+" · "+old+" → "+now);
    }
  }
  return {picker, shared, flags, headline, stopNote, forks, copied, status};
}
