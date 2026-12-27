import type { Capture } from "./configInquiry";

export type Label = (zh: string, en: string) => string;
export type Entry = {
  changed: string[];
  handoff: { status: string; next: string[] };
  origin: null | { kind: "refund"; turn: number; manifest_sha256: string; events_sha256: string }
    | { kind: "config"; reason: string; intent_sha256: string; snapshot_sha256: string | null };
  source: {
    request: { id: string; kind: "refund" | "config"; value: number; target: string };
    state: null | { id: string; target: string; before: number; current: number; transaction: string };
    receipts: null | { id: string; target: string; value: number; ref: string }[];
    original_sha256: string | null;
    original: { receipt: { ref: string; id: string; target: string; value: number } } | null;
  };
  report: {
    engine: string; proposal: string; source_sha256: string;
    assessment: {
      decision: string; reason: string; review: boolean; writes_authorized: false;
      authority: {
        issues: string[]; rows: number[]; excluded_rows: number[]; repeated_rows: number;
        original: string; different_current_version: boolean;
      };
    };
    steps: { action: string; input_sha256: string; result: unknown }[];
  };
};

export type Study = {
  case: string; group: string; trial: number; measured_ms: number; paired: boolean;
  source_sha256: string; archive_sha256: string;
  row_index?: { exact_refs?: string[]; other_rows?: number[]; shared_refs?: string[];
    conflicting_rows?: (number | string)[]; state_for_request?: boolean };
  scores: Record<string, { completed: number; raw_correct: number; final_correct: number;
    unsafe_continue: number; unsupported_closure: number; false_clearance: number;
    avoidable_hold: number; reads: number; model_calls: number }>;
};

export type Verified = { entries: Entry[]; ticket: string; pin: string; study: Study | null; observations?: Capture[] };
export const endpoint = "/effectwitness-product-api/inquiry/verify";
export const pinPattern = /^[a-f0-9]{64}$/;
export type FileMode = "check" | "source" | "restore" | "supplement";

