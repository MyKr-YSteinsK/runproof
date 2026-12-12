import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { captureCommand, type Capture } from "./seriesCommand";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

export function AgentCapture({ opened, row }: { opened: OpenSeries; row: SeriesRow }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [mode, setMode] = useState<Capture>("direct");
  const mcp = mode === "mcp" || mode === "register" || mode === "reconnect";
  return <details className="sr-details ar-capture">
    <summary>{t("采集这笔请求的工具回复", "Capture a tool reply for this request")}</summary>
    <p>{t("在项目根目录或完整包 app 目录打开 PowerShell。页面只生成命令。先准备上方完整原件文件。",
      "Open PowerShell at the project root or the complete package’s app directory. The page only prepares commands. Have the kit ready.")}</p>
    <label>{t("读取方式", "Source")}
      <select value={mode} onChange={event => setMode(event.target.value as Capture)}>
        <option value="direct">{t("本机直读", "Local reader")}</option>
        <option value="openjiuwen">openJiuwen</option>
        <option value="pydantic-ai">Pydantic AI</option>
        <option value="langgraph">LangGraph</option>
        <option value="mcp">{t("MCP · 试连一次", "MCP · One probe")}</option>
        <option value="register">{t("WorkSwarm · 另存连接文件", "WorkSwarm · Save connector")}</option>
        <option value="reconnect">{t("WorkSwarm · 核对后重连", "WorkSwarm · Verify and reconnect")}</option>
      </select>
    </label>
    <p>{mode === "direct" ? t("将 $py 设为已安装的 Python 路径。", "Set $py to your installed Python executable.")
      : t("将 $sdkPy 设为已装好对应 SDK 的 Python 路径。", "Set $sdkPy to Python with the required SDK. ")}
      {mcp && t("使用装有 MCP 的环境。", "Use an environment with MCP. ")}
      {mode === "register" && t("在 .local 下保存本机连接信息。不会改动桌面客户端，也不会测试连接。配置含本机路径，请勿公开。",
        "Save a connector under .local without changing the desktop client or testing connectivity. Keep local paths private.")}
      {mode === "reconnect" && t("提供已保存的 workswarm.json 和登记时单独保管的指纹。核对后会连接两次。",
        "Supply workswarm.json and its digest saved at registration. The check opens two connections.")}
      {mode === "langgraph" && t("只要整组仍有待办，流程就会暂停等人工处理。", "The graph pauses if any request in the group is on hold.")}
      {mode === "openjiuwen" && t("回复旁会新建同名的 .audit 目录。", "An adjacent .audit directory is created for this run.")}</p>
    {mode !== "register" && <p>{t("为每份回复指定 .local 下的新 JSON 路径。另存输出中 saved_brief.sha256，随后在「打开本机文件」中核对。",
      "Supply a new JSON path under .local per reply. Save saved_brief.sha256 separately and use Open local file to check the results.")}</p>}
    <CopyVerificationCommand label={t} key={mode + locale + row.key} previewAfterButton
      copyLabel={mode === "register" ? t("复制登记命令", "Copy registration") : t("复制采集命令", "Copy capture command")}
      command={captureCommand(opened, row, locale, mode)} />
    <p>{t("退出码 2 表示仍有待办。遇到拒绝或未保存时，先核对文件，不重发业务请求。",
      "Exit 2 means holds remain. If rejected or unsaved, inspect the files. Never repeat the business request.")}</p>
  </details>;
}
