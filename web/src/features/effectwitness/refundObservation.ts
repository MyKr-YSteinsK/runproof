import { digest, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { investigationSchema, type AgentEvent, type AgentInvestigation } from "./competitionAgentApi";

type Label = (zh: string, en: string) => string;

function isDigest(value: unknown): value is string {
  return typeof value === "string" && digest.test(value);
}

// Describe the saved first round only. A later investigation snapshot cannot fill any of these slots.
export function refundObservation(report: AgentInvestigation, operation: string, label: Label) {
  const { events, session_id } = report.session;
  if (report.schema !== investigationSchema || !Array.isArray(events)) return;
  const write = events.find(e => e?.kind === "WRITE_INTENT" && e.origin === "controller"
    && e.data?.action_id === operation);
  if (!write || !Number.isSafeInteger(write.seq) || write.seq < 1 || events[write.seq - 1] !== write) return;

  function next(previous: AgentEvent | undefined, kind: string, origin: string) {
    if (!previous) return;
    const event = events[previous.seq];
    if (event?.kind === kind && event.origin === origin && event.seq === previous.seq + 1 && event.data) return event;
  }
  const tool = next(write, "UNKNOWN_OBSERVED", "tool");
  const unknown = tool?.data.action_id === operation && tool.data.status === "UNKNOWN_OUTCOME" ? tool : undefined;
  const query = next(unknown, "AUTHORITY_READBACK", "authority");
  const lookup = query?.data.domain === "order" && isDigest(query.data.after_sha256) ? query : undefined;
  const answer = next(lookup, "VERIFIED_FEEDBACK", "oracle");
  const value = answer?.data.value;
  const feedback = record(value) && value.domain === "order" && value.session_id === session_id
    && isDigest(write.data.contract_sha256)
    && value.after_sha256 === lookup?.data.after_sha256 && value.contract_sha256 === write.data.contract_sha256
    && isDigest(answer?.data.sha256) ? answer : undefined;
  const replan = next(feedback, "AGENT_REPLAN", "agent");
  const seen = next(replan, "AGENT_OBSERVATION", "agent");
  const observation = seen?.data.step === 2 ? seen : undefined;

  const steps = [
    { event: unknown, title: label("退款响应未知", "Unknown refund outcome") },
    { event: lookup, title: label("独立读回", "Authority readback") },
    { event: feedback, title: label("已核验退款反馈", "Verified refund feedback") },
    { event: replan, title: label("开始重新规划", "Replanning started") },
    { event: observation, title: label("下一次 Agent 观察", "Next Agent observation") },
  ].map(({ event, title }) => ({
    event, text: title + " " + (event ? "#" + event.seq : label("未见对应记录", "not found")),
  }));
  const path = steps.map(step => step.text).join(" · ");
  let conclusion = label("无法确认 Agent 收到了退款反馈。暂停写入，转人工核查。",
    "Cannot confirm what the Agent received. Pause writes for manual review.");
  if (observation && feedback) {
    try {
      const matches = replan?.data.input_feedback_sha256 === feedback.data.sha256 && record(observation.data.feedback)
        && canonicalJson(observation.data.feedback) === canonicalJson(feedback.data);
      conclusion = matches
        ? label("下一次观察与退款反馈相符。", "The next observation matches the refund feedback.")
        : label("下一次观察与退款反馈不符。暂停写入，转人工核查。",
          "The next observation differs from the refund feedback. Pause writes for manual review.");
    } catch (error) {
      // An excessively nested attachment cannot establish a match. Keep the other evidence visible.
      if (!(error instanceof RangeError)) throw error;
    }
  }
  const warning = label("事后收据不能证明当时收到了反馈，也不授权重发退款。",
    "A later receipt cannot prove earlier feedback delivery or authorize a retry.");
  return { steps, path, conclusion, warning };
}
