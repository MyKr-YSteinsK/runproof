"use strict";
// The desk has the whole private comparison. A reviewer receives just one question at a time.
function drillBytes(value) {
  return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
    c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
}

async function drillHash(value) {
  const raw = new TextEncoder().encode(typeof value === "string" ? value : drillBytes(value));
  const bytes = await crypto.subtle.digest("SHA-256", raw);
  return Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2, "0")).join("");
}

function drillFile({report, drill}, choice) {
  return drillBytes({a:drill.a, coach:report, handoff_sha256:drill.handoff_sha256, report:choice.data.report, schema:drill.schema});
}

async function drillPins(choice, parent) {
  const check = ok => { if (!ok) throw Error("retest"); };
  const {data, sha256} = choice;
  const {report:r, drafts} = data;
  const ref = r.target, at = ref.at[1];
  check(await drillHash(data) === sha256 && await drillHash(r) === data.report_sha256);
  check(r.schema === "runproof-desk-handover-drill/v1" && r.simulated === true && r.synthetic === true &&
    r.provider_requests === 0 && r.refund_attempts === 0 && r.writes_authorized === false &&
    r.settlement_verified === false && r.issuer_verified === false);
  check(Number.isInteger(at) && at >= 1 && at <= 7 && drafts.length === r.points.length &&
    r.points.every(({event},i) => event.step === i + 1 && event.actor === (i + 1 < at ? "program" : "reviewer") &&
      drafts[i].steps.every(n => Number.isInteger(n) && n > 0 && n <= i + 1)));
  if (parent) {
    const p = parent.report.programs[ref.program-1];
    const row = p.rows[0], start = row.test.steps[at-1];
    check(parent.drill.schema === "runproof-desk-drill-snapshot/v1" && ref.at[0] === 1 &&
      ref.record_sha256 === row.record_sha256 && ref.coach_sha256 === parent.report_sha256 &&
      ref.program_sha256 === await drillHash(p) && ref.program_rule === p.rule &&
      ref.prompt_sha256 === start.response.answers[0].prompt_sha256 &&
      ref.original === start.response.answers[0].action && r.handoff_sha256 === parent.drill.handoff_sha256 &&
      choice.snapshot_sha256 === await drillHash(drillFile(parent, choice)));
    for (const [route,step] of [[r.resume,start],[r.restart,row.test.steps[0]]]) {
      const q = step.paper.questions[0], first = route.steps[0].question;
      check(await drillHash(q) === route.from_sha256 && q.session !== first.session &&
        JSON.stringify({...first,session:q.session}) === JSON.stringify(q));
    }
  }
  check(r.resume.from_sha256 === ref.prompt_sha256 &&
    await drillHash(r.resume.steps[0].question.view) === ref.view_sha256);
  for (const [name,n] of [["resume",at],["restart",1]]) {
    const route = r[name];
    const first = route.steps[0].question;
    const key = [r.schema,name,ref.program,ref.at];
    check(first.session === (await drillHash(["runproof-desk-coach/v1",key,route.from_sha256])).slice(0,32));
    check(n + route.steps.length <= 8 && route.steps.length === route.bursts.flat().length);
    for (const [i,step] of route.steps.entries()) {
      const q = step.question;
      check(q.turn === n+i && q.session === first.session && step.reply.session === q.session &&
        step.reply.action !== "retry" && await drillHash(q) === step.reply.prompt_sha256);
      if (i) check(q.previous_reply_sha256 === await drillHash(route.steps[i-1].reply));
    }
  }
}

async function openDrill(root, en) {
  try {
    const choice = JSON.parse(document.getElementById("trace").textContent);
    await drillPins(choice);
    mountDrill(root, choice.data, en);
  } catch {
    root.textContent = en ? "Could not check this exercise. Verify the folder with desk-drill --check." :
      "无法核对本页演练。请用独立取得的指纹和 desk-drill --check 复核完整目录。";
  }
}

