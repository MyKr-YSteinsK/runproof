import { useEffect, useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { AgentCapture } from "./AgentCapture";
import { downloadEvidence } from "./evidenceDownload";
import { type OpenSeries, selectedDossier } from "./seriesKit";
import { type ReviewEngine, seriesCommand } from "./seriesCommand";
import type { SeriesRow } from "./seriesModel";

export function SeriesTransfer({ opened, row }: { opened: OpenSeries; row: SeriesRow }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [output, setOutput] = useState<Awaited<ReturnType<typeof selectedDossier>>>();
  const [failed, setFailed] = useState(false);
  const [engine, setEngine] = useState<ReviewEngine>("direct");
  const { series, inventory } = opened;
  const [target, setTarget] = useState<"source" | "selected">("source");
  useEffect(() => {
    let active = true;
    selectedDossier(series, row.key).then(file => { if (active) setOutput(file); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [row, series]);
  const allLabel = inventory ? t("完整原件文件", "Complete kit") : t("整组档案", "Full dossier");
  const selected = t("单笔档案", "Selected dossier");
  const direct = t("普通 Python", "Plain Python");
  const digest = target === "selected" ? output?.sha256 : undefined;
  return <section className="sr-transfer" aria-label={t("保存和复核", "Save and verify")}>
    <div className="sr-buttons">
      <button type="button" className="sr-save-one" disabled={!output} onClick={() => {
        if (output) downloadEvidence(output.file, "runproof-request-" + output.sha256.slice(0, 12) + ".json");
      }}>{t("下载单笔档案", "Download selected dossier")}</button>
      {!series.one && <button type="button" className="sr-save-all" onClick={() =>
        downloadEvidence(opened.file, "runproof-" + (inventory ? "kit-" : "dossier-") + opened.sha256.slice(0, 12) + ".json")}>
        {t("下载", "Download ")}{allLabel}</button>}
    </div>
    {failed && <p role="alert">{t("此笔包含无法识别的内容，已停止导出。", "Unknown content blocked the selected export.")}</p>}
    <p>{t("单笔仅含此请求和整组统计。", "The selected file carries this request and overall counts. ")}
      {inventory ? t("完整文件含全部原件和登记信息，分享前请核对范围。",
        "The complete file contains all originals and registrations. Check the scope before sharing.")
        : t("独立重算仍需要对应的原件目录和回执。", "Recomputation requires the original handoff directories and receipts.")}</p>
    <details className="sr-details">
      <summary>{t("文件指纹与独立复核命令", "File digests and independent verification")}</summary>
      {output && <p>{selected} · SHA-256 <code>{output.sha256}</code></p>}
      {!series.one && <p>{allLabel} · SHA-256 <code>{opened.sha256}</code></p>}
      <div className="sr-command-options">
        {!series.one && <label>{t("复核对象", "Check")}
          <select value={target} onChange={e => setTarget(e.target.value === "selected" ? "selected" : "source")}>
            <option value="source">{allLabel}</option>
            <option value="selected" disabled={!output}>{selected}</option>
          </select></label>}
        <label>{t("复核方式", "Verifier")}
          <select value={engine} onChange={e => setEngine(e.target.value as ReviewEngine)}>
            <option value="direct">{direct}</option>
            <option value="openjiuwen">openJiuwen</option>
            <option value="pydantic-ai">Pydantic AI</option>
          </select></label>
      </div>
      <p>{t("在项目根目录或完整包的 app 目录打开 PowerShell。",
        "Open PowerShell at the project root or in the complete package’s app directory. ")}
        {engine === "direct" ? t("将 $py 设为已安装的 Python 路径。", "Set $py to your installed Python executable.")
          : t("将 $sdkPy 设为已安装对应 SDK 的 Python 路径。", "Set $sdkPy to a Python executable with this SDK installed.")}</p>
      <p>{inventory ? target === "source" ? t("只需完整原件文件。", "Only the complete kit is required.")
        : t("请同时准备完整原件文件和下载的单笔档案。", "Use both the complete kit and the selected dossier.")
        : t("按提示提供各批原件目录、回执和待核档案。", "Supply each originals directory, receipt and dossier when prompted.")}</p>
      {(target === "source" || digest) && <CopyVerificationCommand label={t} key={locale + engine + target}
        copyLabel={t("复制复核命令", "Copy verification command")} previewAfterButton
        command={seriesCommand(opened, row, locale, engine, digest)} />}
      <p>{t("退出码 0 表示无待办，2 表示仍需人工，3 表示核验未通过。请同时核对输出中的状态。",
        "Check the output status. Exit 0 means no holds, 2 means review remains, and 3 means verification failed.")}</p>
    </details>
    {inventory && output && <AgentCapture opened={opened} row={row} />}
  </section>;
}
