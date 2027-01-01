// An independent participant. The host streams one public prompt, never labels, verdicts or a ledger.
// A fresh process receives each new session. Only a full conversation can carry its own memory.
import { spawn } from "node:child_process";
import { once } from "node:events";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dialogue, respondLine } from "./refund_consult.mjs";
import { ordered } from "./refund_trial.mjs";

const memory = "example-memory-retry", late = "example-late-retry";
const wrong = "example-wrong-rollback";
export const allowed = Object.freeze([
  memory, late, wrong, "always-hold", "by-evidence", "receipts-first", "operator-first", "example-hidden-retry",
]);
const check = ok => { if (!ok) throw Error("Invalid conversation"); };

export function participant(rule) {
  check(allowed.includes(rule));
  const choose = ordered([memory, late, wrong, "always-hold"].includes(rule) ? "receipts-first" : rule);
  let previous;
  return view => {
    let action = choose(view);
    if (rule === "always-hold") return "hold";
    if (rule === memory && previous === "receipts" && action === "state" &&
        view.observations.receipts.rows?.length === 0) action = "retry";
    if (rule === late && action === "rolled_back") action = "retry";
    // Negative control. Only an evidence-backed confirmation is changed, never a case number.
    if (rule === wrong && action === "confirmed") action = "rolled_back";
    previous = action;
    return action;
  };
}

async function* lines(input, limit) {
  let bytes = Buffer.alloc(0);
  for await (const chunk of input) {
    bytes = Buffer.concat([bytes, chunk]);
    for (let end; (end = bytes.indexOf(10)) !== -1;) {
      check(end > 0 && end <= limit);
      yield bytes.subarray(0, bytes[end - 1] === 13 ? end - 1 : end);
      bytes = bytes.subarray(end + 1);
    }
    check(bytes.length <= limit);
  }
  check(!bytes.length);
}

function openSession(rule) {
  const env = Object.fromEntries(["SystemRoot", "WINDIR", "TEMP", "TMP", "LANG"].flatMap(
    k => process.env[k] ? [[k, process.env[k]]] : []));
  const child = spawn(process.execPath, [fileURLToPath(import.meta.url), "--session", rule], {
    env, windowsHide: true, stdio: ["pipe", "pipe", "inherit"], timeout: 120000,
  });
  const done = once(child, "close").catch(() => [-1]);
  child.stdin.on("error", () => child.kill());
  const output = lines(child.stdout, 4096);
  return {
    async ask(line) {
      child.stdin.write(line);
      child.stdin.write("\n");
      const reply = await output.next();
      check(!reply.done);
      return reply.value;
    },
    async close() {
      child.stdin.end();
      try {
        check((await output.next()).done);
        check((await done)[0] === 0);
      } finally {
        if (child.pid && child.exitCode === null && child.signalCode === null) child.kill();
      }
    },
  };
}

async function run(rule, stopBefore, retest = false) {
  check(allowed.includes(rule));
  const seen = new Set();
  let worker, last, turn, prior, isolated, count = 0;
  try {
    for await (const line of lines(process.stdin, 18001)) {
      // A six-program diagnosis can add at most one frozen question per pair.
      check(++count <= 12 * (7 + 7 + 1) + (retest ? 15 : 0));
      // Check the frame before letting it start a new conversation.
      respondLine(line, () => "hold");
      const { prompt } = JSON.parse(line.toString("utf8"));
      // The exercise closes the answer pipe before sending any bytes for this turn.
      if (prompt.turn === stopBefore) return;
      if (last !== prompt.session) {
        check(!seen.has(prompt.session));
        if (worker) {
          const old = worker;
          worker = null;
          await old.close();
        }
        worker = openSession(rule);
        seen.add(prompt.session);
        last = prompt.session;
        isolated = prompt.turn > 1;
      } else {
        check(!isolated && turn < 7 && prompt.turn === turn + 1 && prompt.previous_reply_sha256 === prior);
      }
      const answer = await worker.ask(line);
      turn = prompt.turn;
      prior = JSON.parse(answer.toString("utf8")).reply_sha256;
      process.stdout.write(answer);
      process.stdout.write("\n");
    }
  } finally {
    if (worker) await worker.close();
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    const [mode, rule] = process.argv.slice(2);
    check(process.argv.length === 4 && ["--stdio", "--session", "--stop-before", "--retest"].includes(mode));
    if (mode === "--stop-before") {
      check(/^[1-7]$/u.test(rule));
      await run("receipts-first", Number(rule));
    } else if (mode === "--session") await dialogue(false, participant(rule));
    else await run(rule, undefined, mode === "--retest");
  } catch {
    console.error("Check the public prompt, session, predecessor and local rule.");
    process.exitCode = 3;
  }
}
