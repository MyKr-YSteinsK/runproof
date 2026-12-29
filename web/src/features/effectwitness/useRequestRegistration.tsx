import { useState } from "react";
import { newRequestId } from "../../app/browserChecks";
import { useI18n } from "../../i18n";

// An unreadable store may still contain a request. Only null means there is no entry.
export function readRecovery(read: () => string | null) {
  try {
    const value = read();
    return value === null || value.trim() ? value : undefined;
  } catch {
    return undefined;
  }
}

export function RecoveryUnavailable() {
  return <p role="alert">{useI18n().locale === "zh-CN"
    ? "无法读取浏览器里的恢复记录。新请求已停用。请保留原窗口和请求编号，检查站点存储权限，再刷新并核对旧请求。"
    : "Cannot read the recovery record in this browser. New requests are disabled. Keep this tab and any request ID, check site storage permissions, then refresh and look up the previous request."}</p>;
}

// Only failures before a call belong here. Never turn a gateway response into "not sent".
export function useRequestRegistration() {
  const [failure, setFailure] = useState<"id" | "storage" | null>(null);
  const zh = useI18n().locale === "zh-CN";
  function register(previous: string | undefined, remember: (id: string) => void) {
    const id = previous || newRequestId();
    if (!id) {
      setFailure("id");
      return null;
    }
    try {
      remember(id);
    } catch {
      setFailure("storage");
      return null;
    }
    setFailure(null);
    return id;
  }
  const notice = failure && <p role="alert">
    {failure === "id"
      ? zh ? "本次请求未发出。浏览器无法生成请求编号。请使用可信 HTTPS 或本机回环地址，检查浏览器是否支持 randomUUID。"
        : "No request was sent this time. Use trusted HTTPS or a loopback address and check browser support for randomUUID."
      : zh ? "本次请求未发出。无法保存恢复信息。请保留已有的请求编号，检查浏览器存储设置。"
        : "No request was sent this time. Recovery information could not be saved. Keep any existing request ID and check browser storage."}
  </p>;
  return { register, notice };
}
