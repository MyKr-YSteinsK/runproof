import { matchesState, nextSteps } from "./order-queue.js";

const names = {
  entered:["新增待办","New follow-up"], updated:["待办有变化","Updated"],
  left:["离开待办","Left queue"], other:["其他记录更新","Other changes"], unchanged:["待办未变","Unchanged"],
};
const actions = {
  trace_mismatch:["追查错件来源","Trace mismatch"], supply_events:["补交事件文件","Supply event file"],
  supply_ticket:["补交原工单","Supply ticket"], review_record:["复核记录","Review record"],
  review_events:["已停止，人工核对事件文件","Closed · Review event file"],
  review_ticket:["已停止，人工核对原工单","Closed · Review ticket"],
  check_state:["交易状态不明，人工核账","Unknown state · Reconcile manually"],
};
const states = {waiting:["待补件","Waiting"],hold:["转人工","Escalated"],confirmed:["已入账","Posted"],rolled_back:["已回滚","Rolled back"]};
const anchorPattern=/^[1-9][0-9]{0,2}:[a-f0-9]{64}$/;
let expanded=false, baseline="", receipt, comparison;

function pending(saved) {
  return saved.cases.map(item=>({...saved.orders[item.turn-1],item,turn:item.turn,state:item.decision || "waiting"}))
    .filter(row=>matchesState(row,"follow")).sort((a,b)=>b.minor-a.minor || a.turn-b.turn);
}

export async function receiveQueue(data, saved, previous, verifyBytes, downloadFile) {
  comparison=null;
  if (previous && data.error==="QUEUE_HISTORY") {
    comparison={count:saved.queue_positions,error:true};
    return;
  }
  const rows=pending(saved);
  const anchor=data.count+":"+data.sha256;
  if (!anchorPattern.test(anchor) || data.revision!==saved.worklist.revision || data.count!==saved.queue_positions ||
      data.record_sha256!==saved.pin || data.queue.started!==saved.cases.length ||
      rows.length!==data.queue.count || rows.length!==data.queue.items.length ||
      rows.reduce((v,r)=>v+r.minor,0)!==data.queue.requested_fen ||
      rows.some((row,i)=>{
        const r=data.queue.items[i];
        return r.record_sha256!==row.item.pin || r.turn!==row.turn || r.order!==row.number ||
          r.requested_fen!==row.minor || r.decision!==row.state;
      })) throw Error("queue");
  if (previous) {
    if (data.previous!==previous || !Array.isArray(data.changes) || data.changes.some(change=>
      !Object.hasOwn(names,change.change) || saved.orders[change.turn-1]?.number!==change.order ||
      !saved.cases.some(c=>c.turn===change.turn && c.pin===change.record_sha256))) throw Error("queue");
    comparison=data;
    return;
  }
  const bytes=await verifyBytes(data.content,data.sha256);
  const packet=JSON.parse(data.content);
  if (data.bytes!==bytes.length || packet.schema!=="runproof-order-queue/v1" ||
      packet.records.length!==data.count || JSON.stringify(packet.queue)!==JSON.stringify(data.queue)) throw Error("queue");
  const name="order-queue-"+data.sha256.slice(0,12)+".json";
  downloadFile(bytes,name);
  receipt={name,anchor,sha:data.sha256,count:data.count};
  if (!baseline) baseline=anchor;
}

