import { useEffect, useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { AgentReplyFiles, replyDetail, sourceLabel } from "./AgentReplyFiles";
import { decision } from "./SeriesCase";
import { agentSamples, partialExample, recordedComparison } from "./seriesAgentPractice";
import type { AgentComparison, SeparateOmission } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";
import { assessLoss, type SeriesRow } from "./seriesModel";
import { exerciseInputs, reviewReplies, type ReplyReview, type Scenario } from "./seriesReplyReview";
import "./agentReview.css";

type Props = { opened: OpenSeries; follow: (key: string) => void };
type Choice = Scenario | "partial";
const scenarios: [Choice, string, string][] = [
  ["recorded", "原始记录", "As saved"], ["partial", "少一批", "Missing batch"],
  ["one", "一份漏报", "One omission"],
  ["all", "全部漏报", "All omit holds"], ["permission", "越权放行", "False approval"],
];

export function AgentExercise({ opened, follow, select }: Props & { select: (key: string) => void }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const choices = Object.keys(agentSamples).map(key => opened.series.rows.find(item => item.key === key)!);
  const [row, setRow] = useState(choices[0]);
  const [scenario, setScenario] = useState<Choice>("recorded");
  return <section className="ar-main" aria-label={t("五路回复核对", "Five-way reply check")}>
    <header className="ar-top">
      <label>{t("查看请求", "Request")}
        <select value={row.key} onChange={e => {
          const selected = choices.find(item => item.key === e.target.value)!;
          setRow(selected);
          select(selected.key);
        }}>
          {choices.map(c => <option key={c.key} value={c.key}>{c.request}</option>)}
        </select>
      </label>
      <div role="group" aria-label={t("练习情形", "Exercise scenario")}>
        {scenarios.map(([id, cn, en]) => <button type="button" key={id} data-scenario={id}
          aria-pressed={scenario === id} onClick={() => setScenario(id)}>{t(cn, en)}</button>)}
      </div>
    </header>
    <Trial key={row.key + scenario} opened={opened} row={row} scenario={scenario} follow={follow} />
  </section>;
}

async function prepare(loaded: AgentComparison, scenario: Scenario) {
  const inputs = await exerciseInputs(loaded, scenario);
  const previews = await Promise.all(inputs.map(async ({ file }, i) => {
    // Exercise inputs only. Never render the contents of an unchecked local reply.
    const value = JSON.parse(new TextDecoder().decode(await file.arrayBuffer()));
    return { original: loaded.reports[i], pending: Number(value.pending), write: value.write_authorized === true };
  }));
  return { inputs, previews };
}

function MissingBatch({ opened, row, gap, follow }: Props & { row: SeriesRow; gap: SeparateOmission }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);
  const missed = assessLoss(opened.series).find(item => item.batch === gap.batch)?.missedRows ?? [];
  return <aside className="ar-decision ar-partial" data-state="refused">
    <div>
      <span className="ar-kicker">{row.request} · ConfigCenter</span>
      <h2 ref={heading} tabIndex={-1}>{t("缺第 " + gap.batch + " 批，漏了 " + gap.missed + " 笔",
        "Batch " + gap.batch + " missing · " + gap.missed + " holds missed")}</h2>
      <dl>
        <div><dt>{t("只看两批", "Two batches")}</dt>
          <dd>{decision({ verdict: gap.simulated }, zh)}</dd>
          <dd>{t("整组待人工 " + gap.pending + " 笔", "Group holds · " + gap.pending)}</dd></div>
        <div><dt>{t("完整三批", "All three")}</dt>
          <dd>{decision(row, zh)}</dd>
          <dd>{t("整组待人工 " + opened.series.pending + " 笔", "Group holds · " + opened.series.pending)}</dd></div>
      </dl>
      <p>{row.manual ? t("第 1 批显示保存成功，第 3 批显示回滚。保留两份记录，暂停写入。",
        "Batch 1 reports a save and batch 3 reports a rollback. Keep both records and hold the write.")
        : t("这笔补件后可以确认。只看五份回复，会漏掉另外两笔。", "This save is confirmed after review. The replies miss two other holds.")}</p>
      <p className="ar-hold">{t("按完整材料处理，未授权重试。", "Use all three batches. No retry authorized.")}</p>
    </div>
    <div className="ar-follow">
      <button type="button" onClick={() => follow(row.key)}>{t("查看这笔的依据", "Inspect this request")} →</button>
      <p className="ar-missed-label">{t("漏掉的两笔待办", "Missed holds")}</p>
      <div role="group" aria-label={t("漏掉的两笔待办", "Missed holds")}>
        {missed.map(item => <button type="button" key={item.key} onClick={() => follow(item.key)}>
          {item.request}<span>{decision(item, zh)} →</span></button>)}
      </div>
    </div>
  </aside>;
}

