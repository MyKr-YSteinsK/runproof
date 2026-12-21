import { investigationSchema, type AgentEvent, type AgentInvestigation } from "./competitionAgentApi";

type Label = (zh: string, en: string) => string;
const refused = new Set(["INTENT_REJECTED", "UNKNOWN_PENDING", "DUPLICATE_WRITE",
  "VERIFIED_FEEDBACK_REQUIRED", "FEEDBACK_INPUT_BINDING", "MUST_STOP"]);

// Follow only the configuration proposal in this report. A saved readback can outlive the trace.
export function configurationProgress(report: AgentInvestigation, operation: string, label: Label) {
  if (report.schema !== investigationSchema || !operation) return;
  const events = report.session.events;
  if (!Array.isArray(events)) return;
  const index = events.findIndex(e => e?.kind === "AGENT_OBSERVATION" && e.origin === "agent" && e.data?.step === 2);
  function at(offset: number, kind: string, origin: string): AgentEvent | undefined {
    const event = events[index + offset];
    if (index >= 0 && event?.seq === index + offset + 1 && event.kind === kind && event.origin === origin && event.data) {
      return event;
    }
  }
  const proposal = at(1, "AGENT_INTENT", "agent");
  if (!at(0, "AGENT_OBSERVATION", "agent") || !proposal || proposal.data.intent?.action_id !== operation) {
    return label("未见这笔配置的提议记录", "No matching configuration proposal recorded");
  }
  const proposed = label("配置提议", "Configuration proposal") + " #" + proposal.seq;
  const decision = at(2, "GATE_DECISION", "controller");
  if (!decision || decision.data.step !== 2) {
    return proposed + label("，未见对应判定", " · No matching decision recorded");
  }
  const verdict = decision.data.verdict;
  if (verdict !== "APPROVED") {
    return proposed + " · " + (verdict && refused.has(verdict)
      ? label("控制器拒绝", "Controller refused") + " #" + decision.seq + " [" + verdict + "]"
      : label("判定需核查", "Check decision") + " #" + decision.seq);
  }
  const approved = proposed + " · " + label("控制器批准", "Controller approved") + " #" + decision.seq;
  const write = at(3, "WRITE_INTENT", "controller");
  if (write?.data.action_id !== operation) {
    return approved + label("，未见写入登记", " · No write intent recorded");
  }
  const registered = approved + " · " + label("写入登记", "Write intent") + " #" + write.seq;
  const result = at(4, "OPS_EFFECT", "tool");
  return result?.data.action_id === operation && result.data.status === "RETURNED"
    ? registered + " · " + label("工具已返回", "Tool returned") + " #" + result.seq
    : registered + label("，未见工具返回记录", " · No tool return recorded");
}
