// Applicant controls and the holder's receipt. No file reads or positions supplied by the browser.
import { oneChoice, oneReceipt } from "./one.js";

export function showClues({ doc, saved, stopped }, { t, el, add, clear, send, badge }) {
  const log = clear("clueLog");
  const panel = clear("clueBox");
  const routes = clear("clueRoute");
  const entries = doc.clues || [];
  const last = entries.at(-1);
  const current = last?.after === doc.deliveries.length ? last : null;
  const names = {
    channel:t("办理渠道", "Channel"), station:t("窗口", "Counter"), batch:t("办理时段", "Time of day"),
    none:t("不提问", "No question"),
    shop:t("门店", "In store"), web:t("线上", "Online"),
    a:t("A 窗口", "Counter A"), b:t("B 窗口", "Counter B"), c:t("C 窗口", "Counter C"),
    am:t("上午", "Morning"), pm:t("下午", "Afternoon"), eve:t("晚间", "Evening"),
    other:t("都不符合", "None of these"), unavailable:t("记不清", "Not sure"), refused:t("不愿回答", "Prefer not to say"),
  };
  const summary = entry => entry.public.answers.map(a => names[a.value ?? a.kind]).join(" · ");
  const holder = item => item.to === "initiator" ? t("发起人 · 原工单", "Initiator · ticket") :
    t("维护者 · 事件文件", "Operator · event file");
  const inventory = (parent, entry) => {
    const { remaining, position } = entry.steps.at(-1);
    const filed = add(parent, "div", undefined, "clueShelf");
    filed.setAttribute("role", "list");
    filed.setAttribute("aria-label", t("同名候选文件", "Files with the same name"));
    entry.public.rows.forEach((row, index) => {
      const i = index + 1;
      const checked = position === i;
      const possible = remaining.includes(i);
      const slot = add(filed, "div", undefined, checked ? "selected" : possible ? "possible" : "excluded");
      slot.setAttribute("role", "listitem");
      const state = checked ? (entry.selection.status === "MATCH" ? t("已核实", "Match") : t("错件", "Mismatch")) :
        possible ? t("待核实", "Possible") : t("已排除", "Ruled out");
      if (checked && entry.selection.status !== "MATCH") slot.classList.add("wrong");
      add(slot, "strong", t("位置 ", "Slot ") + i + " · " + state);
      add(slot, "span", row.map(v => names[v] ?? t("未询问", "Not asked")).join(" / "));
    });
  };
  const manual = doc.waiting && !saved.archive && !stopped;
  routes.hidden = !manual || !!current;
  panel.hidden = !current || stopped;
  log.hidden = !entries.length;
  if (!routes.hidden) {
    const canReuse = saved.can_reuse;
    const row = add(routes, "div");
    add(row, "strong", canReuse || last?.one ? t("同一笔，换了一位保管人", "Same request, different holder") :
      t("手里只有几份同名文件？", "Only have files with the same name?"));
    add(row, "div", canReuse ?
      t("已核实 ", "Verified earlier · ") + summary(last) + t("。换个顺序重新找，只读一份。",
        ". Use these clues in the new order. Read one file.") :
      last?.one ? t("一次答复已经用完，未获准沿用。请直接交件。", "The one reply is spent. No reuse agreed. Send the file directly.") :
      t("没有位置登记时，先问申请人。最多问两句，只取一份。", "No index? Ask the applicant up to two questions before opening one file."), "small");
    const actions = add(routes, "div", undefined, "actions");
    if (canReuse) {
      const use = add(actions, "button", t("沿用这次答复", "Use verified answers"), "primary");
      use.id = "clueReuse";
      use.onclick = () => send({op:"reuse"});
    }
    if (!last?.one) {
      const start = add(actions, "button", canReuse ? t("重新问", "Ask again") : t("按办理线索找", "Find by clues"));
      start.id = "clueStart";
      start.onclick = () => send({op:"clues"});
    }
    if (saved.question_options) oneChoice(routes, saved, {t, add, names, send,
      anotherHolder:doc.route.start === "none" && !doc.deliveries.length});
  }
  if (current && !stopped) {
    const stage = clear("stage");
    el("handover").hidden = true;
    const step = current.steps.at(-1);
    const count = step.remaining.length;
    if (!current.selection) {
      const { field, remaining } = step;
      const number = current.steps.length;
      const { fields, rows } = current.public;
      const values = [...new Set(remaining.map(p => rows[p-1][fields.indexOf(field)]))];
      const question = {
        channel:t("当时在哪里办理？", "Where did you apply?"),
        station:t("当时去了哪个窗口？", "Which counter did you use?"),
        batch:t("大概是什么时候办的？", "What time of day was it?"),
      };
      const limit = current.public.limit;
      badge(stage, holder(current) + t(" · 第 " + number + " / " + limit + " 问",
        " · Question " + number + " of " + limit), "warn");
      add(stage, "h2", question[field]);
      add(stage, "p", (number > 1 ? t("上一答", "Last reply") + " · " + summary(current) + "  /  " : "") +
        t("还剩 " + count + " 份候选，尚未取件或查账。",
          count + " candidates remain. No pickup or ledger check yet."));
      const cue = add(panel, "div", undefined, "cue");
      cue.id = "clueCue";
      add(cue, "span", t("你扮演申请人 · 模拟记忆", "Your role · applicant with synthetic details"), "small");
      const details = fields.map(f => names[saved.applicant[f]]).filter(Boolean);
      add(cue, "strong", details.join("  /  ") || t("留言里没有说能查这一项。可以选记不清或不愿回答。",
        "The note does not confirm this detail. Choose Not sure or Prefer not to say."));
      add(cue, "div", t("这张提示只给你看。提问工具只收到候选表和已经说出的答复。",
        "Only you see this hint. The planner sees the table and your replies."), "small");
      if (current.one?.use === "range") {
        add(panel, "p", current.one.share ?
          t("核对第一份原件通过后，第二位保管人才可沿用这一答。",
            "The second holder can reuse this reply after the first file is verified.") :
          t("这次答复仅用于本次取件。", "This reply is for this pickup only.")).id = "clueReplyScope";
      }
      const reply = (parent, kind, value) => {
        const button = add(parent, "button", names[value ?? kind]);
        button.dataset.clue = value ?? kind;
        button.onclick = () => send({op:"answer", question_sha256:step.question_sha256, kind, value});
      };
      const choices = add(panel, "div", undefined, "actions clueValues");
      for (const value of values) reply(choices, "value", value);
      const uncertain = add(panel, "div", undefined, "actions");
      reply(uncertain, "unavailable", null);
      reply(uncertain, "value", "other");
      reply(uncertain, "refused", null);
      add(panel, "p", t("唯一匹配时，保管人会取这一份核对。记错可能取错件。无法确认就停，不再换一份试。",
        "One candidate left triggers one file check. A wrong answer can pick a wrong file. No second try."), "small");
      const why = add(panel, "details");
      why.id = "clueWhy";
      add(why, "summary", t("为什么问", "Why ask about ") + names[field] + t("？", "?"));
      inventory(why, current);
      add(why, "p", t("假设每次都能按表回答，哪一问能让更多文件在剩余次数内被单独认出来？",
        "If each reply is accurate, how many files could each question distinguish within the remaining turns?"));
      for (const plan of step.options) {
        add(why, "div", names[plan.field] + " · " + plan.separable + " / " + count +
          (plan.field === field ? t("  已选", "  chosen") : ""));
      }
      add(why, "p", t("只看当前能区分文件的项目。数量相同，先减小最难区分的一组，再比较总提问数。",
        "Only useful fields are shown. Ties favor a smaller worst group, then fewer questions overall."), "small");
    } else {
      const reason = {
        REFUSED:t("申请人不愿回答", "Applicant declined to answer"),
        CONFLICT:t("回答与候选表对不上", "No candidate fits the answer"),
        LIMIT:!current.steps.some(s => s.action === "ask") ? t("没有能确认的项目，未提问", "Nothing confirmed. No question asked.") :
          current.one ? t("一问后还有 " + count + " 份", count + " files still fit after one question") :
          t("两问后还有 " + count + " 份", count + " files still fit after two questions"),
        NO_UNIQUE_BRANCH:t("可问项都不能单独定位，未提问", "No permitted field isolates a file. No question asked."),
        INDISTINGUISHABLE:t("候选在可问项上都相同，未提问", "The permitted values are identical. No question asked."),
      };
      const wrong = current.selection.status === "WRONG_FILE";
      badge(stage, t("停止取件 · 尚未查账", "Pickup stopped · ledger not checked"), "warn");
      add(stage, "h2", wrong ? t("取到的文件与登记不符", "The file failed its digest check") :
        reason[step.reason] || t("线索还不够", "Not enough clues"));
      add(stage, "p", t("还缺", "Still missing · ") + holder(current));
      add(panel, "p", wrong ? t("已隔离错件，没有交给调查台。请保管人核对原件来源和登记。",
        "The mismatched file was withheld. Check the source and register with the holder.") :
        t("没有打开候选文件。请负责人另查归档，不要催交。这不代表保管人拒交。",
          "No candidate was opened. Escalate the archive check. This is not a file refusal."));
      add(panel, "div", t("请保存完整交接。本次取件已结束，同一笔重查会另开一轮模拟。",
        "Save the handoff. This pickup is closed. Rechecking starts a separate simulation."), "small");
    }
  }
  if (!entries.length) return;
  add(log, "h3", t("线索与取件", "Clues and pickup"));
  for (const entry of entries) {
    const { selection, steps, reuse } = entry;
    const row = add(log, "div", undefined, "clueReceipt");
    const n = reuse ? 0 : steps.filter(s => s.action === "ask").length;
    add(row, "strong", holder(entry) + " · " + (reuse ? t("沿用答复，未重问", "Reused, no new question") :
      t("已问 " + n + " 次", "Questions asked · " + n)));
    const line = steps.map(s => s.remaining.length).join(" → ");
    add(row, "div", (summary(entry) || t("还没有答复", "No answers yet")) + "  /  " + t("候选 ", "Candidates ") + line);
    if (selection?.reads) {
      const hit = selection.status === "MATCH";
      add(row, "div", t("只取位置 " + selection.position + " 的文件", "Took only position " + selection.position) +
        (hit ? t("，指纹相符，已交给第 " + doc.route.turn + " 笔。", ". Digest matched. Sent to request " + doc.route.turn + ".") :
          t("，不符，未交件。", ". Mismatch. Not delivered.")), hit ? "match" : "warning");
    } else add(row, "div", t("取件 0 份", "Files opened · 0"));
    const more = add(row, "details");
    add(more, "summary", t("核对问题、工具和登记", "Check questions, tools and register"));
    if (entry.one && !reuse) oneReceipt(more, entry.one, {t, add, names});
    inventory(more, entry);
    const tools = entry.dispatches.flat();
    add(more, "div", tools.length ? t("记录中的 openJiuwen 调用", "Recorded openJiuwen calls") + " · " + tools.join(" → ") :
      t("本机规则，未调用 SDK。", "Local rules. No SDK calls."));
    for (const answer of entry.public.answers) {
      add(more, "p", names[answer.field] + " · " + names[answer.value ?? answer.kind]);
      add(more, "code", answer.question_sha256);
    }
    if (!selection) add(more, "code", steps.at(-1).question_sha256);
    add(more, "p", t("登记指纹", "Registered digest"));
    add(more, "code", doc.expected[entry.to === "initiator" ? "ticket" : "events"]);
    if (selection?.matched_sha256) {
      add(more, "p", t("实收指纹", "Received digest"));
      add(more, "code", selection.matched_sha256);
    }
    add(more, "p", t("这里只计本轮取件。重建原案会先读取整组合成资料。",
      "Pickup counts exclude rebuilding the full synthetic case."));
  }
}
