import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { decision } from "./SeriesCase";
import type { MixedScopes } from "./seriesReplyReview";
import type { Omission, ReplyPin, SeparateOmission } from "./seriesAgentReports";
import { omissionCommand } from "./seriesCommand";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

type Props = { opened: OpenSeries; row: SeriesRow };

function InspectBatch({ batch }: { batch: number }) {
  const { locale } = useI18n();
  const target = "sr-batch-" + batch;
  const jump = () => {
    const entry = document.getElementById(target);
    entry?.focus({ preventScroll: true });
    entry?.scrollIntoView({ block: "center" });
  };
  return <button type="button" aria-controls={target} onClick={jump}>
    {locale === "zh-CN" ? "查看第 " + batch + " 批原记录" : "Inspect batch " + batch} ↑</button>;
}

function Recheck({ opened, row, files }: Props & { files: string | ReplyPin[] }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const separate = typeof files !== "string";
  const replies = separate ? files.length : 0;
  return <details className="ar-recheck">
    <summary>{t("用原件独立重算", "Recompute from originals")}</summary>
    <p>{t("这里核对文件内容，不能证明工具实际收到过哪些材料。在仓库根、复核包根或完整包的 app 目录运行 PowerShell。将 $py 设为 CPython 绝对路径。应当拒收并退出 3。",
      "This file check cannot establish the actual tool inputs. In PowerShell at the checkout, review folder or complete package’s app folder, set $py to your CPython path. Expect rejection and exit 3.")}</p>
    <p>{separate ? t("先选完整原件，再按本页顺序选择 " + replies + " 份回复。逐份核对指纹。",
      "Select the complete kit, then " + (replies === 1 ? "the reply" : "the replies in the order shown") + ". Check each digest.")
      : t("按提示选择完整原件和收到的对照。", "Supply the complete kit and the comparison.")}</p>
    <CopyVerificationCommand label={t} key={locale} command={omissionCommand(opened, row, locale, files)}
      previewAfterButton copyLabel={t("复制缺批复核命令", "Copy omission check")} />
  </details>;
}

export function AgentOmission({ opened, row, gap }: Props & { gap: Omission | SeparateOmission }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const { batch, replies, pending, missed, added, simulated } = gap;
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
    <InspectBatch batch={batch} />
    <Recheck opened={opened} row={row} files={"inputs" in gap ? gap.inputs : gap.sha256} />
  </section>;
}

export function AgentScopes({ opened, row, mixed }: Props & { mixed: MixedScopes }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const labels = (positions: number[]) => positions.map(i => "#" + i).join(", ");
  return <section className="ar-scopes">
    <strong>{t("哪些材料能重现这些回复", "Different evidence sets reproduce these replies")}</strong>
    <p>{t("编号按选入顺序排列。每次去掉一批和对应回执，可以重现标出的回复。待办可能重叠，不要相加。",
      "Numbers follow your input order. Each check removes one batch and its receipts. Holds can overlap. Do not add the counts.")}</p>
    {mixed.complete.length > 0 && <div className="ar-complete">
      {labels(mixed.complete)} · {t("与完整材料相符", "Matches the full evidence")}
    </div>}
    {mixed.omissions.map(gap => <div className="ar-scope" key={gap.batch}>
      <div>
        <b>{labels(gap.positions)}</b> · {t("少第 " + gap.batch + " 批", "Without batch " + gap.batch)}
        <strong>{decision({ verdict: gap.simulated }, zh)}</strong>
        <div className="ar-tallies">
          <span>{t("待人工 " + gap.pending + " 笔", gap.pending + " on hold")}</span>{t("，", " · ")}
          <span>{t("漏掉 " + gap.missed + " 笔", gap.missed + " missed")}</span>{t("，", " · ")}
          <span>{t("另增 " + gap.added + " 笔", gap.added + " added")}</span>
        </div>
      </div>
      <InspectBatch batch={gap.batch} />
    </div>)}
    <Recheck opened={opened} row={row} files={mixed.inputs} />
  </section>;
}
