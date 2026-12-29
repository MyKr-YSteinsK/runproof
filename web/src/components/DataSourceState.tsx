import { useEffect, useState } from "react";
import { navigate } from "../app/navigation";
import type { ControlPlaneApiError } from "../data/controlPlaneApi";
import { useI18n } from "../i18n";
import { LocaleSwitcher } from "./LocaleSwitcher";

function OpenExercise({ href, title, detail }: { href: string; title: string; detail: string }) {
  return <a href={href} referrerPolicy="no-referrer" onClick={event => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(href);
  }}>
    <strong>{title}<span aria-hidden="true"> →</span></strong><span>{detail}</span>
  </a>;
}

function Exercises() {
  const zh = useI18n().locale === "zh-CN";
  return <section className="entry-steps">
    <h2>{zh ? "只想先试一笔？" : "Want to try a case?"}</h2>
    <p>{zh ? "以下练习只用内置的合成记录。选择不会发起退款、保存配置或调用在线模型。"
      : "Both exercises use synthetic records. Choosing an answer won’t issue refunds, save settings or call a model service."}</p>
    <div className="entry-choices">
      <OpenExercise href="/effectwitness/workbench?view=decisions"
        title={zh ? "试判六次超时" : "Try six timeouts"}
        detail={zh ? "保存或退款超时，该重试吗？" : "A save or refund timed out. What now?"} />
      <OpenExercise href="/effectwitness/workbench?view=series&mode=compare"
        title={zh ? "核对五路回复" : "Compare five replies"}
        detail={zh ? "同一次保存，哪些说法有依据？" : "One save. Which claims can you verify?"} />
    </div>
  </section>;
}

export const DataSourceState = ({ status, error }: { status: "loading" | "error"; error?: ControlPlaneApiError }) => {
  const { t, locale } = useI18n();
  const unavailable = status === "error";
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (unavailable) return;
    const timer = window.setTimeout(() => setSlow(true), 2500);
    return () => window.clearTimeout(timer);
  }, [unavailable]);
  return (
    <main className="data-source-state">
      <div className="data-source-state-card entry-help">
        <div className="entry-meta"><span>{t("state.apiEyebrow")}</span><LocaleSwitcher /></div>
        <div role="status">
          <h1>{unavailable ? t("state.unavailableTitle") : t("state.loadingTitle")}</h1>
          <p>{unavailable ? t("state.unavailableDescription") : t("state.loadingDescription")}</p>
          {unavailable && <div className="entry-restore">
            <button type="button" className="entry-action" onClick={() => window.location.reload()}>
              {locale === "zh-CN" ? "重新读取本页" : "Reload this page"}
            </button>
            <code>{error?.code || "API_UNAVAILABLE"}{error?.status ? " · HTTP " + error.status : ""}</code>
          </div>}
        </div>
        {(unavailable || slow) && <Exercises />}
      </div>
    </main>
  );
};

export const NotFoundState = ({ path }: { path: string }) => {
  const { t } = useI18n();
  return (
    <main className="data-source-state" aria-live="polite">
      <div className="data-source-state-card error">
        <LocaleSwitcher />
        <span className="eyebrow">{t("state.notFoundEyebrow")}</span>
        <h1>{t("state.notFoundTitle")}</h1>
        <p>{t("state.notFoundDescription")}</p>
        <code>{path}</code>
      </div>
    </main>
  );
};
