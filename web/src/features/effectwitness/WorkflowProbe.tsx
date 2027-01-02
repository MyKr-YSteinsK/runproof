import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/RunProofIcon";
import { probeWorkflow, validLimit, type Probe, type ProbeFile, type ProbeInput, type Sample, type Trace } from "./workflowProbeApi";
import "./workflowProbe.css";

type Text = (zh:string,en:string) => string;
type Save = (data:string,name:string) => void;

function TracePanel({trace,title,t,className,rounds}:{
  trace:Trace; title:string; t:Text; className:string; rounds?:number;
}) {
  const stops = {
    conflict:t("已定位冲突","Conflict located"),
    limit:t("已用完查询次数","Read limit reached"),
    blind:t("可见字段不足","Limited field visibility"),
    missing:t("读回缺失或不匹配","Missing or mismatched data"),
    complete:t("可见读回未见冲突","No visible conflict"),
    handoff:t("主动交回核验","Handed back for review"),
    invalid:t("无效回复","Invalid response"),
    unsupported:t("提议缺少依据","Unsupported proposal"),
  };
  return <section className={"wp-trace " + className}>
    <h3>{title}</h3>
    <strong className={"wp-stop " + trace.stop}>{stops[trace.stop]}</strong>
    <p>{t("读现状","Current reads")} <b>{trace.reads.length}</b> · {t("折合工具调用","Equivalent calls")} <b>{trace.calls}</b></p>
    {rounds !== undefined && <p>{rounds} {t("轮 · 相同请求复用记录","rounds · identical requests reuse records")}</p>}
    {trace.pair.length > 0 && <b className="wp-pair">{trace.pair.join(" ↔ ")}</b>}
    {!!trace.reads.length && <ol>
      {trace.reads.map(({id,matched,available},i) => <li key={id}>
        <span>{i+1}</span>
        <div><b>{id}</b>
          <small>{!available ? t("缺当前读回","No current data") :
            matched.length ? t("可对照 ","Compare with ") + matched.join(" · ") :
            t("暂无可对照步骤","No prior match")}</small>
        </div>
      </li>)}
    </ol>}
  </section>;
}

// These values come from the operator's original input, never from the masked trace.
function HostEvidence({report,t}:{report:Probe; t:Text}) {
  const {host,input} = report;
  const steps = new Map(input.steps.map(s => [s.case.id,s.case]));
  const pairs = [...host.current_conflicts,...host.hidden_pairs.filter(([a,b]) =>
    !host.current_conflicts.some(([x,y]) => a === x && b === y))];
  const [index,setIndex] = useState(0);
  if (!pairs.length) return null;
  const [a,b] = pairs[index].map(id => steps.get(id)!);
  const left = a.current, right = b.current;
  const comparable = left && right && a.system === b.system && left.target === right.target && left.version === right.version;
  // A third step on this object may make a field material to this comparison.
  const fields = [...new Set(input.steps.filter(({case:c}) =>
    c.system === a.system && c.target === left?.target).flatMap(s => Object.keys(s.case.expected)))]
    .filter(k => [a,b].some(c=>Object.hasOwn(c.expected,k) || Object.hasOwn(c.current?.values ?? {},k)));
  const hidden = (row:typeof a,k:string) => row.target !== row.current?.target || !Object.hasOwn(row.expected,k);
  const show = (row:typeof left,key:string) => row && Object.hasOwn(row.values,key) ?
    JSON.stringify(row.values[key]) : t("缺失","Missing");
  return <div className="wp-gaps">
    <div>
      <strong>{t("原件核对","Check originals")}</strong>
      {pairs.length > 1 && <select aria-label={t("选择对照步骤","Select step pair")} value={index}
        onChange={e=>setIndex(Number(e.target.value))}>
        {pairs.map((pair,i)=><option key={i} value={i}>
          {i < host.current_conflicts.length ? t("冲突","Conflict") : t("视野差异","Scope")} · {pair.join(" / ")}
        </option>)}
      </select>}
    </div>
    {(index >= host.current_conflicts.length || fields.some(k=>hidden(a,k) || hidden(b,k))) &&
      <p>{t("逐步工具只查询各自要求的字段，可能漏掉冲突。以下原件值仅供操作者核对。",
      "Each tool read covers its own requested fields and may miss a conflict. Only the operator sees these originals.")}</p>}
    {comparable ? <>
      <p>{a.system} · {left.target} · v{left.version}</p>
      <table>
        <thead><tr><th>{t("字段","Field")}</th><th>{a.id}</th><th>{b.id}</th></tr></thead>
        <tbody>{fields.map(k=><tr key={k}>
          <td>{k}</td>
          {[a,b].map(c=><td key={c.id}>{show(c.current,k)}
            {hidden(c,k) && <small>{t("工具不可见","Hidden from tool")}</small>}
          </td>)}
        </tr>)}</tbody>
      </table>
    </> : <p>{a.id} / {b.id} · {t("缺少可直接对照的同版读回，请核对原件。","No comparable current snapshots. Check the original records.")}</p>}
  </div>;
}

