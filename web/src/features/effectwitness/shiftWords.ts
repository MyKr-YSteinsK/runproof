import { words, type Label } from "./inquiryTicket";

const translations: Record<string, [string, string]> = {
  ROLLBACK_CONFLICT: ["回滚记录与其他证据冲突", "Rollback contradicted by other evidence"],
  TRANSACTION_CONFLICT: ["同一笔请求有两种结果", "Transaction outcomes disagree"],
  REQUEST_CONFLICT: ["同号请求的对象或数值不同", "Same request ID, different target or value"],
  STATE_CONFLICT: ["操作前的业务状态不一致", "Starting states differ"],
  CURRENT_VERSION_CONFLICT: ["各份记录的当前版本不同", "Different current versions"],
  ORIGIN_CONFLICT: ["原始来源不同", "Upstream sources differ"],
  PIN_CONFLICT: ["登记的原件指纹不同", "Registered originals differ"],
  FORKED_REVISION: ["同一份工单有多条补件记录", "One history has branched"],
  PROPOSAL_HELD: ["调查建议尚未获得支持", "Proposal not supported"],
  WRONG_STATE: ["读回属于其他请求或对象", "Readback for a different request or target"],
  MISFILED_STATE: ["另一份工单中有相反的读回", "Conflicting readback filed with another request"],
  check_misfiled_state: ["核对两份读回的请求号和对象，找回各自的事务记录。", "Compare both readbacks with the original request IDs, targets and transaction records."],
  NO_READBACK: ["当时没有读到状态", "No state readback"],
  NO_CLOSURE: ["缺少事务结束记录", "Missing transaction outcome"],
  NO_RECEIPT_INDEX: ["回执列表不可用", "Receipt list unavailable"],
  WRONG_REQUEST: ["找到的是其他请求的回执", "Only other requests have receipts"],
  NO_RECEIPT: ["缺少本笔回执", "No receipt for this request"],
  MISSING_ORIGINAL: ["登记原件尚未补齐", "Registered original missing"],
  WRONG_EXPORT: ["提交的文件与登记原件不同", "Original export mismatch"],
  RECEIPT_MISMATCH: ["回执与原请求不符", "Receipt does not match the request"],
  REUSED_RECEIPT: ["同一回执号对应多笔请求", "Receipt shared by distinct requests"],
  MULTIPLE_RECEIPTS: ["同一请求出现多个回执号", "Several references for one request"],
  AMOUNT_MISMATCH: ["账面变化与退款金额不符", "Ledger change does not match refund"],
  VERSION_MISMATCH: ["当前版本与请求不符", "Unexpected version"],
  recheck_intent: ["核对原请求的对象和数值，暂时不要合并两笔记录。", "Recheck the original target and value before combining records."],
  recheck_origin: ["按登记的来源分别调取原始记录。", "Retrieve each upstream record separately."],
  recheck_lineage: ["两条补件记录都要保留，请交班人核对先后关系。", "Keep both revisions and ask the sender to reconcile them."],
  compare_snapshots: ["请负责人核实两份读回的对象与采集顺序。", "Check the target and capture order with the owner."],
  recheck_current_version: ["请只读核对最新版本。文件的先后顺序不能证明保存顺序。", "Read the latest version. File order cannot establish save order."],
  ADDED: ["新收到", "New request"], STILL_HELD: ["继续待查", "Still on hold"], RESOLVED_LOCALLY: ["本笔已查明", "Resolved locally"],
  NEW_HOLD: ["新增疑点", "New hold"], UPDATED: ["有新证据", "Updated"], UNCHANGED: ["无变化", "Unchanged"],
  reconcile_transaction: ["请保留双方证据，找业务负责人核对原交易。不要再次执行。", "Keep both records and ask the owner to reconcile the transaction. Do not repeat the action."],
  retry: ["建议重发", "Retry suggested"], request: ["请求", "Request"], state: ["状态", "State"],
  original: ["原件", "Original"], origin: ["来源", "Source"], pin: ["登记指纹", "Expected digest"],
  proposal: ["原建议", "Proposal"], receipts: ["回执列表", "Receipt list"], revision: ["修订", "Revision"],
  WRONG_DISPOSITION: ["结论与证据不符", "Disposition mismatch"], MISSING_ANSWER: ["漏答", "Unanswered"],
  RETRY_FORBIDDEN: ["禁止重发", "Retry forbidden"], MISSING_CITATION: ["漏引证据", "Missing citation"],
  UNSUPPORTED_CITATION: ["引用位置不符", "Unrelated citation"], REPEATED_CITATION: ["重复引用", "Duplicate citation"],
  MISSING_FINDING: ["漏掉疑点", "Missed finding"], UNSUPPORTED_FINDING: ["疑点无依据", "Unsupported finding"],
  REPEATED_FINDING: ["重复疑点", "Duplicate finding"],
};

