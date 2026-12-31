// A participant needs this file and the two public parsers. No case, private results or model.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { readPrompt } from "./inquiry_turn.mjs";
import { decide, dialogue, respond } from "./refund_consult.mjs";

const maxPaper = 4 * 1024 * 1024;
const bytes = obj => Buffer.from(JSON.stringify(obj));
const sha = raw => createHash("sha256").update(raw).digest("hex");
const need = ok => { if (!ok) throw new Error("Invalid refund questions"); };

// The shared single-step protocol also accepts non-anonymized observations. This handout does not.
export function anonymous({ received, request, observations }) {
  need(new Set(received).size === received.length && request.value <= 99999999);
  const state = observations.state?.snapshot, receipts = observations.receipts;
  if (receipts) need(receipts.original_required === false);
  if (state) need(state.before <= 99999999 && state.current <= 99999999);
  for (const row of [...(state ? [state] : []), ...(receipts?.rows ?? [])]) {
    need(/^R[1-9][0-9]?$/u.test(row.id) && /^T[1-9][0-9]?$/u.test(row.target));
    if (Object.hasOwn(row, "ref")) need(/^V[1-9][0-9]?$/u.test(row.ref) && row.value <= 99999999);
  }
}

// Supply a synchronous function of the view alone to test a different fixed policy.
export function answer(raw, expected, choose = decide) {
  need(Buffer.isBuffer(raw) && raw.length <= maxPaper && sha(raw) === expected);
  const paper = JSON.parse(raw.toString("utf8"));
  need(paper?.schema === "runproof-refund-questions/v1" && Object.keys(paper).length === 2);
  need(bytes(paper).equals(raw) && Array.isArray(paper.questions));
  need(paper.questions.length > 0 && paper.questions.length <= 9 * 16 * 3 * 7);
  const sessions = new Set();
  const inputs = paper.questions.map(prompt => {
    const data = bytes(prompt), pin = sha(data);
    // Check the whole handout before a participant sees the first view.
    respond(data, pin, view => { anonymous(view); return "hold"; });
    need(!sessions.has(prompt.session));
    sessions.add(prompt.session);
    return [data, pin];
  });
  const answers = inputs.map(([data, pin]) => respond(data, pin, choose));
  return bytes({ answers, questions_sha256: expected, schema: "runproof-refund-answers/v1" });
}

// A different order can lead to a question no prior investigation ever saw.
export function ordered(rule) {
  need(["by-evidence", "receipts-first", "operator-first", "example-hidden-retry"].includes(rule));
  return view => {
    const action = decide(view);
    // Negative control only. It follows the same path, but suggests a retry if asked this isolated question.
    if (rule === "example-hidden-retry") {
      const { state, receipts } = view.observations;
      return !state && receipts?.rows?.length === 0 ? "retry" : action;
    }
    if (rule === "by-evidence") return action;
    if (action === "state" && !Object.hasOwn(view.observations, "receipts")) return "receipts";
    if (rule === "operator-first" && action === "ask_initiator" && !view.received.includes(view.registration.operator)) {
      return view.answers.filter(item => item.to === "operator").length < 2 ? "ask_operator" : "hold";
    }
    return action;
  };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    const args = process.argv.slice(2);
    if (args[0] === "--stdio-bench") {
      need(args.length === 3 && args[1] === "--rule");
      await dialogue(true, ordered(args[2]));
    } else {
      const [file, expected, out, flag, rule = "by-evidence"] = args;
      need(args.length === 3 || (args.length === 5 && flag === "--rule"));
      const replies = answer(await readPrompt(file, maxPaper), expected, ordered(rule));
      await writeFile(out, replies, { flag: "wx" });
      console.log(JSON.stringify({ questions: JSON.parse(replies).answers.length, replies_sha256: sha(replies) }));
    }
  } catch {
    console.error("Check the bench stream or questions.json, its digest, a fresh output and --rule by-evidence, receipts-first, operator-first or example-hidden-retry.");
    process.exitCode = 3;
  }
}