export function ProbeResult({saved,t,save,origin}:{saved:ProbeFile; t:Text; save:Save; origin:string}) {
  const {report} = saved;
  const {input,host,model} = report;
  const hold = host.decision === "hold";
  return <section className="wp-result">
    <header className="wp-title">
      <div><small>{origin} · {input.id}</small>
        <h2>{t("每版最多查 ","Up to ")}{report.limit}{t(" 次，能否发现同版数据冲突？"," reads each. Can they find a revision conflict?")}</h2>
      </div>
      <button className="wp-save" onClick={()=>save(saved.raw,"workflow-probe.json")}>
        <Icon name="file" />{t("下载取证报告","Save probe report")}
      </button>
    </header>
    <div className={"wp-host" + (hold ? " wp-hold" : "")}>
      <strong>{t("宿主核对完整原件","Full host review")} · {hold ? t("整单暂缓","Hold workflow") : t("原提交有据","Original commits supported")}</strong>
      <p>{host.conflicts.length > 0 ? t("先核对矛盾记录（含历史）","Reconcile conflicting records, including history") + " · " + host.conflicts.join(" / ") :
        hold ? t("请回到调查，核对尚未证实的步骤。","Return to review and check unverified steps.") :
        t("本次核验不代表目前仍生效。","This does not establish the current effect.")}</p>
      {!!host.pending.length && <p>{t("待核实","Pending")} · {host.pending.join(" / ")}</p>}
    </div>
    <p>{t("本机复用只读工具视图。只比较同一对象同一版本的可见字段。未见矛盾时仍须交回宿主，不允许整单重发。",
      "Local replay uses the read-only tool view. Only visible fields on the same object and revision are compared. Refer back to the host even when no conflict is visible. Never resend the workflow.")}</p>
    <div className="wp-traces">
      <TracePanel className="wp-fixed" title={t("按文件顺序","File order")} trace={report.fixed} t={t}/>
      <TracePanel className="wp-linked" title={t("优先查关联步骤","Related steps first")} trace={report.linked} t={t}/>
      {model && <TracePanel className="wp-model" title={t("DeepSeek Flash · 历史回放","DeepSeek Flash · replay")}
        trace={model.trace} rounds={model.calls} t={t}/>}
    </div>
    <p>{t("任务图和每步请求各计一次，共 ","One call for the graph and one per request gives ")}{report.setup_calls}
      {t(" 次，每读一次现状加一次。可对照表示有共同字段，不代表值相同。本次未连接 MCP 或调用模型。",
        " setup calls. Add one per current read. Shared fields allow comparison without implying equal values. No live model call or MCP connection.")}</p>
    <HostEvidence report={report} t={t}/>
    <details className="wp-pins">
      <summary>{t("核对文件指纹与使用范围","File digests and scope")}</summary>
      <p>{t("任务","Workflow")} SHA-256 · <code>{report.input_sha256}</code></p>
      <p>{t("报告","Report")} SHA-256 · <code>{saved.sha256}</code></p>
      <p>{t("报告含完整输入。请在可信环境保存，分享前先脱敏。","Report contains the full input. Store it in a trusted environment and sanitize before sharing.")}</p>
    </details>
  </section>;
}