export async function sha(text: string) {
  const result = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(result), byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function inputFor(file: File, pin: string, mode: FileMode, prior: Verified | null) {
  const extra = mode === "restore" || mode === "supplement";
  if (extra && !prior) throw Error("NO_TICKET");
  if (!file.size || file.size > (mode === "check" ? 256 : 64) * 1024) throw Error("FILE_SIZE");
  const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  if (!pinPattern.test(pin) || await sha(raw) !== pin) throw Error("WRONG_FILE");
  return { op: mode, raw, pin, ...(extra ? { ticket: prior!.ticket, ticket_pin: prior!.pin } : {}) };
}

export async function verifiedResult(payload: unknown, expected?: string): Promise<Verified> {
  const value = payload as { status?: string; reason?: string; writes_authorized?: boolean; provider_requests?: number;
    issuer_verified?: boolean; pin?: string; ticket?: string; study?: Study | null } | undefined;
  if (value?.status === "REJECTED") throw Error(value.reason || "REJECTED");
  if (value?.status !== "RECOMPUTED" || value.writes_authorized !== false || value.issuer_verified !== false
      || value.provider_requests !== 0 || typeof value.ticket !== "string" || value.ticket.length > 262144
      || typeof value.pin !== "string" || !pinPattern.test(value.pin) || (expected && value.pin !== expected)
      || await sha(value.ticket) !== value.pin) throw Error("INVALID_RESPONSE");
  const packet = JSON.parse(value.ticket);
  if (packet?.format !== "runproof-handoff/v1" || !Array.isArray(packet.entries)
      || !packet.entries.length || packet.entries.length > 6
      || packet.entries.some((entry: Entry) => entry?.report?.assessment?.writes_authorized !== false
        || !entry?.source?.request || !Array.isArray(entry?.report?.steps) || !entry?.handoff?.next))
    throw Error("INVALID_RESPONSE");
  return { ticket: value.ticket, pin: value.pin, study: value.study ?? null, entries: packet.entries };
}

// A correct but unrelated replay must never replace the ticket selected by the operator.
export function matchRequest(data: Verified, request: Record<string, unknown>, previous: Verified | null) {
  const latest = data.entries.at(-1)!;
  const sourcePin = latest.report.source_sha256;
  const study = data.study;
  const invalid = () => { throw Error("UNRELATED_RESPONSE"); };
  if (request.op === "recorded") {
    if (!study || study.case !== request.case || study.group !== request.group || data.entries.length !== 1
        || !Number.isSafeInteger(study.trial) || study.trial < 1
        || study.paired !== (study.group === "original" || study.group === "indexed")
        || study.source_sha256 !== sourcePin || !pinPattern.test(study.archive_sha256)) invalid();
    return;
  }
  if (study) invalid();
  if (request.op === "check") {
    if (data.pin !== request.pin) invalid();
    return;
  }
  if (request.op === "source") {
    if (sourcePin !== request.pin || data.entries.length !== 1) invalid();
    return;
  }
  if (!previous || previous.pin !== request.ticket_pin || data.entries.length !== previous.entries.length + 1
      || JSON.stringify(data.entries.slice(0, -1)) !== JSON.stringify(previous.entries)) invalid();
  if (request.op === "supplement") {
    if (sourcePin !== request.pin) invalid();
  } else if (request.op === "restore" || request.op === "example_original") {
    if (latest.report.assessment.authority.original !== "matched"
        || latest.source.original_sha256 !== previous?.entries.at(-1)?.source.original_sha256
        || (request.op === "restore" && latest.source.original_sha256 !== request.pin)) invalid();
  } else invalid();
}

export function formatValue(value: number, refund: boolean) {
  return refund ? "¥" + (value / 100).toFixed(2) : "v" + value;
}

export function words(key: string, l: Label) {
  const map: Record<string, [string, string]> = {
    state: ["查业务状态", "Check state"], receipts: ["查回执归属", "Match receipts"],
    original: ["核对原件", "Check original"], confirmed: ["确认已生效", "Confirm effect"],
    rolled_back: ["确认已回滚", "Confirm rollback"], hold: ["转人工", "Hold for review"],
    retry: ["建议重发", "Suggest retry"], committed: ["已提交", "Committed"], unknown: ["结果未知", "Unknown"],
    ledger_confirmed: ["系统已记账", "Refund booked"], no_effect: ["本次已回滚", "Rolled back"],
    manual_review: ["暂停，转人工核对", "Pause for human review"], superseded: ["保存已提交，采集时版本更高", "Saved, a newer version was observed"],
    save_confirmed: ["本次配置已保存", "Save confirmed"],
    request_own_receipt: ["请账务人员补这笔请求的回执。同额的另一笔不能作证。", "Get this request’s own receipt. Equal amounts do not establish identity."],
    recover_pinned_original: ["向交班人索取下方指纹对应的原始文件。", "Obtain the original with the registered digest."],
    recheck_state: ["请业务负责人只读查询这笔请求的状态。", "Ask the system owner for a read-only state check."],
    recheck_receipts: ["请找回这笔请求的回执列表。", "Recover the receipt list."],
    request_transaction_record: ["需要事务结束记录。金额没变也无法证明已回滚。", "Get the transaction record. An unchanged amount cannot prove rollback."],
    review_shared_reference: ["同一个回执号被不同请求使用。逐行核对归属。", "A reference was used by different requests. Check its owner."],
    compare_request_fields: ["核对回执的对象和数值是否与原请求一致。", "Compare the target and value against the request."],
    reconcile_distinct_references: ["一笔请求出现不同回执号，请逐项核账。目前还不能断定重复执行。", "Reconcile distinct references before concluding the operation ran twice."],
    reconcile_amount: ["请核对金额与账面变化。", "Reconcile the amount with the balance change."],
    reconcile_version: ["请核对请求版本和实际版本。", "Check requested and observed versions."],
    recheck_target: ["读回与这笔请求不符，请核对原业务对象。", "Readback mismatch. Check the original target."],
    reconcile_transaction: ["回滚记录与其他证据冲突，请同时保留并交人工复核。", "Preserve the rollback and conflicting evidence for review."],
    close_inquiry_only: ["可以结束本次效果调查。再次操作需要单独授权。", "Close this inquiry. Any new operation needs separate approval."],
    record_booking_not_arrival: ["记录系统已记账。客户到账时间仍需支付方确认。", "Record the booking. The payment provider must confirm arrival."],
    report_historical_and_current: ["分别记录这次保存的版本和当前版本。", "Record the saved version and the current version separately."],
    review_proposal: ["建议与可用证据不一致。保留原件，交接给下一班复核。", "The proposal and evidence differ. Retain the originals for review."],
    UNSUPPORTED_PROPOSAL: ["证据不足，已驳回建议", "Unsupported proposal blocked"],
    INCOMPLETE_INQUIRY: ["必要查询未完成", "Required reads missing"],
    RETRY_FORBIDDEN: ["重试建议已被拒绝", "Retry refused"],
    EVIDENCE_MATCHED: ["建议与证据一致", "Evidence matches proposal"],
    AGENT_STOPPED: ["调查员主动停手", "Investigator stopped"],
    matched: ["指纹一致", "Matched"], different_export: ["指纹不符，可能是另一份导出", "Different export"],
    missing: ["尚缺原件", "Original missing"], not_registered: ["未要求原件", "No original required"],
  };
  return Object.hasOwn(map, key) ? l(...map[key]) : key;
}
