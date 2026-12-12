import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";

const actions = ["setup", "check", "rebind", "reconnect"] as const;
type Action = typeof actions[number];

export function WorkSwarmCommands({ indexPin }: { indexPin: string }) {
  const { locale } = useI18n();
  const [action, setAction] = useState<Action>("setup");
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const steps = {
    setup: {
      title: label("首次接入", "Set up"),
      button: label("复制新建配置命令", "Copy setup command"),
      hint: label("从原件重算并另存 workswarm.json。单独保管终端给出的配置指纹。先测试连接，再导入 WorkSwarm。",
        "Recompute the evidence and save workswarm.json. Keep its printed fingerprint separately. Test before importing."),
    },
    check: {
      title: label("检查旧配置", "Check settings"),
      button: label("复制离线检查命令", "Copy settings check"),
      hint: label("检查文件与路径，不启动连接。如果目录或解释器已改变，先确认搬迁原因。指纹不符时请找回原文件。",
        "Check files and paths offline. Confirm any move before rebuilding. Recover the originals if a fingerprint differs."),
    },
    rebind: {
      title: label("搬迁后重新登记", "Rebuild after a move"),
      button: label("复制重新登记命令", "Copy rebuild command"),
      hint: label("仅在确认搬迁后使用。旧文件保留，配置失效时另存一份。请用新路径和新指纹测试连接，再更新桌面端。",
        "Use only after confirming a move. Keep the old file. If replaced, test the new path and fingerprint before updating the desktop app."),
    },
    reconnect: {
      title: label("断开并重连", "Test reconnection"),
      button: label("复制重连核验命令", "Copy reconnection test"),
      hint: label("关闭首次只读连接，再核对一次。verified_connections 为 2 才表示两次都通过。退出码 2 表示仍有人工待办，继续停写。",
        "Close the first read-only session and check again. Look for verified_connections of 2. Exit code 2 means manual review is pending. Keep writes paused."),
    },
  };
  const step = steps[action];
  const prompt = (name: string, text: string) => `$${name} = (Read-Host '${text}').Trim().Trim('"')`;
  const lines = [prompt("runProofIncoming", label("请输入 .local 下的收件目录", "Received directory under .local"))];
  if (action !== "setup") {
    lines.push(prompt("runProofFile", label("请输入 .local 下的 workswarm.json 路径", "Path to workswarm.json under .local")),
      prompt("runProofPin", label("请输入另存的配置指纹", "Independently saved connector SHA-256")));
  }
  const start = "& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.";
  const batch = `"$runProofIncoming" --index-sha256 '${indexPin}'`;
  const saved = `"$runProofFile" "$runProofPin" --summary ${locale}`;
  if (action === "reconnect") {
    lines.push(`${start}probe_saved_batch ${batch} --reconnect --connector ${saved}`);
  } else {
    const options = action === "setup" ? "--format workswarm-json --save-entry" : `--${action}-connector ${saved}`;
    lines.push(`${start}prepare_saved_batch --handoff-directory ${batch} ${options}`);
  }

  return <details className="wb-batch-command wb-workswarm">
    <summary>{label("在 WorkSwarm 中复核这批原件", "Review this folder in WorkSwarm")}</summary>
    <p>{label("在 RunProof 根目录或完整包的 app 目录打开 PowerShell。将 $mcpPython 设为装有 MCP 的 Python 路径。按提示选择同一个收件目录。",
      "Open PowerShell in the RunProof root or the complete package’s app folder. Set $mcpPython to a Python interpreter with MCP installed. Enter the same received folder when prompted.")}</p>
    <label>{label("操作", "Action")}
      <select value={action} onChange={event => setAction(event.currentTarget.value as Action)}>
        {actions.map(value => <option key={value} value={value}>{steps[value].title}</option>)}
      </select>
    </label>
    <p aria-live="polite">{step.hint}</p>
    <CopyVerificationCommand key={locale + action} label={label} previewAfterButton
      copyLabel={step.button} copiedLabel={label("已复制当前操作命令。", "Command copied.")}
      command={lines.join("\n")} />
  </details>;
}
