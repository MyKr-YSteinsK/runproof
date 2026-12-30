import { readRecovery, RecoveryUnavailable, useRequestRegistration } from "./useRequestRegistration";
import {useEffect,useState} from 'react';
import {AppShell} from '../../components/AppShell';
import {useI18n} from '../../i18n';
import {navigate} from '../../app/navigation';
import {crossCopy, reviewedUnavailable, reviewedVerifierHint} from './crossDomainCopy';
import * as api from './crossDomainApi';
import './lab.css';
const BASE='/effectwitness/cross-domain';const PENDING='runproof.rpf60.pending';const ACTIVE='runproof.rpf60.active';
const pretty=(x:unknown)=>JSON.stringify(x,null,2);
export function CrossDomainPage({path,search}:{path:string;search:string}){
 const {locale}=useI18n();const c=crossCopy[locale];const sid=path.match(/^\/effectwitness\/cross-domain\/sessions\/(rpf60-session-[a-f0-9]{16})$/)?.[1];
 const registration = useRequestRegistration();
 const isReviewed=path===BASE+'/reviewed';const valid=path===BASE||!!sid||isReviewed;
 const [s,setS]=useState<api.CrossSession|null>(null),[cap,setCap]=useState<api.CrossCapability|null>(null),[error,setError]=useState(''),[online,setOnline]=useState(false),[rev,setRev]=useState(0),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[url,setUrl]=useState(''),[hashChecked,setHashChecked]=useState(false);
 const [pending, setPending] = useState(() => readRecovery(() => sessionStorage.getItem(PENDING)));
 const active = readRecovery(() => sessionStorage.getItem(ACTIVE));
 const canStart = online && cap?.enabled === true && pending !== undefined && !pending && !busy;
 useEffect(()=>{let disposed=false;let timer:ReturnType<typeof setTimeout>|undefined;setS(null);setCap(null);setConfirm(false);setOnline(false);setUrl('');setHashChecked(false);
  async function load(){try{const x=isReviewed?await api.getReviewed():sid?await api.getSession(sid):await api.capabilities();if(disposed)return;setOnline(true);setError('');if(sid||isReviewed)setS(x as api.CrossSession);else setCap(x as api.CrossCapability);if(sid&&!api.TERMINAL.has((x as api.CrossSession).status))timer=setTimeout(()=>void load(),1200);}catch(e){if(!disposed){setOnline(false);setError(e instanceof Error?e.message:'GATEWAY_UNAVAILABLE');}}}
  if(valid)void load();return()=>{disposed=true;if(timer)clearTimeout(timer);};
 },[sid,isReviewed,valid,rev]);
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
 function go(id:string){sessionStorage.setItem(ACTIVE,id);sessionStorage.removeItem(PENDING);setPending('');navigate(BASE+'/sessions/'+id);}
 async function start() {
   if (!canStart || !confirm || !cap?.nonce) return;
   const id = registration.register(undefined, id => sessionStorage.setItem(PENDING, id));
   if (!id) return;
   setPending(id); setBusy(true);
   try { go((await api.createSession(id, cap.nonce)).session_id); }
   catch (e) { setError(e instanceof Error ? e.message : "CREATE_UNKNOWN"); setOnline(false); }
   finally { setBusy(false); }
 }
 async function recover() {
   if (!pending || busy) return;
   setBusy(true);
   try { go((await api.recoverSession(pending)).session_id); }
   catch (e) { setError(e instanceof Error ? e.message : "REQUEST_UNKNOWN"); }
   finally { setBusy(false); }
 }
 const selected=s?.events.find(e=>e.event_id===new URLSearchParams(search).get('event'));
 const status=(x:string)=>x+' · '+(c.states[x as keyof typeof c.states]||x);
 return <AppShell lab crossDomain surfaceName={locale === "zh-CN" ? "跨域实验" : "Cross-domain lab"}><section className="ew-lab ew-cross"><header className="ew-heading"><span className="ew-source">{isReviewed?'REVIEWED · RPF-59':sid?'LIVE · RPF-60':'LOCAL GATEWAY'}</span><h1>{c.title}</h1><p>{c.subtitle}</p><nav className="ew-cross-links"><a href={BASE}>{c.back}</a><a href={BASE+'/reviewed'}>{c.reviewed}</a><a href="/effectwitness">{locale==='zh-CN'?'订单 / 运维 Lab':'Order / ops Lab'}</a><a href="/effectwitness/recorded">RPF-46 RECORDED</a><a href="/effectwitness/explorations">{locale==='zh-CN'?'订单 PGE':'Order PGE'}</a></nav></header>
 {(!valid||error)&&<div className="ew-error" role="alert"><strong>{valid?error:'INVALID_LAB_ROUTE'}</strong>
  <p>{error === "INVALID_CROSS_CAPABILITIES"
    ? locale === "zh-CN"
      ? "网关的启动信息不完整或相互矛盾。已停用新会话。请重新连接并检查当前可用次数，旧请求仍可查询。"
      : "The gateway returned incomplete or inconsistent start details. New sessions are disabled. Reconnect and check availability. You can still look up an existing request."
    : isReviewed && error.startsWith("REVIEWED_") ? reviewedUnavailable[locale] : c.offline}</p>
  <button onClick={()=>setRev(x=>x+1)}>{c.reconnect}</button></div>}
 {!sid && !isReviewed && valid && <section className="ew-panel">
   <h2>{c.live}</h2><p>{c.limits}</p><p>{c.scope}</p>
   <p>{cap?.reason || "UNAVAILABLE"} · {cap?.remaining_sessions ?? 0}</p>
   <label className="ew-confirm"><input type="checkbox" checked={confirm} disabled={!canStart}
     onChange={e => setConfirm(e.target.checked)} />{c.confirm}</label>
   <button className="ew-primary" disabled={!canStart || !confirm} onClick={() => void start()}>{c.start}</button>
   {pending === undefined ? <RecoveryUnavailable /> : registration.notice}
   {pending && <div role="status"><p>{c.unknown}</p><code>{pending}</code>
     <button disabled={busy} onClick={() => void recover()}>{c.recover}</button></div>}
   {active && <p><a href={BASE + "/sessions/" + active}>{active}</a></p>}
 </section>}
 {s&&<><section className="ew-session" aria-live="polite"><strong>{online?status(s.status):'UNAVAILABLE / SNAPSHOT'}</strong><code>{s.session_id}</code><button onClick={()=>setRev(x=>x+1)}>{c.reconnect}</button>{s.error_code&&<p role="alert">{s.error_code}</p>}{s.source==='LIVE'&&!api.TERMINAL.has(s.status)&&<><button disabled={!online||s.cancel_requested} onClick={()=>void api.cancelSession(s.session_id).then(setS).catch(e=>setError(e.message))}>{c.cancel}</button><p>{c.cancelNote}</p></>}</section>
 <section className="ew-panel"><h2>{c.source}</h2><p>{s.source} · REAL_PROVIDER_EXPLORER · RATIONALE_NOT_RECORDED</p><p>{c.scope}</p><code>{s.source_sha256}</code><p>{c.trust}</p><details><summary>{c.details}</summary><pre>{pretty(s.boundaries)}</pre></details></section>
 <section className="ew-panel"><h2>{c.timeline} · {s.events.length}</h2><ol className="ew-events ew-cross-timeline">{s.events.map(e=><li key={e.event_id}><a href={path+'?event='+e.event_id} aria-current={selected?.event_id===e.event_id?'step':undefined} onClick={ev=>{ev.preventDefault();navigate(path+'?event='+e.event_id);}}>{e.seq} · {e.type}<small>{e.round??'—'} · {e.domain??'—'}</small></a></li>)}</ol>{selected&&<pre tabIndex={0}>{pretty(selected)}</pre>}</section>
 {s.rows.map(r=><section className="ew-panel" key={r.run_id}><h2>{r.round} · {r.candidate_id}</h2><code>{r.run_id}</code><p>{r.target_source} · {r.authority}</p><strong>{status(r.status)}</strong><p>{r.tool_call_id} · {r.response_id}</p><h3>{c.diff}</h3>{r.state_diff&&<table className="ew-diff"><thead><tr><th>Field</th><th>{c.before}</th><th>{c.after}</th></tr></thead><tbody>{Object.entries(r.state_diff).map(([k,x])=><tr key={k}><th>{k}</th><td>{pretty(x.before)}</td><td>{pretty(x.after)}</td></tr>)}</tbody></table>}<p>{status(r.fault_status||'NOT_TRIGGERED')} · {pretty(r.fault)}</p><h3>{c.feedback}</h3><code>{r.feedback_sha256}</code><details><summary>{c.feedback}</summary><pre>{pretty({input:r.input,feedback:r.feedback,cleanup:r.cleanup})}</pre></details></section>)}
 <section className="ew-panel"><h2>{c.witness}</h2><p>{s.witness?.status||c.notIssued}</p>{s.witness&&<><code>{s.witness.sha256}</code><p>{pretty(s.witness.verifier)}</p><button disabled={!online||busy} onClick={()=>{setBusy(true);void api.witnessBytes(s).then(raw=>{setUrl(URL.createObjectURL(new Blob([raw.slice().buffer],{type:'application/json'})));setHashChecked(true);}).catch(e=>{setError(e.message);setHashChecked(false);}).finally(()=>setBusy(false));}}>{c.check}</button><p role="status">{hashChecked?'RAW_SHA256_CHECKED':'RAW_SHA256_NOT_CHECKED'}</p>{url&&online&&<a href={url} download={s.session_id+'-witness.json'}>{c.download}</a>}{s.source === 'REVIEWED' && <p>{reviewedVerifierHint[locale]}</p>}<pre>{`python -B -m runtime.runproof_runtime.effectwitness.${s.source==='REVIEWED'?'pge_select_verify':'lab_cross_domain_verify'} <downloaded-witness.json> --sha256 ${s.witness.sha256}`}</pre></>}<p>{c.trust}</p></section>
 <section className="ew-panel"><h2>{c.usage}</h2><pre>{pretty({actual:s.usage,reserved:s.reserved_budget,research:s.research})}</pre></section></>}
 </section></AppShell>;
}
