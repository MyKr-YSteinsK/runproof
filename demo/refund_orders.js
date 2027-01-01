import {matchesState, nextSteps, orderQuery, overview} from "./order-queue.js";

// Public order metadata only. A channel, amount or priority never supplies a finding.
const words = {
  wechat:["微信支付","WeChat Pay"], alipay:["支付宝","Alipay"], unionpay:["银联","UnionPay"],
  card:["银行卡","Bank card"], wallet:["账户余额","Account credit"], corporate:["对公转账","Bank transfer"],
  retail:["零售","Retail"], travel:["出行","Travel"], software:["企业软件","Software"], hotel:["酒店","Hotel"],
  food:["餐饮","Food"], logistics:["物流","Logistics"], devices:["数码","Electronics"], events:["票务","Events"],
  return:["退货退款","Return"], damage:["破损赔付","Damage"], short:["缺货少件","Short shipment"],
  price:["差价退还","Price adjustment"], cancel:["订单取消","Cancellation"], reschedule:["改签退差","Rescheduling"],
  duplicate:["重复扣款","Duplicate charge"], renewal:["取消续费","Renewal"], downgrade:["套餐降级","Downgrade"],
  deposit:["押金退回","Deposit"], freight:["运费调整","Freight"], urgent:["紧急","Urgent"], high:["优先","High"],
  normal:["常规","Normal"], open:["待调查","Open"], waiting:["待补件","Waiting"], hold:["转人工","Escalate"],
  confirmed:["已入账","Posted"], rolled_back:["已回滚","Rolled back"], excluded:["错件待查","Trace mismatch"],
  follow:["待跟进","Follow-up"], unknown:["未查明","Unresolved"],
  recent:["时间从新到旧","Newest first"], value:["金额从高到低","Largest first"], rank:["紧急优先","Priority first"],
};
const label = (key,t) => t(...words[key]);
const defaults = {query:"",channel:"",state:"",priority:"",sort:"recent",page:0};
let filter = {...defaults};
let compactBatch = true;
const size = 5;

export function orderText(o,t) {
  return [o.number, o.at, label(o.channel,t), label(o.line,t), label(o.reason,t)].join(" · ");
}

