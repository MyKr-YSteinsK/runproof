export type ConfigTerminal = "powershell" | "posix";

export function renderConfigCommand(shell: ConfigTerminal, paths: Array<[variable: string, label: string]>,
  invocation: string, zh: boolean) {
  if (shell === "powershell") {
    const prompts = paths.map(([variable, label]) => `$${variable} = (Read-Host '${label}').Trim().Trim('"')`);
    return [...prompts, `& $py ${invocation}`].join("\n");
  }
  const prompts = paths.map(([variable, label]) =>
    `printf '%s: ' '${label}' >&2 && IFS= read -r ${variable} && [ -n "$${variable}" ]`);
  const noPath = zh ? "未输入路径，已停止复核。" : "No path entered. Verification stopped.";
  return `if ${prompts.join(" &&\n   ")}; then\n` +
    `  python3 ${invocation}\nelse\n  printf '%s\\n' '${noPath}' >&2\n  false\nfi`;
}
