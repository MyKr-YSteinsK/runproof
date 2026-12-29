// Trusted local demonstration. Only the host gets the case path, its independent anchor and the final report.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { once } from "node:events";

const examples = dirname(fileURLToPath(import.meta.url));
const root = resolve(examples, "../../..");
const desk = process.argv[2] === "--desk";
const [python, source, pin, ...options] = process.argv.slice(desk ? 3 : 2);
const receipt = desk ? options.shift() : null;
const accepts = ["--en", "--json"];
const env = Object.fromEntries(["SystemRoot", "WINDIR", "TEMP", "TMP", "LANG"].flatMap(
  k => process.env[k] ? [[k, process.env[k]]] : []));
const start = (exe, args, cwd, report) => spawn(exe, args, {
  cwd, env, windowsHide: true, stdio: ["pipe", "pipe", report], timeout: 150000,
});

async function run() {
  if (!python || !isAbsolute(python) || !existsSync(python) || !source || !/^[a-f0-9]{64}$/u.test(pin ?? "") ||
      (desk && (!receipt || receipt.startsWith("-"))) ||
      options.length > 1 || options.some(k => !accepts.includes(k))) {
    throw new Error("Expected an absolute Python path, input and digest. In desk mode add a new receipt file.");
  }
  // Neither child takes a program name, a filename or a command-line option from a message.
  const command = desk
    ? ["demo.refund_walk", "desk-retest", resolve(source), pin, "--out", resolve(receipt)]
    : ["demo.refund_relay", "turn", "--case", resolve(source), pin];
  const host = start(python, ["-E", "-S", "-B", "-X", "utf8", "-m", ...command, "--stdio", ...options],
    root, process.stdout);
  const participant = start(process.execPath, ["refund_consult.mjs", "--stdio"], examples, "inherit");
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
  console.error(desk ? "Expected --desk PYTHON HANDOFF SHA256 NEW_RECEIPT [--en|--json]. Keep existing files."
    : "Check the trusted Python executable, case and digest. Keep the existing files for review.");
  process.exitCode = 3;
}
