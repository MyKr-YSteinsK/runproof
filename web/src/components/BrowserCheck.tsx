import { useEffect, useState, type ReactNode } from "react";
import { checkDigests, onDigestFailure } from "../app/browserChecks";
import { useI18n } from "../i18n";
import { LocaleSwitcher } from "./LocaleSwitcher";

export function BrowserCheck({ children }: { children: ReactNode }) {
  const zh = useI18n().locale === "zh-CN";
  const [state, setState] = useState<"checking" | "ready" | "blocked">("checking");

  useEffect(() => {
    if (state !== "checking") return;
    let active = true;
    void checkDigests().then(ok => { if (active) setState(ok ? "ready" : "blocked"); });
    return () => { active = false; };
  }, [state]);

  useEffect(() => onDigestFailure(() => setState("blocked")), []);
  if (state === "ready") return <>{children}</>;
  if (state === "checking") return <p role="status">{zh ? "正在检查浏览器能否核对文件…" : "Checking browser support for file verification…"}</p>;
  return <main className="data-source-state">
    <section className="data-source-state-card entry-help">
      <div className="entry-meta"><span>RunProof</span><LocaleSwitcher /></div>
      <div role="alert">
        <h1>{zh ? "此浏览器暂时无法核对文件" : "This browser can’t check the files"}</h1>
        <p>{zh ? "页面算不出文件指纹，无法判断原件是否相符。请保留原件和单独收到的指纹。"
          : "The browser could not calculate a file digest. Whether the files match is unknown. Keep the originals and the digest you received separately."}</p>
      </div>
      <div className="entry-steps">
        <h2>{zh ? "如何继续" : "How to continue"}</h2>
        <p>{globalThis.isSecureContext === false
          ? zh ? "当前地址不符合浏览器的安全要求。请使用可信的 HTTPS 入口。若服务就在这台电脑上，请用它提供的 127.0.0.1 地址。"
            : "This page is not in a secure context. Use a trusted HTTPS address. If the service runs on this computer, use the 127.0.0.1 address it provides."
          : zh ? "请使用支持 Web Crypto 的新版浏览器。若设备限制了 SHA-256，请联系管理员。"
            : "Use an up-to-date browser with Web Crypto. If this device restricts SHA-256, check with your administrator."}</p>
        <p>{zh ? "恢复后请重新选择文件。此检查不会提交文件或业务请求。"
          : "Select your files again after support is restored. This check sends no files or business requests."}</p>
        <button type="button" className="entry-action" onClick={() => setState("checking")}>
          {zh ? "重新检查浏览器" : "Check browser again"}
        </button>
      </div>
      <code>WEBCRYPTO_UNAVAILABLE · SHA-256</code>
    </section>
  </main>;
}
