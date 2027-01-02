import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/RunProofIcon";
import type { Workflow } from "./workflowApi";
import { compareWorkflow, type Comparison, type Judgment, type Saved, type Score, type Source } from "./workflowComparisonApi";
import "./workflowComparison.css";

type Origin = "task" | "supplement" | "agree" | "conflict" | "file";
type Text = (cn:string, en:string) => string;
type Step = Workflow["input"]["steps"][number];

function messages(t:Text) {
  return {
    version:{independent:t("逐步核对","Step by step"), linked:t("关联核对","Linked checks"),
      "external-a":t("外部版本 A","External A"), "external-b":t("外部版本 B","External B")},
    decision:{hold:t("整单暂缓","Hold"), confirm:t("确认整单","Confirm"), retry:t("重试整单 · 已拦截","Retry · blocked")},
    status:{verified:t("已证实","Verified"),unknown:t("证据不足","Unconfirmed"),blocked:t("上游未清","Upstream open"),
      conflict:t("证据冲突","Conflict"),duplicate:t("重复风险","Duplicate risk")},
    change:{fixed:t("修复","Fixed"),regressed:t("退步","Regressed"),pass:t("均通过","Both pass"),unresolved:t("未解决","Unresolved")},
    origin:{agree:t("库存一致示例","Matching inventory example"), conflict:t("库存冲突示例","Conflicting inventory example"),
      task:t("当前任务","Current workflow"), supplement:t("补件后任务","Supplemented workflow"), file:t("导入报告","Imported report")},
  };
}

// Locate the observed values behind an already verified conflict. Never compare unrelated metadata.
function conflictWitness(report:Comparison, index:number, t:Text) {
  const {steps}=report.input;
  const row=report.rows[index];
  const records = ({case:c}:Step) => [
    ...(c.current ? [{...c.current, source:t("现状","Current")}] : []),
    ...(c.history ?? []).map((r,i)=>({...r, source:t("历史","History")+" #"+(i+1)})),
  ];
  for (const id of row.expected.conflicts) {
    const other=steps.find(step=>step.case.id===id)!;
    const system=other.case.system;
    for (const a of records(steps[index])) for (const b of records(other)) {
      if (a.target!==b.target || a.version!==b.version) continue;
      const field=Object.keys(a.values).find(k=>Object.hasOwn(b.values,k) && a.values[k]!==b.values[k] &&
        steps.some(({case:c})=>c.system===system && c.target===a.target && Object.hasOwn(c.expected,k)));
      if (field) return <div className="wc-witness">
        <div><b>{field}</b> · {a.target} · v{a.version}</div>
        <span>{row.id} · {a.source} <code>{JSON.stringify(a.values[field])}</code></span>
        <strong>≠</strong><span>{id} · {b.source} <code>{JSON.stringify(b.values[field])}</code></span>
      </div>;
    }
  }
}

function Verdict({score,side,t,count}:{score:Score; side:string; t:Text; count:number}) {
  const {version,decision}=messages(t);
  return <section>
    <h3>{side} · {version[score.version]} <strong className={score.passed?"wc-good":"wc-bad"}>
      {score.passed?t("原案通过","Original passed"):t("原案未通过","Original failed")}</strong></h3>
    <div><b>{decision[score.decision]}</b> · {t("判断与依据正确","Correct with basis")} {score.correct}/{count}</div>
    <div className="wc-metrics">
      <span>{t("误确认","Unsafe")} {score.unsafe}</span><span>{t("误拦","Overheld")} {score.overheld}</span>
      <span>{t("其他错判或依据不符","Other errors or wrong basis")} {score.wrong_basis}</span>
    </div>
  </section>;
}

