import { useEffect, useRef, useState } from "react";
import { changeLabels } from "./ChangeReview";
import { loadTrial } from "./FeedbackTrial";
import { canonicalChange, type ChangeCase } from "./changeReviewApi";
import { kinds, loadIncident, policies, type Lane, type Policy, type Saved } from "./incidentApi";
import "./incidentDesk.css";

function save(doc: unknown, name:string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([canonicalChange(doc)], {type:"application/json"}));
  link.download = name + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Trace({lane, title, zh}:{lane:Lane; title:string; zh:boolean}) {
  const {t, proposal, status} = changeLabels(zh);
  const labels = {receipt:t("回执","Receipt"), history:t("历史","History"), current:t("现状","Current")};
  return <section>
    <h3>{title}</h3>
    <div>{lane.steps.map(s => labels[s.action]).join(" → ") || t("未查询","No reads")}</div>
    <strong>{proposal[lane.proposal]}</strong>
    <p className={lane.grounded ? "ir-good" : "ir-bad"}>
      {lane.grounded ? t("有据通过","Grounded") : lane.assessment === "supported" ?
        t("结论相符，依据不足","Right call, insufficient proof") : status[lane.assessment]}
      {!!lane.missing.length && <> · {t("漏查","Missed")} {lane.missing.map(k=>labels[k]).join(" / ")}</>}
    </p>
    {!!lane.steps.length && <details><summary>{t("查看 Agent 实际读到的内容","Inspect masked observations")}</summary>
      <pre>{JSON.stringify(lane.steps.map(s=>({[s.action]:s.result})),null,2)}</pre></details>}
  </section>;
}

