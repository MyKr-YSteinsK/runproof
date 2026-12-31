// Independent Node participant. No files, session store or SDK. Each envelope carries its own explicit history.
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { allowed, participant } from "./refund_coach.mjs";
import { respond } from "./refund_consult.mjs";
import { anonymous } from "./refund_trial.mjs";

export const rules = Object.freeze(allowed.filter(k => k !== "example-hidden-retry"));
const requireValid = ok => { if (!ok) throw Error("Invalid context question"); };
const sorted = (_, v) => v && typeof v === "object" && !Array.isArray(v)
  ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v;
const bytes = v => Buffer.from(JSON.stringify(v, sorted));
const hash = v => createHash("sha256").update(bytes(v)).digest("hex");
const same = (a,b) => bytes(a).equals(bytes(b));

function successor({ prompt, reply }, next) {
  requireValid(next.previous_reply_sha256 === hash(reply) && next.session === prompt.session &&
    next.turn === prompt.turn + 1);
  const { action } = reply, expected = structuredClone(prompt.view), after = next.view;
  if (action === "receipts" || action === "state") {
    requireValid(!Object.hasOwn(expected.observations, action) && Object.hasOwn(after.observations, action));
    expected.observations[action] = after.observations[action];
  } else {
    const owner = action === "ask_initiator" ? "initiator" : "operator";
    const contact = after.answers.at(-1);
    requireValid(action === "ask_" + owner && contact?.to === owner &&
      !expected.received.includes(expected.registration[owner]) && !Object.keys(expected.observations).length &&
      !expected.answers.some(item => item.file === null));
    expected.answers.push(contact);
    if (contact.file !== null) {
      requireValid(expected.received.includes(contact.file) === (contact.answer === "copy"));
      if (contact.answer !== "copy") expected.received.push(contact.file);
    }
    requireValid(same(expected.received.sort(), [...after.received].sort()));
    expected.received = after.received;
  }
  requireValid(same(expected, after));
}

export function respondContext(line, rule, seen) {
  requireValid(rules.includes(rule) && Buffer.isBuffer(line) && line.length < 131072);
  const frame = JSON.parse(line.toString("utf8")), { prompt } = frame;
  const { schema, messages, ticket } = prompt, { history, current } = messages;
  requireValid(schema === "runproof-refund-context-question/v1" && typeof ticket === "string" &&
    /^[a-f0-9]{64}$/u.test(ticket) && !seen.has(ticket) && seen.size < 18 &&
    Array.isArray(history) && [0, current.turn - 1].includes(history.length) && current.turn <= 7);
  const request = { messages:{current, history}, schema, ticket };
  requireValid(line.equals(bytes({ prompt:request, prompt_sha256:hash(request) })));
  const choose = participant(rule);
  const answer = q => respond(bytes(q), hash(q), view => { anonymous(view); return choose(view); });
  for (const [index, entry] of history.entries()) {
    const reply = answer(entry.prompt);
    requireValid(same(entry, {prompt:entry.prompt, reply}));
    successor(entry, index + 1 < history.length ? history[index+1].prompt : current);
  }
  const reply = { answer:answer(current), engine:"node", input_sha256:hash(messages),
    request_sha256:hash(request), rule, version:null };
  seen.add(ticket);
  return bytes({reply, reply_sha256:hash(reply)});
}

async function run(rule) {
  let pending = Buffer.alloc(0);
  const seen = new Set();
  for await (const chunk of process.stdin) {
    pending = Buffer.concat([pending,chunk]);
    for (let end; (end = pending.indexOf(10)) >= 0;) {
      process.stdout.write(respondContext(pending.subarray(0,end), rule, seen));
      process.stdout.write("\n");
      pending = pending.subarray(end+1);
    }
    requireValid(pending.length < 131072);
  }
  requireValid(!pending.length && seen.size > 0);
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    requireValid(process.argv.length === 4 && process.argv[2] === "--stdio");
    await run(process.argv[3]);
  } catch {
    console.error("Check the public history, current prompt, ticket and local strategy.");
    process.exitCode = 3;
  }
}