function batchPanel(panel, saved, rows, hits, active, {add,t,money,send,investigate,runner}) {
  panel.replaceChildren();
  if (!saved.batch_limit) return;
  const batch = saved.worklist.batch;
  const done = batch?.reports.length || 0;
  const pending = batch && !batch.cancelled && done < batch.turns.length;
  const sum = list => money(list.reduce((v,r)=>v+r.minor,0));
  const action = (parent,id,title,fn,primary=false) => {
    const item = add(parent,"button",title,primary ? "primary" : "");
    item.id=id;
    item.onclick=fn;
    return item;
  };
  const showRows = (parent,items,reports=[]) => {
    const list = add(parent,"div",undefined,"batchRows");
    items.forEach((o,i)=>{
      const report = reports[i];
      const link = report && !pending && !runner && o.item?.pin===report.pin && o.turn!==active && saved.round<saved.limit;
      const row = add(list,link ? "button" : "div");
      add(row,"code",o.number);
      add(row,"span",money(o.minor));
      if (report) {
        const name=label(report.decision,t)+(o.item?.pin!==report.pin ? t("（旧记录）"," (previous)") : "");
        add(row,"b",name+(link ? " ↗" : "")).dataset.state=report.decision;
        if (link) {
          row.dataset.report=o.turn;
          row.onclick=()=>send({op:"resume",turn:o.turn,pin:report.pin});
        }
      } else add(row,"span",label(o.channel,t));
    });
  };
  if (runner) {
    compactBatch=false;
    const bar=add(panel,"div",undefined,"bar");
    const n=pending ? done : 0;
    add(bar,"strong",t("正在核对第 ","Checking order ")+(n+1)+t(" 笔",""));
    const pause=action(bar,"batchPause",t("本笔完成后暂停","Pause after this order"),()=>{
      runner.pause=true;
      pause.disabled=true;
      pause.textContent=t("正在保存本笔","Finishing this order");
    });
  }
  if (batch && (!runner || pending)) {
    const items=batch.turns.map(n=>rows[n-1]);
    const container=pending ? panel : add(panel,"details",undefined,"batchHistory");
    if (!pending) {
      container.open=!compactBatch;
      container.ontoggle=()=>{if (container.isConnected) compactBatch=!container.open;};
    }
    const bar=pending ? add(container,"div",undefined,"bar") : add(container,"summary");
    const state=batch.cancelled ? t("已结束","Ended") : pending ?
      t("批量核对","Batch review") : t("核对完成","Complete");
    add(bar,"strong",(pending ? "" : t("最近一批 · ","Last batch · "))+state+" · "+done+" / "+items.length).id="batchStatus";
    add(bar,"span",t("已查申请额 ","Reviewed requests ")+sum(items.slice(0,done)));
    const groups=add(container,"div",undefined,"batchTotals");
    for (const id of ["hold","confirmed","rolled_back"]) {
      const subset=items.filter((_,i)=>batch.reports[i]?.decision===id);
      const section=add(groups,"div");
      section.dataset.state=id;
      add(section,"span",label(id,t)+" · "+subset.length);
      add(section,"b",sum(subset));
    }
    const details=add(container,"div");
    details.hidden=!!runner;
    add(details,"small",t("本批明细 · 不随筛选变化 · 金额均为申请额",
      "Batch details · Independent of filters · Requested amounts"));
    showRows(details,items.slice(0,done),batch.reports);
    if (pending && !runner) {
      add(panel,"strong",t("剩余待查 ","Remaining ")+(items.length-done)+" · "+sum(items.slice(done)));
      showRows(panel,items.slice(done));
      const actions=add(panel,"div",undefined,"actions");
      action(actions,"batchResume",t("继续核对","Continue review"),()=>investigate(batch.turns,done),true);
      action(actions,"batchCancel",t("结束本批，余单留待调查","End batch and leave rest open"),
        ()=>send({op:"cancel_batch",turns:batch.turns,index:done,revision:saved.worklist.revision}));
    }
  }
  if (pending || runner) return;
  const eligible=hits.filter(o=>!o.item);
  const selected=eligible.slice(0,Math.min(saved.batch_limit,saved.limit-saved.round,saved.worklist.remaining));
  if (!selected.length) return;
  const preview=add(panel,"details",undefined,"batchPreview");
  const summary=add(preview,"summary",t("批量核对筛选结果","Review filtered orders")+" · "+
    t("未开始的前 "+selected.length+" 笔","First "+selected.length+" unopened")+" · "+sum(selected));
  summary.id="batchPreview";
  add(preview,"p",t("按筛选排序跨页选取，跳过已开始的工单。逐笔核对申请和交易记录，只查账，不发起退款。",
    "Uses filtered order across pages. Skips started cases. Checks both originals without issuing refunds."));
  showRows(preview,selected);
  action(preview,"batchStart",t("确认核对这 "+selected.length+" 笔","Check these "+selected.length+" orders"),
    ()=>investigate(selected.map(o=>o.turn),0),true);
}

