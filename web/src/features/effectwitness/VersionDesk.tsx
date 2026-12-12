import { useEffect, useState, type FormEvent } from "react";
import { openReplies, practicePin, type Handout, type Reply } from "./decisionFiles";
import type { Label } from "./DecisionExercise";
import { roles, versionSample } from "./decisionVersions";
import { practiceTrace, type DecisionTrace } from "./decisionRecord";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { roleTitle, VersionReview } from "./VersionReview";

type Props = { input: Handout; l: Label; changeSource: () => void };
type Received = { replies: Reply[]; trace?: DecisionTrace };

function VersionSample({ input, l, changeSource }: Props) {
  const [data, setData] = useState<{ replies: Reply[]; trace: DecisionTrace } | null>();
  useEffect(() => {
    let current = true;
    Promise.all([versionSample(input), practiceTrace(input)]).then(([replies, trace]) => {
      if (current) setData({ replies, trace });
    }, () => { if (current) setData(null); });
    return () => { current = false; };
  }, [input]);
  if (!data) return <p role="status" className="dq-message">{data === null ?
    l("记录核对失败，已隐藏结果。", "Sample check failed. Results hidden.") :
    l("正在核对三份答卷和原运行…", "Checking three replies and original runs…")}</p>;
  return <VersionReview input={input} l={l} replies={data.replies} trace={data.trace} sample receive={changeSource} />;
}

type InboxProps = Props & { receivePage: () => void };

function VersionInbox({ input, l, changeSource, receivePage }: InboxProps) {
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }, { pin: "" }]);
  const { check, reset, outcome } = useFileCheck<Received>();
  const internal = input.pin === practicePin;
  const ready = files.every(f => f.file && f.pin.trim());
  const busy = outcome.status === "busy";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    void check(async () => {
      const replies = await openReplies(input, files);
      return { replies, trace: internal ? await practiceTrace(input) : undefined };
    });
  }

  const [slot, reason] = outcome.status === "error" ? outcome.code.split("/") : [];
  const invalid = roles[Number(slot) - 1];
  return <>
    <section className="dq-inbox dv-inbox">
      <header>
        <h2>{l("按改版顺序核对", "Check your versions")}</h2>
        {internal && <button id="dv-sample" type="button" onClick={changeSource}>{l("返回实跑样本", "View recorded sample")}</button>}
      </header>
      <p>{l("为同一套题选择原始答卷。请单独取得每份指纹并确认顺序。文件只在本机读取。",
        "Choose replies to the same handout. Obtain each fingerprint separately and confirm the order. Files stay local.")}</p>
      <details><summary>{l("当前题面", "Current handout")} · {input.pin.slice(0, 12)}…</summary>
        <code>SHA-256 {input.pin}</code></details>
      <form onSubmit={submit}>
        <div className="dq-filter" role="group" aria-label={l("选择版本", "Version roles")}>
          {internal && <button type="button" id="dv-page" onClick={receivePage}>
            {l("我收到的是整页报告", "I have an HTML report")}</button>}
          {[2, 3].map(n => <button key={n} id={"dv-count-" + n} type="button" aria-pressed={n === files.length}
            onClick={() => {
              if (files.length === n) return;
              reset();
              setFiles(n === 2 ? files.slice(0, 2) : [...files, { pin: "" }]);
            }}>{n === 2 ? l("旧版与新版", "Two versions") : l("再加一份复测", "Include retest")}</button>)}
        </div>
        <div className="dq-inputs">
          {files.map((value, i) => <DecisionInput key={roles[i]} name={"dv-" + roles[i]}
            title={roleTitle(roles[i], l)} l={l} value={value} change={next => {
              reset();
              setFiles(old => old.map((entry, j) => i === j ? next : entry));
            }} />)}
        </div>
        <button type="submit" id="dv-check" className="dq-next" disabled={busy || !ready}>
          {busy ? l("正在核对…", "Checking…") : l("核对改版风险", "Check for regressions")}</button>
        {outcome.status === "error" && <p role="alert">{invalid ?
          roleTitle(invalid, l) + " · " + errorMessage(reason, l) :
          l("原运行记录未通过核对，已隐藏结果。", "Original run check failed. Results hidden.")}</p>}
      </form>
    </section>
    {outcome.status === "ready" && <VersionReview input={input} l={l} {...outcome.data} />}
  </>;
}

export default function DecisionVersions(props: InboxProps & { incoming: boolean }) {
  return props.input.pin !== practicePin || props.incoming ? <VersionInbox {...props} /> : <VersionSample {...props} />;
}
