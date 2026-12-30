import { useEffect, useState } from "react";
import { followEvidenceLink } from "../app/navigation";
import type { ControlPlaneApiError } from "../data/controlPlaneApi";
import { useI18n } from "../i18n";
import { Appearance, Wordmark } from "./RunProofIcon";
import { LocaleSwitcher } from "./LocaleSwitcher";

export function EntryHeader() {
  return <div className="entry-meta"><Wordmark /><Appearance /><LocaleSwitcher /></div>;
}

export function WaitingPage({ message }: { message: string }) {
  return <main className="entry-wait">
    <Wordmark />
    <p role="status">{message}</p>
  </main>;
}

export function EntryNotice({ label, title, description, detail }: {
  label: string; title: string; description: string; detail?: string;
}) {
  return <main className="data-source-state" aria-live="polite">
    <section className="data-source-state-card entry-help">
      <EntryHeader />
      <div className="entry-brand">{label}</div>
      <h1>{title}</h1>
      <p>{description}</p>
      {detail && <code>{detail}</code>}
    </section>
  </main>;
}

function OpenExercise({ href, title, detail }: { href: string; title: string; detail: string }) {
  return <a href={href} referrerPolicy="no-referrer" onClick={followEvidenceLink}>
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
        <EntryHeader />
        <div className="entry-brand">{t("state.apiEyebrow")}</div>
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
  return <EntryNotice label={t("state.notFoundEyebrow")} title={t("state.notFoundTitle")}
    description={t("state.notFoundDescription")} detail={path} />;
};
