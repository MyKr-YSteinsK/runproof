export const batchEvidenceGuidance = {
  "zh-CN": {
    pause: "保留原请求并暂停相关写入。",
    followUp: {
      readback: "缺少读回。请向原数据维护者取得这笔请求的只读快照或读回原件。",
      witness: "请取得同一原会话的 Witness 和可信指纹。",
      investigation: "请取得这笔原请求的调查 JSON 和可信指纹。",
      source: "请在与原证据匹配的 RunProof 源码版本中重核。",
      conflict: "有互相矛盾的证据。保留两份材料，请业务维护者核对原回执和历史。",
      review: "请用原登记及原件在终端重核，再由业务维护者确认缺口。",
    },
  },
  "en-US": {
    pause: "Keep the original request and pause related writes.",
    followUp: {
      readback: "Readback is missing. Ask the data owner for a read-only snapshot or the original readback for this request.",
      witness: "Obtain the original Witness and trusted fingerprint for this session.",
      investigation: "Obtain the original investigation JSON and its trusted fingerprint for this request.",
      source: "Recheck the original evidence with the matching RunProof source version.",
      conflict: "The evidence conflicts. Keep both copies and ask the maintainer to check the original receipt and history.",
      review: "Recheck the original registration and files in the terminal, then ask the maintainer to review the gap.",
    },
  },
} as const;
