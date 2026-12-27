// A participant needs this file and the two public parsers. No case, private results or model.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { readPrompt } from "./inquiry_turn.mjs";
import { decide, respond } from "./refund_consult.mjs";

const maxPaper = 4 * 1024 * 1024;
const bytes = obj => Buffer.from(JSON.stringify(obj));
const sha = raw => createHash("sha256").update(raw).digest("hex");
const need = ok => { if (!ok) throw new Error("Invalid refund questions"); };

// The shared single-step protocol also accepts non-anonymized observations. This handout does not.
function anonymous({ received, request, observations }) {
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
  need(["by-evidence", "receipts-first", "operator-first"].includes(rule));
  return view => {
    const action = decide(view);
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
    const [file, expected, out, flag, rule = "by-evidence"] = process.argv.slice(2);
    need(process.argv.length === 5 || (process.argv.length === 7 && flag === "--rule"));
    const replies = answer(await readPrompt(file, maxPaper), expected, ordered(rule));
    await writeFile(out, replies, { flag: "wx" });
    console.log(JSON.stringify({ questions: JSON.parse(replies).answers.length, replies_sha256: sha(replies) }));
  } catch {
    console.error("Check questions.json, its digest, a new output path and --rule by-evidence, receipts-first or operator-first.");
    process.exitCode = 3;
  }
}
