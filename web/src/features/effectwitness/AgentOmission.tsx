import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { decision } from "./SeriesCase";
import type { Omission, SeparateOmission } from "./seriesAgentReports";
import { omissionCommand } from "./seriesCommand";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

type Props = { opened: OpenSeries; row: SeriesRow; gap: Omission | SeparateOmission };

export function AgentOmission({ opened, row, gap }: Props) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const { batch, replies, pending, missed, added, simulated } = gap;
  const separate = "inputs" in gap;
  const target = "sr-batch-" + batch;
  const jump = () => {
    const entry = document.getElementById(target);
    entry?.focus({ preventScroll: true });
    entry?.scrollIntoView({ block: "center" });
  };
  return <section className="ar-gap">
    <div role="alert">
      <strong>{t("对照未通过，请核对第 " + batch + " 批", "Comparison rejected. Check batch " + batch)}</strong>
      <p>{t("去掉这批和对应回执，能重现收到的 " + replies + " 份回复。仍按完整材料处理，不要重发。",
        "Removing this batch and its receipts reproduces " + (replies === 1 ? "the reply" : "all " + replies + " replies") + ". Use the full evidence. Do not retry.")}</p>
    </div>
    <dl>
      <div><dt>{t("完整材料", "Full evidence")}</dt><dd>{decision(row, zh)}</dd>
        <dd>{t("整组待人工 " + opened.series.pending + " 笔", "Group holds · " + opened.series.pending)}</dd></div>
      <div><dt>{t("少第 " + batch + " 批", "Without batch " + batch)}</dt>
        <dd>{decision({ verdict: simulated }, zh)}</dd><dd>{t("整组待人工 " + pending + " 笔", "Group holds · " + pending)}</dd></div>
    </dl>
    <p>{t("按原请求逐笔对照，少这批会漏掉 " + missed + " 笔待办，另增 " + added + " 笔。",
      "Comparing requests one by one, the reduced set misses " + missed + (missed === 1 ? " hold" : " holds") + " and adds " + added + ".")}</p>
    <button type="button" aria-controls={target} onClick={jump}>
      {t("查看第 " + batch + " 批原记录", "Inspect batch " + batch)} ↑</button>
    <details className="ar-recheck">
      <summary>{t("用原件独立重算", "Recompute from originals")}</summary>
      <p>{t("这里核对文件内容，不能证明工具实际收到过哪些材料。在仓库根、复核包根或完整包的 app 目录运行 PowerShell。将 $py 设为 CPython 绝对路径。应当拒收并退出 3。",
        "This file check cannot establish the actual tool inputs. In PowerShell at the checkout, review folder or complete package’s app folder, set $py to your CPython path. Expect rejection and exit 3.")}</p>
      <p>{separate ? t("先选完整原件，再按本页顺序选择 " + replies + " 份回复。逐份核对指纹。",
        "Select the complete kit, then " + (replies === 1 ? "the reply" : "the replies in the order shown") + ". Check each digest.")
        : t("按提示选择完整原件和收到的对照。", "Supply the complete kit and the comparison.")}</p>
      <CopyVerificationCommand label={t} key={locale} command={omissionCommand(opened, row, locale, separate ? gap.inputs : gap.sha256)}
        previewAfterButton copyLabel={t("复制缺批复核命令", "Copy omission check")} />
    </details>
  </section>;
}