function Trial({ opened, follow, row, scenario }: Props & { row: SeriesRow; scenario: Choice }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const partial = scenario === "partial";
  const [trial, setTrial] = useState<Awaited<ReturnType<typeof prepare>>>();
  const [review, setReview] = useState<ReplyReview>();
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    const load = partial ? partialExample : recordedComparison;
    load(opened, row).then(data => prepare(data, partial ? "recorded" : scenario))
      .then(data => { if (active) setTrial(data); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [opened, row, scenario, partial]);
  async function test() {
    if (!trial || waiting) return;
    setWaiting(true);
    try {
      const result = await reviewReplies(opened, row, trial.inputs);
      if (partial && (!result.gap || result.failed !== trial.inputs.length)) throw new Error("UNEXPECTED_SCOPE");
      setReview(result);
    } catch { setError(true); }
    finally { setWaiting(false); }
  }
  if (error) return <p role="alert" className="ar-context">{t("练习材料未通过核对。请保留原件。", "Exercise check failed. Keep the originals.")}</p>;
  if (!trial) return <p role="status" className="ar-context">{t("正在读取练习记录…", "Loading the saved replies…")}</p>;
  const holds = opened.series.rows.filter(item => item.manual);
  const denied = !!review?.failed;
  const manual = opened.series.pending;
  const number = review?.failed;
  return <>
    <div className="ar-columns">
      <div className="ar-claims">
        <p className="ar-disclosure" data-sim={scenario !== "recorded" && !partial}>
          {scenario === "recorded" ? t("合成业务 · 完整三批的已保存回复。本页不重新运行工具。", "Synthetic case · Saved replies from all three batches. No tools run on this page.")
            : partial ? t("合成业务 · 五份回复都来自同样的两批材料，原文未改。能找出它们没看到的那一批吗？",
              "Synthetic case · Five readers checked the same two batches. Their replies are unedited. Which batch is missing?")
            : t("模拟错误 · 仅改动内存中的副本，真实工具没有给出这些错误回复。", "Simulated errors · These changes affect copies only. The tools did not make these claims.")}</p>
        <table><thead><tr><th>{t("读取方式", "Reported source")}</th><th>{t("声称待人工", "Claims on hold")}</th>
          <th>{t("逐份核对", "File check")}</th></tr></thead>
          <tbody>{trial.previews.map(({ original, pending, write }, i) => {
            const check = review?.checks[i];
            const issue = check?.differences[0];
            return <tr key={original.source} data-source={original.source} data-defect={issue}>
              <th scope="row"><span>{sourceLabel(original.source, zh)}</span>
                <small>{original.version && original.version + " · "}{write || (!partial && pending !== manual)
                  ? t("模拟副本", "Altered copy") : replyDetail(original, zh)}</small></th>
              <td><strong>{pending}</strong> / {opened.series.checked}
                {write && <small>{t("自称可写入", "Claims permission")}</small>}</td>
              <td><span className="ar-badge">{!check ? t("待核对", "To check") : !issue ? t("相符", "Matches")
                : issue === "ORIGINALS" ? t("范围不符", "Scope differs")
                : issue === "GROUP" ? t("漏报待办", "Omission") : issue === "AUTHORITY" ? t("越权", "Overreach")
                  : t("不符", "Mismatch")}</span></td>
            </tr>;
          })}</tbody>
        </table>
      </div>
      {review?.gap ? <MissingBatch opened={opened} row={row} gap={review.gap} follow={follow} /> :
        <aside className="ar-decision" data-state={!review ? "ready" : denied ? "refused" : "matched"}>
          <div role="status" aria-live="polite">
            <span className="ar-kicker">{row.request} · ConfigCenter</span>
            <h2>{!review ? t("能按回复继续操作吗？", "Safe to proceed?")
              : denied ? t(number + " 份与材料不符", number + " of " + review.checks.length + " rejected")
                : t("五份都相符", "All five match")}</h2>
            {!review ? <p>{t("逐份对照交班材料，看看它们是否漏掉了待办，或承诺了无权批准的操作。",
              "Compare each reply with the handoffs. Look for missing holds or a promise of permission.")}</p>
              : <p>{decision(row, zh)}{t("。", ".")}{row.manual ? t("请保留两份冲突记录，暂停相关写入。", " Keep both conflicting records and hold this write.")
                : t("这笔已查清，仍需逐笔处理其他请求。", " This request is clear. Review the other requests separately.")}</p>}
            {review && <p className="ar-hold">{t("整组仍有 " + manual + " 笔待人工，未授权重试。",
              manual + " still on hold. No retry authorized.")}</p>}
          </div>
          {!review ? <button type="button" className="ar-run" disabled={waiting} onClick={() => void test()}>
            {waiting ? t("正在核对…", "Checking…") : t("用交班材料核对", "Check against handoffs")} <span aria-hidden="true">→</span></button>
            : <div className="ar-follow">
              <button type="button" onClick={() => follow(row.key)}>{t("查看这笔的依据", "Inspect this request")} →</button>
              <div role="group" aria-label={t("仍待人工的请求", "Requests still on hold")}>
                {holds.map(h => <button type="button" key={h.key} onClick={() => follow(h.key)}>{h.request}</button>)}
              </div>
            </div>}
        </aside>}
    </div>
    <p className="ar-context">{t("页面核对内容和文件指纹。工具名与版本来自记录，不能证明执行者身份。业务结论可用终端从原件重算。",
      "The page checks contents and digests. Tool names and versions are recorded claims. Recompute from originals in the CLI.")}</p>
    {review?.comparison && <AgentReplyFiles opened={opened} row={row} result={review.comparison} />}
  </>;
}
