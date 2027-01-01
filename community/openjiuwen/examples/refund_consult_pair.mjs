// Trusted local demonstration. Only the host gets the case path, its independent anchor and the final report.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { once } from "node:events";

const examples = dirname(fileURLToPath(import.meta.url));
const root = resolve(examples, "../../..");
const bench = process.argv[2] === "--bench";
const retest = process.argv[2] === "--retest";
const coach = retest || process.argv[2] === "--coach";
const context = process.argv[2] === "--context";
const statements = process.argv[2] === "--statements";
const disconnect = process.argv[2] === "--disconnect";
const desk = bench || coach || context || statements || disconnect || process.argv[2] === "--desk";
const [python, source, pin, ...options] = process.argv.slice(desk ? 3 : 2);
const practice = disconnect && source === "--new";
const receipt = practice ? pin : desk ? options.shift() : null;
const stop = disconnect && !practice && options[0] === "--before" ? options.splice(0,2)[1] : "4";
const reference = bench && options[0] === "--against" ? options.splice(0, 3) : [];
const program = retest ? options.shift() : null;
const policy = coach || context || statements ? options.shift() : null;
const engine = context && options[0] === "--engine" ? options.splice(0,2)[1] : "node";
const sdk = ["openjiuwen","langgraph","pydantic-ai"].includes(engine);
const runtime = sdk ? options.shift() : python;
const accepts = ["--en", "--json"];
const env = Object.fromEntries(["SystemRoot", "WINDIR", "TEMP", "TMP", "LANG"].flatMap(
  k => process.env[k] ? [[k, process.env[k]]] : []));
const start = (exe, args, cwd, report) => spawn(exe, args, {
  cwd, env, windowsHide: true, stdio: ["pipe", "pipe", report], timeout: context || retest ? 240000 : 150000,
});

async function run() {
  if (!python || !isAbsolute(python) || !existsSync(python) || !source || (!practice && !/^[a-f0-9]{64}$/u.test(pin ?? "")) ||
      (disconnect && !/^[1-7]$/u.test(stop ?? "")) ||
      (desk && (!receipt || receipt.startsWith("-"))) ||
      (retest && !/^[1-6]$/u.test(program ?? "")) ||
      (coach && !(await import("./refund_coach.mjs")).allowed.includes(policy)) ||
      (context && (!(await import("./refund_context.mjs")).rules.includes(policy) ||
        (!sdk && !["node","python"].includes(engine)) || !runtime || !isAbsolute(runtime) || !existsSync(runtime))) ||
      (statements && !Object.hasOwn((await import("./refund_reply.mjs")).policies, policy)) ||
      (reference.length && (!reference[1] || reference[1].startsWith("-") || !/^[a-f0-9]{64}$/u.test(reference[2] ?? ""))) ||
      options.length > 1 || options.some(k => !accepts.includes(k))) {
    throw new Error("Expected an absolute Python path, input and digest. In desk mode add a new receipt file.");
  }
  // Neither child takes a program name, a filename or a command-line option from a message.
  const command = disconnect
    ? ["demo.refund_walk", ...(practice ? ["desk-coach", "--new"] : ["desk-retest", resolve(source), pin]),
       "--on-disconnect", resolve(receipt), "--out", resolve(receipt) + (practice ? ".complete" : ".complete.json")]
    : context
    ? ["demo.refund_walk", "desk-context", "--reuse", resolve(source), pin, "--out", resolve(receipt)]
    : statements
    ? ["demo.refund_walk", "desk-reply", "--attach", resolve(source), pin, "--out", resolve(receipt)]
    : retest
    ? ["demo.refund_walk", "desk-coach", "--retest", resolve(source), pin, "--program", program, "--out", resolve(receipt)]
    : coach
    ? ["demo.refund_walk", "desk-coach", "--lab", resolve(source), pin, "--out", resolve(receipt)]
    : desk
    ? ["demo.refund_walk", bench ? "desk-bench" : "desk-retest", resolve(source), pin, "--out", resolve(receipt)]
    : ["demo.refund_relay", "turn", "--case", resolve(source), pin];
  if (reference.length) command.push("--against", resolve(reference[1]), reference[2]);
  if (sdk) Object.assign(env, { LANGSMITH_TRACING:"false", LANGCHAIN_TRACING_V2:"false", PYDANTIC_AI_NO_BANNER:"1" });
  const host = start(python, ["-E", "-S", "-B", "-X", "utf8", "-m", ...command, "--stdio", ...options],
    root, process.stdout);
  const worker = context && engine !== "node";
  const clientArgs = worker ? ["-E", sdk ? "-s" : "-S", "-B", "-X", "utf8", "-m",
    "integrations.openjiuwen.answer_context", "--engine", engine, "--rule", policy] :
    context ? ["refund_context.mjs", "--stdio", policy] :
    statements ? ["refund_reply.mjs", "--stdio", policy] :
    disconnect ? ["refund_coach.mjs", "--stop-before", stop] :
    coach ? ["refund_coach.mjs", retest ? "--retest" : "--stdio", policy] :
    ["refund_consult.mjs", bench ? "--stdio-bench" : "--stdio"];
  if (engine === "openjiuwen") clientArgs.push("--audit-dir", resolve(receipt) + ".workflow");
  const participant = start(worker ? runtime : process.execPath, clientArgs, worker ? root : examples, "inherit");
  try {
    // The host closes its question stream after the decision. Only then does the participant see EOF.
    const pipe = (source, target) => {
      target.stdin.on("error", error => {
        if (error.code !== "EPIPE") target.kill();
      });
      source.stdout.pipe(target.stdin);
    };
    pipe(host, participant);
    pipe(participant, host);
    const [[code], [client]] = await Promise.all([once(host, "close"), once(participant, "close")]);
    if (code === 3) return 3;
    if (client !== 0 || (code !== 0 && code !== 2)) throw new Error("The two local processes did not complete.");
    return code;
  } finally {
    for (const child of [host, participant]) {
      if (child.pid && child.exitCode === null && child.signalCode === null) child.kill();
    }
  }
}

try {
  process.exitCode = await run();
} catch {
  console.error(context ? "Expected --context PYTHON BASE PIN NEW_DIR RULE [--engine node|python|SDK [SDK_PYTHON]] [--en|--json]."
    : statements ? "Expected --statements PYTHON BASE PIN NEW_DIR guarded|hasty|silent [--en|--json]."
    : retest ? "Expected --retest PYTHON DIAGNOSIS PIN NEW_DIR PROGRAM RULE [--en|--json]."
    : coach ? "Expected --coach PYTHON LAB PIN NEW_DIR RULE [--en|--json]."
    : disconnect ? "Expected --disconnect PYTHON --new NEW_DIR or --disconnect PYTHON HANDOFF PIN NEW_DIR [--before 1..7] [--en|--json]."
    : bench ? "Expected --bench PYTHON REVIEW PIN NEW_DIR [--against A_DIR A_PIN] [--en|--json]."
    : desk ? "Expected --desk PYTHON HANDOFF SHA256 NEW_RECEIPT [--en|--json]. Keep existing files."
    : "Check the trusted Python executable, case and digest. Keep the existing files for review.");
  process.exitCode = 3;
}
