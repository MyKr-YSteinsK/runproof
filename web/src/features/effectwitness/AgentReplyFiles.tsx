import { useI18n } from "../../i18n";
import { downloadEvidence } from "./evidenceDownload";
import type { AgentComparison, RestoredReply, Source } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";

export function sourceLabel(source: Source, zh: boolean) {
  return { direct: zh ? "本机直读" : "Local reader", openjiuwen: "openJiuwen", "pydantic-ai": "Pydantic AI",
    langgraph: "LangGraph", mcp: "MCP · stdio" }[source];
}

export function replyDetail(reply: RestoredReply, zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  if (reply.paused) return reply.acknowledged ? t("已记录接手", "Handoff noted") : t("等待人工", "Paused for review");
  if (reply.paused === false) return t("未中断", "No pause");
  if (reply.connections === 2) return t("已重连", "Reconnected");
  if (reply.connections === 1) return t("连接一次", "One connection");
  return reply.source === "direct" ? t("本地命令", "Local CLI") : t("调用一次工具", "One tool call");
}

export function AgentReplyFiles({ opened, result }: { opened: OpenSeries; result: AgentComparison }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const files = [
    { name: "kit", label: t("整组原件", "Complete kit"), data: opened },
    { name: "comparison", label: t("本笔对照", "Comparison"), data: result },
    ...result.reports.map(r => ({ name: "brief-" + r.source, label: sourceLabel(r.source, zh), data: r })),
  ];
  return <details className="ar-files">
    <summary>{t("下载对照、原件与各路回复", "Download the comparison, kit and individual replies")}</summary>
    <p>{t("整组原件含其他请求的材料。对照只含本笔详情和整组计数。请分别保管文件和 SHA-256 指纹。",
      "The kit includes other requests. The comparison contains the selected details and group counts. Keep each SHA-256 separately.")}</p>
    {files.map(({ name, label, data }) => <div key={name}>
      <button type="button" data-export={name} onClick={() =>
        downloadEvidence(data.file, "runproof-" + name + "-" + data.sha256.slice(0, 12) + ".json")}>
        {t("下载", "Save")} {label}</button>
      <code>{data.sha256}</code>
    </div>)}
  </details>;
}
