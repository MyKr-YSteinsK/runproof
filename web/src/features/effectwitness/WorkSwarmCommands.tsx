import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";

export function WorkSwarmCommands({ indexPin }: { indexPin: string }) {
  const { locale } = useI18n();
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const folder = `$runProofIncoming = (Read-Host '${label("请输入 .local 下的收件目录", "Received directory under .local")}').Trim().Trim('"')`;
  const prepare = `& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory "$runProofIncoming" --index-sha256 '${indexPin}'`;
  return <details className="wb-batch-command wb-workswarm">
    <summary>{label("在 WorkSwarm 中复核这批原件", "Review this folder in WorkSwarm")}</summary>
    <p>{label("在 RunProof 根目录或完整包的 app 目录打开 PowerShell。将 $mcpPython 设为装有 MCP 的 Python 路径。按提示选择同一个收件目录。",
      "Open PowerShell in the RunProof root or the complete package’s app folder. Set $mcpPython to a Python interpreter with MCP installed. Enter the same received folder when prompted.")}</p>
    <p>{label("命令会从原件重算，再另存 workswarm.json。单独保留终端给出的配置指纹。导入前先测试连接，原有待办仍需人工核对。",
      "The command recomputes the evidence and saves workswarm.json. Keep the printed connector fingerprint separately. Test before importing. Pending requests still need review.")}</p>
    <CopyVerificationCommand key={locale} label={label} previewAfterButton
      copyLabel={label("复制新建配置命令", "Copy setup command")}
      copiedLabel={label("已复制新建配置命令。", "Setup command copied.")}
      command={[folder, prepare + " --format workswarm-json --save-entry"].join("\n")} />
  </details>;
}
