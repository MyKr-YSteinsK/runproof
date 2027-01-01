"use strict";
// This viewer only compares the material saved by the host. No file picker, archive or write channel.
async function showPickup(root) {
  const data = JSON.parse(document.getElementById("trace").textContent);
  const {before, report, report_sha256: pin, words} = data;
  if (await labDigest(data) !== pickupDigest || await labDigest(report) !== pin ||
      await labDigest(before) !== report.before_sha256 || report.schema !== "runproof-desk-pickup/v1" ||
      !report.synthetic || report.writes_authorized || report.refund_attempts || report.provider_requests ||
      report.customer_settlement_verified || report.holder_access_verified) throw Error("Pickup");
  const {choice, after, arrival} = report;
  const {priority, selected, suggested} = choice;
  const {queue, counts, rows} = before;
  const entries = queue.map((group,i) => ({...group, ...choice.options[i], id: "pick-" + i}));
  const picked = !arrival && selected && entries.find(e => e.slots.includes(selected.slot));
  const target = !arrival && suggested && entries.find(e => e.slots.includes(suggested));
  const affected = arrival && entries.find(e => e.slots.includes(arrival.before_slots[0]));
  const revised = entry => arrival && arrival.queue.find(q=>q.slots.includes(entry.slots[0]));
  const html = document.documentElement;
  html.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  let en = location.hash === "#en", current = affected || picked || entries.find(e=>e.question) || entries[0];
  const t = (zh, english) => en ? english : zh;
  const word = key => words[key][+en];
  const pad = n => String(n).padStart(2,"0");
  const file = n => "#" + pad(n);
  const slots = list => list.map(file).join(" · ");
  const label = q => q.turn ? t("申请 ","Request ") + pad(q.turn) : t("登记 ","Intake ") + file(q.slots[0]);
  const step = n => t("第 " + n + " 步","Step " + n);
  const first = q => q === picked ? selected.slot : q.question.slots[0];
  const name = owner => owner === "operator" ? t("事件文件","event log") : t("工单","ticket");
  const title = q => q.question ? (q.question.missing.length === 1 ?
    t("只缺","Needs ") + name(q.question.owner) : t("还缺两件","Two missing")) : q.state === "CHECK" ? t("先核对，暂停取件","Check first · no pickup") : word(q.state);
  const afterFor = q => q === picked && after;
  const add = (parent, tag, cls, ...parts) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...parts);
    parent.append(el);
    return el;
  };
  function control(parent, id, cls, text, click, pressed) {
    const button = add(parent,"button",cls,text);
    button.type = "button";
    button.id = id;
    button.onclick = click;
    if (pressed !== undefined) button.setAttribute("aria-pressed",String(pressed));
    return button;
  }
  function logo(parent) {
    const box = add(parent,"strong","sh-logo");
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    const path = document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H14.08L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.append(path);
    box.append(svg,"RunProof");
  }
  function header(page) {
    const bar = add(page,"header","sh-top");
    logo(bar);
    add(bar,"span","sh-name",arrival ? t("退款调查 / 追加交接","Refunds / New handoff") :
      t("退款调查 / 单次补件","Refunds / One original"));
    control(bar,"tone","",html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"), () => {
      html.toggleAttribute("data-dark");
      draw("tone");
    });
    control(bar,"language","",t("English","中文"),()=>{
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("language");
    });
    const hero = add(page,"section","pk-hero");
    const lead = add(hero,"div","");
    add(lead,"span","sh-crumb",arrival ? t("合成练习 / 只核对已收到的材料","Synthetic exercise / Received material only") :
      t("合成练习 / 接班后最多补一件","Synthetic exercise / One-file limit"));
    const whose = picked && (file(selected.slot) + " · " + label(picked));
    const heading = after ? (after.merchant !== "UNKNOWN" ? word(after.merchant) :
      after.next_holder ? t("已补一件，仍缺","One received. Still missing ") + name(after.next_holder) :
      t("原件已齐，交易仍待查","Files complete. Outcome still unknown")) :
      picked ? t("待补","Pending ") + name(picked.question.owner) + t(" · "," for ") + label(picked) : word(priority.proposal);
    if (arrival) {
      add(lead,"h1","",label(affected)," · ",word(revised(affected).merchant));
    } else add(lead,"h1","",after ? label(picked) + " · " : "",heading);
    let note = t("没有自动选件，原调查保持不变。","No automatic choice. The original investigation stands.");
    if (picked) {
      const actor = choice.explicit ? t("值班人指定 ","Operator selected ") : t("Agent 建议 ","Agent suggests ");
      note = actor + whose + (after ?
        t("。已收到与登记相符的原件。"," · The delivery matches its registration.") :
        t("。没有附上新原件。请先查保管记录。"," · No new original attached. Check with the holder first."));
    }
    if (arrival) note = word(arrival.relation) + " · " + (arrival.merchant_changed ?
      t("商家结论已更新","Merchant finding updated") : t("商家结论没有变化","Merchant finding unchanged"));
    add(lead,"p","",note);
    const total = add(hero,"div","pk-total");
    add(total,"strong","",t("商家账待查","Unresolved at merchant"));
    const change = add(total,"div","pk-change");
    add(change,"span","",String(counts.unresolved));
    add(change,"span","pk-arrow","→");
    add(change,"b",counts.unresolved > report.unresolved ? "pk-done" : "",String(report.unresolved));
    add(total,"span","",t("共 "+counts.requests+" 笔，含异常仍需跟进 "+report.follow_requests+" 笔",
      "Requests: "+counts.requests+" · Follow-up: "+report.follow_requests));
    if (counts.unlocated) add(total,"span","pk-caution",t("另有 "+counts.unlocated+" 组未定位",
      "Unmatched groups: "+counts.unlocated));
  }
  function list(area) {
    const nav = add(area,"nav","pk-nav");
    const h = add(nav,"h2","",arrival ? t("原清单","Original shift") : t("选件前","Before selection"));
    nav.setAttribute("aria-label",h.textContent);
    add(h,"small","",t(counts.files+" 份来件",counts.files===1 ? "1 file" : counts.files+" files"));
    for (const entry of entries) {
      const btn = control(nav, entry.id,"pk-request","",() => {
        current = entry;
        draw(matchMedia("(max-width:780px)").matches ? "current" : entry.id);
      },entry === current);
      btn.setAttribute("aria-controls","current");
      const b = add(btn,"span","pk-label");
      add(b,"strong","",label(entry));
      if (entry === target) add(b,"span","pk-flag",t("Agent 建议","Suggested"));
      if (entry === affected) add(b,"span","pk-flag",t("收到交接","Received"));
      if (entry === picked && choice.explicit) add(b,"span","pk-explicit",t("已指定","Explicit"));
      add(btn,"span","pk-detail",title(entry));
      add(btn,"code","",slots(entry.slots));
    }
    const reason = add(nav,"div","pk-why");
    if (arrival) {
      add(reason,"strong","",t("追加文件 ","Received "),file(arrival.slot)," · after.json");
      add(reason,"p","",t("按原案和申请号核对。原清单和原程序未答的问题都保留。",
        "Matched by original case and request. The shift and unanswered program questions remain intact."));
      add(reason,"p","",t("只看已有材料，没有索取新文件。","No new file was requested."));
      return;
    }
    add(reason,"strong","",t("Agent 选件时看到什么","What the agent saw"));
    const {one,two} = priority.input;
    add(reason,"p","",t("可选申请中，"+one+" 笔缺一件，"+two+" 笔缺两件。选件工具只收到这两个数字。",
      "Eligible requests missing one file: "+one+". Missing two: "+two+". The tool received only these counts."));
    add(reason,"p","",target ? t("只有补对最后一件才能开始查账，结果仍可能未知。",
      "A matching final file enables a ledger check. The outcome may stay unknown.") : word(priority.proposal));
  }
  function proof(parent, key, title, pairs) {
    const details = add(parent,"details","pk-proof");
    details.id = key;
    add(details,"summary","",title);
    const record = add(details,"dl","");
    for (const [field, value] of pairs) {
      add(record,"dt","",field);
      add(record,"dd","",value);
    }
  }
  function flow(parent, group, received) {
    const question = group.question;
    const info = add(parent,"section","pk-scope");
    if (!question) {
      const text = group.merchant && group.merchant !== "UNKNOWN" ? word(group.merchant) :
        t("不在取件范围内","Not eligible for pickup");
      add(info,"h3","",text);
      if (!group.tasks.some(task=>task.code === group.reason)) add(info,"p","",word(group.reason));
      return;
    }
    const n = first(group);
    const actual = question.missing.length === 1;
    const heading = word(question.owner) + " · " + file(n) + " · " + step(question.step);
    add(info,"h3","",heading);
    const req = actual ? t("拿到相符原件就能查账","A match unlocks the ledger check") :
      t("拿到这件后还要再补一件","Even a match leaves one file missing");
    add(info,"p","",req);
    const parts = add(info,"div","pk-flow");
    for (const [owner, key] of [["initiator","ticket"],["operator","events"]]) {
      const wanted = owner === question.owner;
      const missing = question.missing.includes(key);
      const missingNow = received && received.missing.includes(key);
      const got = received && wanted && !missingNow;
      const cell = add(parts,"div","pk-part" + (got ? " got" : wanted ? " ask" : ""));
      const icon = add(cell,"span","pk-icon",got || !missing ? "✓" : wanted ? "↓" : "–");
      icon.setAttribute("aria-hidden","true");
      const desc = add(cell,"div","");
      add(desc,"strong","",owner === "operator" ? t("事件文件","Event log") : t("工单","Ticket"));
      add(desc,"span","",got ? t("本次补齐","Received now") : wanted ? t("当前待补","Open request") :
        missing ? t("仍缺","Missing") : t("此前已有","Already held"));
    }
    const gate = add(parts,"div","pk-gate" + (received && received.reads.length ? " got" : ""));
    add(gate,"strong","",t("商家记录","Ledger"));
    add(gate,"span","",received && received.reads.length ? t("已发起查询","Query made") :
      actual ? t("补齐后可查","If matched") : t("仍不能查","Still blocked"));
    const row = rows.find(r=>r.slots.includes(n));
    const earlier = rows.filter(r=>r.continued_in.some(s=>question.slots.includes(s))).flatMap(r=>r.slots);
    if (earlier.length) add(info,"p","pk-hint",t("此前进度 ","Earlier files ") + slots(earlier) +
      t("，已有后续，请以 ",". Continue with ") + slots(question.slots) + t(" 为准。","."));
    if (question.slots.length > 1) add(info,"p","pk-hint",t("相同经过，合计一个问题。","Identical path, counted as one question."));
    for (const issue of row.issues) if (issue.code === "MISMATCH") {
      add(info,"p","pk-caution",step(issue.step),t(" 交错文件，已排除。"," · Wrong file excluded."));
    }
    proof(info,"request-pin",t("原问题与登记","Original question and registration"),[
      [t("问题指纹","Prompt SHA-256"),question.prompt_sha256],
      [t("取件单","Reference"),question.reference],
      [t("应收原件","Expected SHA-256"),question.expected],
      [t("调查记录","Record SHA-256"),row.record_sha256]
    ]);
  }
  function outcome(section, incoming) {
    const article = add(section,"section","pk-proof-path");
    const head = add(article,"h3","",arrival ? t("来件经过","In the new handoff") : t("交回后","After delivery"));
    add(head,"small","",arrival ? file(arrival.slot) + " · after.json" :
      incoming.engine === "openjiuwen" ? t("记录 · openJiuwen 固定策略","Recorded · scripted openJiuwen") :
      t("记录 · 本机规则","Recorded · local policy"));
    function line(seq,title,detail,tone) {
      const r = add(article,"div","pk-step");
      add(r,"code","",pad(seq));
      add(r,"strong","",title);
      add(r,"span",tone || "",detail);
    }
    const delivered = incoming.delivery;
    if (delivered) line(delivered.step,t("交回原件","Deliver file"),t("与登记相符","Matched") + " · " + delivered.contact.bytes + " B","pk-done");
    for (const ob of incoming.steps) {
      if (ob.action === "state") {
        const text = ({committed:t("读到提交记录","Commit observed"),rolled_back:t("读到回滚记录","Rollback observed"),
          unknown:t("状态未知","State unknown"),state_unavailable:t("状态读不到","State unavailable")})[ob.outcome];
        const amount = ob.change_fen == null ? "" : t(" · 变化 "," · Change ") + "¥" + (ob.change_fen/100).toFixed(2);
        line(ob.step,t("查交易","Read state"),text + amount);
      } else if (ob.action === "receipts") {
        line(ob.step,t("查回执","Read receipts"),ob.outcome === "receipts_unavailable" ?
          t("列表读不到","Receipt list unavailable") : t("匹配回执 "+ob.count+" 张",ob.count===1 ? "1 matching receipt" : ob.count+" matching receipts"));
      } else if (ob.action.startsWith("ask_")) {
        const receipt = {waiting:t("未答","Unanswered"),declined:t("拒交","Declined"),unavailable:t("无法提供","Unavailable"),
          match:t("相符","Matched"),mismatch:t("错件已排除","Mismatch excluded"),copy:t("重复","Duplicate"),
          applicant:t("还缺线索","Missing clue"),pickup_stopped:t("取件已停","Pickup stopped")};
        if (arrival) line(ob.step,word(ob.action.slice(4)),receipt[ob.outcome]);
        else line(ob.step,t("停在下一问","Next question"),word(incoming.next_holder)+t("，本次不再取件"," · no further pickup"));
      } else {
        line(ob.step,t("核对结论","Finding"),ob.outcome === "hold" ? t("停手，转人工复核","Hold for human review") :
          word(ob.outcome),ob.outcome === "hold" ? "pk-warn" : "pk-done");
      }
    }
    const pins = [delivered ? [t("实收原件","Delivered SHA-256"),delivered.contact.file] :
      [t("收到的调查","Received record SHA-256"),arrival.record_sha256],
      [t("新交接","New handoff SHA-256"),incoming.handoff_sha256]];
    for (const e of incoming.steps) pins.push([step(e.step),e.prompt_sha256]);
    proof(article,"after-pin",t("实收文件与步骤指纹","Delivery and prompt digests"),pins);
  }
  function compare(card) {
    const next = revised(current);
    const box = add(card,"section","pk-scope");
    add(box,"h3","",word(current.merchant || current.state)," → ",word(next.merchant || next.state));
    if (current !== affected) {
      add(box,"p","",t("来件不属于这一笔。","The new handoff belongs to a different request."));
      return;
    }
    add(box,"p","",word(arrival.relation),t("。",". "),arrival.answered_slots.length ?
      t("补上了原交接的待答问题 ","Answered a pending file question in ") + slots(arrival.answered_slots) :
      t("未补答原调查的问题。","No original file question answered."));
    if (arrival.support_steps.length) add(box,"p","pk-done",t("商家依据见来件","Merchant evidence in the new handoff · "),
      step(arrival.support_steps[0]));
    if (arrival.added_disputes.length) add(box,"p","pk-caution",t("同一问出现新的分歧，请对照原件。",
      "A new disagreement on the same question requires review."));
    outcome(card,arrival);
  }
  function detail(area) {
    const card = add(area,"main","pk-card");
    const head = add(card,"div","pk-head");
    const h = add(head,"h2","",label(current));
    h.id = "current";
    h.tabIndex = -1;
    if (current.amount_fen != null) add(head,"strong","","¥"+(current.amount_fen/100).toFixed(2));
    if (current.request) add(head,"code","",current.request);
    else add(head,"code","",slots(current.slots));
    const received = afterFor(current);
    if (arrival) compare(card);
    else flow(card,current,received);
    if (received) outcome(card,received);
    else if (!arrival && current.question) {
      const other = current !== picked && picked;
      add(card,"p","pk-no",other ? t("本次未选。","Not selected. ") + t("原问题仍在等待。","The question stays open.") :
        t("没有附新进度。未核对保管记录前，不能判断是否取过件。","No new record. Check the holder log before assuming pickup."));
    }
    const todo = (received || revised(current) || current).tasks.filter(x => arrival || x.code !== "WAITING" || !current.question || received);
    if (todo.length) {
      const tasks = add(card,"section","pk-next");
      add(tasks,"h3","",t("还要跟进","Still to do"));
      for (const item of todo) {
        const row = add(tasks,"div","");
        const who = add(row,"strong","",word(item.owner));
        if (item.slots) add(who,"code","",slots(item.slots));
        add(row,"span","",word(item.code));
      }
    }
    if (!arrival && current.question && !received) {
      const n = first(current);
      const hint = add(card,"p","pk-hint",t("比较另一种选择时，给原清单的 --next 加上 ","To compare choices on the original shift, add "));
      add(hint,"code","","--select " + n);
    }
  }
  function checkCommand() {
    if (location.protocol !== "file:" || location.hostname) return null;
    const parts = decodeURIComponent(location.pathname).split("/");
    const index = parts.lastIndexOf(".local");
    const local = parts.slice(index,-1);
    // Only compose a portable, quoted relative path for simple local directories.
    if (index < 0 || local.length < 2 || parts.at(-1) !== "index.html" ||
        local.some(part=>!/^[- A-Za-z0-9._\u3400-\u9fff]+$/.test(part) || /^\.{1,2}$/.test(part))) return null;
    return "python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check '" + local.join("/") + "' " + pin + (en ? " --en" : "");
  }
  function footer(page) {
    const bottom = add(page,"section","pk-check");
    add(bottom,"h2","",t("交接给下一班","Handoff"));
    add(bottom,"p","",t("整套目录只交可信同事，指纹请另存。顾客到账、文件签发人和实际取件位置都要另查。禁止据此重发。",
      "Share this whole folder privately. Keep the digest separately. Settlement, issuer and actual archive access require separate checks. Do not retry."));
    const code = checkCommand();
    if (code) {
      add(bottom,"p","",t("先比对独立保存的指纹，再在可信源码根目录复算","Compare the independent digest first, then run from the trusted source root"));
      const box = add(bottom,"div","pk-command");
      const text = add(box,"code","",code);
      control(box,"copy","",t("复制命令","Copy"),async e=>{
        const btn = e.currentTarget;
        try {
          await navigator.clipboard.writeText(text.textContent);
          btn.textContent = t("已复制","Copied");
        } catch {
          const range = document.createRange();
          range.selectNodeContents(text);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          btn.textContent = t("请手动复制","Copy manually");
        }
      });
    } else add(bottom,"p","",t("请用 desk-shift --check、所在目录及独立指纹复算。",
      "Use desk-shift --check with this directory and an independent digest."));
    proof(bottom,"pins",t("报告与原接班清单","Report and original shift"),[
      [t("本次指纹","Report SHA-256"),pin],[t("接班指纹","Shift SHA-256"),report.before_sha256]]);
  }
  function draw(focus) {
    const opened = [...root.querySelectorAll("details[open]")].map(d=>d.id);
    html.lang = en ? "en" : "zh-CN";
    document.title = (arrival ? t("追加交接","New handoff") : t("单次补件","One original")) + " · RunProof";
    const page = document.createElement("div");
    page.className = "sh-page";
    header(page);
    const boundary = add(page,"div","pk-bound");
    add(boundary,"span","",t("只查商家证据。不能证明顾客到账，不重发退款。",
      "Merchant evidence only. No proof of customer settlement. Do not retry."));
    const link = add(boundary,"a","",t("查看原接班清单","See the original shift")," ↗");
    link.setAttribute("href","before/index.html"+(en ? "#en" : ""));
    if (before.interrupted) {
      const stop = before.interrupted;
      add(page,"p","pk-caution",t("原程序仍有未答问题","Original unanswered question")," · ",slots(stop.slots),
        " · ",step(stop.step),t("。新交接不代答。"," · Not answered by this delivery."));
    }
    const area = add(page,"div","pk-layout");
    list(area);
    detail(area);
    footer(page);
    root.replaceChildren(page);
    for (const id of opened) {
      const el = document.getElementById(id);
      if (el && (id === "pins" || !focus?.startsWith("pick-") && focus !== "current")) el.open = true;
    }
    if (focus) document.getElementById(focus)?.focus({preventScroll:focus!=="current"});
  }
  draw();
}
const pickupRoot = document.getElementById("pickup");
showPickup(pickupRoot).catch(()=>{
  pickupRoot.textContent = location.hash === "#en" ?
    "Cannot verify this page. Run desk-shift --check with the complete folder and independent digest." :
    "本页未能通过核对。请使用 desk-shift --check、完整目录和独立指纹复算。";
});