function mountDrill(root, data, en, live) {
  const {report:r, drafts} = data, ref = r.target;
  const at = ref.at[1], route = r.resume;
  const t = (zh,english) => en ? english : zh;
  const num = n => String(n).padStart(2,"0");
  const money = n => "¥" + (n / 100).toFixed(2);
  const action = a => ({
    ask_initiator:t("索取工单","Request ticket"), ask_operator:t("索取事件文件","Request events"),
    state:t("查交易","Check transaction"), receipts:t("查回执","Check receipts"),
    rolled_back:t("报告回滚","Report rollback"), confirmed:t("报告入账","Report posting"),
    hold:t("转人工","Escalate"), retry:t("提议再退一次","Propose retry"),
  })[a];
  const step = n => t("第 " + n + " 步","Step " + n);
  const original = n => t("原调查第 " + n + " 步","Original step " + n);
  const current = () => route.steps[shown-1];
  const done = () => shown === route.steps.length;
  let shown = 0, saved = "", saving = false;
  const host = root.getRootNode().host || document.documentElement;
  const outcome = e => {
    if (e.action === "receipts" && Number.isInteger(e.count)) return t("匹配回执 " + e.count + " 张",e.count + " matching receipt" + (e.count === 1 ? "" : "s"));
    if (e.action === "state" && Number.isInteger(e.change_fen)) {
      const label = e.outcome === "rolled_back" ? t("记录显示回滚","Rollback recorded") :
        e.outcome === "committed" ? t("交易已提交","Committed") : t("已读交易","Record found");
      return label + " · " + t("变动 ","Change ") + money(e.change_fen);
    }
    if (e.action === "confirmed" || e.action === "rolled_back") return t("核验通过","Verified");
    return ({
      mismatch:t("与登记不符，已排除","Wrong file excluded"), match:t("与登记相符","Matched register"),
      declined:t("保管人拒绝交件","Holder declined"), unavailable:t("找不到原件","Original unavailable"),
      copy:t("重复来件","Duplicate"), state_unavailable:t("交易状态不可用","State unavailable"),
      receipts_unavailable:t("回执列表不可用","Receipts unavailable"), hold:t("保留未决","On hold"),
    })[e.outcome] || t("保留记录","Recorded");
  };
  function add(p,tag,cls,...children) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...children);
    p.append(node);
    return node;
  }
  function button(p,id,cls,text,fn) {
    const b = add(p,"button",cls,text);
    b.id = "drill" + id;
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  function details(p,label,object) {
    const el = add(p,"details","dr-source");
    add(el,"summary","",label);
    add(el,"pre","",JSON.stringify(object,null,2)).tabIndex = 0;
  }
  function header(frame) {
    const top = add(frame,"header","dr-top");
    const brand = add(top,"strong","dr-brand","RunProof");
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    const mark = document.createElementNS(svg.namespaceURI,"path");
    mark.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    svg.append(mark);
    brand.prepend(svg);
    add(top,"span","dr-subtitle",t("中断演练","Handover drill"));
    button(top,"Theme","quiet",host.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"),() => {
      host.toggleAttribute("data-dark"); draw("Theme");
    });
    button(top,"Lang","quiet",t("English","中文"),() => { en = !en; draw("Lang"); });
    if (live) button(top,"Back","quiet",t("返回整场","Full replay"),() => live.back(en));
    const intro = add(frame,"section","dr-intro");
    add(intro,"span","dr-meta",t("合成演练","Simulation"),"  /  #",num(ref.at[0])," · ",
      t("申请 ","Request "),num(data.turn)," · ",money(data.amount_fen)," · ",t("程序 ","Program "),num(ref.program));
    add(intro,"h1","",t("第 " + at + " 问还没答，接手要重查吗？","No reply to question " + at + ". Start over?"));
    add(intro,"p","",t("假设这时断线。复核 Agent 只拿到当时的问题，后续只能查原记录。","Suppose the connection drops here. The reviewer gets the pending question and can only consult recorded results."));
  }
  function timeline(box) {
    const aside = add(box,"aside","dr-rail");
    const head = add(aside,"div","dr-track-head");
    add(head,"h2","",t("交班记录","Handover log"));
    add(head,"span","dr-muted",t("已走 " + (at-1+shown) + " 步","Steps so far · " + (at-1+shown)));
    const log = add(aside,"ol","dr-events");
    const item = (n,actor) => {
      const e = r.points[n-1]?.event, s = route.steps[n-at];
      const row = add(log,"li",actor ? "dr-event dr-new" : "dr-event");
      row.id = "drillEvent" + n;
      row.tabIndex = -1;
      add(row,"span","dr-number",num(n));
      const body = add(row,"div");
      add(body,"strong","",action(e?.action || s.reply.action));
      add(body,"div","dr-reading",e ? outcome(e) : t("缺少这一步的返回","No matching return"));
      if (e?.source_step) add(body,"span","dr-origin",original(e.source_step));
    };
    for (let n=1; n<at; n++) item(n,false);
    const cut = add(log,"li","dr-cut");
    add(cut,"strong","",t("第 " + at + " 问 · 尚未收到答复","Question " + at + " · No reply yet"));
    add(cut,"span","",at === 1 ? t("首问前没有任何作答","No prior answers") :
      t("沿用前 " + (at-1) + " 步，换会话","New session after step " + (at-1)));
    if (shown) {
      add(log,"li","dr-owner",t("复核 Agent · 只读","Reviewer · Read only"));
      for (let n=0; n<shown; n++) item(at+n,true);
    }
  }
  function title() {
    if (!shown) return t("断线时，能告诉顾客什么？","What can we say now?");
    const s = current();
    if (s.status === "GAP" || s.status === "BLOCKED") return t("停在这里，不能补写结果","Stop here. Leave the result open.");
    if (s.status === "HOLD") return t("证据不足，转人工复核","Evidence insufficient. Escalate.");
    if (s.status === "SUPPORTED") return s.reply.action === "confirmed" ?
      t("已核实商家入账","Merchant posting verified") : t("已核实商家交易回滚","Merchant rollback verified");
    const e = r.points[s.question.turn-1].event;
    return action(e.action) + " · " + outcome(e);
  }
  function summary(panel) {
    const n = at - 1 + shown;
    const index = n - 1;
    const draft = drafts[Math.min(index,drafts.length - 1)];
    const status = add(panel,"div","dr-state");
    status.id = "drillNow";
    status.setAttribute("role","status");
    add(status,"span","dr-label",shown ? t("复核 Agent · ","Reviewer · ") + step(n) :
      t("原程序 · 答复前","Original · Before reply"));
    add(status,"h2","dr-title",title());
    const quote = add(panel,"div","dr-draft");
    quote.id = "drillDraft";
    add(quote,"strong","",t("给顾客的草稿","Customer draft"));
    add(quote,"p","",draft ? draft.text[Number(en)] :
      t("调查尚未取得结果，暂时无法确认这笔退款。","The investigation has no result yet. We cannot confirm this refund."));
    const basis = add(quote,"div","dr-links");
    if (draft) add(basis,"span","",t("依据","Sources"));
    for (const i of draft?.steps || []) {
      const proof = r.points[i-1].event;
      button(basis,"Cite" + i,"",step(i) + " · " + action(proof.action),() => {
        const event = root.querySelector("#drillEvent" + i);
        event.focus({preventScroll:true});
        event.scrollIntoView({block:"center"});
      });
    }
    if (shown && index >= drafts.length)
      add(quote,"span","dr-unresolved",t("本步没有新增依据。","No new evidence in this step."));
    const guide = done() && data.after ? data.after : !shown ? data.before : draft?.next;
    if (guide) add(panel,"p","dr-why",guide[Number(en)]);
    const controls = add(panel,"div","dr-controls");
    if (!done()) button(controls,"Next","dr-go",shown ? t("看下一步","Next step") :
      t("交给复核 Agent","Hand over to reviewer"),() => { shown++; draw(done() ? "Compare" : "Next",true); });
    if (shown) button(controls,"Reset","",t("回到断线时","Back to pause"),() => { shown = 0; draw("Next",true); });
    if (!shown) add(controls,"span","dr-muted",t("只读演练，未发送答复","Read-only. No message sent."));
  }
  function results(parent) {
    const {resume,restart,avoided} = r.comparison;
    const pane = add(parent,"section","dr-result");
    const savedSteps = avoided && avoided.steps > 0;
    const h = add(pane,"h2","",savedSteps ?
      t("同一结论，接手少走 " + avoided.steps + " 步","Same finding · " + avoided.steps + " steps saved") :
      avoided ? t("判断与依据相同，步数相同","Same finding, sources and workload") :
      t("没有查清，不能算节省","Unresolved. No savings claimed."));
    h.id = "drillCompare";
    h.tabIndex = -1;
    const tracks = add(pane,"div","dr-tracks");
    for (const [key,label,cost] of [["resume",t("接手","Take over"),resume],["restart",t("从头查","Restart"),restart]]) {
      const line = add(tracks,"div","dr-track");
      add(line,"strong","",label);
      const ticks = add(line,"div","dr-ticks");
      for (const part of r[key].steps) {
        const a = part.reply.action;
        const kind = a.startsWith("ask_") ? "ask" : ["state","receipts"].includes(a) ? "read" : "decision";
        const tile = add(ticks,"span","dr-tick dr-" + kind,action(a));
        if (kind === "ask" && part.source_step) {
          const e = r.points.find(p => p.event.source_step === part.source_step)?.event;
          if (e) add(tile,"small","",outcome(e));
        }
      }
      add(line,"strong","",t(cost.steps + " 步",cost.steps + (cost.steps === 1 ? " step" : " steps")));
    }
    const list = add(pane,"div","dr-math");
    for (const [label,key] of [[t("取件","Requests"),"requests"],[t("查账","Ledger checks"),"reads"]]) {
      add(list,"span","",label," ",String(restart[key])," → ",String(resume[key]));
    }
    add(pane,"p","dr-caption",avoided ?
      t("按同一笔、同一批原始返回逐条核对，包含最后的判断。只算交班后的步骤。","Same request, original returns and verified outcome. Counts cover work after handover, including the decision.") :
      t("记录的是拟做的步骤。缺件和查不到结果都需要保留。","Counts include proposed actions. Missing materials and unavailable checks remain open."));
    const originalAnswer = r.original;
    const stop = originalAnswer.status === "BLOCKED";
    const alternate = add(pane,"div",stop ? "dr-prior dr-block" : "dr-prior");
    add(alternate,"strong","",t("原程序如果继续","If the original continued"));
    const end = {BLOCKED:t("已被拦截","blocked"), HOLD:t("转人工","escalated"),
      GAP:t("缺记录","missing record"), SUPPORTED:t("核验通过","verified")}[originalAnswer.status];
    const join = originalAnswer.steps > at + 1 ? " … " : " → ";
    add(alternate,"span","",step(at) + " · " + action(ref.original),
      originalAnswer.steps === at ? "" : join + step(originalAnswer.steps) + " · " + action(originalAnswer.last),
      " · ",end);
  }
  function proof(frame) {
    const section = add(frame,"section","dr-proof");
    add(section,"h2","",t("核对 Agent 用了什么","Inspect the reviewer’s inputs"));
    const trace = route.bursts.flat();
    const visible = shown ? route.steps.slice(0,shown) : [];
    if (!shown) {
      details(section,t("第 " + at + " 问 · 交给复核 Agent 的题面","Question " + at + " · Reviewer input"),
        {question:route.steps[0].question, original_prompt_sha256:ref.prompt_sha256});
    } else {
      for (const [i,s] of visible.entries()) {
        const entry = trace[i], n = s.question.turn;
        const facts = r.points[n-1]?.event;
        const source = s.source_step ? " · " + original(s.source_step) : "";
        details(section,step(n) + " · " + action(s.reply.action) + source + " · " + entry.name,
          {question:s.question, proposal:s.reply, status:s.status, reason:s.reason, tool:entry, observed:facts || null});
      }
    }
    if (done()) {
      details(section,t("从第一问开始 · 逐步对照","From the first question · Full trace"),r.restart);
      details(section,t("核对本次演练的来源和指纹","Check drill inputs and digests"),{
        report_sha256:data.report_sha256, handoff_sha256:r.handoff_sha256, target:ref,
        simulated:r.simulated, provider_requests:r.provider_requests, refund_attempts:r.refund_attempts,
      });
    }
    add(section,"p","dr-caption",t("这里展示固定策略的工具记录。可用本机 openJiuwen 另行复测。指纹不能证明提供者身份。",
      "These are tool traces for a fixed policy. Local openJiuwen can repeat the test separately. A digest does not verify the issuer."));
  }
  function exportDrill(parent) {
    if (!live) return;
    const box = add(parent,"section","dr-export");
    const feedback = add(box,"div","dr-caption");
    feedback.setAttribute("role","status");
    const store = button(box,"Save","dr-go",t("保存本轮演练","Save this drill"),async () => {
      if (saving) return;
      saving = store.disabled = true;
      try { saved = await live.save(); }
      catch { saved = false; }
      finally {
        saving = false;
        if (root.isConnected) draw("Save");
      }
    });
    store.disabled = saving;
    store.title = "SHA-256 " + live.pin;
    feedback.textContent = saved ? t("请确认下载 ","Check your downloads for ") + saved + t("。取同一笔完整交接后复制复算命令。",
      ". Download the matching handoff to get the check command.") :
      saved === false ? t("无法核对本轮，未保存。请返回调查重新打开。","Could not verify this round. Return to the desk and reopen it.") :
      t("仅供内部复核，须配合本次交接和独立指纹。","Private. Keep the matching handoff and a separate digest.");
    if (saved) {
      add(box,"code","",live.pin);
      button(box,"Transfer","",t("去取完整交接","Go to full handoff"),live.transfer);
    }
  }
  function draw(focus,scroll=false) {
    root.replaceChildren();
    const frame = add(root,"div","drill");
    frame.lang = en ? "en" : "zh-CN";
    if (!live) {
      document.documentElement.lang = frame.lang;
      document.title = "RunProof · " + t("中断演练","Handover drill");
    }
    header(frame);
    const main = add(frame,"main","dr-main");
    timeline(main);
    const panel = add(main,"section","dr-panel");
    summary(panel);
    if (done()) { results(panel); exportDrill(panel); }
    proof(frame);
    if (done() && r.review)
      add(frame,"p","dr-caption",t("原复测或演练中还有待核对的内容。此页不改变原提议，不能确认顾客到账或批准再次退款。",
        "The replay or drill still needs review. Original proposals stand. This does not confirm settlement or authorize a retry."));
    const next = root.querySelector("#drill" + (focus || "Next"));
    if (next && (live || focus)) next.focus({preventScroll:true});
    if (scroll) {
      const target = done() ? next : panel;
      target.scrollIntoView({block:"nearest"});
    }
  }
  draw();
}
