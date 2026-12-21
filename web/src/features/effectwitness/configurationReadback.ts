import { digest, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { investigationSchema, type AgentInvestigation, type Snapshot } from "./competitionAgentApi";

export const readbackDiffers = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND";
const success = "CONTRACT_SATISFIED_IN_RUN";

// Display the round recorded in this file. The independent verifier checks its bytes and business outcome.
function recordedConfiguration(report: AgentInvestigation, operation: string) {
  const { session } = report;
  if (!Array.isArray(session.candidates) || !Array.isArray(session.rounds) || !Array.isArray(session.events)) return;
  const candidates = session.candidates.filter(c => c?.candidate === "ops");
  const rounds = session.rounds.filter(r => r?.domain === "ops");
  const writes = session.events.filter(e => e?.kind === "WRITE_INTENT" && e.origin === "controller"
    && e.data?.action_id === operation);
  if (candidates.length !== 1 || rounds.length !== 1 || writes.length !== 1) return;
  const [contract] = candidates, [round] = rounds, [write] = writes;
  const after = round.after;
  if (contract.effect?.operation_id !== operation || !digest.test(contract.sha256)
      || write.data.contract_sha256 !== contract.sha256 || round.outcome?.contract_outcome !== success
      || after?.config?.operation_id !== operation || !Array.isArray(after.receipts)
      || after.receipts.length !== 1 || !record(after.receipts[0]) || after.receipts[0].operation_id !== operation
      || after.receipts[0].release !== after.config.release || after.receipts[0].revision !== after.config.revision) return;

  const index = session.events.indexOf(write);
  const tool = session.events[index + 1], readback = session.events[index + 2], answer = session.events[index + 3];
  const value = answer?.data?.value;
  if (write.seq !== index + 1 || tool?.seq !== index + 2 || tool.kind !== "OPS_EFFECT" || tool.origin !== "tool"
      || tool.data?.action_id !== operation || tool.data.status !== "RETURNED"
      || readback?.seq !== index + 3 || readback.kind !== "AUTHORITY_READBACK" || readback.origin !== "authority"
      || readback.data?.domain !== "ops" || !digest.test(readback.data.after_sha256 ?? "")
      || answer?.seq !== index + 4 || answer.kind !== "VERIFIED_FEEDBACK" || answer.origin !== "oracle"
      || !record(value) || value.domain !== "ops" || value.session_id !== session.session_id
      || value.contract_outcome !== success || value.contract_sha256 !== contract.sha256
      || value.after_sha256 !== readback.data.after_sha256 || !digest.test(round.feedback?.sha256)
      || canonicalJson(answer.data) !== canonicalJson(round.feedback)) return;
  return after;
}

export function configurationReadback(report: AgentInvestigation, domain: AgentInvestigation["summary"]["domains"][number],
  current: Snapshot | undefined, label: (zh: string, en: string) => string) {
  if (report.schema !== investigationSchema || domain.domain !== "ops" || !domain.operation) return;
  try {
    const after = recordedConfiguration(report, domain.operation);
    if (!after) return;
    const release = after.config?.release, revision = after.config?.revision;
    if (typeof release !== "string" || !release || typeof revision !== "number"
        || !Number.isSafeInteger(revision) || revision < 0) return;
    const history = [release, label("修订号", "revision") + " " + revision,
      label("收据数", "receipts") + " " + after.receipts.length].join(" · ");
    if (!current || !domain.gaps.includes(readbackDiffers) || !record(current.config)) return { history };

    const state = canonicalJson(after.config) !== canonicalJson(current.config);
    const receipts = canonicalJson(after.receipts) !== canonicalJson(current.receipts);
    if (!state && !receipts) return { history };
    const difference = state && receipts
      ? label("配置状态和收据记录都不同。", "Both configuration state and receipt records differ.")
      : state
        ? label("配置状态不同，收据记录相同。旧收据不能证明原版本仍在使用。",
          "Configuration state differs. Receipt records match. The receipt alone cannot establish the current version.")
        : label("配置状态相同，收据记录不同。", "Configuration state matches, but receipt records differ.");
    return { history, difference };
  } catch {
    // Malformed or excessively nested saved data must not hide the report's original warnings.
    return;
  }
}
