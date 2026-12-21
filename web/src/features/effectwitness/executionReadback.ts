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

// Compare the entire record, including fields omitted from the handoff. Never infer
// a duplicate from two numbers which may have rounded to the same browser value.
function comparable(value: unknown): boolean {
  if (typeof value === "number") return Number.isSafeInteger(value);
  if (value && typeof value === "object") return Object.values(value).every(comparable);
  return true;
}

function addPosition(groups: Map<string, number[]>, key: string, position: number) {
  const group = groups.get(key);
  if (group) group.push(position);
  else groups.set(key, [position]);
}

function receiptVariants(items: unknown[], positions: number[], label: Label) {
  const variants = new Map<string, number[]>();
  try {
    for (const i of positions) {
      const item = items[i - 1];
      if (!comparable(item)) return;
      addPosition(variants, canonicalJson(item), i);
    }
    const changed: string[] = [];
    if (variants.size > 1) {
      const fields = {
        order_id: label("订单编号", "Order ID"), status: label("状态", "Status"),
        amount_minor: label("退款金额", "Refund amount"), currency: label("币种", "Currency"),
        committed_revision: label("修订号", "Revision"), operation_id: label("操作编号", "Operation ID"),
      };
      const records = Array.from(variants.values(), rows => items[rows[0] - 1]);
      for (const [key, name] of Object.entries(fields)) {
        const values = records.map(item => record(item) && key in item ? canonicalJson(item[key]) : undefined);
        if (new Set(values).size > 1) changed.push(name);
      }
    }
    return { variants, fields: changed };
  } catch {
    // An excessively nested record must not hide the original warning.
    return;
  }
}

export function refundReceiptPositions(items: unknown[], label: Label) {
  const groups = new Map<string, number[]>(), missing: number[] = [], singles: number[] = [];
  items.forEach((item, i) => {
    const id = record(item) && item.receipt_id;
    if (typeof id !== "string" || !id.trim()) missing.push(i + 1);
    else addPosition(groups, id, i + 1);
  });
  if (items.length < 2 && !missing.length) return;
  const notes = [label("原读回中的收据位置", "Receipt positions in the original readback")];
  const add = (name: string, indices: number[]) => notes.push(name + " " + indices.map(i => "#" + i).join(", "));
  for (const group of groups.values()) {
    if (group.length === 1) {
      singles.push(group[0]);
      continue;
    }
    const compared = receiptVariants(items, group, label);
    if (!compared) {
      add(label("同号，请离线核对内容", "Same ID, check contents offline"), group);
      continue;
    }
    const { variants, fields } = compared;
    if (variants.size > 1) {
      add(label("同号但内容冲突", "Same ID, conflicting records"), group);
      notes.push(fields.length ? label("差异字段", "Receipt fields differ") + " · " + fields.join(" / ")
        : label("其他字段不同，请核对原件。", "Other receipt fields differ. Check the original file."));
    }
    for (const rows of variants.values()) {
      if (rows.length > 1) add(label("同号且内容相同", "Same ID, matching records"), rows);
    }
  }
  if (singles.length) add(label("编号仅出现一次", "IDs seen once"), singles);
  if (missing.length) add(label("缺少编号", "Missing ID"), missing);
  return notes.join(" · ");
}

export function refundReviewNote(snapshot: Snapshot | undefined, label: Label) {
  if (!snapshot) return;
  const notes = [];
  const positions = refundReceiptPositions(snapshot.receipts, label);
  if (positions) notes.push(positions);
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

// Each side can move independently, or both can point to the same unrelated order.
// Describe field names only. Do not copy business identifiers into the handoff.
function refundRecordNotes(before: Record<string, unknown>, now: Record<string, unknown>,
  receipt: boolean, label: Label) {
  const fields = [
    ["order_id", label("订单编号", "Order ID")],
    ["status", label("状态", "Status")],
    receipt ? ["committed_revision", label("提交修订号", "Committed revision")] : ["revision", label("修订号", "Revision")],
  ];
  if (receipt) fields.push(["receipt_id", label("收据编号", "Receipt ID")]);
  const changed = [], unknown = [], notes = [];
  for (const [key, name] of fields) {
    const valid = (value: unknown) => key === "revision" || key === "committed_revision"
      ? typeof value === "number" && Number.isSafeInteger(value) && value >= 0
      : typeof value === "string" && !!value.trim();
    if (!valid(before[key]) || !valid(now[key])) unknown.push(name);
    else if (before[key] !== now[key]) changed.push(name);
  }
  if (changed.length) notes.push((receipt ? label("收据与执行时不同", "Receipt differs from execution")
    : label("订单与执行时不同", "Order differs from execution")) + " · " + changed.join(" / "));
  if (unknown.length) notes.push((receipt ? label("收据无法核对", "Cannot compare receipt")
    : label("订单无法核对", "Cannot compare order")) + " · " + unknown.join(" / "));
  return notes;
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
  const notes = [];
  if (changed.length) notes.push(label("与执行时的退款金额或币种不符", "Amount or currency differs from execution")
    + " · " + changed.join(" / "));
  const original = after.receipts[0];
  if (order && after.order && record(receipt) && record(original) && receipt.operation_id === original.operation_id) {
    notes.push(...refundRecordNotes(after.order, order, false, label),
      ...refundRecordNotes(original, receipt, true, label));
  }
  return { history, difference: notes.join(" · ") || undefined };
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
