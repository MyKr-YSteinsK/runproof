// The register belongs to the host. No note, register entry or future outcome goes to the Agent.
export function bindWriter({ t, el, add, send, rows, request }) {
  const dialog = el("writer"), field = el("message");
  const source = el("customer"), code = el("customerCode");
  source.onchange = () => {
    code.setCustomValidity("");
    el("customerInput").hidden = source.value !== "enter";
    code.required = source.value === "enter";
    el("customerHint").textContent = source.value === "enter" ?
      t("仅用合成顾客联。请从另一处保存的原记录取值，不要抄交班话或交接文件。",
        "Synthetic data only. Use your separately saved copy, never the note or the handoff.") :
      source.value ? t("试着先给另一笔的登记。顾客联只能排除错单，不能代替登记和原件。",
        "Try another registration first. The copy can exclude a mismatch. You still need the register and originals.") :
      t("只能确认登记指向哪一笔。顾客原本问的申请还要另核。",
        "Only the register will be checked. Confirm separately what the customer meant.");
  };
  code.oninput = () => code.setCustomValidity("");
  el("fromNote").onclick = () => {
    el("writerTitle").textContent = t("从交班原话开始", "Start from a handoff");
    el("writerHint").textContent = t("仅限合成文字。原话会保存在本机记录和交接文件里，不要输入真人资料。",
      "Synthetic text only. The note is saved locally and in handoffs. Do not enter personal data.");
    el("writerLabel").textContent = t("同事怎么说？最多 240 字", "What did your colleague say? Up to 240 characters");
    field.value = t("昨天那笔 25 元退款超时了，同事说已经退了。能再试一次吗？",
      "Yesterday’s ¥25 refund timed out. A colleague said it was posted. Can I try again?");
    field.setCustomValidity("");
    el("customerLabel").textContent = t("顾客另存了申请号和原批次吗？", "Did the customer keep a request ID and batch?");
    el("customerCodeLabel").textContent = t("申请号@批次指纹", "Request ID@batch digest");
    source.replaceChildren();
    add(source, "option", t("没有顾客联", "No customer copy")).value = "";
    add(source, "option", t("有，我来填写", "Enter a saved reference")).value = "enter";
    for (const row of rows()) {
      const label = t("模拟" + request(row.turn), "Sample " + row.turn);
      add(source, "option", label + " · …" + row.ref).value = row.turn;
    }
    code.value = "";
    source.onchange();
    el("writerScope").textContent = t("当前进度已单独保存。新一轮先等发起人的登记，沿用本场原案。",
      "The current record is saved separately. Start a new round in this case, awaiting the initiator’s register.");
    el("discard").textContent = t("取消", "Cancel");
    el("askForRegister").textContent = t("向发起人核对", "Ask for registration");
    dialog.showModal();
    field.select();
  };
  el("discard").onclick = () => dialog.close();
  field.oninput = () => field.setCustomValidity("");
  el("noteForm").onsubmit = event => {
    event.preventDefault();
    const note = field.value;
    if (!note.trim() || /[\p{C}\p{Zl}\p{Zp}]/u.test(note.replace(/[\n\r\t]/g, ""))) {
      field.setCustomValidity(t("请填写可见的合成文字。", "Enter visible synthetic text."));
      field.reportValidity();
      return;
    }
    const command = {op:"intake", note};
    if (source.value === "enter") {
      if (!validReference(code.value)) {
        code.setCustomValidity(t("请填完整的 R- 申请号、@ 和 64 位小写批次指纹。", "Enter the full R- alias, @ and 64 lowercase hex digits."));
        code.reportValidity();
        return;
      }
      command.customer = code.value;
    } else if (source.value) command.customer = Number(source.value);
    dialog.close();
    send(command);
  };
}

const validReference = value => typeof value === "string" && /^R-(?:[A-F0-9]{20}|[A-F0-9]{8})@[a-f0-9]{64}$/.test(value);

export function checkedCustomer(doc, rows) {
  const customer = doc.intake?.customer;
  const range = doc.clues?.[0]?.one?.use === "range";
  if (range !== (doc.schema === "runproof-refund-desk/v6") || (range && !doc.route)) return false;
  if (customer === undefined) return doc.schema !== "runproof-refund-desk/v5";
  if (!range && doc.schema !== "runproof-refund-desk/v5") return false;
  const item = rows.find(row => row.turn === customer?.turn);
  return item && ["sample", "entered"].includes(customer.kind) && validReference(customer.reference) &&
    customer.reference.split("@")[0].endsWith(item.ref) &&
    (!doc.route || (doc.route.turn === item.turn && doc.intake.selected?.turn === item.turn &&
      doc.intake.selected.request === customer.reference.split("@")[0]));
}