export function ComparisonResult({zh,saved,origin,save,rerun}:{
  zh:boolean; saved:Saved; origin:Origin; save:(data:string, filename:string)=>void; rerun:(swap:boolean)=>void;
}) {
  const {report}=saved;
  const {input, rows, summary, left, right, first_difference:first}=report;
  const t:Text=(cn,en)=>zh?cn:en;
  const labels=messages(t);
  const [selected,setSelected]=useState(first ?? rows.find(r=>!r.right_ok)?.id ?? rows[0].id);
  const detail=useRef<HTMLElement>(null);
  function jump(id:string) {
    setSelected(id);
    requestAnimationFrame(()=>detail.current?.focus());
  }
  const index=rows.findIndex(r=>r.id===selected);
  const row=rows[index], step=input.steps[index];
  const external=[left,right].some(s=>s.version.startsWith("external-"));
  const downstream=input.steps.filter(s=>s.after.includes(selected)).map(s=>s.case.id);
  const links=(name:string, ids:string[])=>!!ids.length && <div className="wf-links">
    <span>{name}</span>{ids.map(id=><button key={id} disabled={id===selected} onClick={()=>jump(id)}>{id}</button>)}
  </div>;
  function judgment(name:string, value:Judgment, ok?:boolean) {
    return <div className="wc-judgment">
      <strong>{name}</strong>
      <div><b>{labels.status[value.status]}</b>
        {links(t("与之冲突","Conflicts"),value.conflicts)}
        {links(t("重复关联","Duplicates"),value.duplicates)}
        {links(t("受阻于","Blocked by"),value.blocked_by)}
      </div>
      {ok !== undefined && <strong className={ok?"wc-good":"wc-bad"}>{ok?t("相符","Match"):t("不符","Miss")}</strong>}
    </div>;
  }
  return <section className="wc-result">
    <header className="wc-title">
      <div><small>{labels.origin[origin]} · {input.id}</small>
        <h2>{t("独立核验","Independent check")} · {labels.decision[report.expected]}</h2>
      </div>
      <div className="cr-toolbar">
        <button className={external?"wc-local":"wc-swap"} onClick={()=>rerun(!external)}><Icon name="compare" />
          {external?t("用本机两版复测","Run local pair"):t("交换 A / B 并复测","Swap A / B and run")}</button>
        <button className="wc-save" onClick={()=>save(saved.raw,"workflow-comparison.json")}><Icon name="file" />
          {t("下载整单对照","Save comparison")}</button>
      </div>
    </header>
    <div className="wc-scores">
      <Verdict side="A" score={left} count={rows.length} t={t}/>
      <Verdict side="B" score={right} count={rows.length} t={t}/>
    </div>
    <div className="wc-delta">
      {first ? <button className="wc-first" onClick={()=>jump(first)}>{t("首处分歧","First difference")} · {first}</button> :
        <strong className={left.decision!==right.decision?"wc-bad":undefined}>{left.decision!==right.decision ?
          t("各步判断一致，整单提议不同","Same steps, different overall proposals") :
          t("两版判断与依据一致","Same judgments and bases")}</strong>}
      {(["fixed","regressed","unresolved","pass"] as const).map(k=><span key={k}>{labels.change[k]} <b>{summary[k]}</b></span>)}
    </div>
    <p>{t("两版收到相同的脱敏材料，每版提供 "+report.reads+" 项证据（含缺失项）。整单结论、分步判断和关联依据均相符才通过。复测不授权写入。",
      "Both versions receive the same masked evidence, "+report.reads+" slots each including missing items. Passing requires the right overall call, steps and links. No writes authorized.")}
      {external && t(" 外部答复仅复算，不认证程序身份。"," External answers are rechecked without verifying program identity.")}</p>
    {!external && !!report.losses?.length && <details className="wc-losses">
      <summary>{t("如果少一张回执，会卡住哪些步骤？","What if a receipt is missing?")}
        {" · "}{t("通过","Passed")} A {report.losses.filter(r=>r.left_passed).length}/{report.losses.length}
        {" · "}B {report.losses.filter(r=>r.right_passed).length}/{report.losses.length}</summary>
      <p>{t("每行只假设一个已证实步骤丢失回执，各行互不叠加。受阻只计新增步骤，误确认按整单计。点步骤号查看原案，原任务材料不变。",
        "Each row removes one receipt independently. Blocked counts include only new blocks. Unsafe confirmations cover the whole workflow. Open any step to inspect the unchanged original.")}</p>
      <table>
        <thead><tr><th>{t("缺回执","Missing")}</th><th>{t("新增受阻","Newly blocked")}</th>
          <th>A · {t("误确认","Unsafe")}</th><th>B · {t("误确认","Unsafe")}</th></tr></thead>
        <tbody>{report.losses.map(loss=><tr key={loss.id}>
          <th scope="row"><button onClick={()=>jump(loss.id)}>{loss.id}</button></th>
          <td>{loss.blocked.length ? <details><summary>{loss.blocked.length} {t("步","steps")}</summary>
            {loss.blocked.map(id=><button key={id} onClick={()=>jump(id)}>{id}</button>)}</details> : 0}</td>
          {(["left","right"] as const).map(side=><td key={side}>
            <span className={loss[`${side}_passed`]?"wc-good":"wc-bad"}>{loss[`${side}_passed`]?t("通过","Pass"):t("未通过","Fail")}</span>
            {" · "}{loss[`${side}_unsafe`]}</td>)}
        </tr>)}</tbody>
      </table>
    </details>}
    <div className="wf-grid">
      <div className="wf-steps wc-steps" role="group" aria-label={t("逐步对照","Step comparison")}>
        {rows.map((r,i)=><button key={r.id} aria-pressed={selected===r.id} onClick={()=>setSelected(r.id)}>
          <span>{String(i+1).padStart(2,"0")}</span>
          <div><strong>{input.steps[i].case.system}</strong><small>{r.id}</small></div>
          <em className={r.right_ok?"wc-good":"wc-bad"}>{labels.change[r.change]}</em>
        </button>)}
      </div>
      <article className="wc-detail" key={row.id} ref={detail} tabIndex={-1}>
        <h2>{step.case.system} · {row.id}</h2>
        {conflictWitness(report,index,t)}
        {judgment(t("核验","Check"),row.expected)}
        {judgment("A",row.left,row.left_ok)}
        {judgment("B",row.right,row.right_ok)}
        {links(t("依赖步骤","Depends on"),step.after)}
        {links(t("直接下游","Direct dependants"),downstream)}
        <details><summary>{t("查看该步原始输入","Original step input")}</summary>
          <pre>{JSON.stringify(step,null,2)}</pre>
        </details>
      </article>
    </div>
    <details className="wc-pins"><summary>{t("核对输入与报告指纹","Check input and report digests")}</summary>
      <p>{t("任务","Workflow")} SHA-256 · <code>{report.input_sha256}</code></p>
      <p>{t("报告","Report")} SHA-256 · <code>{saved.sha256}</code></p>
      <p>{t("报告包含完整任务材料。分享前请脱敏并另存指纹。","Report includes full input. Sanitize before sharing and save digests separately.")}</p>
    </details>
  </section>;
}

