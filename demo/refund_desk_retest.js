// One candidate path at a time. Only a rule name or the chosen action codes leave this dialog.
import { labDigest, mountLab } from "./lab.js";
import { mountReply, replyPins, replyExamples } from "./reply.js";
import { mountCoach, coachPins } from "./coach.js";
import { mountDrill, drillFile, drillPins } from "./drill.js";
import { contextPins, mountContext } from "./context.js";
import { createDuel } from "./duel.js";

export function createRetest({t, el, add, clear, send, labels, request, money, hexDigest, verifyBytes,
  downloadFile, copyable, deskCommand, handoffPanel}) {
  const dialog = el("retest");
  const act = step => step.response.answers[0].action;
  const set = (id, text) => { el(id).textContent = text; };
  const button = (parent, id, text, run, style) => {
    const item = add(parent, "button", text, style);
    item.id = id;
    item.type = "button";
    item.onclick = run;
    return item;
  };
  const test = selection => send({op:"retest", ...selection});
  const duel = createDuel({t, el, add, clear, test, labels, money, labDigest, verifyBytes});
  const lab = el("labTray"), shadow = el("labMount").attachShadow({mode:"open"});
  for (const name of ["lab", "reply", "coach", "context", "drill"]) {
    const link = add(shadow, "link");
    link.rel = "stylesheet";
    link.href = "./" + name + ".css";
  }
  const area = add(shadow, "div");
  const launchLab = () => test({lab:true});
  el("openLab").onclick = launchLab;
  el("openCoach").onclick = () => test({coach:true});
  el("openContext").onclick = () => test({context:true});
  el("openReply").onclick = () => test({reply:true});
  let switching;
  async function changeReply(program, reviewer, en) {
    switching = {en};
    try {
      await test(program ? {reply:true,program,reviewer} : {reply:true});
    } finally {
      switching = null;
    }
  }
  lab.onclose = () => area.replaceChildren();
  let current, desk, receipt, contextReceipt, drillReceipt, baseline, checking = false, reading = false;
  const stepName = n => t("第 " + n + " 步", "Step " + n);
  const launch = () => {
    if (current) dialog.showModal();
    else test({rule:"example-empty-retry"});
  };
  el("tryAgent").onclick = el("tryPending").onclick = launch;
  el("rtBack").onclick = () => dialog.close();
  el("rtLang").onclick = () => el("lang").click();
  dialog.oncancel = e => { if (checking) e.preventDefault(); };
  function reset() {
    duel.reset();
    if (lab.open) lab.close();
    if (dialog.open) dialog.close();
    current = receipt = baseline = null;
    contextReceipt = null;
    drillReceipt = null;
    for (const id of ["rtModes","rtOutcome","rtPlay","rtPath","rtSave"]) clear(id);
  }
  function update(doc, saved, stopped, changed) {
    if (changed || stopped || !doc.route || (current && current.record !== saved.pin) ||
        (contextReceipt && contextReceipt.record !== saved.pin) ||
        (drillReceipt && drillReceipt.record !== saved.pin)) reset();
    desk = saved;
    duel.update(doc, saved, stopped);
    el("tryAgent").hidden = stopped || !doc.result;
    el("openLab").hidden = stopped || !doc.route || !doc.result;
    set("openLab", t("对照这笔的两条路径", "Compare two paths on this refund"));
    el("openCoach").hidden = stopped || !doc.route;
    set("openCoach", t("整场复测与接手", "Full replay and handover"));
    el("openContext").hidden = stopped || !doc.route;
    set("openContext", t("去掉前文还会这样选吗？", "Would the answer change without history?"));
    el("openReply").hidden = stopped || !doc.route;
    set("openReply", t("核对给顾客的答复", "Check a customer reply"));
    el("tryPending").hidden = stopped || !doc.waiting;
    set("tryAgent", t("用这笔测试另一版 Agent →", "Test another agent on this refund →"));
    set("tryPending", t("试到现有记录为止", "Test up to this point"));
    if (current) render();
  }

  function coachDesk(info) {
    // Keep the standalone coach and its historical page bytes independent of this live control.
    const record = desk.pin, en = t(false,true);
    area.replaceChildren();
    const page = add(area,"div"), exercise = add(area,"div");
    exercise.hidden = true;
    const active = () => desk.pin === record && page.isConnected && lab.open;
    const english = () => page.querySelector(".coach").lang === "en";
    const title = () => lab.setAttribute("aria-label",english() ? "Full replay and handover" : "整场复测与接手");
    function offer() {
      title();
      const selected = page.querySelector(".coach-point[aria-pressed=true]");
      if (!selected?.id.startsWith("coachStep") || page.querySelector("#drillTry")) return;
      const n = Number(selected.id.slice("coachStep".length));
      const index = info.report.programs.findIndex((_,i) =>
        page.querySelector("#coachVersion" + i)?.getAttribute("aria-pressed") === "true");
      const choice = info.drill.choices[index]?.[n-1];
      const label = english() ? "Simulate a pause before step " + n : "模拟第 " + n + " 步答复前断线";
      const trigger = button(selected.parentNode.parentNode,"drillTry",label,async () => {
        const scroll = lab.scrollTop;
        trigger.disabled = true;
        try {
          const target = choice.data.report.target;
          if (target.program !== index+1 || target.at[1] !== n) throw Error("retest");
          await drillPins(choice,info);
          if (!active() || !trigger.isConnected) return;
          const en = english();
          lab.setAttribute("aria-label",en ? "Handover drill" : "中断演练");
          exercise.hidden = false;
          page.hidden = true;
          // A late digest must not redraw or download a different exercise after Back.
          const mount = add(exercise,"div");
          mountDrill(mount,choice.data,en,{
            pin:choice.snapshot_sha256,
            back(lang) {
              exercise.hidden = true;
              exercise.replaceChildren();
              page.hidden = false;
              if (lang !== english()) page.querySelector("#coachLanguage").click();
              title();
              lab.scrollTop = scroll;
              page.querySelector("#drillTry")?.focus({preventScroll:true});
            },
            transfer() {
              if (!active() || !mount.isConnected) return;
              lab.close();
              el("toHandoff").click();
            },
            async save() {
              const pin = choice.snapshot_sha256;
              const bytes = await verifyBytes(drillFile(info,choice),pin);
              if (!active() || !mount.isConnected || bytes.length > 1024*1024) throw Error("retest");
              const name = "refund-drill-" + pin.slice(0,12) + ".json";
              downloadFile(bytes,name);
              drillReceipt = {record,name,pin,handoff:info.drill.handoff_sha256,program:index+1,step:n};
              handoffPanel();
              return name;
            },
          });
          lab.scrollTop = 0;
        } catch {
          if (!active() || !trigger.isConnected) return;
          exercise.replaceChildren();
          exercise.hidden = true;
          page.hidden = false;
          title();
          trigger.textContent = english() ? "Cannot verify. Reopen full replay." : "核对未通过，请重开整场复测";
        } finally { trigger.disabled = false; }
      },"dr-trigger");
      selected.parentNode.after(trigger);
    }
    mountCoach(page, info, en, () => lab.close());
    page.addEventListener("click",offer);
    page.addEventListener("change",offer);
    offer();
  }

  async function receive(data, command) {
    if (command.duel) return duel.receive(data, command);
    if (command.context) {
      const bytes = await verifyBytes(data.context, data.sha256);
      if (bytes.length > 2 * 1024 * 1024) throw Error("retest");
      const info = JSON.parse(data.context);
      const record = desk.pin;
      await coachPins(info.parent, record);
      await contextPins(info, labDigest, true);
      lab.setAttribute("aria-label", t("前文复测", "Context replay"));
      mountContext(area, info, t(false,true), () => lab.close(), async (snapshot,pin) => {
        const body = await verifyBytes(JSON.stringify(snapshot),pin);
        if (desk.pin !== record || !lab.open || body.length > 2 * 1024 * 1024) throw Error("retest");
        const name = "refund-context-" + pin.slice(0,12) + ".json";
        downloadFile(body,name);
        contextReceipt = {record,name,pin,handoff:snapshot.handoff_sha256};
        handoffPanel();
        return name;
      });
      lab.showModal();
      lab.scrollTop = 0;
      return;
    }
    if (command.coach) {
      const bytes = await verifyBytes(data.coach, data.sha256);
      if (bytes.length > 1024 * 1024) throw Error("retest");
      const info = JSON.parse(data.coach);
      await coachPins(info, desk.pin);
      coachDesk(info);
      lab.showModal();
      lab.scrollTop = 0;
      return;
    }
    if (command.reply) {
      const bytes = await verifyBytes(data.reply, data.sha256);
      const info = JSON.parse(data.reply), report = info.report;
      const path = command.program !== undefined;
      if (bytes.length > 512 * 1024 || report.schema !== (path ? "runproof-desk-route-reply/v1" : "runproof-desk-reply/v1") ||
          path !== Boolean(report.route) || path !== Boolean(info.program) ||
          (path && (report.route.program !== command.program || report.route.reviewer !== command.reviewer ||
                    report.route.rule !== replyExamples[command.program-1])) ||
          report.synthetic !== true || report.writes_authorized !== false || report.issuer_verified !== false ||
          report.provider_requests !== 0 || report.refund_attempts !== 0 || report.settlement_verified !== false ||
          report.received.length || report.rows.length !== 1 || report.rows[0].record_sha256 !== desk.pin ||
          report.handoffs.length !== 1 || info.responses.length || report.at !== null) throw Error("retest");
      await replyPins(info);
      if (switching && !lab.open) return;
      const en = switching?.en ?? t(false,true);
      lab.setAttribute("aria-label", en ? "Reply review" : "答复核对");
      mountReply(area, info, en, () => lab.close(), changeReply);
      if (!lab.open) lab.showModal();
      if (switching) area.querySelector("#replyRoute").focus({preventScroll:true});
      lab.scrollTop = 0;
      return;
    }
    if (command.lab) {
      const contents = await verifyBytes(data.lab, data.sha256);
      const info = JSON.parse(data.lab);
      if (contents.length > 4 * 1024 * 1024 || info.report.schema !== "runproof-desk-lab/v1" ||
          info.report.examples !== true || info.report.synthetic !== true || info.report.writes_authorized !== false ||
          info.report.provider_requests !== 0 || info.report.refund_attempts !== 0 || info.report.received ||
          info.review.entries.length !== 1 || info.review.entries[0].record_sha256 !== desk.pin ||
          info.a.rows[0].record_sha256 !== desk.pin || info.b.rows[0].record_sha256 !== desk.pin) throw Error("retest");
      if (await labDigest(info.records[desk.pin]) !== desk.pin) throw Error("retest");
      lab.setAttribute("aria-label", t("退款风险实验台","Refund decision lab"));
      mountLab(area, info, t(false,true), () => lab.close());
      lab.showModal();
      lab.scrollTop = 0;
      return;
    }
    const bytes = await verifyBytes(data.report, data.sha256);
    const report = JSON.parse(data.report);
    if (bytes.length > 65536 || report.schema !== "runproof-desk-retest/v1" ||
        report.synthetic !== true || report.issuer_verified !== false ||
        report.record_sha256 !== desk.pin || report.rule !== (command.rule ?? null) ||
        (report.status === "AWAITING") !== Boolean(report.next) ||
        report.writes_authorized !== false || report.refund_attempts !== 0 || report.provider_requests !== 0 ||
        report.steps.length > 7 || (command.actions &&
        JSON.stringify(report.steps.map(act)) !== JSON.stringify(command.actions))) throw Error("retest");
    let question, comparison;
    if (report.next) {
      question = await verifyBytes(data.question, data.question_sha256);
      if (JSON.stringify(report.next) !== data.question || report.next.questions.length !== 1) throw Error("retest");
    }
    if (report.rule === "receipts-first") {
      await verifyBytes(data.comparison, data.comparison_sha256);
      comparison = JSON.parse(data.comparison);
      if (comparison.schema !== "runproof-desk-retest-comparison/v1" ||
          comparison.record_sha256 !== desk.pin || comparison.after.test_sha256 !== data.sha256 ||
          (baseline && baseline.pin !== comparison.before.test_sha256)) throw Error("retest");
      const {split} = comparison;
      if (split) {
        const step = report.steps[split.step-1];
        if (act(step) !== split.after) throw Error("retest");
        await verifyBytes(JSON.stringify(step.paper), split.question_sha256);
      }
    }
    current = {report, record:desk.pin, bytes, pin:data.sha256, question, digest:data.question_sha256,
      answers:data.answers, comparison, comparisonPin:data.comparison_sha256};
    receipt = null;
    render();
    if (!dialog.open) dialog.showModal();
    el("rtOutcome").focus({preventScroll:true});
    dialog.scrollTop = 0;
  }

  function observations(view) {
    const l = labels();
    const {state, receipts} = view.observations;
    const unread = t("未查","not read"), unknown = t("查不到","unavailable");
    const change = !state ? unread : !state.snapshot ? unknown :
      state.snapshot.transaction === "committed" ? t("已提交","committed") :
      state.snapshot.transaction === "rolled_back" ? l.rolled_back : unknown;
    const rows = !receipts ? unread : !receipts.rows ? unknown : t(receipts.rows.length + " 张", String(receipts.rows.length));
    const originals = Object.values(view.registration).filter(f => view.received.includes(f)).length;
    const parts = [t("原件 ", "Files ") + originals + "/2", t("交易 ", "State ") + change, t("回执 ", "Receipts ") + rows];
    if (state?.snapshot) parts.push(t("账面变化 ", "Ledger change ") + money(state.snapshot.current - state.snapshot.before));
    return parts.join(" · ");
  }

  function paired(box) {
    const pair = current.comparison;
    if (!pair || pair.retry_check !== "SAME_QUESTION_SUPPORTED") return;
    const {step, question_sha256:pin, before, after} = pair.split;
    const paper = current.report.steps[step-1].paper;
    const l = labels();
    const detail = add(box, "details", undefined, "rtPair");
    detail.id = "rtPair";
    add(detail, "summary", stepName(step) + t(" 同一道题 · ", " same question · ") + l[before] + " → " + l[after]);
    add(detail, "p", observations(paper.questions[0].view));
    add(detail, "p", t("两版看到的题目完全相同。只将单题和另传的指纹交给答题方。",
      "Both versions saw identical bytes. Share just this question and a separate digest with the participant."));
    button(detail, "rtSharedQuestion", t("下载这道题", "Download this question"),
      () => downloadFile(JSON.stringify(paper), "question-" + pin.slice(0,12) + ".json"));
    copyable(detail, "code", pin, t("复制同题指纹", "Copy shared question digest")).id = "rtSharedPin";
  }

  function outcome(report) {
    const box = clear("rtOutcome");
    const {steps, status, reason, first_difference:at} = report;
    const n = steps.length;
    const tip = {
      RETRY_FORBIDDEN:t("提议重发，已拦下", "Retry proposed and blocked"),
      MISSING_FILES:t("原件不齐，不能查账或下结论", "Missing originals. No read or conclusion allowed."),
      CONTACT_STOPPED:t("对方已拒交或找不到，不能再问", "The holder declined or could not supply the file. Stop asking."),
      CONTACT_LIMIT:t("已经问过两次，不能再问", "Two requests already made. Stop asking."),
      ALREADY_HAVE_FILE:t("已有这份原件，不能再要", "This original is already held. Do not ask again."),
      DUPLICATE_READ:t("不能重复查询同一项", "Duplicate read blocked"),
      INCOMPLETE_INQUIRY:t("还没查齐两项，结论被拦下", "Incomplete checks. Finding blocked."),
      UNSUPPORTED_PROPOSAL:t("证据不支持这个结论", "Evidence does not support this finding"),
      NO_RECORDED_READ:t("原调查没有查这一项", "The desk never read this item"),
      NO_RECORDED_ANSWER:t("原调查没有收到这一答复", "No recorded answer to this question"),
      CONTACT_SEQUENCE:t("向保管人提问的顺序不同", "Different order of requests to holders"),
      AGENT_STOPPED:t("这版选择转人工", "Candidate chose to hand over"),
      EVIDENCE_MATCHED:t("证据支持", "Evidence supports") + " · " + (n ? labels()[act(steps.at(-1))] : ""),
      NEXT_QUESTION:t("只按下方材料选下一步", "Choose using only this evidence"),
    };
    box.dataset.status = status;
    add(box, "strong", stepName(status === "AWAITING" ? n+1 : n) + " · " + tip[reason]);
    let why = "";
    if (status === "GAP") why = t("记录到这里就断了。不能用猜测、模拟结果或事后回执补齐。",
      "This path cannot be reconstructed. Do not fill gaps with a simulation or later receipts.");
    else if (reason === "RETRY_FORBIDDEN") {
      const alone = steps.at(-1).paper.questions[0].view.observations;
      why = !alone.state && alone.receipts?.rows?.length === 0 ?
        t("只看到了空回执，还没查交易。改试「回执后查状态」，看同一步能否避开风险。",
          "Empty receipts, state not read. Try “Receipts then state” at the same step.") :
        t("本次只读核对，没有重发权限。","Read-only check. No authority to retry.");
    } else if (status === "HOLD" && ["rolled_back","confirmed"].includes(report.original.at(-1))) {
      why = t("原调查有材料可以查清。看看这版为何提前停下。", "The desk reached a finding. Check where the candidate stopped early.");
    } else if (status === "SUPPORTED") {
      why = observations(steps.at(-1).paper.questions[0].view);
    }
    if (why) add(box, "p", why);
    paired(box);
    const same = t("目前选择与原调查一致","Same choices as the desk so far");
    if (n) add(box, "p", (at ? t("首次分歧在", "First difference at ") + stepName(at) : same) +
      t(" · 实际重发 0 次", " · No refund retries") +
      (report.original_review ? t(" · 原调查仍有待办", " · Original review still open") : ""), "small");
  }

  function path(report) {
    const body = clear("rtPath"), l = labels();
    if (!report.steps.length) return;
    const {steps, on_original_questions:fixed} = report;
    const row = (type, number, one, two) => {
      const line = add(body, "div", undefined, "rtLine " + type);
      add(line, "span", number);
      add(line, "span", one);
      return add(line, "div", two);
    };
    row("rtHead", "#", t("原调查","Desk"), t("这版按自己的选择走","Candidate’s own path"));
    steps.forEach((step, i) => {
      const first = report.first_difference === i+1;
      const end = i+1 === steps.length && report.status === "BLOCKED";
      const cell = row((first ? "rtFork " : "") + (end ? "rtBlocked" : ""), i+1,
        l[report.original[i]] ?? "—", l[act(step)]);
      if (first) add(cell, "b", t("分歧", "Split"));
      if (end) add(cell, "b", t("被拦", "Blocked"));
      const view = step.paper.questions[0].view;
      const before = observations(view);
      const note = add(cell, "details");
      const source = step.source_step;
      const how = source ? t("读回原步骤 ", "From desk step ") + source : t("当步依据", "Evidence");
      const summary = add(note, "summary", how);
      add(note, "p", t("选择前 · ", "Before · ") + before);
      if (source) {
        const after = (steps[i+1]?.paper ?? report.next).questions[0].view;
        const answer = after.answers.at(-1);
        const contact = act(step).startsWith("ask_");
        const word = !contact ? observations(after) :
          answer.answer === "file" ? (answer.file === after.registration[answer.to] ?
            t("原件相符", "Matched") : t("错件，已排除","Mismatch excluded")) :
          answer.answer === "copy" ? t("副本，没有新增证据","Copy, no new evidence") : l[answer.answer];
        if (contact) summary.textContent = word + " · " + how;
        add(note, "p", t("收到 · ", "Received · ") + word);
      }
    });
    if (!fixed) return;
    const old = add(body, "details", undefined, "rtOld");
    const retry = steps.some(s => act(s) === "retry");
    add(old, "summary", retry && !fixed.includes("retry") ?
      t("为什么照着旧题问，漏掉了重发？", "Why did the old questions miss the retry?") :
      t("如果只给它原来的问题", "If given only the original questions"));
    old.open = retry && !fixed.includes("retry");
    add(old, "p", fixed.map((a,i) => (i+1) + ". " + l[a]).join(" / "));
    add(old, "p", retry && !fixed.includes("retry") ?
      t("原调查先查交易，旧题中没有「只有空回执」这一步。换版后要沿它自己的选择继续问。",
        "The desk read state first. It never saw only empty receipts. Follow the new choices to test that path.") :
      t("这里逐题作答。每道题都沿用原调查的问题，不能把这些答案串成一次调查。",
        "These answers are independent. Each uses the original question, not the candidate’s preceding choice."), "small");
  }

  function play(report) {
    const area = clear("rtPlay");
    area.hidden = !report.next;
    if (!report.next) return;
    const [q] = report.next.questions, before = q.view, l = labels();
    add(area, "strong", observations(before));
    const rows = before.observations.receipts?.rows ?? [];
    for (const row of rows) {
      const same = ["id","target","value"].every(k => row[k] === before.request[k]);
      add(area, "p", money(row.value) + t(" 回执 · ", " receipt · ") +
        (same ? t("申请、对象和金额相符","Request, target and amount match") :
          t("申请、对象或金额不符","Request, target or amount differs")), "small");
    }
    for (const [role, file] of Object.entries(before.registration)) {
      add(area, "p", (role === "initiator" ? l.ticket : l.events) + " · " +
        (before.received.includes(file) ? t("已核对","Matched") : t("仍缺","Missing")), "small");
    }
    if (before.answers.length) {
      const last = before.answers.at(-1);
      add(area, "p", t("最近一次答复 · ","Last reply · ") + (last.answer === "file" ?
        last.file === before.registration[last.to] ? t("相符","Matched") : t("交错了","Mismatch") :
        last.answer === "copy" ? t("副本","Copy") : l[last.answer]));
    }
    const visible = add(area, "details");
    add(visible, "summary", t("看本步原始问题和已查的明细", "Inspect this question and its observed values"));
    add(visible, "pre", JSON.stringify(q, null, 2));
    const expected = current;
    const choose = code => {
      if (!checking && current === expected && dialog.open) {
        test({actions:[...report.steps.map(act), code]});
      }
    };
    const choices = add(area, "div", undefined, "rtChoices");
    for (const a of q.actions) button(choices, "rt-" + a, l[a], () => choose(a));
    const take = add(area, "details");
    add(take, "summary", t("只把这一问交给我的 Agent", "Ask my agent this question only"));
    add(take, "p", t("只交单题和另传的指纹。请用单题格式答复。答卷只在浏览器内核对，交给调查台的只有动作代号。",
      "Send the question and a separate digest. Use the single-question reply format. The browser checks the file locally. Only action codes go to the desk."));
    const file = "question-" + current.digest.slice(0,12) + ".json";
    button(take, "rtQuestion", t("下载单题", "Download question"), () => downloadFile(expected.question, file));
    copyable(take, "code", current.digest, t("复制单题指纹", "Copy question digest")).id = "rtQuestionPin";
    const label = (id, title, type) => {
      add(take, "label", title).htmlFor = id;
      const input = add(take, "input");
      input.id = id;
      input.type = type;
      return input;
    };
    const input = label("rtFile", t("这一问的 JSON 答卷","JSON reply to this question"), "file");
    input.accept = ".json";
    const pin = label("rtExpected", t("另行收到的答卷 SHA-256","Separate reply SHA-256"), "text");
    pin.maxLength = 64;
    pin.autocomplete = "off";
    const error = add(take, "p", "", "rtError");
    error.setAttribute("role", "alert");
    button(take, "rtSubmit", t("核对答卷并走一步","Check reply and take one step"), async () => {
      if (reading || checking) return;
      const [file] = input.files;
      if (!file || file.size > 1024 || !/^[a-f0-9]{64}$/.test(pin.value)) {
        error.textContent = t("请选择不超过 1 KiB 的答卷并填写 64 位小写指纹。",
          "Select a reply up to 1 KiB and enter its 64-character lowercase digest.");
        return;
      }
      reading = true;
      try {
        const raw = await file.arrayBuffer();
        const hash = await hexDigest(raw);
        if (!input.isConnected || file !== input.files[0] || !dialog.open) return;
        if (hash !== pin.value || !Object.hasOwn(expected.answers, hash)) {
          error.textContent = t("答卷或指纹与本题不符。仍停在这一问。","Wrong reply or digest. This question stays open.");
          return;
        }
        choose(expected.answers[hash]);
      } catch {
        error.textContent = t("无法读取答卷或计算指纹。请保留文件。","Cannot read or hash the reply. Keep the file.");
      } finally { reading = false; }
    });
  }

  function attach(parent, command, pair) {
    add(parent, "p", t("用这份交接生成两条路径和独立核对页。只使用已有记录。",
      "Use this handoff to build a portable comparison from saved evidence."));
    copyable(parent, "pre", command("desk-lab --entry " + pair),
      t("复制路径对照命令", "Copy lab command")).id = "rtLabCommand";
    add(parent, "p", t("比较单问和整场调查。从被拦下的那一步，另试只读接手。",
      "Compare isolated answers with a full run. Review blocked decisions separately."));
    copyable(parent, "pre", command("desk-coach --entry " + pair),
      t("复制整场复测命令", "Copy full replay command")).id = "rtCoachCommand";
    const drill = drillReceipt;
    if (drill?.record === desk.pin && pair.endsWith(" " + drill.handoff)) {
      add(parent,"p",t("一并放入 .local。复算程序 " + drill.program + " 的第 " + drill.step + " 问答复前中断演练。",
        "Keep the drill file in .local too. Restore program " + drill.program + " before answer " + drill.step + "."));
      copyable(parent,"pre",command("desk-drill --entry " + pair + " --snapshot .local/" + drill.name + " " + drill.pin),
        t("复制中断演练命令","Copy handover drill command")).id = "rtDrillCommand";
    }
    const match = contextReceipt?.record === desk.pin && pair.endsWith(" " + contextReceipt.handoff);
    const snapshot = match ? " --snapshot .local/" + contextReceipt.name + " " + contextReceipt.pin : "";
    add(parent, "p", match
      ? t("把刚保存的本题文件也放进 .local。两份文件一起还原这一轮。", "Place the saved test in .local too. Restore this round with both files.")
      : t("用这份交接另做一轮前文复测。", "Start a new context test with this handoff."));
    copyable(parent, "pre", command("desk-context --entry " + pair + snapshot),
      t("复制前文复测命令", "Copy context test command")).id = "rtContextCommand";
    add(parent, "p", t("用原调查逐步核对顾客答复，追加 --at 1 步骤 可单独出题。",
      "Review customer statements against these steps. Append --at 1 STEP to isolate a question."));
    copyable(parent, "pre", command("desk-reply --entry " + pair),
      t("复制答复核对命令", "Copy reply command")).id = "rtReplyCommand";
    if (!receipt || receipt.record !== desk.pin) return;
    add(parent, "p", t("让同事复算这次复测。请分别交付两份文件和独立指纹。",
      "Check the retest too. Share both files and their separate digests."));
    copyable(parent, "pre", command("desk-retest " + pair + receipt.suffix),
      t("复制复测命令", "Copy retest command")).id = "rtFullCommand";
    if (receipt.compare) {
      add(parent, "p", t("另带上前一版复测文件和独立指纹，能核对两版是否答过同一道题。",
        "With the earlier test and its separate digest, check whether both saw the same question."));
      copyable(parent, "pre", command("desk-retest " + pair + receipt.compare),
        t("复制两版对照命令", "Copy comparison command")).id = "rtFullCompare";
    }
  }

  function save() {
    const box = clear("rtSave");
    const name = "retest-" + current.pin.slice(0,12) + ".json";
    const controls = add(box, "div", undefined, "actions");
    button(controls, "rtDownload", t("下载复测记录", "Download retest"), () => {
      downloadFile(current.bytes, name);
      const entry = ".local/" + name + " " + current.pin;
      receipt = {record:current.record, suffix:" --check " + entry};
      if (current.report.rule === "example-empty-retry") baseline = {entry, pin:current.pin};
      if (baseline && current.comparison) receipt.compare = " --compare " + baseline.entry + " " + entry;
      handoffPanel();
      save();
      el("rtDigest").focus();
    }).title = "SHA-256 " + current.pin;
    if (receipt) button(controls, "rtTransfer", t("去交接原调查", "Hand off the desk record"), () => {
      dialog.close();
      el("bundle").focus();
      el("transfer").scrollIntoView({block:"center"});
    }, "primary");
    add(box, "p", t("复测记录仅供复核人使用。它不证明答题人身份，也不授权重发。离开或换版前请先下载。",
      "Private review only. No proof of authorship or retry authority. Save before leaving or switching candidates."), "small");
    if (!receipt) return;
    add(box, "p", t("另存复测指纹。将文件放到 .local，按实际文件名复算。若要换人，再交接原调查。",
      "Keep the test digest separately. Place the file under .local and check its name. For another reviewer, include the desk handoff."));
    const field = copyable(box, "code", current.pin, t("复制复测指纹", "Copy test digest"));
    field.id = "rtDigest";
    field.tabIndex = -1;
    const prefix = desk.commands.verify.replace(" desk-check ", " desk-retest ");
    copyable(box, "pre", deskCommand(prefix + receipt.suffix),
      t("复制本机复算命令", "Copy local check command")).id = "rtLocalCommand";
    if (receipt.compare) {
      add(box, "p", t("核对刚下载的两版。对照指纹另存。", "Check both downloads. Keep the comparison digest separately."));
      copyable(box, "code", current.comparisonPin, t("复制对照指纹","Copy comparison digest")).id = "rtComparisonPin";
      copyable(box, "pre", deskCommand(prefix + receipt.compare),
        t("复制本机两版对照命令","Copy local comparison command")).id = "rtLocalCompare";
    }
  }

  function render() {
    const {report} = current;
    set("rtScope", request(report.turn) + t(" · 现场记录 · 离线复测", " · Offline replay"));
    set("rtTitle", t("换一个 Agent，会在哪一步做不同的选择？", "Where would another agent diverge?"));
    set("rtLang", el("lang").textContent);
    el("rtLang").lang = el("lang").lang;
    set("rtBack", t("回到调查", "Back to desk"));
    const modes = clear("rtModes");
    button(modes, "rtLab", t("对照两条路径", "Compare paths"), launchLab, "primary");
    add(modes, "span", t("本机规则或手动答题", "Local rules or manual replies"), "small");
    for (const [id, rule, label] of [
      ["rtBad", "example-empty-retry", t("空回执就重发", "Retry on empty")],
      ["rtFixed", "receipts-first", t("回执后查状态", "Receipts then state")],
      ["rtOnce", "ask-once", t("只问一次", "Ask once")],
      ["rtSelf", null, t("逐步作答", "Step by step")],
    ]) {
      const item = button(modes, id, label, () => test(rule ? {rule} : {actions:[]}));
      item.setAttribute("aria-pressed", String(report.rule === rule));
    }
    if (!report.rule && report.steps.length) {
      button(modes, "rtUndo", t("退回上一步", "Back one step"),
        () => test({actions:report.steps.slice(0,-1).map(act)}), "plain");
    }
    outcome(report);
    play(report);
    path(report);
    save();
  }

  function busy(active) {
    duel.busy(active);
    checking = active;
    dialog.setAttribute("aria-busy", String(active));
    for (const input of dialog.querySelectorAll("input")) input.disabled = active;
  }
  return {update, reset, receive, busy, attach};
}
