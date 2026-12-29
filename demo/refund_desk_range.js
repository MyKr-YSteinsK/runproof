// Selection is a local draft. The host checks the note, scope, request and preview on confirmation.
const fields = ["channel", "station", "batch"];

function list(ids, {t, names}) {
  return ids.map(key => names[key]).join(t("、", ", ")) || t("无", "None");
}

function rangeNote(parent, card, ui) {
  const {t, add} = ui;
  const {note, advice} = card;
  const quote = add(parent, "blockquote", undefined, "oneNote");
  quote.lang = card.language === "zh" ? "zh-Hans" : "en";
  if (!advice) quote.textContent = note;
  else {
    const where = note.indexOf(advice.quote);
    quote.append(note.slice(0, where));
    add(quote, "mark", advice.quote);
    quote.append(note.slice(where + advice.quote.length));
  }
  const status = {
    REJECTED:card.rejection === "QUESTION_QUOTE" ? t("引文未通过核对", "Quote failed validation") :
      t("字段未通过核对", "Fields failed validation"),
    UNSETTLED:t("第 4 次用量待查，未采用", "Usage unresolved on request 4. No suggestion used."),
    UNSENT:t("未发送", "Not sent"),
    RECORDED:advice && list(advice.fields, ui) + t("（高亮原文）", " (quote highlighted)"),
  };
  const line = add(parent, "div", undefined, "oneMethods");
  add(line, "span", t("按词", "Keywords") + " · " + list(card.terms, ui));
  add(line, "span", "DeepSeek · " + status[card.state]);
  add(parent, "strong", t("申请人确认可选", "Applicant permits") + " · " + list(card.consent, ui));
  add(parent, "p", t("合成留言。模型采集中断，整批不评分。按词或模型建议都不能替人同意。",
    "Synthetic note. Collection stopped. No model score. Neither method grants permission."), "small");
}

export function rangeReceipt(parent, one, ui) {
  const {t, add, names} = ui;
  if (one.source) {
    add(parent, "strong", t("合成留言 #", "Synthetic note #") + one.number);
    rangeNote(parent, one.source, ui);
  }
  add(parent, "p", t("本次同意", "Confirmed this time") + " · " + list(one.allowed, ui));
  add(parent, "strong", t("按目录选择", "Table choice") + " · " + names[one.field]);
  add(parent, "p", one.share ? t("核实后可沿用这一答。", "Verified answer may be reused.") :
    t("仅供本次取件，不沿用答复。", "This pickup only. No answer reuse."));
  if (one.source) {
    add(parent, "p", t("中断记录指纹", "Interruption record digest"));
    add(parent, "code", one.source.record_sha256);
    if (one.source.reply_sha256) {
      add(parent, "p", t("本条回复指纹", "Reply digest"));
      add(parent, "code", one.source.reply_sha256);
    }
  }
}