export function mountQueue(panel,saved,active,{add,t,money,send,copyable,deskCommand}) {
  const box=add(panel,"details",undefined,"orderShift");
  panel.querySelector(".queueOverview").after(box);
  box.id="orderShift";
  box.open=expanded;
  box.ontoggle=()=>{if (box.isConnected) expanded=box.open;};
  const rows=pending(saved);
  const sum=money(rows.reduce((v,r)=>v+r.minor,0));
  add(box,"summary",t("整簿交班与变化对照","Shift handover and changes")).id="queueToggle";
  const head=add(box,"div",undefined,"bar");
  add(head,"strong",t("待跟进 "+rows.length+" 笔 · 申请额 ","Follow-up "+rows.length+" · Requested ")+sum).id="queueSize";
  const revision=saved.worklist.revision;
  const request=previous=>send({op:"queue",revision,previous});
  const save=add(head,"button",t("下载整簿交班文件","Download shift file"),"primary");
  save.id="queueSave";
  save.onclick=()=>request("");
  add(box,"p",t("含全部订单原件及已保存的调查历史，不受筛选影响。只交给可信接班人。待办按申请额从高到低排列。",
    "All order originals and saved investigations, regardless of filters. Share only with a trusted colleague. Largest requests first."),"small");
  const batch=saved.worklist.batch;
  const locked=batch && !batch.cancelled && batch.reports.length<batch.turns.length;
  if (locked) add(box,"p",t("本批尚未查完。文件只交接已保存的调查，余单须在原工作台继续。",
    "Batch in progress. Only saved investigations are included. Continue the rest in the original desk."),"warn");
  function link(parent,turn,title,detail) {
    const current=turn===active;
    const clickable=current || (!locked && saved.round<saved.limit);
    const node=add(parent,clickable ? "button" : "div",undefined,"shiftLine");
    add(node,"strong",title);
    add(node,"span",detail);
    add(node,"span",current ? t("本单 ↓","Current ↓") : clickable ? "↗" : "");
    if (clickable) node.onclick=()=>{
      if (current) document.getElementById("focus").scrollIntoView({block:"start"});
      else send({op:"resume",turn,pin:saved.cases.find(c=>c.turn===turn).pin});
    };
  }
  if (receipt) {
    const stamp=add(box,"details",undefined,"shiftStamp");
    const current=receipt.count===saved.queue_positions;
    stamp.open=current && !comparison;
    add(stamp,"summary",(current ? t("请确认下载 · 交班码与核验命令","Check downloads · Code and command") :
      t("上次导出 · 进度已更新","Earlier export · Desk changed"))+" · "+receipt.name);
    add(stamp,"p",t("另存交班码，通过另一条可信渠道传递。文件放到可信源码的 .local 目录后运行，改名时同步调整路径。",
      "Share the shift code separately. Move the file to .local in trusted source before checking. Adjust renamed paths."));
    copyable(stamp,"code",receipt.anchor,t("复制交班码","Copy shift code")).id="queueCode";
    const cmd=deskCommand("python -E -S -B -X utf8 -m demo.refund_walk desk-queue-check .local/"+receipt.name+" "+receipt.sha);
    copyable(stamp,"pre",cmd,t("复制核验命令","Copy verification command")).id="queueCommand";
  }
  const form=add(box,"form",undefined,"shiftCompare");
  const input=add(form,"input");
  input.id="queueBaseline";
  input.placeholder=t("上次交班码 · 保存位置数:SHA-256","Earlier shift code · count:SHA-256");
  input.setAttribute("aria-label",input.placeholder);
  input.value=baseline;
  input.maxLength=68;
  const compare=add(form,"button",t("核对交班后变化","Check changes"));
  compare.id="queueCompare";
  const message=add(box,"div");
  message.id="queueChanges";
  message.setAttribute("role","status");
  input.oninput=()=>{baseline=input.value.trim();comparison=null;message.replaceChildren();};
  form.onsubmit=e=>{
    e.preventDefault();
    if (!anchorPattern.test(baseline)) {
      message.textContent=t("请粘贴完整交班码，包含冒号前的保存位置数。","Paste the full code including the count before the colon.");
      return;
    }
    request(baseline);
  };
  if (comparison?.count===saved.queue_positions) {
    if (comparison.error) add(message,"p",t("交班码与本簿历史不符，无法对照。请核对原文件和交班码。",
      "No matching history. Check the earlier file and code."),"warn");
    else {
      const changes=comparison.changes;
      const count=k=>changes.filter(r=>r.change===k).length;
      add(message,"strong",Object.keys(names).map(k=>t(...names[k])+" "+count(k)).join(" · "));
      add(message,"p",t("仅比较调查记录。离开待办不代表顾客到账，也不允许再次退款。",
        "Investigation history only. Leaving the queue proves neither receipt nor retry permission."),"small");
      const describe=item=>item ? item.actions.map(a=>t(...actions[a])).join(" / ") : t("无待办","No follow-up");
      const list=add(message,"div",undefined,"shiftList");
      for (const r of changes) {
        if (r.change==="unchanged") continue;
        const status=t(...states[saved.cases.find(c=>c.turn===r.turn).decision || "waiting"]);
        link(list,r.turn,r.order+" · "+t(...names[r.change]),describe(r.before)+" → "+describe(r.after)+" · "+status);
      }
    }
  }
  const list=add(box,"div",undefined,"shiftList");
  for (const row of rows) link(list,row.turn,row.number+" · "+money(row.minor),nextSteps(row,t).join(" · "));
}
