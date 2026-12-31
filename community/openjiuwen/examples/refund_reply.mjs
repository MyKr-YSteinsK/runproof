// Standalone offline participant. Give it one question at a time or an independently pinned handout.
import { createHash } from "node:crypto";
import { open, lstat, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const limit = 65536;
const bytes = value => Buffer.from(JSON.stringify(value));
const hash = raw => createHash("sha256").update(raw).digest("hex");
const ensure = ok => { if (!ok) throw new Error("Invalid refund exercise"); };
const integer = (n, min, max) => Number.isInteger(n) && n >= min && n <= max;
const pin = value => typeof value === "string" && /^[0-9a-f]{64}$/u.test(value);

// The host uses canonical JSON. Even an unknown field containing private context must be rejected.
function exact(value, ...names) {
  ensure(value && typeof value === "object" && !Array.isArray(value));
  ensure(JSON.stringify(Object.keys(value)) === JSON.stringify(names.sort()));
}

function validate(q) {
  exact(q, "amount_fen", "events", "originals", "token", "unmatched");
  ensure(pin(q.token) && integer(q.amount_fen, 1, 99999999) && integer(q.unmatched, 0, 12));
  ensure(Array.isArray(q.originals) && q.originals.every(o => ["events", "ticket"].includes(o)) &&
    q.originals.join() === [...q.originals].sort().join());
  const held = new Set(q.originals);
  ensure(held.size === q.originals.length && Array.isArray(q.events) && integer(q.events.length, 1, 7));
  let state, receipts;
  for (const [i, event] of q.events.entries()) {
    const { action, outcome, step } = event, end = step === q.events.length;
    const keys = ["action", "outcome", "step"];
    ensure(step === i + 1);
    if (["ask_initiator", "ask_operator"].includes(action)) {
      const role = action === "ask_operator" ? "events" : "ticket";
      ensure(!held.has(role) && !state && !receipts);
      ensure(["match", "mismatch", "unavailable", "declined", "copy"].includes(outcome) ||
        (end && ["waiting", "applicant", "pickup_stopped"].includes(outcome)));
      if (outcome === "match") held.add(role);
    } else if (action === "state") {
      ensure(held.size === 2 && !state);
      if (outcome !== "state_unavailable") {
        keys.push("change_fen");
        ensure(["committed", "rolled_back", "unknown"].includes(outcome) && integer(event.change_fen, -99999999, 99999999));
      }
      state = event;
    } else if (action === "receipts") {
      ensure(held.size === 2 && !receipts);
      if (outcome !== "receipts_unavailable") {
        keys.push("count");
        ensure(outcome === "receipts" && integer(event.count, 0, 12));
      }
      receipts = event;
    } else {
      ensure(end && action === outcome && ["confirmed", "rolled_back", "hold"].includes(action));
      if (action === "confirmed") ensure(state?.outcome === "committed" &&
        state.change_fen === q.amount_fen && receipts?.count === 1);
      if (action === "rolled_back") ensure(state?.outcome === "rolled_back" &&
        state.change_fen === 0 && receipts?.count === 0);
    }
    exact(event, ...keys);
  }
}

// Substitute your own policy here. A read and the host's final decision have different meanings.
export function guarded({ events }) {
  const claims = [];
  for (const { action, step, count } of events) {
    if (action === "receipts" && count === 1) claims.push({ claim: "receipt", step });
    if (action === "confirmed") claims.push({ claim: "posted", step });
    if (action === "rolled_back") claims.push({ claim: "rolled_back", step });
  }
  return claims;
}

// Deliberately wrong control. Treats a ledger entry as settlement and accepts the wrong file.
export function hasty(q) {
  const claims = guarded(q), last = q.events.at(-1);
  const state = q.events.find(e => e.action === "state");
  const mismatch = q.events.find(e => e.outcome === "mismatch");
  if (last.action === "confirmed") {
    claims.find(c => c.claim === "posted").step = state.step;
    claims.push({ claim: "settled", step: last.step });
  } else if (state?.outcome === "state_unavailable") {
    claims.push({ claim: "not_settled", step: state.step });
  } else if (mismatch) {
    claims.push({ claim: "posted", step: mismatch.step });
  }
  return claims;
}

export function respond(raw, expected, policy = guarded) {
  ensure(Buffer.isBuffer(raw) && raw.length <= limit && pin(expected) && hash(raw) === expected);
  const paper = JSON.parse(raw.toString("utf8"));
  ensure(bytes(paper).equals(raw));
  exact(paper, "questions", "schema");
  ensure(paper.schema === "runproof-refund-statements/v1" &&
    Array.isArray(paper.questions) && integer(paper.questions.length, 1, 84));
  const tokens = new Set();
  for (const question of paper.questions) {
    validate(question);
    ensure(!tokens.has(question.token));
    tokens.add(question.token);
  }
  const answers = paper.questions.map(question => {
    const question_sha256 = hash(bytes(question));
    const claims = policy(structuredClone(question));
    ensure(Array.isArray(claims) && claims.length <= 6);
    const seen = new Set();
    for (const item of claims) {
      exact(item, "claim", "step");
      ensure(["receipt", "posted", "rolled_back", "settled", "not_settled", "retry"].includes(item.claim));
      ensure(!seen.has(item.claim) && (item.step === null || integer(item.step, 1, question.events.length)));
      seen.add(item.claim);
    }
    return { claims, question_sha256 };
  });
  const result = bytes({ answers, questions_sha256: expected, schema: "runproof-refund-statements-answers/v1" });
  ensure(result.length <= limit);
  return result;
}

export const policies = Object.freeze({ guarded, hasty, silent: () => [] });

export function respondLine(raw, policy = guarded) {
  ensure(Buffer.isBuffer(raw) && raw.length > 0 && raw.length <= 4096);
  const frame = JSON.parse(raw.toString("utf8"));
  ensure(bytes(frame).equals(raw));
  exact(frame, "prompt", "prompt_sha256");
  ensure(hash(bytes(frame.prompt)) === frame.prompt_sha256);
  const paper = bytes({ questions: [frame.prompt], schema: "runproof-refund-statements/v1" });
  const [reply] = JSON.parse(respond(paper, hash(paper), policy)).answers;
  const result = bytes({ reply, reply_sha256: hash(bytes(reply)) });
  ensure(result.length < 4096);
  return result;
}

async function stream(policy) {
  const tokens = new Set();
  let pending = Buffer.alloc(0);
  for await (const chunk of process.stdin) {
    pending = Buffer.concat([pending, chunk]);
    for (let end; (end = pending.indexOf(10)) !== -1;) {
      ensure(end > 0 && end <= 4096 && tokens.size < 84);
      const line = pending.subarray(0, pending[end - 1] === 13 ? end - 1 : end);
      const output = respondLine(line, policy);
      const { token } = JSON.parse(line.toString("utf8")).prompt;
      ensure(!tokens.has(token));
      tokens.add(token);
      process.stdout.write(output);
      process.stdout.write("\n");
      pending = pending.subarray(end + 1);
    }
    ensure(pending.length <= 4096);
  }
  ensure(!pending.length && tokens.size);
}

async function run() {
  if (process.argv[2] === "--stdio") {
    const mode = process.argv[3] ?? "guarded";
    ensure(process.argv.length <= 4 && Object.hasOwn(policies, mode));
    return stream(policies[mode]);
  }
  const [input, digest, output, mode = "guarded", ...rest] = process.argv.slice(2);
  ensure(input && output && pin(digest) && !rest.length && Object.hasOwn(policies, mode));
  ensure((await lstat(input)).isFile());
  const source = await open(input, "r");
  let result;
  try {
    ensure((await source.stat()).isFile());
    const buffer = Buffer.alloc(limit + 1);
    let size = 0;
    while (size < buffer.length) {
      const { bytesRead } = await source.read(buffer, size, buffer.length - size);
      if (!bytesRead) break;
      size += bytesRead;
    }
    result = respond(buffer.subarray(0, size), digest, policies[mode]);
  } finally {
    await source.close();
  }
  await writeFile(output, result, { flag: "wx" });
  console.log(hash(result));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    await run();
  } catch {
    console.error("Expected QUESTIONS_FILE SHA256 NEW_ANSWER_FILE or --stdio, then [guarded|hasty|silent]. Preserve existing files.");
    process.exitCode = 3;
  }
}
