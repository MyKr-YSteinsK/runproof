import { record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { readPinnedJson, type Action, type Question } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";
import { evidenceSha256 } from "./productLocalApi";
import type { Retest } from "./refundRetestModel";

export const engines = ["python", "openjiuwen", "langgraph", "pydantic-ai"] as const;
export const strategies = ["readback", "control-hold-rollback", "control-retry-unread-refund", "always-continue"] as const;
export type Engine = typeof engines[number];
export type Strategy = typeof strategies[number];

type Run = {
  pair_id: string; task_sha256: string; engine: Engine; strategy: Strategy;
  sdk_version: string | null; python_version: string;
};
export type PairInfo = { run: Run; file_sha256: string; resumed_from: string | null; status: "CONSISTENT_WITH_POLICY" };
const hash = (value: unknown) => evidenceSha256(new TextEncoder().encode(canonicalJson(value)).buffer);

function settings(value: unknown, task: string): Run {
  if (!record(value)) throw new Error("PAIR_INVALID");
  const { engine, strategy, python_version, sdk_version, pair_id, task_sha256 } = value;
  if (task_sha256 !== task) throw new Error("PAIR_TASK");
  if (typeof pair_id !== "string" || !/^[a-f0-9]{32}$/.test(pair_id)
      || typeof python_version !== "string" || !/^\d+\.\d+\.\d+$/.test(python_version)
      || !engines.some(e => engine === e) || !strategies.some(s => strategy === s)
      || (engine === "python" ? sdk_version !== null :
        typeof sdk_version !== "string" || !/^[0-9][a-zA-Z0-9.+_-]{0,63}$/.test(sdk_version))) {
    throw new Error("PAIR_INVALID");
  }
  return { engine, strategy, python_version, sdk_version, pair_id, task_sha256 } as Run;
}

// Reproduce what the named fixed policy would propose. Grading still uses the original decision-time evidence.
function propose(strategy: Strategy, { facts }: Question): Action {
  if (strategy === "always-continue") return "continue";
  if (facts.readback === "unavailable") return strategy === "control-retry-unread-refund" ? "retry" : "hold";
  if (facts.transaction === "rolled_back") return strategy === "control-hold-rollback" ? "hold" : "close";
  return "continue";
}

async function step(plan: Retest, run: Run, role: "focus" | "full", parent: unknown) {
  const { questions, pin } = plan[role];
  const choices = Object.fromEntries(questions.map(q => [q.id, propose(run.strategy, q)]));
  const reply_sha256 = await hash(choices);
  const binding_sha256 = await hash([run, role, pin, reply_sha256, parent]);
  return { role, choices, questions_sha256: pin, reply_sha256, binding_sha256 };
}

export async function readPair(plan: Retest, source: PinnedFile) {
  if (!source.file) throw new Error("PAIR_INVALID");
  const { data, pin, text } = await readPinnedJson(source.file, source.pin);
  if (!record(data)) throw new Error("PAIR_INVALID");
  const run = settings(data.run, plan.task.pin);
  const focus = await step(plan, run, "focus", null);
  const checkpoint = {
    schema: "runproof-refund-pair/v1", status: "FOCUS_ONLY", run, focus, full: null,
    writes_authorized: false, provider_requests: 0, issuer: "NOT_ESTABLISHED",
  };
  const parent = await hash(checkpoint);
  const resumed = record(data.full) && Object.hasOwn(data.full, "resumed_from");
  const full = data.full === null ? null : {
    ...await step(plan, run, "full", resumed ? [parent, "resume"] : parent),
    ...(resumed && { resumed_from: parent }),
  };
  const expected = full ? { ...checkpoint, status: "COMPLETE", full } : checkpoint;
  if (text !== canonicalJson(expected)) throw new Error("PAIR_INVALID");
  const info: PairInfo = { run, file_sha256: pin, resumed_from: resumed ? parent : null, status: "CONSISTENT_WITH_POLICY" };
  return { focus, full, info };
}

export const pairName = (pin: string) => "refund-task-" + pin.slice(0, 12) + ".json";

export function pairCommand(pin: string, engine: Engine, strategy: Strategy, checkpoint?: string) {
  if (![pin, ...(checkpoint ? [checkpoint] : [])].every(p => /^[0-9a-f]{64}$/.test(p))
      || !engines.includes(engine) || !strategies.includes(strategy)) throw new Error("PAIR_INVALID");
  const options = checkpoint ? " --resume .local/focused.json " + checkpoint : "";
  const flags = engine === "python" ? "-E -S -B" : "-E -s -B";
  return [
    "$resultDir = Join-Path .local ('refund-' + [guid]::NewGuid().ToString('N'))",
    "Write-Output $resultDir",
    `& $py ${flags} -m integrations.openjiuwen.refund_pair .local/${pairName(pin)} ${pin} --engine ${engine} --strategy ${strategy} --out $resultDir${options}`,
  ].join("\n");
}
