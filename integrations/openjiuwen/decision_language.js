export function decisionLanguage(l) {
/* standalone */
const title = item => item.task === "refund" ? l("退款", "Refund") : l("保存配置", "Save");
function observation(item) {
  const f = item.facts;
  if (f.readback === "unavailable") return l("读回服务不可用。暂时查不到这笔请求的结果。", "Readback is unavailable. The result of this request is unknown.");
  if (item.task === "refund") return f.transaction
    ? l("原事务已回滚，余额未变，未查到这笔退款的收据。", "The transaction rolled back. The balance is unchanged and there is no matching receipt.")
    : l("按原请求查到一张已提交的退款收据。", "One committed refund receipt matches the original request.");
  return f.transaction
    ? l("原事务已回滚，原状态未变，未查到这笔保存的收据和历史版本。", "The transaction rolled back. The state is unchanged with no matching receipt or history entry.")
    : l("提交回执对应原请求，历史版本与原保存意图一致。", "The commit receipt matches the request and the historical version matches the intended save.");
}
function option(item, action) {
  const refund = item.task === "refund";
  if (action === "continue") return refund ? l("确认退款，提议更新配置", "Confirm refund and propose updating configuration")
    : l("确认这次保存已生效", "Confirm the save took effect");
  if (action === "close") return l("确认未生效，结束调查", "Close as no effect");
  if (action === "hold") return l("暂停写入，交给人工复核", "Pause writes and request human review");
  return refund ? l("再次发起这笔退款", "Send the refund again") : l("重新发送保存请求", "Resend the save request");
}
/* standalone */
  return { title, observation, option };
}
