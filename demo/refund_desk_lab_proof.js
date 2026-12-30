"use strict";
// The host embeds canonical JSON. No response files, network or business tools are opened by this page.
const labBytes = value => new TextEncoder().encode(
  JSON.stringify(value).replace(/[\u007f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0")));
async function labDigest(value) {
  const hash = await crypto.subtle.digest("SHA-256", labBytes(value));
  return Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2, "0")).join("");
}

async function verifyLab(model, recordIndex, probeIndex, oldAnswer) {
  const {report, report_sha256, review, records, a, b, paper, response} = model;
  const first = a.rows[recordIndex], second = b.rows[recordIndex];
  const record = records[first.record_sha256];
  const checks = [];
  const compare = (name, actual, expected) => {
    checks.push({name, actual, expected, ok: actual === expected});
    return actual === expected;
  };
  if (!compare("report", await labDigest(report), report_sha256)) return checks;
  for (const [name, data] of Object.entries({review, a, b})) {
    if (!compare(name, await labDigest(data), report.inputs[name])) return checks;
  }
  const recordPin = await labDigest(record);
  for (const slot of first.slots) {
    if (!compare("record." + slot, recordPin, review.entries[slot-1].record_sha256)) return checks;
  }
  const split = second.comparison?.split;
  if (split) {
    for (const [side, row] of [["A", first], ["B", second]]) {
      const before = row.test.steps[split.step-1].paper;
      if (!compare(side + ".split", await labDigest(before), split.question_sha256)) return checks;
    }
  }
  for (const [side, row] of [["A", first], ["B", second]]) {
    if (!compare(side + ".record", row.record_sha256, recordPin)) return checks;
    if (!row.test) continue;
    if (!compare(side + ".test", await labDigest(row.test), row.test_sha256)) return checks;
    let previous = null;
    for (const [i, step] of row.test.steps.entries()) {
      const prompt = step.paper.questions[0], proposal = step.response.answers[0];
      const key = side + "." + (i+1);
      if (!compare(key + ".previous", previous, prompt.previous_reply_sha256) ||
          !compare(key + ".paper", await labDigest(step.paper), step.response.questions_sha256) ||
          !compare(key + ".prompt", await labDigest(prompt), proposal.prompt_sha256) ||
          !compare(key + ".session", proposal.session, prompt.session)) return checks;
      previous = await labDigest(proposal);
      if (step.source_step) {
        const action = proposal.action;
        const source = record.steps[step.source_step-1];
        if (!compare(key + ".source", source.reply.action, action)) return checks;
        const after = record.steps[step.source_step].question.view;
        const next = row.test.steps[i+1].paper.questions[0].view;
        const observation = v => action.startsWith("ask_") ? v.answers.at(-1) : v.observations[action];
        if (!compare(key + ".read", await labDigest(observation(next)), await labDigest(observation(after)))) return checks;
      }
    }
  }
  if (probeIndex < 0) return checks;
  const ref = report.probes[probeIndex], q = paper.questions[probeIndex];
  const original = first.test.steps[ref.step-1];
  // Recreate the host's new session from the same ordered object and the verified input digests.
  const {choices, prompt_sha256, ...origin} = ref;
  const seed = [report.schema, report.inputs, report.round, probeIndex+1, origin];
  if (!compare("questions", await labDigest(paper), report.questions_sha256) ||
      !compare("round", (await labDigest(seed)).slice(0,32), q.session) ||
      !compare("options", await labDigest(choices.map(c => c.action)), await labDigest(q.actions)) ||
      !compare("predecessor", q.previous_reply_sha256, original.paper.questions[0].previous_reply_sha256) ||
      !compare("prior", await labDigest(original.paper.questions[0]), ref.original_prompt_sha256) ||
      !compare("visible", await labDigest(q.view), ref.visible_sha256) ||
      !compare("originalVisible", await labDigest(original.paper.questions[0].view), ref.visible_sha256) ||
      !compare("probe", await labDigest(q), prompt_sha256)) return checks;
  const replies = Object.values(report.controls).map(item => [item.reply, item.reply_sha256]);
  if (response) replies.push([response, report.received.reply_sha256]);
  for (const [n, [reply, pin]] of replies.entries()) {
    const key = "reply." + (n+1);
    if (!compare(key, await labDigest(reply), pin) ||
        !compare(key + ".paper", reply.questions_sha256, report.questions_sha256) ||
        !compare(key + ".count", reply.answers.length, paper.questions.length)) return checks;
    for (const [i, answer] of reply.answers.entries()) {
      if (!compare(key + ".session." + (i+1), answer.session, paper.questions[i].session) ||
          !compare(key + ".prompt." + (i+1), answer.prompt_sha256, await labDigest(paper.questions[i]))) return checks;
    }
  }
  // Try the actual old proposal against the detached question. Keep the loaded evidence unchanged.
  if (oldAnswer) {
    const stale = original.response.answers[0];
    compare("old.session", stale.session, q.session);
    compare("old.prompt", stale.prompt_sha256, await labDigest(q));
  }
  return checks;
}
