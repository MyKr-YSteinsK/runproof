import { type ReactNode, useEffect, useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { decision, domainName, SeriesCase } from "./SeriesCase";
import { SeriesTransfer } from "./SeriesTransfer";
import { SeriesImpact } from "./SeriesImpact";
import { AgentExercise } from "./AgentExercise";
import { AgentFileReview } from "./AgentFileReview";
import { type OpenSeries, openSeriesFile } from "./seriesKit";
import { loadExercise } from "./seriesPractice";
import "./seriesDesk.css";

type Mode = { practice: boolean; compare: boolean };

function Investigation({ opened, practice, compare }: { opened: OpenSeries } & Mode) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const { series, inventory } = opened;
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [focus, setFocus] = useState(practice && compare ? "inspect_config_save:BANNER-72" : series.rows[0].key);
  const filtered = series.rows.filter(row =>
    (filter === "all" || (filter === "holds" && row.manual) || (filter === "resolved" && !row.manual) ||
      (filter === "cross" && row.receipt === "SERIES_REVIEW") ||
      (filter === "noReceipt" && ["UNCHECKED", "UNLISTED"].includes(row.receipt))) &&
    (row.key + " " + domainName(row)).toLowerCase().includes(query.trim().toLowerCase()));
  const row = filtered.find(item => item.key === focus) ?? filtered[0];
  const marker = practice ? t("合成练习", "Synthetic exercise") : inventory ? t("本机原件文件", "Local kit")
    : series.one ? t("单笔档案", "Selected request") : t("整组档案", "Full dossier");
  function select(key: string) {
    setQuery("");
    setFilter("all");
    setFocus(key);
  }
  function follow(key: string) {
    select(key);
    requestAnimationFrame(() => {
      const heading = document.getElementById("sr-current");
      heading?.focus({ preventScroll: true });
      heading?.scrollIntoView({ block: "center" });
    });
  }
  const board = <div className="sr-board">
    <div className="sr-summary">
      <div><strong>{marker}</strong><p>{series.sources.length} {t("批交班", "handoffs")} · {series.receipts.length} {t("份回执", "receipts")}</p></div>
      <dl>{[[series.checked, t("全部请求", "Requests")], [series.pending, t("仍待人工", "On hold")],
        [series.totals.SERIES_REVIEW, t("需跨批核对", "Cross-batch")],
        [series.checked - series.pending, t("已确认", "Confirmed")]].map(([number, text], i) =>
        <div key={i}><dt>{text}</dt><dd>{number}</dd></div>)}</dl>
    </div>
    <div className="sr-source">
      <span>{t("文件指纹匹配", "File digest matched")}</span>
      {inventory ? t("已核对 " + inventory.distinct + " 份文件的内容指纹。业务结论请用终端从原件重算。",
        "Checked " + inventory.distinct + " distinct files. Use the CLI to recompute from originals.")
        : series.one ? t("仅核对可见的一笔。整组数字来自档案，其余明细未提供。",
          "Only this request is visible. Group counts come from the file. Other rows were omitted.")
        : t("各批报告与回执指纹一致。此档案未携带业务原件。",
          "Report and receipt digests match. Business originals are not included.")}
    </div>
    <SeriesImpact series={series} onSelect={follow} />
    <div className="sr-columns">
      <aside aria-label={t("请求列表", "Requests")} className="sr-queue">
        <div className="sr-filter">
          {!series.one && <>
            <input type="search" value={query} aria-label={t("搜索原请求", "Search requests")}
              placeholder={t("搜索请求号或来源", "Request ID or source")} onChange={e => setQuery(e.target.value)} />
            <select value={filter} onChange={e => setFilter(e.target.value)} aria-label={t("筛选请求", "Filter requests")}>
              <option value="all">{t("全部请求", "All requests")}</option>
              <option value="holds">{t("仍待人工", "On hold")}</option>
              <option value="cross">{t("需跨批核对", "Cross-batch review")}</option>
              <option value="noReceipt">{t("待办未见对应回执", "Hold without receipt")}</option>
              <option value="resolved">{t("已确认", "Confirmed")}</option>
            </select>
          </>}
          <span role="status">{t("显示", "Showing")} {filtered.length} / {series.checked}</span>
        </div>
        <ul>{filtered.map(item => <li key={item.key}>
          <button type="button" aria-pressed={item.key === row?.key} data-key={item.key} onClick={() => setFocus(item.key)}>
            <span className={"sr-mark " + (item.manual ? "is-held" : "is-clear")} aria-hidden="true" />
            <span><b>{item.request}</b><small>{domainName(item)}</small></span>
            <span>{decision(item, zh)}</span>
          </button>
        </li>)}</ul>
      </aside>
      {row ? <div key={row.key} className="sr-selection"><SeriesCase row={row} />
        {!practice && <AgentFileReview opened={opened} row={row} expanded={compare} />}
        <SeriesTransfer opened={opened} row={row} /></div> :
        <div className="sr-empty"><p>{t("没有符合条件的请求。", "No matching requests.")}</p>
          <button type="button" onClick={() => { setQuery(""); setFilter("all"); }}>{t("清除筛选", "Clear filters")}</button></div>}
    </div>
    <details className="sr-details sr-manifest"><summary>{t("档案、索引与报告指纹", "File, index and report digests")}</summary>
      <p>{t("文件", "File")} · SHA-256 <code>{opened.sha256}</code></p>
      {series.sources.map((src, i) => <section key={src.indexSha256}>
        <h4>{t("第 " + (i + 1) + " 批", "Batch " + (i + 1))}</h4>
        <p>index.json <code>{src.indexSha256}</code></p><p>review.json <code>{src.reportSha256}</code></p>
        {series.receipts.filter(r => r.batch === i + 1).map(r => <p key={r.sha256}>
          {t("回执", "Receipt")} <code>{r.sha256}</code></p>)}
      </section>)}
    </details>
  </div>;
  return <>
    {practice && compare && <AgentExercise opened={opened} follow={follow} select={select} />}
    {board}
  </>;
}

