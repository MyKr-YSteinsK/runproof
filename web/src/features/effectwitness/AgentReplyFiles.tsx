import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { comparisonCommand, type Recheck } from "./seriesCommand";
import type { SeriesRow } from "./seriesModel";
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

export function AgentReplyFiles({ opened, row, result }: { opened: OpenSeries; row: SeriesRow; result: AgentComparison }) {
  const [mode, setMode] = useState<Recheck>("comparison");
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
    <section className="ar-recheck">
      <h3>{t("用终端从原件重算", "Recompute from originals in the terminal")}</h3>
      <label>{t("复核方式", "Recheck method")}
        <select value={mode} onChange={event => setMode(event.target.value as Recheck)}>
          <option value="comparison">{t("核对整份对照", "Check the comparison")}</option>
          <option value="separate">{t("逐份核对回复", "Check the separate replies")}</option>
          {result.reports.map(reply => <option key={reply.source} value={reply.source}>
            {t("恢复原始回复", "Recover reply")} · {sourceLabel(reply.source, zh)}</option>)}
        </select>
      </label>
      <p>{t("在项目根目录或完整包的 app 目录打开 PowerShell，将 $py 设为已安装的 Python 路径。按提示先提供整组原件，",
        "Open PowerShell at the project root or the complete package’s app folder. Set $py to your installed Python executable. Supply the kit, ")}
        {mode === "separate" ? t("再依次提供各路回复。", "then each reply in the indicated order.")
          : mode === "comparison" ? t("再提供本笔对照。", "then the comparison.")
            : t("再提供本笔对照和 .local 目录下的新文件路径。", "then the comparison and a new file path under .local.")}</p>
      <CopyVerificationCommand label={t} key={locale + mode + result.sha256}
        copyLabel={t("复制独立复核命令", "Copy independent check")} previewAfterButton
        command={comparisonCommand(opened, row, locale, result, mode)} />
      <p>{t("退出码 2 表示仍有待办。3 表示材料或操作被拒绝。0 表示没有待办。均不授权重试。",
        "Exit 2 means holds remain. Exit 3 means rejection. Exit 0 means no holds. None authorizes a retry.")}</p>
    </section>
  </details>;
}
