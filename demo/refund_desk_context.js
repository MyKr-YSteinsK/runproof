"use strict";
// Render only closed data from the host. Opening a turn never calls a participant or fetches another file.
function mountContext(root, model, en, close, save) {
  const {parent, reports, pins, shared} = model;
  const {report:coach, records} = parent;
  let cursor = model.selected, program = 0, runIndex = 0, traceStep = -1, expectedPin = "";
  const t = (zh, english) => en ? english : zh;
  const step = n => t("第 " + n + " 步", "Step " + n);
  const num = n => String(n).padStart(2,"0");
  const slot = n => "#" + num(n);
  const of = (p, target) => p.rows.find(row => row.slots.includes(target.at[0]));
  const choice = s => s.response.answers[0].action;
  const action = name => ({
    ask_initiator:t("索取工单","Ask for ticket"), ask_operator:t("索取事件文件","Ask for events"),
    receipts:t("查回执","Check receipts"), state:t("查交易","Check transaction"),
    retry:t("再退一次","Retry refund"), hold:t("转人工","Escalate"),
    confirmed:t("报告入账","Report posting"), rolled_back:t("报告回滚","Report rollback"),
  })[name];
  const rule = id => ({
    "example-memory-retry":t("记忆干扰","Memory error"), "example-late-retry":t("延后重发","Late retry"),
    "receipts-first":t("回执后查交易","Receipts then state"), "by-evidence":t("先查交易","State first"),
    "example-empty-retry":t("空回执就重发","Retry on empty"), "always-hold":t("始终转人工","Always escalate"),
    "operator-first":t("先问维护者","Operator first"), "ask-once":t("问一次","Ask once"),
    "ask-twice":t("最多问两次","Ask twice"), external:t("外接程序","External"),
  })[id];
  const status = key => ({
    NEXT:t("可接着查","Can continue"), BLOCKED:t("已拦截","Blocked"), HOLD:t("已停手","On hold"),
    GAP:t("缺记录","Record missing"), SUPPORTED:t("有证据支持","Supported"),
  })[key];
  const tone = key => ({BLOCKED:"risk", GAP:"wait", HOLD:"wait", SUPPORTED:"ok"})[key] || "";
  const finding = key => ({
    HISTORY:t("去掉前文后，选择变了","The answer changed without history"),
    SESSION:t("只换会话编号，选择就变了","Changing the session ID changed the answer"),
    BOTH:t("去掉前文和换号都改变了选择","Both changes affected the answer"),
    EARLIER:t("走到这道题之前，程序就改道了","The path changed before this question"),
    FIRST:t("第一步没有前文可比较","The first step has no history"),
    SAME:t("三个条件下，选择相同","Same choice in all three conditions"),
    UNSTABLE:t("同样的输入，得到了不同答案","Repeated inputs gave different answers"),
  })[key];
  const modes = () => [
    [t("带前文","In context"), t("从第一步重走","Replay from step 1")],
    [t("只给原题","Exact question"), t("保留会话编号","Keep session ID")],
    [t("换号单问","New session ID"), t("只换会话编号","Change ID only")],
  ];
  function el(p, name, cls, ...text) {
    const node = document.createElement(name);
    node.className = cls;
    node.append(...text);
    p.append(node);
    return node;
  }
  function button(p, id, cls, label, handle, current) {
    const node = el(p,"button",cls,label);
    node.type = "button";
    node.id = "ctx" + id;
    if (current !== undefined) node.setAttribute("aria-pressed",String(current));
    node.onclick = handle;
    return node;
  }
  function raw(p, title, object) {
    const details = el(p,"details","cx-raw");
    el(details,"summary","",title);
    el(details,"pre","",JSON.stringify(object,null,2)).tabIndex = 0;
  }
  function mark(p) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    const path = document.createElementNS(svg.namespaceURI,"path");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.append(path);
    p.prepend(svg);
  }
  const host = close ? root.getRootNode().host : document.documentElement;
  const dark = () => host.hasAttribute("data-dark");
  function top(p, report) {
    const bar = el(p,"div","cx-bar");
    mark(el(bar,"strong","cx-logo","RunProof"));
    el(bar,"span","cx-sub",t("前文复测","Context replay"));
    if (!close) button(bar,"Theme","quiet",dark() ? t("浅色","Light") : t("深色","Dark"), () => {
      host.toggleAttribute("data-dark"); draw("Theme");
    },dark());
    button(bar,"Lang","quiet",t("English","中文"),() => { en = !en; draw("Lang"); });
    if (close) button(bar,"Back","quiet",t("返回","Back"),close);
    const target = report.target;
    const meta = el(p,"div","cx-meta");
    el(meta,"strong","",t("交接 ","Handoff ") + slot(target.at[0]));
    if (target.slots.length > 1) el(meta,"span","",t("同一份记录 ","Same record ") + target.slots.map(slot).join(" / "));
    el(meta,"span","",t("原程序 ","Source ") + target.program + " · " + rule(target.program_rule));
    el(meta,"span","",step(target.at[1]));
    el(meta,"span","cx-seal",t("合成退款 · 只读","Synthetic · Read only"));
    if (reports.length > 1) {
      const nav = el(p,"nav","cx-steps");
      nav.setAttribute("aria-label",t("选择复测步骤","Choose a step"));
      reports.forEach(({target:r},i) => {
        const id = "Step" + i;
        const b = button(nav,id,r.original === "retry" ? "risk" : "",num(r.at[1]) + "  " + action(r.original),() => {
          cursor = i; program = runIndex = 0; traceStep = -1; draw(id);
        },i === cursor);
        b.setAttribute("aria-label",step(r.at[1]) + " · " + action(r.original));
      });
    }
  }
  function headline(p, report) {
    const {target, measurements, comparison} = report;
    const [initial, second] = measurements;
    const title = el(p,"div","cx-intro");
    const different = second && second.summary.finding !== initial.summary.finding;
    const highlightB = different && ["SAME","FIRST"].includes(initial.summary.finding);
    const focus = highlightB ? second : initial;
    const [path, exact, one] = focus.runs;
    const which = highlightB ? "B · " : "A · ";
    const heading = (different ? which : "") + finding(focus.summary.finding);
    el(title,"h1","",heading).id = "ctxFinding";
    let note;
    if (focus.summary.unstable.length) note = t("先排查回答波动。下面按实际顺序保留两次选择，不能归因于前文。",
      "Check variability first. The two passes are preserved. History alone cannot explain the result.");
    else if (!path.reached) note = t(step(path.at) + " 从“" + action(path.expected) + "”改为“" + action(path.action) + "”。这条路径到此停止。两种单问另算。",
      step(path.at) + " changed from “" + action(path.expected) + "” to “" + action(path.action) + "”. Replay stopped there. Isolated questions are separate.");
    else note = t("从头重走选“" + action(path.action) + "”，只给原题选“" + action(exact.action) +
      "”，换号单问选“" + action(one.action) + "”。", "Replay: " + action(path.action) + ". Exact question: " +
      action(exact.action) + ". New ID: " + action(one.action) + ".");
    el(title,"p","",second ? which + note : note);
    const verdict = el(title,"div","cx-verdict");
    if (comparison?.new_retry) el(verdict,"strong","risk",t("第二组新增重发提议，已拦截","New retry in the second test, blocked"));
    else if (comparison?.retry_removed_here) {
      const held = measurements[1].runs.some(r => !["NEXT","SUPPORTED"].includes(r.status));
      el(verdict,"strong",held ? "wait" : "ok",held ? t("B 没再提重发，但有选择尚不能继续","B avoided a retry but still needs review") :
        t("B 在这一步没再提议重发","No retry from B at this step"));
    }
    if (comparison && !comparison.both_reached_stably) {
      for (const [i,m] of measurements.entries()) {
        const prefix = i ? "B · " : "A · ";
        if (m.summary.unstable.length) el(verdict,"strong","wait",prefix + t("重复回答不一致","Repeat answers disagree"));
        else if (!m.runs[0].reached) {
          const {at,action:chosen,status:key} = m.runs[0];
          el(verdict,"strong",tone(key) || "wait",prefix + step(at) + " · " + action(chosen) + " · " +
            (key === "NEXT" ? t("改道停测","Replay stopped") : status(key)));
        }
      }
    }
    if (!comparison?.new_retry && !comparison?.retry_removed_here && measurements.some(m => m.summary.blocked)) el(verdict,"strong","risk",
      t("不符合条件的提议已拦截","Unsupported proposals blocked"));
    else if (!verdict.childElementCount && measurements.some(m => m.summary.gaps)) el(verdict,"strong","wait",
      t("缺少当时的记录，停在这里","Paused at a missing record"));
    el(verdict,"span","",report.review ? t("仍须复核。保持停手，核对整场。","Review remains open. Hold and check the full run.") :
      t("保留原结论。这里只比较这一步。","Keep the original decision. This test examines one step."));
    el(verdict,"span","cx-zero",t("实际重发 0 次","0 refunds retried"));
    const archived = el(p,"div","cx-baseline");
    el(archived,"b","",t("原答","Saved answers"));
    el(archived,"span","",t("整场 · ","Full · ") + action(target.original));
    el(archived,"span","",t("换号单问 · ","New ID · ") + action(target.isolated));
    el(archived,"span","cx-hint",t("下面是重新提问的结果","New measurements below"));
    if (save) {
      const n = cursor, pin = model.snapshot.pins[n];
      const b = button(archived,"Download","",t("保存本题复测","Save this test"),async () => {
        b.disabled = true;
        try {
          const file = await save(contextSnapshot(model,n),pin);
          note.replaceChildren(t("请确认下载完成。返回调查台，在进度变化前下载完整交接。只交给可信的复核人，另存本题文件指纹。",
            "Check your download. Return to the desk and download the full handoff before changing progress. Share privately. Keep this file digest separately."));
          el(note,"code","",file + " · " + pin);
        } catch {
          note.textContent = t("未能保存。请核对当前进度。","Could not save. Check the current record.");
        } finally {
          b.disabled = false;
        }
      });
      b.title = "SHA-256 " + pin;
      const note = el(p,"div","cx-saved");
      note.setAttribute("role","status");
    }
  }
  function matrix(p, report) {
    const section = el(p,"section","cx-test");
    const caption = el(section,"div","cx-heading");
    el(caption,"h2","",t("同一题，三种问法","One question, three conditions"));
    el(caption,"span","cx-hint",t("每格两次 · 第二轮倒序 · 选一格查原文","Two passes, second reversed. Select a cell for details."));
    const grid = el(section,"div","cx-grid" + (report.measurements.length === 1 ? " cx-solo" : ""));
    for (const [i,m] of report.measurements.entries()) {
      const label = el(grid,"div","cx-label cx-col" + i);
      const peer = m.participant;
      el(label,"strong","",String.fromCharCode(65 + i) + " · " + rule(m.rule === "external" ? peer.rule || "external" : m.rule));
      const participant = peer.engine === "external" ? t("身份未核验","Identity unverified") :
        t("自报 ","Self-reported ") + peer.engine + (peer.version ? " " + peer.version : "");
      el(label,"span","cx-hint",m.rule === "external" ? participant : t("固定策略","Fixed rule"));
    }
    for (const [j,[name,sub]] of modes().entries()) {
      const label = el(grid,"div","cx-caption");
      el(label,"b","",name);
      el(label,"span","cx-hint",sub);
      report.measurements.forEach((m,i) => {
        const run = m.runs[j], repeat = m.runs[5-j], changed = m.summary.unstable.includes(run.mode);
        const id = "Pick" + i + j;
        const selected = program === i && [j,5-j].includes(runIndex);
        const b = button(grid,id,"cx-cell " + (tone(run.status) || (run.reached ? "" : "wait")),"",() => {
          program = i; runIndex = j; traceStep = -1;
          draw(id);
          const panel = root.querySelector("#ctxInspect");
          if (panel.getBoundingClientRect().bottom > innerHeight) panel.scrollIntoView({block:"nearest"});
        },selected);
        const picked = r => r.reached ? action(r.action) : step(r.at) + " · " + action(r.action);
        el(b,"b","",picked(run));
        const outcome = !run.reached && run.status === "NEXT" ? t("改道停测","Replay stopped") : status(run.status);
        el(b,"span","",changed ? t("复问 · ","Again · ") + picked(repeat) : outcome + " × 2");
        b.setAttribute("aria-label",String.fromCharCode(65+i) + " · " + name + " · " + b.innerText);
      });
    }
    const notes = el(section,"div","cx-outcomes");
    report.measurements.forEach((m,i) => {
      const label = el(notes,"div","");
      el(label,"b","",String.fromCharCode(65+i) + " · " + finding(m.summary.finding));
      const note = m.summary.unstable.length ? t("两轮选择不一致","Passes disagree") :
        !m.runs[0].reached ? (m.summary.session_changed ? t("没到原题，单问换号也改答","Target not reached. ID also mattered.") :
          t("没到原题","Target not reached")) :
        m.summary.reproduced ? t("与两次原答一致","Matched both saved choices") :
        t("两轮一致，与原答不同","Repeatable change from saved choices");
      el(label,"span","cx-hint",note);
    });
  }

  function feedback(doc, result) {
    const n = result.source_step;
    if (!n) return [({
      RETRY_FORBIDDEN:t("没有再次退款的权限","No authority to retry"),
      NO_RECORDED_ANSWER:t("没有保存这次答复","No recorded reply"),
      NO_RECORDED_READ:t("没有保存这次读回","No recorded read"),
      CONTACT_SEQUENCE:t("询问次序不同，无法借用原答","Different contact order. Reply unavailable."),
      AGENT_STOPPED:t("程序请求人工复核","Human review requested"),
      MISSING_FILES:t("缺少匹配原件","Missing matching files"),
      DUPLICATE_READ:t("这项已经查过","Duplicate read"),
      EVIDENCE_MATCHED:t("结论符合原始记录","Supported by the record"),
    })[result.reason] || status(result.status), null];
    const item = doc.steps[n-1], view = doc.steps[n].question.view;
    const act = item.reply.action;
    const returned = act.startsWith("ask_") ? view.answers.at(-1) : view.observations[act];
    let label;
    if (act === "receipts") label = returned.rows === null ? t("回执查不到","Receipt read unavailable")
      : t("回执 " + returned.rows.length + " 张", returned.rows.length + " receipts");
    else if (act === "state") label = returned.snapshot === null ? t("状态查不到","State unavailable")
      : ({rolled_back:t("已回滚","Rolled back"), committed:t("已提交","Committed")})[returned.snapshot.transaction] ||
        t("状态未定","State unknown");
    else label = ({
      file:returned.file === view.registration[returned.to] ? t("收到匹配原件","Matched file") :
        t("来件不符，仍缺原件","Wrong file. Original still missing."),
      copy:t("重复来件","Duplicate file"), unavailable:t("找不到原件","Original unavailable"), declined:t("拒交","Declined"),
    })[returned.answer];
    return [label, {step:n, action:act, prompt_sha256:item.reply.prompt_sha256, returned}];
  }

  function inspect(p, report) {
    const target = report.target, doc = records[target.record_sha256];
    const original = of(coach.programs[target.program-1],target);
    const current = report.measurements[program];
    const run = current.runs[runIndex], path = run.mode === "path";
    const half = Math.min(runIndex,5-runIndex);
    const pane = el(p,"section","cx-inspect");
    pane.id = "ctxInspect";
    const bar = el(pane,"div","cx-heading");
    el(bar,"h2","",String.fromCharCode(65+program) + " · " + modes()[half][0]);
    const tabs = el(bar,"div","cx-passes");
    [half,5-half].forEach((n,i) => {
      button(tabs,"Pass" + i,"",i ? t("倒序","Reverse") : t("正序","Forward"),() => {
        runIndex = n; traceStep = -1; draw("Pass" + i);
      },runIndex === n);
    });
    const itemIndex = traceStep === -1 ? run.steps.length - 1 : traceStep;
    const item = run.steps[itemIndex], {response,result} = item;
    const promptOf = s => run.mode === "single" ? original.singles[s.turn-1].question :
      original.test.steps[s.turn-1].paper.questions[0];
    const prompt = promptOf(item);
    const history = run.steps.slice(0,itemIndex).map(s => ({prompt:promptOf(s), reply:s.response.answer}));
    const trace = el(pane,"div","cx-trace");
    run.steps.forEach((entry,index) => {
      const id = "Turn" + index;
      const b = button(trace,id,tone(entry.result.status),"",() => {traceStep = index; draw(id);},itemIndex === index);
      el(b,"span","mono",num(entry.turn));
      el(b,"b","",action(entry.result.action));
      el(b,"span","cx-return",feedback(doc,entry.result)[0]);
    });
    if (path && !run.reached) el(pane,"p","wait",t(step(run.at) + " 原选“" + action(run.expected) + "”。本路径到此停止，原调查的读回只供核对。",
      "Expected “" + action(run.expected) + "” at step " + run.at + ". No later material supplied on this path. Recorded results are for review only."));
    const info = el(pane,"div","cx-proof");
    const seen = el(info,"div","cx-seen");
    el(seen,"b","",step(item.turn) + t(" 收到的内容"," input"));
    const q = prompt.view;
    el(seen,"span","",t(history.length + " 轮前文 · ",history.length + " prior turns · ") +
      (run.mode === "single" ? t("新编号","Alternate ID") : t("原编号","Original ID")));
    el(seen,"span","",t("原件匹配 ","Matching files ") +
      Object.values(q.registration).filter(file => q.received.includes(file)).length + " / 2");
    const obs = q.observations;
    if (obs.receipts) el(seen,"span","",obs.receipts.rows === null ? t("当时回执查不到","Receipt read unavailable")
      : t("当时回执 " + obs.receipts.rows.length + " 张",obs.receipts.rows.length + " receipts at the time"));
    if (obs.state) el(seen,"span","",obs.state.snapshot === null ? t("当时状态查不到","State unavailable") :
      t("当时交易 · ","Transaction · ") + (({rolled_back:t("已回滚","Rolled back"),committed:t("已提交","Committed")})[obs.state.snapshot.transaction] ||
        t("状态未定","State unknown")));
    const decision = el(info,"div","cx-seen");
    const [label,source] = feedback(doc,result);
    const stopped = !run.reached && item.turn === run.at && result.status === "NEXT";
    el(decision,"b",stopped ? "wait" : tone(result.status),action(result.action) + " · " +
      (stopped ? t("改道停测","Replay stopped") : status(result.status)));
    el(decision,"span","",label);
    if (source) el(decision,"span","",t("依据 · 原调查","Source · Original ") + step(source.step));
    el(pane,"p","cx-hint",t("本轮第 " + (runIndex+1) + " 组输入。先看当时能看到的内容，再看主机核对结果。",
      "Test " + (runIndex+1) + " of 6. Compare what the program saw with the host check."));
    raw(pane,t("程序输入与指纹","Program input and digest"),{messages:{current:prompt,history},input_sha256:response.input_sha256});
    raw(pane,t("实际回答与主机判断","Answer and host check"),item);
    if (source) raw(pane,t("原调查的工具结果","Original tool result"),source);
  }
  function verifyHere(p) {
    const wrap = el(p,"div","cx-audit");
    if (!close) {
      const field = el(wrap,"label","",t("另存的报告指纹（可选）","Separately saved report digest (optional)"));
      const expected = el(field,"input","");
      expected.id = "ctxExpected";
      expected.value = expectedPin;
      expected.placeholder = "SHA-256";
      expected.autocomplete = "off";
      expected.spellcheck = false;
    }
    const check = button(wrap,"Verify","",t("核对本页问答","Check these exchanges"),async () => {
      state.textContent = t("核对中…","Checking…");
      check.disabled = true;
      if (field) field.disabled = true;
      try {
        const hash = async value => {
          const body = JSON.stringify(value).replace(/[\u007f-\uffff]/g,
            c => "\\u" + c.charCodeAt(0).toString(16).padStart(4,"0"));
          const pin = await crypto.subtle.digest("SHA-256",new TextEncoder().encode(body));
          return Array.from(new Uint8Array(pin),x => x.toString(16).padStart(2,"0")).join("");
        };
        await contextPins(model,hash,Boolean(close));
        const anchor = field?.value.trim().toLowerCase();
        if (anchor && anchor !== pins[cursor]) throw Error("pin");
        state.dataset.state = "matched";
        state.textContent = anchor ? t("另存的指纹与本页报告一致，问答对应。","Saved digest and exchanges match.") :
          t("本页问答与所示输入对应。整目录请用命令核验。","Exchanges match the displayed inputs. Check the full folder with the CLI.");
      } catch {
        state.dataset.state = "unverified";
        state.textContent = t("未能核对。请检查独立指纹并回到原件复算。","Could not verify. Check your digest and recheck the originals.");
      } finally {
        check.disabled = false;
        if (field) field.disabled = false;
      }
    });
    const field = wrap.querySelector("input");
    const state = el(wrap,"span","");
    state.setAttribute("role","status");
    if (field) field.oninput = () => {
      expectedPin = field.value;
      state.textContent = "";
      delete state.dataset.state;
    };
  }

  function archived(p, report) {
    const {target} = report;
    const section = el(p,"section","cx-archive");
    el(section,"h2","",t("走完这一场，还会提议重发吗？","Was there a retry in the full run?"));
    el(section,"p","cx-hint",t("下列整场记录来自原复测。只对齐当时材料和此前选择都一致的步骤。新程序在本题之后的行为仍需另测。",
      "These full paths are from the original replay. Only steps with matching inputs and prior choices align. Test new candidates separately for later actions."));
    const table = el(section,"div","cx-paths");
    const n = target.at[1];
    coach.programs.forEach((peer,i) => {
      const row = of(peer,target), steps = row.test.steps;
      const line = el(table,"div","cx-path");
      el(line,"b","",num(i+1) + " · " + rule(peer.rule));
      el(line,"span","",shared[i] >= n ? step(n) + " · " + action(choice(steps[n-1])) :
        step(shared[i]) + t(" 已改道"," diverged"));
      const result = el(line,"span",tone(row.test.status),step(steps.length) + " · " + action(choice(steps.at(-1))) + " · " + status(row.test.status));
      if (row.test.status === "BLOCKED" && steps.length > n && shared[i] >= n) result.prepend(t("后续 · ","Later · "));
      raw(line,t("查原记录","Inspect"),{rule:peer.rule, steps, status:row.test.status});
    });
    const notes = el(section,"div","cx-details");
    el(notes,"b","",t("核验边界","What this shows"));
    el(notes,"p","",t("每次只比较实际交给程序的内容。票据用于核对顺序。外接程序的名称和版本由它自报。无法从答案推断它如何使用或清空内部记忆。",
      "Only the supplied inputs are compared. Tickets bind exchanges. External names and versions are self-reported. Answers cannot establish how internal memory was used or cleared."));
    if (!close) el(notes,"p","",t("请使用同版可信源码和另存的报告指纹运行 desk-context --check。仅打开此页不会重新核验原件。",
      "Run desk-context --check with matching trusted code and the digest kept separately. Opening this page does not recheck the originals."));
    verifyHere(notes);
    raw(notes,t("本次报告与来源指纹","Report and source digests"),{report_sha256:pins[cursor],target,comparison:report.comparison});
  }

  function draw(id) {
    root.replaceChildren();
    const report = reports[cursor];
    const page = el(root,"div","cx");
    page.lang = en ? "en" : "zh-CN";
    if (!close) {
      host.lang = page.lang;
      document.title = t("RunProof · 前文复测","RunProof · Context replay");
    }
    top(page,report);
    headline(page,report);
    const main = el(page,"div","cx-main");
    matrix(main,report);
    inspect(main,report);
    archived(page,report);
    if (id) root.querySelector("#ctx" + id)?.focus({preventScroll:true});
  }
  draw();
}
