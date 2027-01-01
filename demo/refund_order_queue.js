// All counts and actions use the latest visible desk positions. Never read
// the order book's original findings or contact a holder while filtering.
const states = ["open","waiting","hold","confirmed","rolled_back"];

export function matchesState(row, key) {
  if (key === "follow") return row.state === "waiting" || row.state === "hold" ||
    !!(row.item?.review || row.item?.excluded);
  if (key === "excluded") return !!row.item?.excluded;
  if (key === "unknown") return ["open","waiting","hold"].includes(row.state);
  return !key || row.state === key;
}

export function nextSteps(row,t) {
  const steps = [];
  const item = row.item;
  if (!item) return steps;
  if (item.excluded) steps.push(t("追查错件来源","Trace the mismatch"));
  if (item.needs_ticket || item.needs_events) {
    const files = item.needs_ticket && item.needs_events ? t("两份原件","both originals")
      : item.needs_ticket ? t("原工单","the ticket") : t("事件文件","the event file");
    steps.push((row.state === "waiting" ? t("补交","Supply ") : t("已停止，人工核对","Closed · Review "))+files);
  } else if (row.state === "hold") {
    steps.push(t("交易状态不明，人工核账","Unknown state · Reconcile manually"));
  } else if (item.review && !item.excluded) {
    steps.push(t("人工复核记录","Review the record"));
  }
  return steps;
}

export function overview(panel, rows, label, choose, {add,t,money}) {
  const root=add(panel,"section",undefined,"queueOverview");
  root.setAttribute("aria-label",t("全簿进度","All orders"));
  const sum=list=>money(list.reduce((v,r)=>v+r.minor,0));
  const head=add(root,"div",undefined,"queueHead");
  add(head,"strong",t("全簿","All orders")+" · "+rows.length+t(" 笔",""));
  add(head,"span",t("申请总额 ","Total requested ")+sum(rows));
  const reset=add(head,"button",t("清空筛选","Clear filters"),"plain");
  reset.id="clearOrders";
  reset.onclick=()=>choose("");
  const grid=add(root,"div",undefined,"queueStats");
  const buttons=new Map();
  function option(parent,key) {
    const list=rows.filter(r=>matchesState(r,key));
    const button=add(parent,"button");
    button.dataset.queue=key;
    button.onclick=()=>choose(key);
    buttons.set(key,button);
    add(button,"span",label(key));
    add(button,"strong",list.length);
    add(button,"small",sum(list));
    return button;
  }
  for (const key of states) option(grid,key);
  const line=add(root,"div",undefined,"queueFollow");
  option(line,"follow");
  const trace=option(line,"excluded");
  trace.hidden=!rows.some(r=>r.item?.excluded);
  add(line,"span",t("待跟进含待补件、转人工和需复核的工单，每单只计一次。","Follow-up includes missing files, escalations and reviews. Each order counts once."));
  return key=>buttons.forEach((button,id)=>button.setAttribute("aria-pressed",String(key===id)));
}

const relations = {
  ">": [">","超过","大于","高于","over","above","more than"],
  ">=": [">=","至少","不低于","大于等于","at least"],
  "<": ["<","低于","小于","少于","under","below","less than"],
  "<=": ["<=","至多","不超过","不高于","小于等于","at most"],
  "=": ["=","等于","exactly"]
};
const compare = (op,a,b) => ({">":a>b,">=":a>=b,"<":a<b,"<=":a<=b,"=":a===b})[op];

function fen(value) {
  const scaled=/^([一二三四五六七八九两])([百千万])$/.exec(value);
  if (scaled) return ("一二三四五六七八九".indexOf(scaled[1].replace("两","二"))+1)*
    ({"百":100,"千":1000,"万":10000})[scaled[2]]*100;
  const [units,decimal=""]=value.split(".");
  return Number(units)*100+Number(decimal.padEnd(2,"0"));
}

// Consume the whole expression. Never silently drop a qualifier and expose
// an overly broad selection to the batch action.
export function orderQuery(raw, words, channels, {t,money}) {
  const key=raw.normalize("NFKC").trim().toLowerCase();
  const error=t("无法完整识别。试试「微信支付 转人工 超过5000元」，或清空后用筛选框。",
    "Could not match all terms. Try “WeChat Pay Escalate over 5000” or clear the filters.");
  if (!key) return {test:()=>true};
  if (/到账|received by|customer received/.test(key)) {
    const alternative=key.replace(/还没确认到账|尚未确认到账|未确认到账/,"未查明");
    const suggestion=alternative!==key && !alternative.includes("到账") &&
      orderQuery(alternative,words,channels,{t,money}).summary ? alternative : null;
    return {error:t("顾客是否到账需另查。未查明指待调查、待补件和转人工。",
      "Customer receipt needs a separate check. Unresolved covers open, waiting and escalated orders."),suggestion};
  }
  if (/^¥?\d{1,9}\.\d{1,2}$/.test(key)) {
    const value=fen(key.replace(/^¥/,""));
    return {test:r=>r.minor===value, summary:"= "+money(value)};
  }
  const aliases=[];
  for (const [kind,keys] of Object.entries({state:[...states,"follow","excluded","unknown"],
      channel:channels,priority:["urgent","high","normal"]})) {
    for (const id of keys) for (const word of words[id]) aliases.push([word.toLowerCase(),kind,id]);
  }
  for (const [op,options] of Object.entries(relations)) for (const s of options) aliases.push([s,"amount",op]);
  aliases.sort((a,b)=>b[0].length-a[0].length);
  let rest=key.replace(/^(?:帮我)?(?:查一下|查找|查看|列出|筛选|找出|show me |show |find )/,"")
    .replace(/(?:的)?(?:退款订单|退款|订单| orders| refunds)$/,"").trim();
  const terms={};
  while (rest) {
    const amountPrefix=rest.startsWith("金额") || rest.startsWith("申请额");
    if (amountPrefix) rest=rest.replace(/^(?:金额|申请额)\s*/,"");
    const token=aliases.find(([word])=>rest.startsWith(word));
    if (amountPrefix && token?.[1]!=="amount") return {error};
    if (!token) {
      if (Object.keys(terms).length || /[<>=¥]|金额|元$|\d+\.\d+\.|^\d+\.\d{3}|超过|低于|以上|以下/.test(key)) return {error};
      return {literal:key};
    }
    const [word,kind,id]=token;
    if (terms[kind]) return {error};
    rest=rest.slice(word.length).trimStart();
    if (kind==="amount") {
      const amount=/^¥?\s*(\d{1,9}(?:\.\d{1,2})?|[一二三四五六七八九两][百千万])\s*元?/.exec(rest);
      if (!amount) return {error};
      terms.amount={op:id,value:fen(amount[1])};
      rest=rest.slice(amount[0].length);
    } else terms[kind]=id;
    rest=rest.trim().replace(/^[、,]\s*/,"");
  }
  if (!Object.keys(terms).length) return {error};
  const {channel,state,priority,amount}=terms;
  const summary=[channel,state,priority].filter(Boolean).map(id=>t(...words[id]));
  if (amount) summary.push(amount.op+" "+money(amount.value));
  if (state==="unknown") summary.push(t("待调查、待补件、转人工","Open, waiting or escalated"));
  return {summary:summary.join(" · "),test:r=>
    (!channel || channel===r.channel) && (!priority || priority===r.priority) && matchesState(r,state) &&
    (!amount || compare(amount.op,r.minor,amount.value))};
}