function Source({ practice, compare }: Mode) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [file, setFile] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const [opened, setOpened] = useState<OpenSeries>();
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(practice);
  const revision = useRef(0);
  function reset() {
    revision.current++;
    setOpened(undefined);
    setWaiting(false);
    setError("");
  }
  async function check() {
    reset();
    if (!file && !practice) return;
    const current = revision.current;
    setWaiting(true);
    try {
      const loaded = await (practice ? loadExercise() : openSeriesFile(file!, pin));
      if (current === revision.current) setOpened(loaded);
    } catch (e) {
      if (current === revision.current) setError(e instanceof Error ? e.message || "INVALID" : "INVALID");
    } finally {
      if (current === revision.current) setWaiting(false);
    }
  }
  useEffect(() => {
    if (practice) void check();
    return () => { revision.current++; };
  }, [practice]);
  return <>
    {!practice && <form className="sr-import" onSubmit={e => { e.preventDefault(); void check(); }}>
      <p>{t("选择整组原件或调查档案，输入通过另一渠道保留的文件指纹。文件只在当前页面处理。",
        "Choose a kit or dossier and enter a separately trusted digest. Files stay in this page.")}</p>
      <label>{t("原件文件或档案 JSON", "Kit or dossier JSON")}
        <input type="file" id="sr-file" accept=".json" onChange={e => {
          reset(); setFile(e.target.files?.[0] ?? null); setPin("");
        }} /></label>
      <label>{t("可信 SHA-256", "Trusted SHA-256")}
        <input id="sr-pin" value={pin} autoComplete="off" spellCheck={false} onChange={e => {
          reset(); setPin(e.target.value);
        }} /></label>
      <button type="submit" disabled={waiting || !file || !pin.trim()}>{t("核对并打开", "Check and open")}</button>
    </form>}
    {waiting && <p className="sr-message" role="status">{t("正在核对材料…", "Checking evidence…")}</p>}
    {error && <p className="sr-message" role="alert">{error === "INVALID_BATCH_DOSSIER_SHA256"
      ? t("需要 64 位十六进制指纹。", "Enter a 64-digit hexadecimal digest.")
      : error === "BATCH_DOSSIER_DIGEST_MISMATCH" ? t("文件指纹不符，请核对来源。", "Digest mismatch. Check the source.")
      : t("材料不完整或内容不一致。请保留原件，重新核对文件与结论。",
        "Incomplete or inconsistent material. Preserve and recheck the originals.")}</p>}
    {opened && <Investigation opened={opened} practice={practice} compare={compare} />}
  </>;
}

export function SeriesDesk({ back, compare }: { back: ReactNode; compare: boolean }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [practice, setPractice] = useState(true);
  return <div className="ew-workbench sr-desk">
    <header className="sr-header"><div>{back}<h1>{practice && compare
      ? t("五份回复，能信几份？", "Can five replies all be wrong?") : t("连续调查", "Handoff investigation")}</h1>
      <p>{practice && compare ? t("同一笔配置保存，五种查看方式。选一种情况，用三批交班材料核对。",
        "One configuration save, five ways to inspect it. Test the replies against three handoffs.")
        : practice ? t("同一笔保存，为什么先说成功，后来又说回滚？从三批材料里找出原因。",
        "One save was reported as committed and later rolled back. Inspect three synthetic handoffs to see which requests to hold.")
        : compare ? t("先打开整组原件，选中一笔请求，再核对这笔的对照文件或 Agent 回复。",
          "Open a complete kit, select a request, then check its comparison or individual replies.")
        : t("按原请求查阅多次交班，只读核对，不发起业务操作。",
          "Follow a request across handoffs. Read-only checks never submit business operations.")}</p></div>
      <div role="group" aria-label={t("材料来源", "Evidence source")}>
        <button type="button" aria-pressed={practice} onClick={() => setPractice(true)}>{t("合成练习", "Exercise")}</button>
        <button type="button" aria-pressed={!practice} onClick={() => setPractice(false)}>{t("打开本机文件", "Open local file")}</button>
      </div>
    </header>
    <Source key={practice ? "exercise" : "local"} practice={practice} compare={compare} />
  </div>;
}