export function ordersPanel(panel, saved, active, api) {
  const {add,t,money,send} = api;
  const progress = new Map(saved.cases.map(c=>[c.turn,c]));
  const rows = saved.rows.map(({turn,ref},i)=>{
    const item = progress.get(turn);
    return {...saved.orders[i],turn,ref,item,state:!item ? "open" : item.decision || "waiting"};
  });
  const mark=overview(panel,rows,key=>label(key,t),choose,api);
  const controls = add(panel,"div",undefined,"orderFilters");
  const input = add(controls,"input");
  input.type = "search";
  input.placeholder = t("订单号、原因或条件，如「转人工 超过5000元」","Order, reason or “Escalate over 5000”");
  input.maxLength=120;
  input.setAttribute("aria-label",input.placeholder);
  input.value = filter.query;
  input.id = "orderSearch";
  input.oninput = () => {filter.query=input.value; filter.page=0; compactBatch=true; draw();};
  function select(key, title, options) {
    const field = add(controls,"select");
    field.setAttribute("aria-label",title);
    field.id = "order-"+key;
    if (key !== "sort") add(field,"option",title).value = "";
    for (const id of options) add(field,"option",label(id,t)).value = id;
    field.value = filter[key];
    field.onchange = () => {filter[key]=field.value; filter.page=0; compactBatch=true; draw();};
    return field;
  }
  const channels=new Set(rows.map(r=>r.channel));
  select("channel",t("全部渠道","All channels"),channels);
  select("priority",t("优先级","Priority"),["urgent","high","normal"]);
  select("state",t("全部进度","All statuses"),["follow","unknown","open","waiting","excluded","hold","confirmed","rolled_back"]);
  select("sort",t("排序","Sort"),["recent","value","rank"]);
  const locate = add(controls,"button",t("定位本单","Find current"));
  locate.id = "orderLocate";
  locate.onclick = () => choose("",Math.floor((active-1)/size));
  function choose(state, pageNumber=0) {
    compactBatch=true;
    filter={...defaults,state,page:pageNumber,sort:state==="follow" || state==="hold" ? "value" : defaults.sort};
    input.value="";
    for (const field of controls.querySelectorAll("select")) field.value=filter[field.id.slice(6)];
    draw();
  }
  const hint=add(panel,"div",undefined,"orderHint");
  hint.id="orderHint";
  hint.setAttribute("role","status");
  input.setAttribute("aria-describedby",hint.id);
  const batchBox = add(panel,"div",undefined,"orderBatch");
  const list = add(panel,"div",undefined,"orderTable");
  const footer = add(panel,"div",undefined,"bar orderPages");
  const count = add(footer,"span");
  count.id = "orderCount";
  count.setAttribute("aria-live","polite");
  const nav = add(footer,"div");
  const back = add(nav,"button",t("上一页","Previous"));
  const page = add(nav,"span");
  const next = add(nav,"button",t("下一页","Next"));
  back.onclick = () => {filter.page--; draw();};
  next.onclick = () => {filter.page++; draw();};
  function draw() {
    mark(filter.state);
    const query=orderQuery(filter.query,words,channels,api);
    const key=query.literal;
    input.setAttribute("aria-invalid",String(!!query.error));
    hint.hidden=!query.error && !query.summary;
    hint.replaceChildren();
    if (query.error) {
      add(hint,"span",query.error);
      if (query.suggestion) {
        const option=add(hint,"button",t("改查未查明订单","Show unresolved orders"),"plain");
        option.onclick=()=>{input.value=query.suggestion;input.oninput();input.focus();};
      }
    }
    const hits = rows.filter(r=>{
      if (filter.channel && r.channel!==filter.channel || filter.priority && r.priority!==filter.priority) return false;
      if (!matchesState(r,filter.state) || query.error) return false;
      if (!key) return query.test(r);
      return [r.number,r.ref,r.at,money(r.minor),...words[r.line],...words[r.reason]].join(" ").toLowerCase().includes(key);
    });
    const ranks = ["urgent","high","normal"];
    if (filter.sort==="rank") hits.sort((a,b)=>ranks.indexOf(a.priority)-ranks.indexOf(b.priority));
    if (filter.sort==="value") hits.sort((a,b)=>b.minor-a.minor);
    if (query.summary) hint.textContent=t("查询条件 · ","Query · ")+query.summary+
      t(" · 匹配 "+hits.length+" 笔"," · "+hits.length+" matches");
    batchPanel(batchBox,saved,rows,hits,active,api);
    const pages = Math.max(1,Math.ceil(hits.length/size));
    filter.page=Math.max(0,Math.min(filter.page,pages-1));
    page.textContent = (filter.page+1)+" / "+pages;
    back.hidden = filter.page===0;
    next.hidden = filter.page===pages-1;
    count.textContent = hits.length+" / "+rows.length+t(" 笔 · 申请退款合计 "," orders · Requested ")+
      money(hits.reduce((v,o)=>v+o.minor,0));
    list.replaceChildren();
    if (!hits.length) add(list,"p",t("没有匹配的订单，请调整筛选条件。","No orders match these filters."));
    else {
      const header = add(list,"div",undefined,"orderHeader");
      for (const title of t(["申请时间","订单号 · 退款尾号","业务 / 原因","支付渠道","申请退款","优先级","调查进度"],
          ["Requested","Order · Refund ref","Business / Reason","Channel","Requested","Priority","Status"]))
        add(header,"span",title);
    }
    for (const o of hits.slice(filter.page*size,(filter.page+1)*size)) {
      const button = add(list,"button");
      button.dataset.case=o.turn;
      button.setAttribute("aria-current",String(active===o.turn));
      const b=saved.worklist?.batch;
      button.disabled=active===o.turn || saved.round>=saved.limit || (!o.item && saved.worklist?.remaining===0)
        || !!(b && !b.cancelled && b.reports.length<b.turns.length);
      add(button,"small",o.at.slice(5));
      add(button,"code",o.number+" · …"+o.ref);
      add(button,"span",label(o.line,t)+" / "+label(o.reason,t));
      add(button,"span",label(o.channel,t));
      add(button,"b",money(o.minor));
      add(button,"span",label(o.priority,t)).dataset.rank=o.priority;
      add(button,"span",label(o.state,t)).dataset.state=o.state;
      const steps=nextSteps(o,t);
      if (steps.length) add(button,"span",steps.join(" · "),"orderNext");
      button.onclick = () => send(o.item ? {op:"resume",turn:o.turn,pin:o.item.pin} : {op:"begin",turn:o.turn,start:"ticket"});
    }
  }
  if (!filter.query && !filter.state && !filter.priority && !filter.channel && filter.sort==="recent")
    filter.page=Math.floor((active-1)/size);
  draw();
}
