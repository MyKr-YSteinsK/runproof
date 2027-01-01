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
  recent:["时间从新到旧","Newest first"], value:["金额从高到低","Largest first"], rank:["紧急优先","Priority first"],
};
const label = (key,t) => t(...words[key]);
const defaults = {query:"",channel:"",state:"",priority:"",sort:"recent",page:0};
let filter = {...defaults};
const size = 5;

export function orderText(o,t) {
  return [o.number, o.at, label(o.channel,t), label(o.line,t), label(o.reason,t)].join(" · ");
}

export function ordersPanel(panel, saved, active, {add,t,money,send}) {
  const progress = new Map(saved.cases.map(c=>[c.turn,c]));
  const rows = saved.rows.map(({turn,ref},i)=>{
    const item = progress.get(turn);
    return {...saved.orders[i],turn,ref,item,state:!item ? "open" : item.decision || "waiting"};
  });
  const controls = add(panel,"div",undefined,"orderFilters");
  const input = add(controls,"input");
  input.type = "search";
  input.placeholder = t("订单号、尾号、金额、日期或原因","Order, reference, amount, date or reason");
  input.setAttribute("aria-label",input.placeholder);
  input.value = filter.query;
  input.id = "orderSearch";
  input.oninput = () => {filter.query=input.value; filter.page=0; draw();};
  function select(key, title, options) {
    const field = add(controls,"select");
    field.setAttribute("aria-label",title);
    field.id = "order-"+key;
    if (key !== "sort") add(field,"option",title).value = "";
    for (const id of options) add(field,"option",label(id,t)).value = id;
    field.value = filter[key];
    field.onchange = () => {filter[key]=field.value; filter.page=0; draw();};
    return field;
  }
  select("channel",t("全部渠道","All channels"),new Set(rows.map(r=>r.channel)));
  select("priority",t("优先级","Priority"),["urgent","high","normal"]);
  select("state",t("全部进度","All statuses"),["open","waiting","excluded","hold","confirmed","rolled_back"]);
  select("sort",t("排序","Sort"),["recent","value","rank"]);
  const locate = add(controls,"button",t("定位本单","Find current"));
  locate.id = "orderLocate";
  locate.onclick = () => {
    filter={...defaults,page:Math.floor((active-1)/size)};
    input.value="";
    for (const field of controls.querySelectorAll("select")) field.selectedIndex=0;
    draw();
  };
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
    const key = filter.query.trim().toLowerCase().replace(/^¥/,"");
    const hits = rows.filter(r=>{
      if (filter.channel && r.channel!==filter.channel || filter.priority && r.priority!==filter.priority) return false;
      if (filter.state==="excluded" ? !r.item?.excluded : filter.state && r.state!==filter.state) return false;
      if (!key) return true;
      if (/^\d+\.\d{1,2}$/.test(key)) return r.minor===Math.round(Number(key)*100);
      return [r.number,r.ref,r.at,money(r.minor),...words[r.line],...words[r.reason]].join(" ").toLowerCase().includes(key);
    });
    const ranks = ["urgent","high","normal"];
    if (filter.sort==="rank") hits.sort((a,b)=>ranks.indexOf(a.priority)-ranks.indexOf(b.priority));
    if (filter.sort==="value") hits.sort((a,b)=>b.minor-a.minor);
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
      button.disabled=active===o.turn || saved.round>=saved.limit || (!o.item && saved.worklist?.remaining===0);
      add(button,"small",o.at.slice(5));
      add(button,"code",o.number+" · …"+o.ref);
      add(button,"span",label(o.line,t)+" / "+label(o.reason,t));
      add(button,"span",label(o.channel,t));
      add(button,"b",money(o.minor));
      add(button,"span",label(o.priority,t)).dataset.rank=o.priority;
      const status = o.item?.excluded ? "excluded" : o.state;
      add(button,"span",label(status,t)).dataset.state=status;
      button.onclick = () => send(o.item ? {op:"resume",turn:o.turn,pin:o.item.pin} : {op:"begin",turn:o.turn,start:"ticket"});
    }
  }
  if (!filter.query && !filter.state && !filter.priority && !filter.channel && filter.sort==="recent")
    filter.page=Math.floor((active-1)/size);
  draw();
}
