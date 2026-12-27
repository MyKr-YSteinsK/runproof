import { useEffect, useRef, useState } from "react";
import { ReviewComparison } from "./ConfigReviewDiff";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { configVerifierOrigin } from "./configVerifier";
import { loadConfigExercise, type ConfigExercise } from "./configExercise";
import { ConfigVersionPractice } from "./ConfigVersionPractice";
import "./configPractice.css";

type Label = (zh: string, en: string) => string;
type Answer = "saved" | "pause";
type Result = Awaited<ReturnType<ConfigExercise["verify"]>>;

function Terminal({ label }: { label: Label }) {
  const command = "& $py -E -S -B -X utf8 -m integrations.config_center.review_practice --run .local/check-save --summary "
    + label("zh-CN", "en-US") + " 1>$null";
  return <div className="cp-terminal">
    <p>{label("也可在仓库根、复核包解压根或完整包的 app 目录打开 PowerShell。把 $py 设为 CPython 绝对路径，首次选择新目录，再用 --verify 代替 --run 复核。",
      "Use PowerShell at the checkout root, in the review folder or in the full package’s app folder. Set $py to your CPython path. Choose a new directory, then replace --run with --verify to recheck it.")}</p>
    <CopyVerificationCommand label={label} command={command} copyLabel={label("复制练习命令", "Copy practice command")} />
  </div>;
}

export default function ConfigPractice({ label, explain }: { label: Label; explain: (reason: string) => string }) {
  const [version, select] = useState(false);
  return <>
    <div className="cp-switch" role="group" aria-label={label("选择练习", "Choose an exercise")}>
      <button type="button" aria-pressed={!version} onClick={() => select(false)}>
        {label("核对两组材料", "Compare two sets")}</button>
      <button type="button" aria-pressed={version} onClick={() => select(true)}>
        {label("查第 3 版", "Check version 3")}</button>
    </div>
    {version ? <ConfigVersionPractice label={label} /> : <ComparisonPractice label={label} explain={explain} />}
  </>;
}

