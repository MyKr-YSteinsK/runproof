import { useMemo, useState } from "react";
import { useI18n } from "../../i18n";
import { decision, domainName } from "./SeriesCase";
import { assessLoss, type SavedSeries } from "./seriesModel";

export function SeriesImpact({ series, onSelect }: { series: SavedSeries; onSelect: (key: string) => void }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const options = useMemo(() => assessLoss(series), [series]);
  const [index, setIndex] = useState(() => options.reduce((best, entry, i) =>
    entry.missed > options[best].missed ? i : best, 0));
  if (!options.length) return null;
  const { batch, changes, missed } = options[index];
  const labels = {
    REQUEST_MISSING: t("这笔请求会完全消失", "Request would disappear"),
    HOLD_MISSED: t("会漏报人工待办", "Hold would be missed"),
    CONFIRMATION_LOST: t("将无法确认", "Confirmation would be lost"),
    CONFLICT_HIDDEN: t("仍需人工，但看不出冲突", "Hold remains, conflict becomes invisible"),
  };
  return <details className="sr-impact">
    <summary>{t("模拟缺件", "Simulate evidence loss")} · {series.one && t("仅此笔 · ", "This request only · ")}
      {t("缺第 " + batch + " 批会漏掉 " + missed + " 笔待办", "Omitting batch " + batch + " would hide " + missed + " holds")}
    </summary>
    <p>{t("任选一批，看看只用其余材料会失去哪些判断。下方仍展示完整结论，原件和下载内容不变。",
      "Set one batch aside to see what the rest would miss. The investigation and downloads keep the full evidence.")}</p>
    <div className="sr-sim-options" role="group" aria-label={t("模拟缺少哪一批", "Batch to omit")}>
      {options.map((item, i) => <button key={item.batch} type="button" aria-pressed={index === i} onClick={() => setIndex(i)}>
        {t("缺第 " + item.batch + " 批", "Omit batch " + item.batch)}</button>)}
    </div>
    <div aria-live="polite" className="sr-sim-results">
      {changes.length === 0 && <p>{t("可见请求中没有发现会遗漏的待办、确认或冲突。仍应保留全部原件。",
        "No visible holds, confirmations or conflicts would be lost. Preserve all originals.")}</p>}
      {changes.map(({ row, impact }) => <button type="button" key={row.key} onClick={() => onSelect(row.key)}>
        <span><b>{row.request}</b> · {domainName(row)}</span>
        <span>{t("完整判断", "Full finding")} · {decision(row, zh)}</span>
        <strong>{labels[impact]} →</strong>
      </button>)}
    </div>
  </details>;
}
