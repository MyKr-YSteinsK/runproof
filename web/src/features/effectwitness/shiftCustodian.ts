import type { Label } from "./inquiryTicket";

export const needLabels = {
  state: ["事务结果", "Transaction outcome"],
  receipts: ["本笔匹配的回执", "Receipt for this request"],
  original: ["登记原件", "Registered original"],
} as const;

export type EvidenceNeed = { kind: keyof typeof needLabels; at: string[] };

export function custodianNote({
  name, slot, need, domain, ticketPin, orderPin, originalPin,
}: {
  name: string; slot: number; need: EvidenceNeed; domain: "refund" | "config";
  ticketPin: string; orderPin: string; originalPin: string | null;
}, l: Label) {
  const contact = need.kind === "original" ? "handoff"
    : need.kind === "receipts" && domain === "refund" ? "ledger" : "system";
  const role = contact === "handoff" ? l("交班人或原件保管人", "Sender or original file custodian")
    : contact === "ledger" ? l("账务人员", "Accounting")
      : l("业务系统负责人", "Business system owner");
  const task = {
    state: l("请按工单里的请求号和对象，只读查找事务结束记录。",
      "Use the request ID and target in the ticket to find the final transaction record by read-only lookup."),
    receipts: domain === "refund" ? l("请核对请求号、订单和金额，提供属于这笔退款的账务回执。",
      "Check the request ID, order and amount, then provide the accounting receipt for this refund.")
      : l("请核对保存请求号、对象和版本，提供这次保存的回执。",
        "Check the save request ID, target and version, then provide the receipt for this save."),
    original: l("请按登记原件的指纹找回原始导出文件。",
      "Find the original export matching the registered file digest."),
  }[need.kind];
  const [zh, en] = needLabels[need.kind];
  const material = l(zh, en);
  const text = [
    l("请补交", "Please provide") + " · " + material + " · " + role,
    name + " · " + l("工单 ", "Ticket ") + slot + " · " + need.at.join(" / "),
    task,
    l("旧工单 SHA-256 ", "Earlier ticket SHA-256 ") + ticketPin,
    ...(need.kind === "original" ? [l("登记原件 SHA-256 ", "Registered original SHA-256 ") + originalPin] : []),
    l("索取单 SHA-256 ", "Request SHA-256 ") + orderPin,
    l("请将材料交给获授权的修订人。回传修订工单时，请另行提供它的指纹。",
      "Give the evidence to the authorized ticket maintainer. Share the revised ticket digest separately when returning it."),
  ].join("\n");
  return { contact, role, material, text };
}
