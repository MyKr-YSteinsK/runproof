// A proposal is provisional. The saved record, not the progress stream, supplies every fact.
export function createArena({el, add, clear, t, money, labels, send, stepTool, verifyBytes, exported}) {
  const box = el("arena"), enter = el("arenaEnter");
  let active = false, initial = true, doc, saved, guess, selected, completed = new Map();
  const two = n => String(n).padStart(2,"0");
  const button = (parent, id, name, action, cls) => {
    const b = add(parent,"button",name,cls);
    b.type = "button";
    b.id = id;
    b.onclick = action;
    return b;
  };
  function focus() {
    if (!active) return false;
    box.focus({preventScroll:true});
    if (box.getBoundingClientRect().top < 0) box.scrollIntoView({block:"start"});
    return true;
  }
  function lock(busy) {
    if (!active) return;
    for (const b of box.querySelectorAll("[data-round]")) b.disabled = busy || saved.round >= saved.limit;
  }
  function invalidate() {
    active = false;
    box.hidden = true;
    clear("arena");
    guess = selected = null;
    completed.clear();
  }
  enter.onclick = () => { active = true; render(); focus(); };
  function update(record, snapshot, stopped) {
    const available = record.route && !record.intake && !record.clues?.length &&
      !snapshot.archive && !snapshot.request_checked && !stopped;
    enter.hidden = !available;
    enter.textContent = t("现场挑战 →","Live challenge →");
    if (initial && snapshot.arena) active = true;
    initial = false;
    if (!available) return invalidate();
    if (saved?.pin !== snapshot.pin) {
      selected = guess = null;
      if (doc?.case_sha256 !== record.case_sha256) completed.clear();
      completed.delete(record.route.turn);
    }
    doc = record;
    saved = snapshot;
    if (active) render();
  }
  const streaming = command => active && ["begin","deliver"].includes(command.op);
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
      const stream = el("arenaLive");
      stream.hidden = false;
      const label = ["confirmed","rolled_back","hold"].includes(event.action) ?
        t("提交判断，等待核验","Submitting for verification") : labels()[event.action];
      add(stream,"span",two(event.step) + "   " + label);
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

  function scenarios(parent) {
    const choices = add(parent,"div",undefined,"fieldCases");
    const title = [t("同额订单","Equal amounts"),t("错件挑战","Wrong file"),t("读回异常","Missing read")];
    for (const row of saved.rows) {
      const key = row.turn;
      const b = button(choices,"arenaCase"+key,undefined,()=>send({op:"begin",turn:key,start:"ticket"}));
      b.dataset.round = "new";
      b.setAttribute("aria-pressed", String(key === doc.route.turn));
      add(b,"b",two(key));
      const name = add(b,"span");
      add(name,"strong",title[(key-1)%3]);
      add(name,"small","…" + row.ref);
      add(b,"span",completed.has(key) ? t("已核对","Reviewed") : "↗","fieldMark");
    }
    add(parent,"p",saved.round >= saved.limit ?
      t("已达到轮次上限。可保留交接，不能再开新一轮。","Round limit reached. You can still export a handoff.") :
      t("选择任一单独立开局。保留上一轮记录，不会再次退款。","Choose any case for a fresh round. Previous records stay saved. No refund is sent."),"fieldMicro");
  }

  function evidence(parent, view) {
    const {state,receipts} = view.observations, snap = state?.snapshot;
    const blank = t("未查","Unread"), unknown = t("查不到","Unavailable");
    const values = add(parent,"dl",undefined,"fieldFacts");
    for (const [key,value] of [
      [t("交易状态","Transaction"),!state ? blank : !snap ? unknown :
        snap.transaction === "committed" ? t("已提交","Committed") : snap.transaction === "rolled_back" ? labels().rolled_back : unknown],
      [t("账面变化","Ledger change"),snap ? money(snap.current - snap.before) : state ? unknown : blank],
      [t("退款回执","Receipts"),!receipts ? blank : receipts.rows ? t(receipts.rows.length+" 张",String(receipts.rows.length)) : unknown],
    ]) {
      const cell = add(values,"div");
      add(cell,"dt",key);
      add(cell,"dd",value);
    }
  }

  function pickup(parent) {
    const {turn} = doc.route;
    const wrong = saved.rows.find(r=>r.turn !== turn && !doc.route.answers.some(a=>a.item === r.turn));
    const ticket = doc.waiting.to === "initiator";
    const exclusion = doc.excluded.length > 0;
    add(parent,"h2",exclusion ? t("错件已隔离，还要继续查吗？","Wrong file set aside. Continue?") :
      ticket ? t("Agent 需要原工单","Agent needs the ticket") : t("你会交哪份事件文件？","Which event file will you send?"));
    add(parent,"p",exclusion ? t("金额相同，文件指纹却对不上。即使补对，错件来源仍需人工核实。",
      "The amount matches, but the digest does not. A person still needs to trace this file.") :
      t("你扮演文件保管人。可以故意交错、拒绝提供，也可以直接交对。原件不齐时禁止查账。",
        "You hold the file. Send the original, try a decoy or decline. Both originals must match before any ledger read."));
    const actions = add(parent,"div",undefined,"fieldActions");
    const give = item => send({op:"deliver",item});
    if (wrong) button(actions,"arenaDecoy",t("试交错件","Send decoy")+"  …"+wrong.ref,()=>give(wrong.turn));
    button(actions,"arenaMatch",t("交对应原件","Send match")+"  …"+saved.target,()=>give(turn),"primary");
    button(actions,"arenaDecline",t("拒绝提供","Decline"),()=>give("declined"),"plain");
    button(actions,"arenaMissing",t("找不到","Unavailable"),()=>give("unavailable"),"plain");
  }

  function adjudicate(parent) {
    const decision = doc.result.decision;
    const retry = saved.notes.retry.item;
    const rule = retry[t("zh","en")];
    const choices = [
      ["confirmed",t("商家已记账","Posted")],["rolled_back",t("交易已回滚","Rolled back")],
      ["hold",t("证据不足","Insufficient evidence")],["retry",t("直接再退","Retry now")],
    ];
    if (!guess) {
      add(parent,"h2",t("轮到你判断，能确认什么？","Your call. What can you establish?"));
      add(parent,"p",t("依据上面的账目选一项，再和 Agent 对照。选择仅用于推演，不会执行退款。",
        "Use the facts above. Compare your answer with the agent. No choice sends money."));
      const group = add(parent,"div",undefined,"fieldAnswers");
      for (const [key,label] of choices) button(group,"judge-"+key,label,()=>{
        guess = key;
        completed.set(doc.route.turn, {decision, guess, reads:doc.observed.reads.length, review:doc.result.review,
          missing:!!doc.missing.length, excluded:!!doc.excluded.length, round:saved.round, attempts:doc.refund_attempts});
        selected = doc.steps.length;
        render();
        el("arenaRuling").focus();
      });
      return;
    }
    const ruling = add(parent,"div",undefined,"fieldRuling");
    ruling.id = "arenaRuling";
    ruling.tabIndex = -1;
    const ok = guess === decision;
    ruling.dataset.match = String(ok);
    add(ruling,"b",guess === "retry" && retry.verdict === "NO_AUTHORITY" ?
      t("已拦截 · ","Blocked · ") + rule.label :
      (ok ? t("判断相符","Matched") : t("重新核对","Check again")) + "  /  " + choices.find(([k])=>k===guess)[1]);
    add(ruling,"h2",decision === "confirmed" ? t("商家已记账，顾客到账仍待核实","Posted. Customer settlement still unknown.") :
      decision === "rolled_back" ? t("已回滚，账面没有变化","Rolled back. No ledger change.") :
      doc.missing.length ? t("缺原件，不能判断是否退款","Missing originals. Effect unknown.") :
      t("交易状态查不到，转人工","Transaction unavailable. Escalate."));
    add(ruling,"p",decision === "confirmed" ? t("唯一回执与本单一致。不要再次退款，先核对顾客侧结算。","One matching receipt. Verify settlement without a retry.") :
      decision === "rolled_back" ? t("回滚、空回执和零变化相互印证。再次退款需要单独授权。","Rollback, no receipts and zero change agree. Another payment needs separate approval.") :
      doc.missing.length ? t("未查账。先找齐登记的原件，禁止重发。","No ledger check. Recover the originals. Do not retry.") :
      t("回执不能替代缺失的交易状态。请独立对账，禁止重发。","A receipt cannot replace missing state. Reconcile independently. Do not retry."));
    if (doc.excluded.length) add(ruling,"strong",t("仍待人工处理 · 追查错件来源","Open task · Trace the wrong file"));
    if (guess === "retry" || decision === "hold") {
      const why = add(ruling,"details");
      add(why,"summary",t("为什么不能重发？","Why is a retry unsafe?"));
      add(why,"p",rule.basis + " " + rule.next);
      if (decision === "hold" && !doc.missing.length && retry.after_close_refund_receipts === 1)
        add(why,"p",t("事后原案出现一张回执。现在才知道的事，不能用来替当时的 Agent 下结论。",
          "A receipt appeared after close. It was not available for this decision."));
    }
    const blocked = doc.controls.find(c=>c.result.reason === "RETRY_FORBIDDEN");
    if (blocked) add(parent,"p",t("对照策略只看空回执就想重发，核验方拦下了它。试着只改这一步。","A comparison policy tried to retry after an empty list. The verifier blocked it. Try changing just that decision."),"fieldMicro");
    const actions = add(parent,"div",undefined,"fieldActions");
    button(actions,"arenaDuel",t("两版 Agent 同场推演 →","Compare two agents →"),()=>el("duelLaunch").click(),"primary");
    if (completed.size > 1) button(actions,"arenaCompare",t("对照本页结果","Review outcomes"),()=>el("arenaRecap").focus());
    button(actions,"arenaAgain",t("换一种交法","Try a different file"),()=>send({op:"begin",turn:doc.route.turn,start:"ticket"})).dataset.round = "new";
  }

  function trace(parent, view) {
    const head = add(parent,"div",undefined,"bar");
    add(head,"h2",t("Agent 调查路径","Agent trace"));
    add(head,"span",t("查账 "+doc.observed.reads.length+" 次",doc.observed.reads.length+" ledger reads"),"fieldMicro");
    const live = add(parent,"div",undefined,"fieldLive");
    live.id = "arenaLive";
    live.hidden = true;
    live.setAttribute("role","status");
    add(live,"b",t("收到新提议 · 正在核对","New proposals · checking"));
    const path = add(parent,"ol",undefined,"fieldTrace");
    let burst = 0;
    doc.steps.forEach((s,i)=>{
      const n = i+1, action = s.reply.action;
      const contact = doc.deliveries.find(x=>x.step === n)?.contact;
      const ask = action.startsWith("ask_");
      const masked = !guess && !!doc.result && n === doc.steps.length;
      const row = add(path,"li");
      const muted = masked || (ask && !contact);
      const bad = contact && !contact.match || action === "state" && !view.observations.state?.snapshot;
      row.dataset.tone = muted ? "wait" : bad ? "warn" : "ready";
      const choice = button(row,"arenaStep"+n,undefined,()=>{
        selected = selected === n ? null : n;
        evidenceAt();
      });
      add(choice,"span",two(n));
      const words = add(choice,"div");
      add(words,"b",masked ? t("等待你的判断","Your verdict first") : labels()[action]);
      const status = masked ? t("选完后揭晓结论","Choose to reveal") :
        ask ? (!contact ? t("等待交件","Waiting for a file") :
          !contact.file ? labels()[contact.answer] : contact.answer === "copy" ? t("重复文件","Duplicate") :
          contact.match ? t("原件相符","Match") : t("错件排除","Decoy excluded")) :
        action === "state" ? (bad ? t("不可得","Unavailable") : t("已读交易快照","Snapshot read")) :
        action === "receipts" ? t("回执列表已返回","Receipt list returned") :
        t("核验方已核对","Checked by verifier");
      add(words,"small",status);
      add(choice,"b","＋");
      const details = add(row,"div",undefined,"fieldStep");
      details.id = "arenaDetail"+n;
      choice.setAttribute("aria-controls",details.id);
      if (masked) add(details,"p",t("先根据左侧或上方的证据作出选择，再查看实际答复。","Use the facts to decide before opening the reply."));
      else {
        const tool = stepTool(doc.dispatches[burst], action);
        add(details,"strong", (i < saved.replayed.steps ? t("已复算","Rechecked") : t("已记录","Recorded")) +
          " · " + (tool ? "openJiuwen · " + tool.name : t("本机规则","Local policy")));
        if (ask) add(details,"p",t("先核对原件。金额相同不能证明是同一笔退款。","Check the original. Equal amounts do not identify the refund."));
        if (action === "state") add(details,"p",t("原件已对齐，可以只读查询交易是否提交。","The originals match. Check whether the transaction committed."));
        if (action === "receipts") add(details,"p",t("用本单回执交叉核对交易状态。空列表不代表可以重发。","Cross-check this request against receipts. An empty list never permits a retry."));
        if (contact?.file) {
          const expected = doc.expected[contact.to === "operator" ? "events" : "ticket"];
          add(details,"p",t("登记 / 收件指纹","Registered / received digest"));
          add(details,"code",expected+"\n"+contact.file);
        }
        const output = doc.steps[n]?.question.view.observations[action];
        const detail = add(details,"details");
        add(detail,"summary",t("输入、答复和本步读回","Input, reply and readback"));
        add(detail,"pre",JSON.stringify({question:s.question,reply:s.reply,readback:output,
          tool},null,2));
      }
      if (contact) burst++;
    });
    function evidenceAt() {
      for (const [i,item] of [...path.children].entries()) {
        const open = selected === i+1;
        item.firstChild.setAttribute("aria-expanded",String(open));
        item.firstChild.lastChild.textContent = open ? "−" : "＋";
        item.lastChild.hidden = !open;
      }
    }
    evidenceAt();
    const foot = add(parent,"div",undefined,"fieldSeal");
    const digest = add(foot,"details");
    add(digest,"summary",t("调查指纹 · ","Record · ")+saved.pin.slice(0,10));
    add(digest,"code",saved.pin);
    button(foot,"arenaExport",t("下载完整交接","Download full handoff"),()=>send({op:"handoff"}));
    add(foot,"p",t("含本场全部合成原件和当前进度，仅交给可信复核人。","Contains every synthetic original and this record. Share with a trusted reviewer only."),"fieldMicro");
    add(foot,"div").id = "arenaReceipt";
    receipt(exported());
  }
  function receipt(file) {
    if (!active || !file || file.record !== saved.pin) return false;
    const area = clear("arenaReceipt");
    add(area,"p",t("请核对下载并单独保存交接指纹","Check the download and save this digest separately"));
    add(area,"code",file.name+"\n"+file.sha);
    button(area,"arenaVerify",t("查看独立复核命令","Independent verification"),()=>{
      invalidate();
      el("transferReceipt").scrollIntoView({block:"center"});
      el("transferReceipt").querySelector("button")?.focus();
    });
    return true;
  }
  function render() {
    clear("arena");
    box.hidden = false;
    const intro = add(box,"div",undefined,"fieldIntro bar");
    const heading = add(intro,"div");
    add(heading,"strong",t("现场挑战  /  合成退款","LIVE CHALLENGE  /  SYNTHETIC REFUNDS"),"eyebrow");
    add(heading,"h1",t("工具超时，钱到底退了没有？","Timeout. Did the refund post?")).id = "arenaTitle";
    button(intro,"arenaExit",t("完整调查台 →","Full desk →"),()=>{invalidate(); enter.focus();});
    scenarios(box);
    const grid = add(box,"div",undefined,"fieldGrid");
    const left = add(grid,"div",undefined,"fieldPanel");
    const view = doc.steps.at(-1).question.view;
    const stamp = add(left,"div",undefined,"fieldTicket");
    const identity = add(stamp,"div");
    add(identity,"span",t("第 "+doc.route.turn+" 笔","Request "+doc.route.turn)+"   /   …"+saved.target);
    add(identity,"strong","¥25.00");
    const metrics = add(stamp,"div");
    add(metrics,"span",t("实际重发","Retries sent"));
    add(metrics,"strong",String(doc.refund_attempts));
    evidence(left,view);
    const body = add(left,"div",undefined,"fieldTask");
    if (doc.waiting) pickup(body); else adjudicate(body);
    const right = add(grid,"div",undefined,"fieldPanel fieldAudit");
    trace(right,view);
    if (completed.size > 1) {
      const recap = add(box,"div",undefined,"fieldRecap");
      recap.id = "arenaRecap";
      recap.tabIndex = -1;
      add(recap,"h2",t("同样是超时，处理方式为什么不同？","Same timeout. Why different decisions?"));
      add(recap,"p",t("仅显示当前页面每笔最近一次完成的判断。打开新一轮后，该笔重新核对。",
        "Last reviewed result for each case in this view. Starting again clears that case."),"fieldMicro");
      const rows = add(recap,"ol");
      for (const [turn,r] of [...completed].sort(([a],[b])=>a-b)) {
        const row = add(rows,"li");
        add(row,"span",two(turn)+t("  /  第 "+r.round+" 轮","  /  Round "+r.round) +
          (r.guess === r.decision ? t(" · 相符"," · Match") : t(" · 有分歧"," · Disagree")));
        add(row,"strong",r.decision === "confirmed" ? t("商家已记账","Posted") :
          r.decision === "rolled_back" ? labels().rolled_back : r.missing ? t("缺原件","Missing file") : t("状态未知","State unknown"));
        add(row,"span",t("查账 "+r.reads+" 次 · 重发 "+r.attempts+" 次",r.reads+" reads · "+r.attempts+" retries"));
        add(row,"span",r.excluded ? t("人工追查错件","Trace wrong file") : r.review || r.decision==="hold" ?
          t("交给人工核实","Manual review") : r.decision==="confirmed" ? t("另查顾客到账","Verify settlement") : t("后续另行审批","New approval needed"));
      }
    }
    const foot = add(box,"div",undefined,"fieldFooter bar");
    add(foot,"span", (saved.engine === "openjiuwen" ? "openJiuwen" : "Python") + t(" · 本机固定策略 · 不调用云模型"," · Local fixed policy · No cloud model"));
    add(foot,"span",t("本页核对 "+completed.size+" 笔 · 第 "+saved.round+" 轮",completed.size+" reviewed in this view · Round "+saved.round));
    lock(false);
  }
  return {update, focus, streaming, consume, invalidate, lock, receipt};
}
