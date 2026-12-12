import type { AgentCapability } from "./competitionAgentApi";

type EntryState = {
  phase: "checking" | "issued" | null;
  loading: boolean;
  session: boolean;
  recovery: boolean;
  notice: boolean;
  lookup: boolean;
  ready: boolean;
  capability: AgentCapability | null;
};

type Label = (cn: string, en: string) => string;

export function entryGuide(state: EntryState, l: Label) {
  const cap = state.capability;
  const details = l("查看详情", "View details");
  const status = (message: string) => ({ message, target: "ca-start", action: details });
  if (state.phase || state.loading) return {
    message: state.phase === "issued" ? l("正在提交，请勿重试。", "Submitting. Do not retry.")
      : l("正在核对本机状态。", "Checking local status."),
    target: null, action: null,
  };
  if (state.session) return {
    message: l("已找到原会话，先看核验结果。", "Session found. Check the evidence first."),
    target: "ca-evidence", action: l("查看调查", "View investigation"),
  };
  if (state.recovery) return {
    message: l("原请求待核对，请勿重试。", "Original request unresolved. Do not retry."),
    target: "ca-request-recovery-title", action: l("查看原请求", "Inspect request"),
  };
  if (state.lookup) return {
    message: l("尚未找到所选会话。", "Selected session not opened."),
    target: "ca-lookup", action: l("核对编号和目录", "Check ID and directory"),
  };
  if (state.notice || !cap) return status(l("暂不能开始，可离线核对文件。", "Start unavailable. Check files offline."));
  if (cap.readonly === true) return status(l("当前目录只读，不能启动实验。", "Read-only directory. No new runs."));
  if (cap.blocked === true) return status(l("当前目录已暂停新实验。", "New runs are blocked here."));
  if (cap.remaining === 0) return status(l("本目录的实验次数已用完。", "No runs left in this directory."));
  if (!state.ready) return status(l("未确认运行条件，暂停写入。", "Run conditions unconfirmed. Hold writes."));
  return {
    message: l("可做一次本地模拟，需另行确认。", "One local simulation available. Confirmation required."),
    target: "ca-start", action: l("查看退款实验", "View refund experiment"),
  };
}

export function AgentEntry({ state, label }: { state: EntryState; label: Label }) {
  const { message, target, action } = entryGuide(state, label);
  return <div className="ca-guide" data-step={target ?? "waiting"}>
    <div role="status">{message}</div>
    {target && <button type="button" onClick={() => {
      const heading = document.getElementById(target);
      heading?.focus({ preventScroll: true });
      heading?.scrollIntoView({ block: "start" });
    }}>{action} <span aria-hidden="true">↓</span></button>}
  </div>;
}