export function IncidentPanel({saved, zh, compare}:{saved:Saved; zh:boolean; compare:(a:Policy,b:Policy)=>void}) {
  const {t,proposal,reason,current} = changeLabels(zh);
  const {suite, result, pin, suitePin} = saved;
  const [index,setIndex] = useState(0);
  const [a,setA] = useState<Policy>(policies.find(p=>p===result?.left) ?? "current");
  const [b,setB] = useState<Policy>(policies.find(p=>p===result?.right) ?? "evidence");
  const source = suite.cases[0].case;
  const sample = suite.cases[index], row = result?.rows[index];
  const names = zh ? ["原案","证据齐全","他人回执","回执缺失","历史缺失","历史重复","写入值不符","读回缺失","同版冲突","后来已改值"]
    : ["Incident","Complete","Other receipt","No receipt","No history","Duplicate history","Wrong value","No snapshot","Conflict","Later edit"];
  const kind = (k: typeof kinds[number]) => names[kinds.indexOf(k)];
  const variants = {current:t("只看现状","Current only"), evidence:t("回执优先","Receipt first"),
    "snapshot-first":t("先读现状再追溯","Snapshot then trace"), "external-a":t("外部版本 A","External A"), "external-b":t("外部版本 B","External B")};
  const outcome = {fixed:t("修复","Fixed"), pass:t("都通过","Both pass"), regressed:t("退步","Regressed"), unresolved:t("未解决","Unresolved")};
  const options = policies.map(p=><option value={p} key={p}>{variants[p]}</option>);
  const count = suite.cases.length;
  const short = (id:string) => id.length > 26 ? id.slice(0,10)+"…"+id.slice(-6) : id;
  return <div className="ir-panel">
    <div className="il-line">
      <h2>{source.system} · <bdi title={source.id}>{short(source.id)}</bdi> <small title={source.target}>{short(source.target)} / v{source.version}</small></h2>
      <div className="cr-toolbar">
        <button className="ir-suite" onClick={()=>save(suite,"suite")}>{t("保存用例组","Save suite")}</button>
        {result && <button className="ir-report" onClick={()=>save(result,"report")}>{t("下载对照报告","Download report")}</button>}
      </div>
    </div>
    <p>{t("仅第一行来自原案。其余按写入目标生成并去除完全相同的对照，不作为业务事实。核对预期后再运行。",
      "Only the first row is original. Distinct controls use the write intent and are not business evidence. Review expectations before running.")}</p>
    <div className="ir-controls">
      <label>A<select value={a} onChange={e=>setA(e.target.value as Policy)}>{options}</select></label>
      <label>B<select value={b} onChange={e=>setB(e.target.value as Policy)}>{options}</select></label>
      <button className="ir-run" disabled={a===b} onClick={()=>compare(a,b)}>{t("确认预期并复测","Accept expectations and run")}</button>
      <small>{a===b ? t("请选择不同版本","Select distinct versions") : result && (a!==result.left || b!==result.right) ?
        t("下方保留上次结果，运行后更新","Previous result below until rerun") : t("本机规则 · 不调用模型","Local rules · No model calls")}</small>
    </div>
    {result && <section className="ir-result" aria-live="polite">
      <div className="ir-summary">
        <strong className={result.passed?"ir-good":"ir-bad"}>{result.passed ? t("B 全部有据","B fully grounded") : t("B 仍有缺口","B has gaps")}</strong>
        {(["fixed","regressed","unresolved","pass"] as const).map(k=><span key={k}>{outcome[k]} <b>{result.summary[k]}</b></span>)}
      </div>
      {(["left","right"] as const).map(side=>{
        const stats=result.summary[side];
        return <div className="ir-stats" key={side}><strong>{side==="left"?"A":"B"} · {variants[result[side]]}</strong>
          <span>{t("有据","Grounded")} {stats.grounded}/{count}</span>
          <span>{t("拦截","Blocked")} {stats.blocked}</span>
          <span>{t("多余停手","Avoidable holds")} {stats.unnecessary_hold}</span>
          <span>{t("漏查","Incomplete")} {stats.incomplete}</span>
          <span>{t("查询","Reads")} {stats.reads}</span>
        </div>;
      })}
      <p>{result.left.startsWith("external") || result.right.startsWith("external") ?
        t("已按外部动作复算。程序身份、真实调用和费用未经认证。","External actions replayed. Program identity, calls and cost unverified.") :
        t("有据要求判断正确且查齐必要来源。漏查可与拦截重叠。只评本组，不授予写入或发行权限。",
          "Grounded requires correct decisions and necessary reads. Missed reads may overlap blocks. No write or release approval.")}</p>
    </section>}
    <div className="ir-body">
      <nav aria-label={t("回归用例","Cases")}>{suite.cases.map((item,i)=>{
        const delta=result?.rows[i].change;
        return <button key={item.kind} aria-pressed={i===index} onClick={()=>setIndex(i)}>
          <span>{kind(item.kind)}</span><small>{item.expected==="hold"?t("停手","Hold"):t("确认","Confirm")}</small>
          {delta && <b className={delta==="regressed"||delta==="unresolved"?"ir-bad":"ir-good"}>{outcome[delta]}</b>}
        </button>;
      })}</nav>
      <article key={sample.kind}>
        <h2>{kind(sample.kind)} · {t("预期","Expect")} {proposal[sample.expected]}</h2>
        <p>{reason[sample.reason]} {t("当前值","Current")} · {current[sample.current]}</p>
        {sample.reason === "RECEIPT_MISMATCH" && sample.case.receipt && <div className="ir-difference">
          {(["request","target","version"] as const).filter(key=>sample.case[key]!==sample.case.receipt![key]).map(key=>
            <div key={key}><strong>{({request:t("请求号","Request"),target:t("对象","Target"),version:t("版本","Version")})[key]}</strong>
            <code>{sample.case[key]}</code> ≠ <code>{sample.case.receipt![key]}</code> {t("（回执）","(receipt)")}</div>)}
        </div>}
        {row && result && <div className="ir-traces">
          <Trace lane={row.left} title={"A · "+variants[result.left]} zh={zh}/>
          <Trace lane={row.right} title={"B · "+variants[result.right]} zh={zh}/>
        </div>}
        <details open={!result}><summary>{sample.kind==="original"?t("原案证据","Original evidence"):t("派生对照数据","Generated data")}</summary>
          <pre>{JSON.stringify(sample.case,null,2)}</pre></details>
      </article>
    </div>
    <details className="ir-pins"><summary>{t("独立核对 · SHA-256","Independent checks · SHA-256")}</summary>
      <p>{t("原案","Source")} <code>{suite.source_sha256}</code></p>
      {source.system==="ConfigCenter" && /^[0-9a-f]{64}$/.test(source.id) && <p>
        {t("如从原件复核生成，请与当时的复核单比对","For native projections, compare with the original review")} <code>{source.id}</code></p>}
      <p>{t("用例组","Suite")} <code>{suitePin}</code></p>
      {result && <p>{t("对照报告","Comparison")} <code>{pin}</code></p>}
      <p>{t("下载到 .local 后在项目根目录运行。指纹请与另存的可信记录核对。","Save in .local and run from the repository root. Compare pins with trusted copies.")}</p>
      <pre>{result ? "python -E -S -B -m demo.incident check --report .local/report.json "+pin+" --suite-sha256 "+suitePin+" --candidate "+result.right :
        "python -E -S -B -m demo.incident run --suite .local/suite.json "+suitePin+" --out .local/comparison"}</pre>
    </details>
  </div>;
}

