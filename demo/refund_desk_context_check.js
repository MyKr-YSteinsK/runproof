function contextSnapshot(model, index) {
  const {a, handoff_sha256, schema} = model.snapshot;
  return {a, coach:model.parent.report, handoff_sha256, report:model.reports[index], schema};
}

// Check the associations visible here. The full folder, including business evidence, requires desk-context --check.
async function contextPins(model, hash, live = false) {
  const {parent, reports, pins, selected, shared, snapshot} = model;
  const check = ok => { if (!ok) throw Error("retest"); };
  check(await hash(parent.report) === parent.report_sha256);
  const origin = reports[selected].target;
  const program = parent.report.programs[origin.program - 1];
  const at = p => p.rows.find(r => r.slots.includes(origin.at[0]));
  const row = at(program);
  const steps = row.test.steps;
  check(await hash(parent.records[row.record_sha256]) === row.record_sha256 && reports.length === pins.length &&
    shared.length === parent.report.programs.length);
  if (live) check(origin.program === 1 && origin.at[0] === 1 && reports.length === steps.length &&
    selected === (row.changed[0] || steps.length) - 1 && snapshot.pins.length === reports.length &&
    snapshot.schema === "runproof-desk-context-snapshot/v1" && /^[a-f0-9]{64}$/.test(snapshot.handoff_sha256) &&
    await hash(snapshot.a) === parent.report.origin.inputs.a);
  else check(reports.length === 1 && selected === 0);
  for (const [i, peer] of parent.report.programs.entries()) {
    const other = at(peer);
    let common = 0;
    check(other.record_sha256 === row.record_sha256);
    for (const [k,s] of other.test.steps.entries()) {
      if (!steps[k]) break;
      check(await hash(s.paper.questions[0].view) === await hash(steps[k].paper.questions[0].view));
      common++;
      if (s.response.answers[0].action !== steps[k].response.answers[0].action) break;
    }
    check(common === shared[i]);
  }
  const programPin = await hash(program);
  const seen = new Set();
  for (const [index, report] of reports.entries()) {
    if (live) check(await hash(contextSnapshot(model,index)) === snapshot.pins[index]);
    const target = report.target, n = live ? index + 1 : origin.at[1];
    const current = steps[n-1].paper.questions[0], one = row.singles[n-1];
    check(await hash(report) === pins[index] && report.schema === "runproof-desk-context/v1" &&
      report.synthetic === true && report.writes_authorized === false && report.issuer_verified === false &&
      report.refund_attempts === 0 && report.provider_requests === 0 && report.measurements.length === (report.comparison ? 2 : 1) &&
      (!live || report.comparison) && target.coach_sha256 === parent.report_sha256 && target.program_sha256 === programPin &&
      target.record_sha256 === row.record_sha256 && target.original_review === parent.report.review &&
      target.program === origin.program && target.program_rule === program.rule &&
      JSON.stringify(target.at) === JSON.stringify([origin.at[0],n]) && JSON.stringify(target.slots) === JSON.stringify(row.slots) &&
      target.original === steps[n-1].response.answers[0].action && target.isolated === one.reply.action &&
      target.prompt_sha256 === await hash(current) && target.view_sha256 === await hash(current.view) &&
      target.single_sha256 === await hash(one.question) && current.session !== one.question.session &&
      await hash({...current,session:one.question.session}) === target.single_sha256);
    for (const [i, measure] of report.measurements.entries()) {
      const {engine,version,rule} = measure.participant;
      if (live) check(measure.rule === rule && rule === (i === 0 ? program.rule : "receipts-first") &&
        engine === "python" && version === null);
      check(measure.runs.map(r => r.mode).join() === "path,exact,single,single,exact,path" &&
        /^[0-9a-f]{32}$/.test(measure.round) && !seen.has(measure.round));
      seen.add(measure.round);
      const scope = await hash([report.schema, measure.round, target]);
      let calls = 0;
      for (const run of measure.runs) {
        const path = run.mode === "path";
        check(run.steps.length === (path ? run.at : 1) && run.reached === (run.at === n) &&
          run.at > 0 && run.at <= n && (run.reached || (path && !live && run.action !== steps[run.at-1].response.answers[0].action)) &&
          run.action === run.steps.at(-1).response.answer.action && run.status === run.steps.at(-1).result.status);
        const history = [];
        for (const [k, step] of run.steps.entries()) {
          const {response, result} = step, answer = response.answer;
          const prompt = path ? steps[k].paper.questions[0] : run.mode === "exact" ? current : one.question;
          const messages = {current:prompt, history};
          const packet = {messages, schema:"runproof-refund-context-question/v1", ticket:await hash([scope, ++calls])};
          check(response.request_sha256 === await hash(packet) && response.input_sha256 === await hash(messages) &&
            response.engine === engine && response.rule === rule && response.version === version &&
            step.turn === prompt.turn && answer.session === prompt.session && answer.prompt_sha256 === await hash(prompt) &&
            result.action === answer.action && prompt.actions.includes(answer.action) && step.turn <= run.at);
          if (step.turn < run.at) check(await hash(answer) === await hash(steps[k].response.answers[0]));
          history.push({prompt, reply:answer});
        }
      }
      check(measure.summary.calls === calls);
    }
  }
}
