import { digest, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { investigationSchema, type AgentInvestigation, type Snapshot } from "./competitionAgentApi";

export const readbackDiffers = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND";
const success = "CONTRACT_SATISFIED_IN_RUN";
type Label = (zh: string, en: string) => string;

export function amountInReport(value: unknown, currency: unknown, label: Label) {
  if (typeof value !== "number" || !Number.isSafeInteger(value)
      || typeof currency !== "string" || !/^[A-Z]{3}$/.test(currency)) return;
  if (currency !== "CNY") return label(`${value} ${currency} 最小单位`, `${value} ${currency} minor units`);
  // Division by 100 loses a cent for some safe integers.
  const digits = Math.abs(value).toString().padStart(3, "0");
  return `${value < 0 ? "-" : ""}${digits.slice(0, -2)}.${digits.slice(-2)} CNY`;
}

export function receiptAmount(receipt: unknown, label: Label) {
  return record(receipt) ? amountInReport(receipt.amount_minor, receipt.currency, label) : undefined;
}

export function refundReviewNote(snapshot: Snapshot | undefined, label: Label) {
  if (!snapshot) return;
  const notes = [];
  if (snapshot.receipts.length > 1) notes.push(label(
    "请逐张核对收据。收据数不能证明退款次数，请勿重试。",
    "Check each receipt. Receipt count cannot establish how many refunds occurred. Do not retry."));
  const unsafe = (value: unknown) => typeof value === "number" && !Number.isSafeInteger(value);
  if (unsafe(snapshot.order?.refunded_minor) || snapshot.receipts.some(r => record(r) && unsafe(r.amount_minor))) {
    notes.push(label("网页无法精确显示该金额，请用离线核验器核对原件。",
      "The page cannot display this amount exactly. Check the original file with the offline verifier."));
  }
  return notes.join(" ");
}

// Display the round recorded in this file. The independent verifier checks its bytes and business outcome.
function recordedSnapshot(report: AgentInvestigation, domain: "order" | "ops", operation: string) {
  const { session } = report;
  if (!Array.isArray(session.candidates) || !Array.isArray(session.rounds) || !Array.isArray(session.events)) return;
  const candidates = session.candidates.filter(c => c?.candidate === domain);
  const rounds = session.rounds.filter(r => r?.domain === domain);
  const writes = session.events.filter(e => e?.kind === "WRITE_INTENT" && e.origin === "controller"
    && e.data?.action_id === operation);
  if (candidates.length !== 1 || rounds.length !== 1 || writes.length !== 1) return;
  const [contract] = candidates, [round] = rounds, [write] = writes;
  const after = round.after;
  if (contract.effect?.operation_id !== operation || !digest.test(contract.sha256)
      || write.data.contract_sha256 !== contract.sha256 || round.outcome?.contract_outcome !== success
      || !Array.isArray(after?.receipts) || after.receipts.length !== 1) return;
  const receipt = after.receipts[0];
  if (!record(receipt) || receipt.operation_id !== operation) return;
  if (domain === "order") {
    const order = after.order;
    if (!order || !order.order_id || order.order_id !== contract.effect.order_id || receipt.order_id !== order.order_id
        || receipt.amount_minor !== order.refunded_minor || receipt.currency !== order.currency
        || receipt.amount_minor !== contract.effect.amount_minor || receipt.currency !== contract.effect.currency
        || receipt.committed_revision !== order.revision) return;
  } else if (after.config?.operation_id !== operation || receipt.release !== after.config.release
      || receipt.revision !== after.config.revision) return;

  const index = session.events.indexOf(write);
  const tool = session.events[index + 1], readback = session.events[index + 2], answer = session.events[index + 3];
  const value = answer?.data?.value;
  const refund = domain === "order";
  if (write.seq !== index + 1 || tool?.seq !== index + 2 || tool.origin !== "tool"
      || tool.kind !== (refund ? "UNKNOWN_OBSERVED" : "OPS_EFFECT") || tool.data?.action_id !== operation
      || tool.data.status !== (refund ? "UNKNOWN_OUTCOME" : "RETURNED")
      || readback?.seq !== index + 3 || readback.kind !== "AUTHORITY_READBACK" || readback.origin !== "authority"
      || readback.data?.domain !== domain || !digest.test(readback.data.after_sha256 ?? "")
      || answer?.seq !== index + 4 || answer.kind !== "VERIFIED_FEEDBACK" || answer.origin !== "oracle"
      || !record(value) || value.domain !== domain || value.session_id !== session.session_id
      || value.contract_outcome !== success || value.contract_sha256 !== contract.sha256
      || value.after_sha256 !== readback.data.after_sha256 || !digest.test(round.feedback?.sha256)
      || canonicalJson(answer.data) !== canonicalJson(round.feedback)) return;
  return after;
}

function refundReadback(after: Snapshot, current: Snapshot | undefined, label: Label) {
  const history = amountInReport(after.order?.refunded_minor, after.order?.currency, label);
  if (!history) return;
  if (!current) return { history };
  const order = current.order;
  const receipt = current.receipts.length === 1 ? current.receipts[0] : undefined;
  const differs = (amount: unknown, currency: unknown) => amountInReport(amount, currency, label) !== undefined
    && (amount !== after.order?.refunded_minor || currency !== after.order?.currency);
  const changed = [];
  if (order && differs(order.refunded_minor, order.currency)) changed.push(label("订单", "Order"));
  if (record(receipt) && differs(receipt.amount_minor, receipt.currency)) changed.push(label("收据", "Receipt"));
  if (!changed.length) return { history };
  const difference = label("与执行时的退款金额或币种不符", "Amount or currency differs from execution")
    + " · " + changed.join(" / ");
  return { history, difference };
}

export function executionReadback(report: AgentInvestigation, domain: AgentInvestigation["summary"]["domains"][number],
  current: Snapshot | undefined, label: Label) {
  if (report.schema !== investigationSchema || !domain.operation || (domain.domain !== "ops" && domain.domain !== "order")) return;
  try {
    const after = recordedSnapshot(report, domain.domain, domain.operation);
    if (!after) return;
    if (domain.domain === "order") return refundReadback(after, domain.gaps.includes(readbackDiffers) ? current : undefined, label);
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
