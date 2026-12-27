import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { respond, respondLine } from "../community/openjiuwen/examples/refund_consult.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkRefundConsult(t, { tab, until, runRelay }, issued) {
  const { page, evaluate, events, visit, click, download } = tab;
  const run = runRelay(2, "-m", "ci.test_refund_case", "--consult", issued.folder, issued.case_sha256);
  assert.equal(run.participant, "local_rule");
  assert.deepEqual(run.actions, ["ask_operator", "ask_operator", "state", "hold"]);
  assert.equal(run.refund_attempts, 0);
  assert.ok(run.review && run.complete);
  const bytes = await readFile(join(run.folder, "consult.json"));
  assert.equal(hash(bytes), run.consult_sha256);
  const doc = JSON.parse(bytes);
  const see = (selector, label) => until(label, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(label) + ")"));
  await visit(pathToFileURL(run.html).href);
  await see("#answer", "来件不符");
  await see("#metrics", "2/2");
  await see("#count", "1/2");
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 900, mobile: false, deviceScaleFactor: 1 });
  await click("#lang", "English");
  for (const [index, step] of doc.steps.entries()) {
    await see("#step", "Step " + (index + 1));
    await see("#answer", ["File did not match", "Original matched", "State unavailable", "manual review"][index]);
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
    const name = "prompt-0" + (index + 1) + ".json";
    const file = await download("Download this question", name, step.reply.prompt_sha256, 0, name, "#download");
    const question = await readFile(file);
    assert.deepEqual(respond(question, step.reply.prompt_sha256), step.reply);
    const frame = Buffer.from(JSON.stringify({ prompt: JSON.parse(question), prompt_sha256: hash(question) }));
    assert.deepEqual(JSON.parse(respondLine(frame)), {
      reply: step.reply, reply_sha256: hash(Buffer.from(JSON.stringify(step.reply))),
    });
    assert.throws(() => respondLine(Buffer.alloc(18001)));
    assert.throws(() => respond(question, "0".repeat(64)));
    const altered = Buffer.from(JSON.stringify({ ...step.prompt, decision: "hold" }));
    assert.throws(() => respond(altered, hash(altered)));
    assert.throws(() => respond(question, hash(question), () => "another_command"));
    if (index === 3) await see("#seen", "State unavailable");
    await click("#next", index === 3 ? "Back to step 1" : "Next step →");
  }
  await see("#step", "Step 1");
  await click("#link", "Inspect all batches and originals →");
  await see("#headline", "停手");
  assert.deepEqual(events.filter(item => ["ExternalRequest", "Runtime.exceptionThrown"].includes(item.method)), []);
  t.diagnostic("RPF-630 delayed original, 4 downloaded questions answered independently, original hold, network 0");
}