function ComparisonPractice({ label, explain }: { label: Label; explain: (reason: string) => string }) {
  const [sample, setSample] = useState<ConfigExercise | null>();
  const [answer, choose] = useState<Answer>();
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => {
    let mounted = true;
    loadConfigExercise().then(data => { if (mounted) setSample(data); },
      () => { if (mounted) setSample(null); });
    return () => { mounted = false; active.current?.abort(); };
  }, []);

  async function verify() {
    if (!sample || !answer || active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setFailed(false);
    try {
      const checked = await sample.verify(controller.signal);
      if (!controller.signal.aborted) setResult(checked);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      if (active.current === controller && !controller.signal.aborted) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  if (sample === undefined) return <p role="status">{label("正在核对练习原件…", "Checking practice materials…")}</p>;
  if (!sample) return <>
    <p role="alert">{label("无法确认练习原件，请检查本地版本。", "Could not verify the practice files. Check the local copy.")}</p>
    <Terminal label={label} />
  </>;

  const local = window.location.origin === configVerifierOrigin;
  const options = [
    ["saved", label("可以确认保存", "Confirm the save")],
    ["pause", label("先暂停写入", "Pause and check")],
  ] as const;
  const report = result?.report;
  return <div className="cp-exercise">
    <div className="cp-tag">{label("合成练习", "Synthetic exercise")} <code>{sample.request}</code></div>
    <h2>{label("两组最后都收到成功回执，能确认保存吗？", "Both reviews end with a success receipt. Is the save confirmed?")}</h2>
    <p>{label("同一笔保存，交接时还查不到结果。两位同事各补交两份快照。先看他们最后交来的文件。",
      "The save had no readback at handoff. Two colleagues each supplied two snapshots. Start with their last files.")}</p>
    <table className="cp-pair">
      <thead><tr><th scope="col">{label("快照", "File")}</th><th scope="col">{label("调查 A", "Review A")}</th>
        <th scope="col">{label("调查 B", "Review B")}</th></tr></thead>
      <tbody>
        <tr>
          <th scope="row">#1</th>
          {[report?.before, report?.after].map((side, i) => {
            const first = side?.rows[1];
            return <td key={i} className={first ? first.status === "CONFIRMED_ROLLED_BACK" ? "cp-rollback" : "cp-saved" : "cp-hidden"}>
              {first ? <>
                <strong>{first.status === "CONFIRMED_ROLLED_BACK" ? label("回滚证据", "Rollback") : label("成功回执", "Success receipt")}</strong>
                <small>{label("采集时版本", "Observed version")} {first.currentVersion}</small>
                <code>{first.snapshotSha256?.slice(0, 12)}</code>
              </> : label("重算后揭晓", "Revealed on check")}
            </td>;
          })}
        </tr>
        <tr>
          <th scope="row">#2</th>
          {[report?.before, report?.after].map((side, i) => <td key={i} className="cp-saved">
            <strong>{label("成功回执", "Success receipt")}</strong>
            {side && <small>{label("采集时版本", "Observed version")} {side.rows[2].currentVersion}</small>}
            <code>{sample.latest.slice(0, 12)}</code>
            {side?.rows[2].duplicateOf && <small>{label("与 #1 同一份", "Same file as #1")}</small>}
          </td>)}
        </tr>
      </tbody>
    </table>
    <p className="cp-fingerprint">{label("表中短码为文件指纹的前 12 位。两组的 #2 逐字节相同。", "Codes show the first 12 digest characters. Both #2 files are byte-identical.")}</p>
    <div aria-live="polite">
      {result && <section className="cp-verdict">
        <h3>{answer === "pause" ? label("暂停是对的。", "Pausing was right.") : label("还不能确认保存。", "It is too early to confirm the save.")}{" "}
          {label("保留两组原件，交人工核对。", "Keep both sets for manual review.")}</h3>
        <p>{label("A 的第 1 份记录了回滚，与第 2 份成功回执冲突。B 两次引用同一份成功快照，只看 B 会漏掉回滚证据。不要再发保存请求。",
          "A’s rollback conflicts with its later success. B repeats one success file. Looking only at B would hide the rollback. Do not send the save again.")}</p>
      </section>}
      {failed && <p role="alert" className="wb-alert">{label("本机未能完整复核两组原件。请检查本机核验服务，或用终端重算。",
        "Local verification of both sets did not finish. Check the local verifier or use the terminal.")}</p>}
    </div>
    {!local ? <>
      <p role="status" className="wb-alert">{label("网页重算需要在本机 4187 端口打开工作台。", "Open the workbench on local port 4187 to recompute in this browser.")}</p>
      <Terminal label={label} />
    </> : result ? <>
      <details className="cp-evidence">
        <summary>{label("查看首次差异，下载两组原件和报告", "Inspect the first difference and download both sets")}</summary>
        <ReviewComparison checked={result} label={label} explain={explain} />
      </details>
      <button type="button" onClick={() => { choose(undefined); setResult(undefined); }}>
        {label("重新练习", "Start over")}</button>
    </> : <>
      <fieldset disabled={busy}>
        <legend>{label("你会怎么处置？", "What would you do?")}</legend>
        <div className="cp-choices">
          {options.map(([key, text]) => <label key={key}>
            <input type="radio" name="practiceAnswer" value={key} checked={key === answer} onChange={() => choose(key)} />
            {text}
          </label>)}
        </div>
      </fieldset>
      <div className="cp-check">
        <button type="button" disabled={busy || !answer} onClick={verify}>
          {busy ? label("正在重算…", "Checking…") : label("重算两组原件", "Check both sets")}</button>
        <span>{label("只将合成原件交给本机核验器。你的选择留在浏览器内。", "Only synthetic files go to the local verifier. Your choice stays here.")}</span>
      </div>
      {failed && <Terminal label={label} />}
    </>}
  </div>;
}