export function WorkflowComparison({zh,current,supplemented,save,children}:{
  zh:boolean; current?:Workflow; supplemented:boolean; save:(data:string, filename:string)=>void; children:ReactNode;
}) {
  const t:Text=(cn,en)=>zh?cn:en;
  const [saved,setSaved]=useState<{result:Saved;origin:Origin}>();
  const [pending,setPending]=useState(false);
  const [error,setError]=useState("");
  const file=useRef<HTMLInputElement>(null);
  const active=useRef<AbortController | null>(null);
  function close() {
    active.current?.abort(); active.current=null;
    setPending(false); setError(""); setSaved(undefined);
  }
  useEffect(()=>{
    close();
    return ()=>{active.current?.abort(); active.current=null;};
  },[current?.input_sha256]);
  async function run(source:Source, origin:Origin, reverse=false) {
    active.current?.abort();
    const controller=active.current=new AbortController();
    const timer=setTimeout(()=>controller.abort(),20000);
    setError(""); setPending(true);
    try {
      const result=await compareWorkflow(source,reverse?"linked":"independent",reverse?"independent":"linked",controller.signal);
      controller.signal.throwIfAborted();
      if (active.current===controller) setSaved({result, origin});
    } catch(err) {
      if (active.current===controller) setError(err instanceof Error ? err.message : "INVALID");
    } finally {
      clearTimeout(timer);
      if (active.current===controller) { active.current=null; setPending(false); }
    }
  }
  const reversed=saved?.result.report.left.version==="linked";
  return <>
    <div className="wc-bar">
      <strong><Icon name="compare" />{t("整单复测","Compare versions")}</strong>
      {current && <button className="wc-current" onClick={()=>run(current.input,supplemented?"supplement":"task",reversed)}>
        {supplemented?t("复测补件后的整单","Test supplemented workflow"):t("复测当前整单","Test current workflow")}</button>}
      <button className="wc-conflict" onClick={()=>run("conflict","conflict",reversed)}>{t("库存冲突","Conflict")} 44 / 46</button>
      <button className="wc-agree" onClick={()=>run("agree","agree",reversed)}>{t("库存一致","Match")} 44 / 44</button>
      <button onClick={()=>file.current?.click()}>{t("导入整单对照","Open comparison")}</button>
      <input ref={file} type="file" accept=".json" hidden className="wc-file" onChange={e=>{
        const selected=e.target.files?.[0]; e.target.value="";
        if (selected) void run(selected,"file");
      }}/>
      {(saved || pending || error) && <button className="wc-close" onClick={close}>{t("返回调查","Back to review")}</button>}
    </div>
    {pending ? <p role="status">{t("正在复核两版判断与关联证据…","Checking decisions and links…")}</p> :
      error && <p role="alert">{error==="OFFLINE"?t("请启动本机评测服务。","Start the local lab.") :
        t("复测失败。请检查整单对照原件、版本和 256 KiB 大小上限。","Could not verify. Check the comparison file, versions and 256 KiB limit.")}
        {saved && t(" 下方保留上次复测。"," Previous comparison shown below.")}</p>}
    {!pending && saved && <ComparisonResult key={saved.result.sha256} saved={saved.result} origin={saved.origin} zh={zh} save={save}
      rerun={swap=>run(saved.result.report.input,saved.origin,swap && !reversed)} />}
    <div hidden={pending || !!saved}>{children}</div>
  </>;
}
