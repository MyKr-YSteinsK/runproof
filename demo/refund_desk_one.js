// The holder chooses what to ask. Only a subsequent bound reply can narrow the shelf.
import { rangePicker, rangeReceipt } from "./range.js";

let draft;

function showNote(parent, source, {t, add, names}) {
  const {note, advice} = source;
  const original = add(parent, "blockquote", undefined, "oneNote");
  original.lang = source.language === "zh" ? "zh-Hans" : "en";
  const start = advice ? note.indexOf(advice.quote) : -1;
  if (start < 0) original.textContent = note;
  else {
    original.append(note.slice(0, start));
    add(original, "mark", advice.quote);
    original.append(note.slice(start + advice.quote.length));
  }
  const model = advice ? names[advice.field] : t("建议无效", "Invalid suggestion");
  const split = advice && source.terms !== advice.field;
  const line = add(parent, "div", undefined, "oneMethods");
  add(line, "span", t("按词判断", "Keywords") + " · " + names[source.terms]);
  add(line, "strong", t("DeepSeek 记录", "DeepSeek replay") + " · " + model);
  if (split) add(line, "span", t("判断不同，请看完整留言", "Disagreement. Read the whole note."), "oneDiff");
}

export function oneChoice(routes, saved, ui) {
  const {t, add, names, send} = ui;
  const {cards, unique, default:plain} = saved.question_options;
  const box = add(routes, "details", undefined, "oneChoice");
  box.id = "oneChoice";
  add(box, "summary", t("只能答一次？自己选，或让 Agent 在允许范围内选", "One reply? Choose or let the agent pick within agreed limits"));
  const rangeRef = saved.question_options.range.cards[0]?.record_sha256;
  if (draft?.pin !== saved.pin || draft?.archive !== cards[0]?.record_sha256 || draft.rangeRef !== rangeRef) {
    draft = {pin:saved.pin, archive:cards[0]?.record_sha256, open:false, rangeRef, useRange:false,
      range:{number:rangeRef ? t(1, 2) : 0, allowed:[], share:false},
      number:cards.length ? t(13, 14) : 0, use:cards.length ? "recorded" : ""};
  }
  const current = draft;
  box.open = current.open;
  box.ontoggle = () => { current.open = box.open; };
  const modes = add(box, "div", undefined, "oneModes");
  const manual = add(modes, "button", t("我指定一项", "I choose one"));
  const ranged = add(modes, "button", t("Agent 在范围内选", "Agent chooses within scope"));
  manual.id = "singleMode";
  ranged.id = "rangeMode";
  const body = add(box, "div", undefined, "oneBody");
  const panel = add(box, "fieldset", undefined, "oneBody");
  panel.id = "rangeForm";
  panel.setAttribute("aria-label", t("确认可问范围", "Confirm permitted questions"));
  function mode(value) {
    current.useRange = value;
    manual.setAttribute("aria-pressed", String(!value));
    ranged.setAttribute("aria-pressed", String(value));
    body.hidden = value;
    panel.hidden = !value;
    if (value && !panel.childElementCount) rangePicker(panel, saved, current.range, ui);
  }
  manual.onclick = () => mode(false);
  ranged.onclick = () => mode(true);
  mode(current.useRange);
  function picker(parent, name, label) {
    const line = add(parent, "label", undefined, "oneLine");
    add(line, "span", label);
    const select = add(line, "select");
    select.id = name;
    return select;
  }
  const note = picker(body, "oneSource", t("申请人能查什么", "Available information"));
  note.add(new Option(t("本人已说明，直接选", "They told me directly"), "0"));
  const titles = [
    t("排队小票", "Queue slip"), t("排队小票", "Queue slip"), t("记得一项", "One detail"),
    t("两次办理", "Two visits"), t("两次办理", "Two visits"), t("只查一项", "Limited access"),
    t("表格顺序", "Order on a form"), t("表格顺序", "Order on a form"), t("新旧单据", "Two tickets"),
    t("是否愿意", "Consent"), t("转述", "Hearsay"), t("旧记录", "Old record")
  ];
  for (const card of cards) {
    const name = "#" + card.number + " · " + titles[Math.floor((card.number-1)/2)] +
      (card.language === "zh" ? " · 中文" : " · EN");
    note.add(new Option(name, String(card.number)));
  }
  note.value = String(current.number);
  const review = add(body, "div");
  const selected = picker(body, "oneField", t("本次如何提问", "Your decision"));
  const preview = add(body, "div");
  preview.setAttribute("role", "status");
  const apply = add(body, "button", undefined, "primary");
  apply.id = "oneApply";
  function decide() {
    const card = cards.find(c => c.number === current.number);
    const field = current.use === "recorded" ? card?.advice?.field : current.use;
    const count = unique[field] || 0;
    apply.hidden = !field;
    apply.textContent = count ? t("只问一次", "Ask once") + " · " + names[field] :
      t("不提问，记录转人工", "Stop without asking and record for review");
    apply.onclick = () => send({op:"one", number:current.number, use:current.use,
      record_sha256:card?.record_sha256 ?? null});
    preview.textContent = !field ? t("只选对方确实愿意回答的一项。", "Choose only a detail they agree to provide.") :
      field === "none" ? t("没有能确认的项目。保留未解决的请求。", "No confirmed detail. Keep this request unresolved.") :
      count ? t("这一问可以单独认出 " + count + " / " + saved.rows.length + " 份。收到答复后才可能取件。",
        "This question can isolate " + count + " of " + saved.rows.length + " files. Wait for the actual reply before pickup.") :
        t("这一栏没有唯一值。即使答了也找不到一份确定的文件。", "No unique value. This answer alone cannot identify any file.");
  }
  function present() {
    review.replaceChildren();
    selected.replaceChildren();
    const card = cards.find(c => c.number === current.number);
    if (card) {
      showNote(review, card, ui);
      add(review, "p", t("高亮是模型引用的原话，可能漏掉前后文。历史留言，离线回放。",
        "Highlights show the model’s quote. Check the context it omitted. Saved notes, replayed offline."), "small");
      add(review, "p", t("只看候选表会先问", "With the table alone, ask about") + " · " + names[plain], "small");
    } else if (!cards.length) {
      add(review, "p", t("留言记录无法核验，仍可直接选择。", "Recording unavailable. You can still choose directly."));
    }
    if (card?.advice) {
      selected.add(new Option(t("采用建议", "Use advice") + " · " + names[card.advice.field], "recorded"));
    } else selected.add(new Option(t("请选择", "Choose one"), ""));
    for (const id of ["station", "batch", "channel", "none"]) {
      selected.add(new Option((card ? t("我选", "I choose") + " · " : "") + names[id], id));
    }
    selected.value = current.use;
    decide();
  }
  note.onchange = () => {
    current.number = Number(note.value);
    current.use = cards.some(c => c.number === current.number && c.advice) ? "recorded" : "";
    present();
  };
  selected.onchange = () => { current.use = selected.value; decide(); };
  present();
}

export function oneReceipt(parent, one, ui) {
  const {t, add, names} = ui;
  if (one.use === "range") return rangeReceipt(parent, one, ui);
  const source = one.source;
  if (source) showNote(parent, source, ui);
  const kind = one.use === "recorded" ? t("采用建议", "Used advice") :
    source ? t("人工选择", "Operator chose") : t("本人说明", "Direct statement");
  add(parent, "strong", (source ? "#" + source.number + " · " : "") + kind + " · " + names[one.field]);
  if (source) {
    add(parent, "p", t("答卷指纹", "Recording digest"));
    add(parent, "code", source.record_sha256);
    add(parent, "p", t("本条回复指纹", "Reply digest"));
    add(parent, "code", source.reply_sha256);
  }
}