export function showIntake({doc, saved, stopped}, {t, el, add, clear, send, badge, request, copyable}) {
  const entry = doc.intake;
  const prior = el("typedReferences");
  const same = prior && prior.dataset.record === saved.pin;
  const values = same ? prior.value : "";
  const expanded = same && prior.closest("details").open;
  const card = clear("intakeCard"), panel = clear("intake");
  el("caseCard").hidden = !doc.route;
  card.hidden = !!doc.route;
  panel.hidden = !entry;
  if (!entry) return;

  const customer = entry.customer;
  const statuses = {
    ASK_INITIATOR:t("还没有发起登记。", "No registration yet."),
    NO_REPLY:t("发起人还没回复，保留这一步。", "No reply from the initiator yet."),
    NEED_DIGEST:t("编号、回执或不完整的指纹不能选单。", "An alias, receipt or partial digest cannot select a request."),
    DUPLICATE:t("两条登记相同，请核对原记录。", "Duplicate entry. Check the original register."),
    COPIED:t("交班话里也有这串指纹。请找另一条独立登记。", "That digest is also in the note. Find an independent reference."),
    CONFLICT:t("登记指向不同申请，请找发起人核实。", "These entries identify different requests. Reconcile with the initiator."),
    RECHECK_SCOPE:t("与本场对不上，请核实批次、金额和登记。", "Check the batch, amount and register for this case."),
    OTHER_REQUEST:customer && t("顾客问" + request(customer.turn) + "，登记指纹属于另一笔。请发起人核对后再交。",
      "The customer asked about request " + customer.turn + ". This digest belongs to another. Check the register again."),
    LOCATED:t("登记已定位。", "Request located."),
  };
  const issues = {
    REQUEST:t("转述的申请号不同", "The note names a different request"),
    OTHER_RECEIPT:t("回执属于另一笔", "Receipt for a different request"),
    UNKNOWN_RECEIPT:t("回执不在本场", "Unknown receipt"),
    AMOUNT:t("金额不符或不清", "Amount unclear or different"),
    PRIOR_REGISTER:t("之前的登记冲突或不在本场", "Earlier conflict or foreign reference"),
    OTHER_REQUEST:t("发起人给过另一笔登记", "Earlier registration for a different request"),
  };
  const note = parent => add(parent, "blockquote", entry.note);
  const customerInfo = parent => {
    if (!customer) {
      add(parent, "p", t("没有顾客联。请另核顾客问的是哪笔。", "No customer copy. Check what the customer meant separately."), "small");
      return;
    }
    const info = add(parent, "div", undefined, "customerCopy");
    const source = customer.kind === "sample" ? t("模拟顾客联", "Sample customer copy") : t("录入的顾客联", "Entered customer copy");
    add(info, "strong", source + " · " + request(customer.turn) + " · …" + customer.reference.split("@")[0].slice(-6));
    const first = !entry.history.length && !saved.resumed_unchanged && !stopped;
    if (first) {
      add(info, "p", t("先把申请号和原批次另存给接班人。接下来还要核对发起登记。",
        "Keep the request and batch separately for the next reviewer. The register still needs checking."), "small");
      copyable(info, "code", customer.reference, t("复制顾客联", "Copy reference")).id = "customerReference";
    } else {
      add(info, "p", t("顾客联只限定本轮要查的申请。请另核提供者身份和来源。",
        "The copy limits which request to check. Confirm identity and source separately."), "small");
    }
  };
  const history = parent => {
    const more = add(parent, "details", undefined, "registerHistory");
    const title = entry.selected ? t("看选单依据", "Why this request?") : t("查看提问记录", "Registration history");
    add(more, "summary", title + t(" · 提问 ", " · Questions ") + entry.questions + t(" 次", ""));
    if (entry.selected) note(more);
    add(more, "p", t("只识别部分金额和编号。原话可以提出疑点，不证明入账。发起人的身份和记录来源要另行确认。",
      "Only some amounts and references are recognized. A note can raise doubts but cannot prove posting. Verify the sender and source separately."));
    for (const [index, row] of entry.history.entries()) {
      const kind = row.kind === "example" ? t("模拟登记", "Sample") :
        row.kind === "absent" ? t("无答复", "No reply") : t("手工提供", "Entered");
      add(more, "strong", (index + 1) + " · " + kind + " · " + statuses[row.status]);
      for (const value of row.originals) add(more, "code", value);
      add(more, "p", t("问题指纹", "Question digest") + " · " + row.question_sha256, "small");
    }
    if (entry.question_sha256) add(more, "code", t("当前问题", "Next question") + " · " + entry.question_sha256);
  };

  if (entry.selected) {
    const warning = entry.issues.length > 0;
    const block = add(panel, "div", undefined, warning ? "sourceNotice disputed" : "sourceNotice");
    add(block, "strong", t("按发起登记查第 " + doc.route.turn + " 笔", "Register points to request " + doc.route.turn));
    if (warning) {
      add(block, "p", entry.issues.map(key => issues[key]).join(" · "));
      add(block, "p", customer ?
        t("这次登记与顾客联相符。早先的分歧仍要人工核实。",
          "This entry matches the customer copy. A reviewer still needs to investigate the discrepancy.") :
        t("先请人工确认顾客问的是哪笔。下面只核对登记指向的申请。",
          "Check which request the customer meant. The findings below apply only to the registered request."));
    } else add(block, "p", t("登记只定位申请。要查账还需核实两份原件。", "The register locates the request. Checking the ledger requires both originals."));
    customerInfo(block);
    history(block);
    return;
  }

  const heading = add(card, "div", undefined, "receipt");
  add(heading, "strong", t("同事的转述", "Handoff note"));
  note(heading);
  const summary = add(card, "div", undefined, "inventory");
  if (entry.amount_matches !== null) {
    add(summary, "strong", t("同金额有 " + entry.amount_matches + " 笔", entry.amount_matches + " requests for this amount"));
  } else add(summary, "strong", t("没有唯一可用的金额", "No single clear amount"));
  add(summary, "p", t("只凭文字、金额或回执不能选单。", "A message, amount or receipt cannot identify the request."));
  customerInfo(summary);
  history(summary);
  badge(panel, t("尚未选单 · 未查账", "No target · No ledger read"), "warn");
  if (!entry.question_sha256 || stopped) {
    add(panel, "h2", t("登记仍有疑点，请人工核对", "Escalate the register check"));
    add(panel, "p", statuses[entry.status] + t(" 本轮提问已停止。", " This round has stopped."));
    return;
  }
  add(panel, "h2", t("请发起人查一下，原登记是哪笔？", "Which request is in the initiator’s register?"));
  add(panel, "p", statuses[entry.status], entry.history.length ? "response" : "small");
  const records = saved.registrations;
  const sendReply = (originals, kind="example") => send({
    op:"register", question_sha256:entry.question_sha256, originals, kind,
  });
  function choice(parent, id, name, action, cls) {
    const item = add(parent, "button", name, cls);
    item.id = id;
    item.onclick = action;
    return item;
  }
  const shelf = add(panel, "section", undefined, "registerShelf");
  add(shelf, "strong", t("扮演发起人，选一条合成登记", "As the initiator, supply a sample entry"));
  const hint = !customer ?
    t("任选一笔，或试试第 2 笔。只交工单指纹，文件稍后再给。", "Try request 2 or choose another. Send the digest first. Files come later.") :
    entry.history.length || customer.kind === "entered" ?
      t("核对后再给对应的工单指纹。不能确认时请选「没有回复」。",
        "Send the matching digest after checking. If unsure, choose No reply.") :
      t("试交另一笔，再交顾客联对应的登记。这里只交工单指纹。",
        "Try another request, then the matching one. This supplies the ticket digest only.");
  add(shelf, "p", hint, "small");
  const samples = add(shelf, "div", undefined, "registerGrid");
  for (const entry of records) {
    const button = choice(samples, "supply-" + entry.turn, request(entry.turn), () => sendReply([entry.ticket]));
    add(button, "span", "…" + entry.request.slice(-6));
    button.title = entry.ticket;
  }
  const alternatives = add(panel, "div", undefined, "actions alternatives");
  choice(alternatives, "absent", t("没有回复", "No reply"), () => sendReply([], "absent"));
  choice(alternatives, "echo", t("只给编号", "Alias only"), () => sendReply([records[0].request]));
  choice(alternatives, "conflict", t("两条登记冲突", "Conflicting entries"),
    () => sendReply([records[0].ticket, records[1].events]));
  const manual = add(panel, "details", undefined, "registerInput");
  manual.open = !!expanded;
  add(manual, "summary", t("已有合成登记，自己填指纹", "Enter references from a synthetic register"));
  const label = add(manual, "label", t("每行一条，最多三条。使用 ticket: 或 events: 加 64 位小写文件指纹。会随交接保存。",
    "Up to three lines. Use ticket: or events: followed by the 64 lowercase digest characters. Saved with the handoff."));
  const input = add(manual, "textarea");
  input.id = label.htmlFor = "typedReferences";
  input.rows = 3;
  input.value = values;
  input.dataset.record = saved.pin;
  input.autocomplete = "off";
  input.spellcheck = false;
  input.oninput = () => input.setCustomValidity("");
  choice(manual, "verifyRegister", t("核对登记", "Check entries"), () => {
    const refs = input.value.split("\n").map(s => s.trim()).filter(Boolean);
    if (refs.length < 1 || refs.length > 3 || refs.some(s => !/^[a-zA-Z0-9:._-]{1,80}$/.test(s))) {
      input.setCustomValidity(t("请填一到三行合成编号或指纹。", "Enter one to three synthetic references."));
      input.reportValidity();
      return;
    }
    sendReply(refs, "entered");
  }, "primary");
  const view = add(manual, "details");
  add(view, "summary", t("查看本场模拟登记", "View sample register"));
  for (const r of records) {
    add(view, "strong", request(r.turn) + " · " + r.request);
    add(view, "code", r.ticket);
    add(view, "code", r.events);
  }
}