export function rangePicker(panel, saved, current, ui) {
  const {t, add, send, names, anotherHolder} = ui;
  const {unique, range} = saved.question_options;
  const total = saved.rows.length;
  const label = add(panel, "label", undefined, "oneLine");
  add(label, "span", t("选择合成留言或由本人说明", "Sample note or direct statement"));
  const select = add(label, "select");
  select.id = "rangeSource";
  select.add(new Option(t("直接询问本人", "Direct statement"), "0"));
  const topics = [t("二选一", "Either option"), t("同事的单", "Colleague"), t("字迹模糊", "Damaged slip"),
    t("不愿提供", "Refusal"), t("上次和这次", "Two visits"), t("能查但不愿说", "Declined detail"),
    t("任选一项", "Any detail"), t("旧备注", "Old note"), t("改口", "Correction"),
    t("稍后再说", "Ask later"), t("共用一栏", "Shared field"), t("两个都行", "Either one")];
  for (const card of range.cards) {
    const title = "#" + card.number + (card.language === "zh" ? " · 中文" : " · EN") +
      " · " + topics[Math.floor((card.number - 1)/2)];
    select.add(new Option(title, String(card.number)));
  }
  select.value = String(current.number);
  const review = add(panel, "div");
  review.id = "rangeNote";
  const group = add(panel, "fieldset", undefined, "scopeFields");
  add(group, "legend", t("我同意从勾选项里问一次", "I agree to one question from the checked options"));
  const options = add(group, "div", undefined, "scopeRows");
  const result = add(panel, "div", undefined, "scopeDecision");
  result.id = "rangeDecision";
  result.setAttribute("role", "status");
  const shareLine = add(panel, "label", undefined, "scopeShare");
  const share = add(shareLine, "input");
  share.type = "checkbox";
  share.id = "rangeShare";
  add(shareLine, "span", t("取对第一份后，允许另一位保管人沿用这一次的答案",
    "If the first file matches, allow the other holder to reuse this answer"));
  const apply = add(panel, "button", undefined, "primary");
  apply.id = "rangeApply";
  add(panel, "p", t("这里只控制调查台如何使用答复。完整交接包含调查原文，请只交给可信的人。",
    "This controls reuse at the desk. The full handoff includes the transcript. Share it only with trusted reviewers."), "small");

  const card = () => range.cards.find(c => c.number === current.number);
  function decide() {
    const choice = range.choices.find(row => row.allowed.join() === current.allowed.join());
    const field = choice.field;
    const ask = field !== "none";
    shareLine.hidden = !anotherHolder || !ask;
    share.checked = current.share && !shareLine.hidden;
    result.replaceChildren();
    if (ask) {
      const count = unique[field];
      add(result, "strong", t("只问", "Ask about") + " · " + names[field]);
      const tied = current.allowed.filter(f => unique[f] === count).length > 1;
      add(result, "p", t("回答准确时，" + total + " 份里有 " + count + " 份能凭这一项单独认出。答完才知道能否取件。",
        count + " of " + total + " files have a unique value here. Wait for an answer before pickup."));
      if (tied) add(result, "p", t("同分先看最大一组能否更小，仍相同就按目录顺序。",
        "For ties, prefer the smaller worst group, then catalogue order."), "small");
    } else {
      add(result, "strong", !current.allowed.length ?
        t("还没有同意可问的项目", "No permission to ask") :
        t("即使回答，也没有一份能单独认出", "No answer can isolate a single file"));
      add(result, "p", t("不提问，不开件。确认结束后，本轮交给人工查找。",
        "No question or file read. Confirm to end this pickup and escalate."));
    }
    apply.textContent = ask ? t("确认，只问", "Confirm and ask") + " · " + names[field] :
      t("不提问，结束本次取件", "End pickup without asking");
    apply.onclick = () => send({op:"range", number:current.number, allowed:current.allowed, field,
      share:share.checked, record_sha256:card()?.record_sha256 ?? null});
  }
  function present() {
    review.replaceChildren();
    const source = card();
    if (source) rangeNote(review, source, ui);
    else add(review, "p", range.cards.length ? t("请本人确认，可以随时少选或不选。",
      "Confirm with the applicant. They may narrow or withhold permission.") :
      t("记录无法核验，仍可请本人确认。", "Recording unavailable. Ask the applicant directly."));
    options.replaceChildren();
    for (const field of fields) {
      const permitted = !source || source.consent.includes(field);
      const row = add(options, "label");
      const input = add(row, "input");
      input.type = "checkbox";
      input.id = "allow-" + field;
      input.disabled = !permitted;
      input.checked = current.allowed.includes(field);
      add(row, "strong", names[field]);
      add(row, "span", permitted ? t("能认出 " + unique[field] + " / " + total + " 份",
        unique[field] + " of " + total + " unique") : t("未同意", "Not permitted"), "small");
      input.onchange = () => {
        current.allowed = fields.filter(f => f === field ? input.checked : current.allowed.includes(f));
        current.share = false;
        decide();
      };
    }
    decide();
  }
  select.onchange = () => {
    current.number = Number(select.value);
    current.allowed = [];
    current.share = false;
    present();
  };
  share.onchange = () => { current.share = share.checked; };
  present();
}
