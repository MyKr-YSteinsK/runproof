import { nextSteps } from "./order-queue.js";

const states = {
  changed:["记录更新，待复核","Updated · Recheck"],
  unread:["未读","Unread"], read:["已读","Read"], taken:["已接手","Taken"],
};
const decisions = {
  waiting:["待补件","Waiting"], hold:["转人工","Escalated"],
  confirmed:["已入账","Posted"], rolled_back:["已回滚","Rolled back"],
};
const reasons = {
  check_state:["交易状态不明","Unknown state"], trace_mismatch:["错件","Mismatch"],
  supply:["待补件","Missing files"], review:["人工复核","Manual review"], left:["已离开待办","Left queue"],
};
let expanded=false, filter="", reason="";

export function mountReview(panel,saved,active,{add,t,money,send}) {
  const batch=saved.worklist.batch;
  const locked=batch && !batch.cancelled && batch.reports.length<batch.turns.length;
  const rows=saved.review_rows.map(r=>{
    const item=saved.cases.find(c=>c.turn===r.turn);
    const order=saved.orders[r.turn-1];
    const groups=r.actions.map(a=>a.startsWith("supply_") ? "supply" : a.startsWith("review_") ? "review" : a);
    return {...r,order,item,groups:groups.length ? groups : ["left"]};
  }).sort((a,b)=>Number(b.state==="changed")-Number(a.state==="changed") ||
    b.order.minor-a.order.minor || a.turn-b.turn);
  const count=key=>rows.filter(r=>r.state===key).length;
  const box=add(panel,"details",undefined,"orderShift reviewQueue");
  panel.querySelector(".queueOverview").after(box);
  box.open=expanded;
  box.ontoggle=()=>{if (box.isConnected) expanded=box.open;};
  const title=add(box,"summary",t("接班复核","Follow-up review"));
  title.id="reviewToggle";
  if (count("changed")) add(title,"strong",t("待复核 ","Recheck ")+count("changed"));
  add(title,"span",t("未读 ","Unread ")+count("unread")+t(" · 已读 "," · Read ")+count("read")+
    t(" · 已接手 "," · Taken ")+count("taken"),"small");
  add(box,"p",t("仅记录本机跟进进度，不改变交易判断或交班文件。更新提醒包括已离开待办的订单。",
    "Local progress only. Findings and shift files stay unchanged. Updates include orders that left the queue."),"small");
  if (locked) add(box,"p",t("请先完成或结束当前批次，再标记复核进度。","Finish or end the batch before marking progress."),"warn");
  const controls=add(box,"div",undefined,"bar");
  function select(id,title,options,current,change) {
    const node=add(controls,"select");
    node.id=id;
    node.setAttribute("aria-label",title);
    add(node,"option",title).value="";
    for (const [key,labels] of Object.entries(options)) add(node,"option",t(...labels)).value=key;
    node.value=current;
    node.onchange=()=>{change(node.value);draw();};
  }
  select("reviewStatus",t("全部进度","All progress"),states,filter,v=>filter=v);
  select("reviewReason",t("全部原因","All reasons"),reasons,reason,v=>reason=v);
  const amount=add(controls,"span",undefined,"small");
  amount.id="reviewTotal";
  amount.setAttribute("role","status");
  const list=add(box,"div",undefined,"reviewList");
  function draw() {
    const shown=rows.filter(r=>(!filter || r.state===filter) && (!reason || r.groups.includes(reason)));
    amount.textContent=shown.length+t(" 笔 · 申请额 ",shown.length===1 ? " order · Requested " : " orders · Requested ")+money(shown.reduce((n,r)=>n+r.order.minor,0));
    list.replaceChildren();
    if (!shown.length) add(list,"p",t("当前条件下没有复核记录。","No reviews match these filters."),"small");
    for (const r of shown) {
      const line=add(list,"div",undefined,"reviewRow");
      line.id="review-"+r.turn;
      line.dataset.state=r.state;
      const open=r.turn===active || (!locked && saved.round<saved.limit);
      const target=add(line,open ? "button" : "div",undefined,"reviewTarget");
      add(target,"strong",r.order.number+" · "+money(r.order.minor));
      const describe=item=>{
        const state=item.decision || "waiting";
        const steps=nextSteps({item,state},t);
        return [t(...decisions[state]),...steps].join(" · ");
      };
      const current=describe(r.item);
      if (r.before) {
        const prior=describe(r.before);
        add(target,"small",prior===current ? t("调查记录已更新，处置相同","Record updated · Same follow-up") :
          t("此前 · ","Before · ")+prior);
      }
      add(target,"span",(r.before ? t("现在 · ","Now · ") : "")+current+
        (r.actions.length ? "" : " · "+t(...reasons.left)));
      if (open) target.onclick=()=>{
        if (r.turn===active) document.getElementById("focus").scrollIntoView({block:"start"});
        else send({op:"resume",turn:r.turn,pin:r.item.pin});
      };
      const badge=add(line,"span",t(...states[r.state]),"reviewState");
      badge.tabIndex=-1;
      if (r.previous) add(badge,"small",t("此前","Previously ")+t(...states[r.previous]));
      if (locked) continue;
      const buttons=add(line,"div");
      function mark(state,label) {
        const button=add(buttons,"button",label);
        button.dataset.mark=state;
        button.setAttribute("aria-label",r.order.number+" · "+label);
        button.onclick=()=>send({op:"mark",turn:r.turn,pin:r.item.pin,state,revision:saved.worklist.revision});
      }
      if (r.actions.length && r.state!=="taken") {
        if (r.state!=="read") mark("read",t("标已读","Mark read"));
        mark("taken",t("接手","Take"));
      }
      if (r.state!=="unread") mark("clear",r.actions.length ? t("重置","Reset") : t("确认已查看","Acknowledge"));
    }
  }
  draw();
}