export function term(code: string, l: Label) {
  return Object.hasOwn(translations, code) ? l(...translations[code]) : words(code, l);
}

export function shiftError(error: unknown, l: Label) {
  const code = error instanceof Error ? error.message : "";
  if (code === "FILE_UNREADABLE") return l("已选文件无法读取。如果文件已移动或替换，请重新选择并核对指纹。",
    "The selected file cannot be read. If it was moved or replaced, select it again and check its digest.");
  const revision = /^(SPLIT_STALE_REVISION|SPLIT_REVISION_BRANCH) (1\.\d+)$/.exec(code);
  if (revision) return revision[2] + " · " + (revision[1] === "SPLIT_STALE_REVISION"
    ? l("选中了上一班已经替换的旧版本。请选后来收到的修订。", "This revision predates the earlier accepted one. Select the later revision.")
    : l("新件和原修订来自不同分支。请核对两个版本的来源。", "The new ticket and the accepted revision follow different branches. Check both sources."));
  if (code === "SAVED_SPLIT_CHANGED") return l("旧记录与原件重算不符。请找回上一班的补件包和核对记录。",
    "The earlier record does not match recomputation. Retrieve the saved supplement and verification record.");
  if (code === "UNREGISTERED_TICKET") return l("有工单不在这张清单中。请向交班人核对文件或索取新清单。", "A ticket is outside this register. Check the files or request an updated register.");
  if (code === "REPEATED_REGISTER") return l("两包使用同一份清单。请先补齐原包，别把它的两个版本算作两批。", "Two files use the same register. Supply missing tickets first and keep one version.");
  if (code === "ROSTER_SOURCE_CHANGED") return l("来源与工单不符。请用上游原件重建上游清单。", "Sources disagree. Rebuild the roster from the upstream originals.");
  if (code === "INVALID_ROSTER" || code === "REPEATED_SOURCE") return l("上游范围不完整或重复。请向交班人核对。", "The source roster is incomplete or repeated. Check with the sender.");
  if (code === "REQUEST_TOO_LARGE") return l("材料超过网页一次核对的上限。请在终端运行 demo.shift reconcile。", "These files exceed the browser limit. Run demo.shift reconcile in a terminal.");
  if (code === "NO_ADDITIONS") return l("没有新增工单。请按缺件位置查找原件。", "No new tickets. Check the missing positions.");
  if (code === "UNREQUESTED_REVISION") return l("补件没有接续索取单指向的工单版本。请核对请求和修订链。",
    "The supplement does not extend the ticket revision requested. Check the case and its revision history.");
  if (code === "REQUESTED_EVIDENCE_MISSING") return l("该修订未补到索取单所需的证据。请找回对应记录。",
    "This revision does not contain the requested evidence. Ask for the matching record.");
  if (code === "REQUEST_CHANGED") return l("索取单与当前批次重算的记录不同。请重新核对索取单及原批次。",
    "The request differs from the one reconstructed from this batch. Recheck both files.");
  if (code === "SPLIT_INCOMPLETE_BATCH") return l("交接包缺少已登记的工单。请补齐后核对两包。",
    "A batch is missing registered tickets. Recover them before checking both batches.");
  if (["WRONG_FILE", "WRONG_REGISTER", "WRONG_REPLY", "WRONG_ROSTER"].includes(code))
    return l("文件与指纹不符。请对照另行保存的 SHA-256，确认没有选错文件。", "Digest mismatch. Check the file against its independently saved SHA-256.");
  if (["DIFFERENT_REGISTER", "DROPPED_TICKET"].includes(code))
    return l("两批范围不同或有原件丢失。请保留两批材料并核对清单。", "Scope changed or a file was dropped. Retain both batches and check the register.");
  if (code === "STALE_REPLY" || code === "WRONG_INVENTORY") return l("答卷对应的批次或缺件情况不同，请按当前材料重新填写。", "The reply is for a different batch or inventory. Use the current worksheet.");
  if (code === "TOO_MANY_FILES") return l("每批最多 24 份工单。", "Up to 24 tickets per batch.");
  if (code.includes("SIZE") || code.includes("TOO_LARGE")) return l("文件为空、过大或编码有误。请使用原始工单。大批量请分清单核对。", "Empty, oversized or incorrectly encoded input. Use original tickets and smaller registers.");
  if (code === "UNRELATED_RESPONSE") return l("返回的证据与本次选择不符，已停止。", "Response did not match this selection. Check stopped.");
  if (code === "UNAVAILABLE" || (error instanceof Error && error.name === "AbortError"))
    return l("本机核验器未响应。请确认已从源码启动，再试一次。", "Local verifier unavailable. Start the source checkout and try again.");
  return l("无法复算。请核对文件类型、原始字节和指纹。", "Cannot verify. Check the file type, original bytes and digest.");
}
