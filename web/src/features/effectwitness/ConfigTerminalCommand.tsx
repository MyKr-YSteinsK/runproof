import { useState } from "react";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import type { ConfigTerminal } from "./configTerminal";

type Label = (zh: string, en: string) => string;

export function ConfigTerminalCommand({ label, copyLabel, commandFor }: {
  label: Label; copyLabel: string; commandFor: (shell: ConfigTerminal) => string;
}) {
  const [shell, setShell] = useState<ConfigTerminal>("powershell");
  const command = commandFor(shell);
  return <>
    <label>{label("终端类型", "Shell")}
      <select name="configCommandShell" value={shell}
        onChange={e => setShell(e.target.value === "posix" ? "posix" : "powershell")}>
        <option value="powershell">PowerShell</option>
        <option value="posix">Bash / Zsh</option>
      </select>
    </label>
    <p>{label("在源码根目录、离线评审目录或完整包的 app 目录打开终端。",
      "Open the terminal in the checkout, review folder or full package’s app directory.")}{" "}
      {shell === "posix"
        ? label("确认 python3 指向已安装的 CPython。按提示粘贴完整路径，路径有空格也无需加引号。",
          "Check that python3 points to your installed CPython. Paste each full path as it appears on disk.")
        : label("将 $py 设为 CPython 的绝对路径。按提示输入完整路径。",
          "Set $py to the absolute CPython path. Enter each full path at its prompt.")}</p>
    <CopyVerificationCommand key={command} label={label} command={command} copyLabel={copyLabel} previewAfterButton />
  </>;
}
