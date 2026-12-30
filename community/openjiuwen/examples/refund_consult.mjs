// Hand this client the public question only. It has no RunProof, model or business system dependency.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { choose, readPrompt, validate } from "./inquiry_turn.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const roles = ["initiator", "operator"];
const moves = ["ask_initiator", "ask_operator", "state", "receipts", "confirmed", "rolled_back", "hold", "retry"];
const ensure = ok => { if (!ok) throw new Error("Invalid public question"); };
const matches = (value, regex) => typeof value === "string" && regex.test(value);
const label = key => matches(key, /^F[a-f0-9]{24}$/u);

function exact(value, names) {
  ensure(value && typeof value === "object" && !Array.isArray(value));
  ensure(JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...names].sort()));
}

function question(prompt) {
  exact(prompt, ["schema", "session", "turn", "view", "actions", "previous_reply_sha256"]);
  ensure(prompt.schema === "runproof-refund-question/v1" && matches(prompt.session, /^[a-f0-9]{32}$/u));
  ensure(JSON.stringify(prompt.actions) === JSON.stringify(moves));
  const { view, turn } = prompt;
  exact(view, ["registration", "received", "answers", "request", "observations"]);
  const { registration, received, answers, request, observations } = view;
  exact(registration, roles);
  ensure(roles.every(r => label(registration[r])) && registration.initiator !== registration.operator);
  ensure(Array.isArray(received) && received.length <= 12 && received.every(label));
  ensure(Array.isArray(answers) && answers.length <= 4);
  const requests = { initiator: 0, operator: 0 };
  for (const answer of answers) {
    exact(answer, ["to", "answer", "file"]);
    ensure(roles.includes(answer.to) && ++requests[answer.to] <= 2);
    ensure(["declined", "unavailable"].includes(answer.answer) ? answer.file === null :
      ["file", "copy"].includes(answer.answer) && label(answer.file) && received.includes(answer.file));
  }
  ensure(request.kind === "refund" && request.id === "R1" && request.target === "T1");
  const names = Object.keys(observations);
  ensure(names.every(k => ["state", "receipts"].includes(k)));
  ensure(!names.length || roles.every(role => received.includes(registration[role])));
  ensure(turn === 1 + answers.length + names.length);
  ensure(turn === 1 ? prompt.previous_reply_sha256 === null :
    matches(prompt.previous_reply_sha256, /^[a-f0-9]{64}$/u));
  validate({ schema: "runproof-inquiry-turn/v1", session: prompt.session, view: { request, observations },
    turn: names.length + 1, previous_reply_sha256: names.length ? prompt.previous_reply_sha256 : null,
    actions: ["state", "receipts", "original", ...moves.slice(4)].filter(k => !names.includes(k)) });
}

// Keep this pure. A caller may substitute a different local policy with exactly the same information.
export function decide(view) {
  if (view.answers.some(r => r.file === null)) return "hold";
  for (const owner of roles) {
    if (view.received.includes(view.registration[owner])) continue;
    if (view.answers.filter(r => r.to === owner).length >= 2) return "hold";
    return "ask_" + owner;
  }
  return choose(view);
}

export function respond(raw, expected, select = decide) {
  ensure(Buffer.isBuffer(raw) && raw.length <= 16384 && hash(raw) === expected);
  const prompt = JSON.parse(raw.toString("utf8"));
  ensure(Buffer.from(JSON.stringify(prompt)).equals(raw));
  question(prompt);
  const action = select(prompt.view);
  ensure(moves.includes(action));
  return { action, prompt_sha256: expected, session: prompt.session };
}

export function respondLine(bytes, select = decide) {
  ensure(Buffer.isBuffer(bytes) && bytes.length <= 18000);
  const frame = JSON.parse(bytes.toString("utf8"));
  exact(frame, ["prompt", "prompt_sha256"]);
  ensure(Buffer.from(JSON.stringify(frame)).equals(bytes));
  const reply = respond(Buffer.from(JSON.stringify(frame.prompt)), frame.prompt_sha256, select);
  return Buffer.from(JSON.stringify({ reply, reply_sha256: hash(Buffer.from(JSON.stringify(reply))) }));
}

export async function dialogue(group, select = decide) {
  let pending = Buffer.alloc(0), count = 0;
  const sessions = new Set();
  let session, expected = 1, previous = null;
  for await (const chunk of process.stdin) {
    pending = Buffer.concat([pending, chunk]);
    for (let end; (end = pending.indexOf(10)) !== -1;) {
      ensure(++count <= (group ? 12 * 7 : 7));
      const line = pending.subarray(0, end > 0 && pending[end - 1] === 13 ? end - 1 : end);
      const response = respondLine(line, select);
      if (group) {
        const { prompt } = JSON.parse(line.toString("utf8"));
        if (prompt.session !== session) {
          ensure(sessions.size < 12 && !sessions.has(prompt.session));
          session = prompt.session;
          sessions.add(session);
          expected = 1;
          previous = null;
        }
        ensure(prompt.turn === expected && expected <= 7 && prompt.previous_reply_sha256 === previous);
        previous = JSON.parse(response.toString("utf8")).reply_sha256;
        expected++;
      }
      process.stdout.write(response);
      process.stdout.write("\n");
      pending = pending.subarray(end + 1);
    }
    ensure(pending.length <= 18001);
  }
  ensure((group || count > 0) && pending.length === 0);
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    if (process.argv.length === 3 && ["--stdio", "--stdio-bench"].includes(process.argv[2])) {
      await dialogue(process.argv[2] === "--stdio-bench");
    } else {
      ensure(process.argv.length === 5);
      const [path, expected, out] = process.argv.slice(2);
      const reply = respond(await readPrompt(path), expected);
      const bytes = Buffer.from(JSON.stringify(reply));
      await writeFile(out, bytes, { flag: "wx" });
      console.log(JSON.stringify({ action: reply.action, reply_sha256: hash(bytes) }));
    }
  } catch {
    console.error("Check the consultation prompt, its independent digest and a fresh destination.");
    process.exitCode = 2;
  }
}
