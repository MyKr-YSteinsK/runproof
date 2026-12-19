import { useState, type ReactNode } from "react";

type Label = (cn: string, en: string) => string;

export function CopyVerificationCommand({ children, heading, copyLabel, command, label, copiedLabel, unavailableLabel, suggestedFilename, previewAfterButton = false }: {
  children?: ReactNode;
  heading?: string; copyLabel: string; command: string; label: Label; suggestedFilename?: string;
  previewAfterButton?: boolean; copiedLabel?: string; unavailableLabel?: string;
}) {
  const [copied, setCopied] = useState<"yes" | "unavailable">();
  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied("yes");
    } catch {
      setCopied("unavailable");
    }
  }
  return <div className={children ? "ca-copy-actions" : undefined}>
    {heading && <h4>{heading}</h4>}
    {suggestedFilename && <p>{label("建议文件名", "Suggested filename")} <code>{suggestedFilename}</code></p>}
    {!previewAfterButton && <pre>{command}</pre>}
    <button type="button" onClick={() => void copy()}>{copyLabel}</button>
    {children}
    {copied && <p role="status">{copied === "yes" ? copiedLabel ?? label("已复制核验命令。", "Verification command copied.")
      : unavailableLabel ?? label("剪贴板不可用。请选中命令手动复制。", "Clipboard unavailable. Select and copy the command manually.")}</p>}
    {previewAfterButton && <pre>{command}</pre>}
  </div>;
}