type Choice = Sample | "current" | "file";
export function WorkflowProbe({zh,current,supplemented,save,children}:{
  zh:boolean; current?:ProbeInput; supplemented:boolean; save:Save; children:ReactNode;
}) {
  const t:Text = (cn,en) => zh ? cn : en;
  const labels = {
    current:supplemented ? t("补件后的任务","Supplemented workflow") : t("当前任务","Current workflow"),
    conflict:t("库存冲突","Stock conflict"), agree:t("库存一致","Matching stock"),
    hidden_conflict:t("盲区 · 预留量冲突","Hidden field · conflict"), hidden_agree:t("盲区 · 预留量一致","Hidden field · match"),
    file:t("导入报告中的任务","Imported workflow")
  };
  const initial = current ? "current" : "conflict";
  const [choice,setChoice] = useState<Choice>(initial);
  const [limit,setLimit] = useState("2");
  const [imported,setImported] = useState<ProbeInput>();
  const [saved,setSaved] = useState<ProbeFile>();
  const [pending,setPending] = useState(false);
  const [error,setError] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  function reset() {
    active.current?.abort();
    active.current = null;
    setError(""); setPending(false); setSaved(undefined);
  }
  useEffect(()=>()=>active.current?.abort(),[]);
  async function run(upload?:File) {
    const source = upload ?? (choice === "file" ? imported : choice === "current" ? current : choice);
    if (!source) return;
    active.current?.abort();
    const controller = active.current = new AbortController();
    const timer = setTimeout(()=>controller.abort(),20000);
    setPending(true); setError("");
    try {
      const next = await probeWorkflow(source,Number(limit),controller.signal);
      if (active.current !== controller) return;
      if (upload) {
        setImported(next.report.input);
        setChoice("file");
        setLimit(String(next.report.limit));
      }
      setSaved(next);
    } catch (err) {
      if (active.current === controller) setError(err instanceof Error ? err.message : "INVALID");
    } finally {
      clearTimeout(timer);
      if (active.current === controller) { active.current = null; setPending(false); }
    }
  }
  const valid = validLimit(Number(limit));
  return <>
    <div className="wp-bar">
      <strong><Icon name="look"/>{t("按需取证","Targeted reads")}</strong>
      <select className="wp-source" aria-label={t("取证任务","Workflow to check")} value={choice}
        onChange={e=>{reset(); setChoice(e.target.value as Choice);}}>
        {current && <option value="current">{labels.current}</option>}
        {(["conflict","agree","hidden_conflict","hidden_agree"] as const).map(k=><option key={k} value={k}>{labels[k]}</option>)}
        {imported && <option value="file">{labels.file}</option>}
      </select>
      <label>{t("查询上限","Read limit")}
        <input className="wp-limit" type="number" min="1" max="32" step="1" value={limit} aria-invalid={!valid}
          onChange={e=>{reset(); setLimit(e.target.value);}}/>
      </label>
      <button className="wp-run" disabled={!valid} onClick={()=>run()}>{t("比较取证路径","Compare paths")}</button>
      <button className="wp-open" onClick={()=>file.current?.click()}>{t("导入取证报告","Open probe report")}</button>
      <input ref={file} className="wp-file" hidden type="file" accept=".json" onChange={e=>{
        const f=e.target.files?.[0]; e.target.value=""; if (f) void run(f);
      }}/>
      {(pending || saved || error || imported) && <button className="wp-close" onClick={()=>{
        reset(); setChoice(initial); setImported(undefined); setLimit("2");
      }}>{t("返回调查","Back to review")}</button>}
    </div>
    {!valid && <p role="alert">{t("查询上限请输入 1 到 32 的整数。","Enter a whole number from 1 to 32.")}</p>}
    {pending ? <p role="status">{t("正在核对两版取证路径…","Checking both read paths…")}</p> :
      error && <p role="alert">{error === "OFFLINE" ? t("请启动本机评测服务。","Start the local lab.") :
        t("无法核实取证报告，请检查原件、版本与 256 KiB 上限。","Could not verify the report. Check the original file, version and 256 KiB limit.")}
        {saved && t(" 下方保留上次结果。"," Previous result shown below.")}</p>}
    {!pending && saved && <ProbeResult key={saved.sha256} saved={saved} origin={labels[choice]} t={t} save={save}/>}
    <div hidden={pending || !!saved}>{children}</div>
  </>;
}