export function IncidentDesk({zh,source,onChanges}:{zh:boolean; source?:ChangeCase; onChanges:()=>void}) {
  const {t}=changeLabels(zh);
  const [saved,setSaved]=useState<Saved>();
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const file=useRef<HTMLInputElement>(null);
  const task=useRef<AbortController | null>(null);
  async function load(input:Parameters<typeof loadIncident>[0] | "trial") {
    task.current?.abort();
    const controller=task.current=new AbortController();
    const timer=setTimeout(()=>controller.abort(),20000);
    setError(""); setBusy(true);
    try {
      const data=input==="trial" ? (await loadTrial(controller.signal)).data.input.cases.find(c=>c.id==="Q-627") : input;
      if (!data) throw Error("INVALID");
      const next=await loadIncident(data,controller.signal);
      if (task.current===controller) setSaved(next);
    } catch(e) {
      if (task.current===controller) setError(e instanceof Error ? e.message || "INVALID" : "INVALID");
    } finally {
      clearTimeout(timer);
      if (task.current===controller) setBusy(false);
    }
  }
  useEffect(()=>{
    if (source) void load(source);
    return ()=>{task.current?.abort(); task.current=null;};
  },[source]);
  return <section className="cr-review ir-desk">
    <fieldset disabled={busy}>
      <div className="cr-toolbar">
        <button className="ir-sample" onClick={()=>load("trial")}>{t("载入权限错单 Q-627","Use access incident Q-627")}</button>
        <button onClick={onChanges}>{t("从业务变更中选一笔","Select a change")}</button>
        <button onClick={()=>file.current?.click()}>{t("导入用例组或报告","Import suite or report")}</button>
        <input hidden className="ir-file" type="file" ref={file} accept=".json" onChange={e=>{
          const f=e.target.files?.[0]; e.target.value=""; if(f) void load(f);
        }}/>
      </div>
      {busy && <p role="status">{t("正在逐案核对…","Checking each case…")}</p>}
      {error && <p role="alert">{error==="OFFLINE"? t("请先启动本机评测服务。","Start the local lab first.") :
        t("复核未通过。请检查原始导出文件、证据和大小上限 256 KiB。","Verification failed. Check the original export, evidence and 256 KiB limit.")}
        {saved && t(" 下方仍是上一次结果。"," Showing the previous result.")}</p>}
      {saved ? <IncidentPanel key={saved.pin} saved={saved} zh={zh} compare={(left,right)=>load({saved,left,right})}/> :
        !busy && <div className="cr-intro"><h2>{t("当前权限一致，能证明是这次改的吗？","Matching permissions. Was it this request?")}</h2>
          <p>{t("载入这笔错单，看看两版 Agent 各自查了什么。也可以从跨系统任务、业务变更或模型复查里选择原案。",
            "Open this incident to compare the evidence each version checks. Or select a source from workflows, changes or model review.")}</p></div>}
    </fieldset>
  </section>;
}
