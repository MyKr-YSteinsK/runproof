import assert from "node:assert/strict";

export async function checkOrders({ page, evaluate, click, until, label, text, move }) {
  const hit = async selector => click(selector,await label(selector));
  const search = value => evaluate("(()=>{const n=document.getElementById('orderSearch');n.value="+
    JSON.stringify(value)+";n.dispatchEvent(new Event('input'));return document.querySelectorAll('[data-case]').length})()");
  assert.match(await text("orderCount"),/^240 \/ 240/);
  const counts=()=>evaluate("Array.from(document.querySelectorAll('.queueStats strong'),n=>Number(n.textContent))");
  assert.deepEqual(await counts(),[239,1,0,0,0]);
  assert.match(await label('[data-case="1"]'),/补交事件文件/);
  assert.equal(await search("128.80"),2);
  assert.match(await text("orderCount"),/¥257\.60/);
  assert.equal(await search("128.81"),1);
  await move('[data-case="3"]');
  await move('[data-item="3"]');
  assert.match(await text("stage"),/多退 128\.81 元/);
  const savedPin=await text("pin");
  await hit("#reviewToggle");
  assert.match(await text("reviewTotal"),/2 笔.*257\.61/);
  await hit('#review-1 [data-mark="read"]');
  await until("read locally",()=>evaluate("document.querySelector('#review-1')?.dataset.state==='read'"));
  await evaluate(`(()=>{
    const original=window.fetch;
    window.reviewOps=[];
    window.fetch=async(...args)=>{
      const op=JSON.parse(args[1].body).op;
      reviewOps.push(op);
      const res=await original(...args);
      if(op==="mark"){await res.text();throw Error("lost response");}
      window.fetch=original;
      return res;
    };
  })()`);
  await hit('#review-1 [data-mark="taken"]');
  await until("lost mark response",()=>evaluate("!document.getElementById('lost').hidden"));
  await hit("#readback");
  await until("reconciled mark",()=>evaluate("document.querySelector('#review-1')?.dataset.state==='taken'"));
  assert.deepEqual(await evaluate("window.reviewOps"),["mark","sync"]);
  assert.equal(await text("pin"),savedPin);
  await hit("#reviewToggle");
  await hit("#queueToggle");
  assert.match(await text("queueSize"),/2 笔.*257\.61/);
  await hit("#queueSave");
  await until("order shift export",async()=>!!await text("queueCode"));
  assert.equal(await text("pin"),savedPin);
  const code=await text("queueCode");
  assert.match(code,/^3:[0-9a-f]{64}$/);
  assert.ok((await text("queueCommand")).endsWith(code.slice(2)));
  await hit("#queueCompare");
  await until("unchanged shift",async()=>(await text("queueChanges"))?.includes("待办未变 2"));
  await hit("#orderLocate");
  await move('[data-case="1"]');
  await move('[data-item="2"]');
  assert.match(await text("engine"),/查账 0 次/);
  assert.match(await label('[data-case="1"]'),/追查错件来源.*补交事件文件/);
  await move('[data-item="1"]');
  assert.match(await text("stage"),/增加 128\.80 元/);
  assert.match(await text("shiftText"),/SO2612310001.*微信支付.*128\.80/);
  assert.match(await text("reviewToggle"),/待复核 1/);
  await hit("#reviewToggle");
  await evaluate(`(()=>{const s=document.getElementById("reviewReason");s.value="trace_mismatch";s.dispatchEvent(new Event("change"));})()`);
  assert.match(await text("reviewTotal"),/1 笔.*128\.80/);
  assert.match(await text("review-1"),/此前 · 待补件.*补交事件文件.*现在 · 已入账.*追查错件来源.*此前已接手/);
  await hit('#review-1 [data-mark="taken"]');
  await until("new evidence taken",()=>evaluate("document.querySelector('#review-1')?.dataset.state==='taken'"));
  assert.ok(!(await text("reviewToggle")).includes("待复核"));
  await hit("#reviewToggle");
  console.log("RPF-687 local review, lost response and changed record");
  assert.match(await text("queueSize"),/2 笔.*257\.61/);
  await hit("#queueCompare");
  await until("same amount, changed record",async()=>(await text("queueChanges"))?.includes("待办有变化 1"));
  assert.match(await text("queueChanges"),/SO2612310001.*补交事件文件.*追查错件来源.*已入账/);
  await evaluate(`(()=>{const n=document.getElementById('queueBaseline');n.value='3:'+'0'.repeat(64);n.dispatchEvent(new Event('input'));})()`);
  await hit("#queueCompare");
  await until("wrong shift code",async()=>(await text("queueChanges"))?.includes("无法对照"));
  assert.ok(!(await text("queueChanges")).includes("待办有变化"));
  await hit("#queueToggle");
  console.log("RPF-686 order handover, unchanged totals, saved prefix and independent digest");
  assert.equal(await search("SO2612030240"),1);
  await move('[data-case="240"]');
  assert.equal(await text("amount"),"0.01");
  assert.equal(await evaluate("document.querySelectorAll('[data-item]').length"),12);
  await move('[data-item="240"]');
  assert.match(await text("stage"),/增加 0\.01 元/);
  await hit("#bundle");
  await until("order handoff",async ()=>(await text("transferReceipt")).includes("desk-check"));
  await hit("#orderLocate");
  await hit("#batchPreview");
  assert.equal(await evaluate("document.querySelectorAll('.batchPreview code').length"),12);
  await evaluate(`(()=>{
    for(const [id,value] of [["channel","wechat"],["priority","urgent"]]){
      const select=document.getElementById("order-"+id);
      select.value=value;
      select.dispatchEvent(new Event("change"));
    }
    const original=window.fetch;
    window.turns=[];
    window.fetch=async(...args)=>{
      const cmd=JSON.parse(args[1].body);
      const res=await original(...args);
      if(cmd.op==="batch"){
        turns.push(cmd.turns[cmd.index]);
        if(turns.length===2){await res.text();throw Error("lost response");}
      }
      return res;
    };
  })()`);
  assert.match(await text("batchPreview"),/7 笔.*37661\.02/);
  await hit("#batchPreview");
  await hit("#batchStart");
  await until("lost batch response",()=>evaluate("!document.getElementById('lost').hidden"));
  await hit("#readback");
  await until("saved prefix",()=>evaluate("!!document.getElementById('batchResume')"));
  assert.match(await text("batchStatus"),/2 \/ 7/);
  assert.deepEqual(await evaluate("window.turns"),[20,25]);
  await hit("#batchResume");
  await until("batch completed",()=>evaluate("!!document.querySelector('[data-report]')"),45000);
  assert.deepEqual(await evaluate("window.turns"),[20,25,31,76,97,144,204]);
  assert.deepEqual(await evaluate("Array.from(document.querySelectorAll('.batchTotals b'),n=>n.textContent)"),
    ["¥9716.20","¥19074.69","¥8870.13"]);
  await move('[data-report="20"]');
  assert.equal(await text("amount"),"3622.10");
  assert.deepEqual(await counts(),[230,0,3,5,2]);
  const beforeQueue=await text("pin");
  await hit('[data-queue="follow"]');
  assert.ok(await evaluate("!document.querySelector('.batchHistory').open"));
  assert.match(await text("orderCount"),/^4 \/ 240.*9973\.81/);
  assert.match(await label('[data-case="1"]'),/已入账[\s\S]*追查错件来源/);
  assert.match(await label('[data-case="20"]'),/交易状态不明/);
  await hit('[data-queue="excluded"]');
  assert.match(await text("orderCount"),/^1 \/ 240.*128\.80/);
  await hit("#clearOrders");
  for (const q of ["帮我查一下金额超过五千元、转人工的退款","微信支付 转人工 >5000","WeChat Pay Escalate over 5000"]) {
    assert.equal(await search(q),1);
    assert.match(await text("orderCount"),/6094\.10/);
    assert.ok(await evaluate("!!document.querySelector('[data-case=\"31\"]')"));
  }
  assert.equal(await search("转人工 >6094.10"),0);
  assert.equal(await search("转人工 >=6094.10"),1);
  assert.equal(await search("已入账 <=0.01"),1);
  for (const q of ["未确认到账","转人工 或 已入账","超过5000.001元","待调查 >0 昨天","转人工 已入账"]) {
    assert.equal(await search(q),0);
    assert.equal(await evaluate("document.getElementById('orderSearch').getAttribute('aria-invalid')"),"true");
    assert.equal(await evaluate("!!document.getElementById('batchStart')"),false);
  }
  assert.equal(await search("帮我查一下金额超过五千元、还没确认到账的退款"),0);
  await hit("#orderHint button");
  assert.match(await text("orderHint"),/未查明.*> ¥5000\.00/);
  assert.ok(await evaluate("Array.from(document.querySelectorAll('[data-case] b')).every(n=>Number(n.textContent.slice(1))>5000)"));
  assert.equal(await text("pin"),beforeQueue);
  console.log("RPF-685 whole-book totals, overlapping reviews, precise amounts and ambiguous queries");
  await hit("#orderLocate");
  await search("SO2612030240");
  assert.match(await text("batchStatus"),/最近一批.*7 \/ 7/);
  assert.match(await text("orderCount"),/^1 \/ 240/);
  assert.equal(await evaluate("!!document.getElementById('batchStart')"),false);
  await move('[data-case="240"]');
  console.log("RPF-684 filtered batch, lost response, seven orders once, totals and drilldown");
  await hit("#lang");
  await page("Emulation.setDeviceMetricsOverride",{width:320,height:850,deviceScaleFactor:1,mobile:false});
  assert.match(await text("stage"),/increased by ¥0\.01/);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=321"));
  const pin=await text("pin");
  await hit("#stop");
  return pin;
}

export async function checkWorklist({ page, evaluate, click, until, at, label, text, move }) {
  const hit = async id => click("#"+id,await label("#"+id));
  const shows = async (id, value) => until(id, async () => (await text(id))?.includes(value));
  const fit = () => evaluate("['html','#worklist','.caseList','#focus','#stage'].every(s=>{" +
    "const n=document.querySelector(s);return n.scrollWidth<=n.clientWidth+1})");
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  await size(1360);
  await shows("workTitle","退款工单");
  await evaluate(`(()=>{
    window.bursts=[];
    const send=window.fetch;
    window.fetch=async(...args)=>{
      if (window.stale) {
        const data = JSON.parse(args[1].body);
        if (data.op === "resume") {
          window.stale = false;
          args[1].body = JSON.stringify({...data,pin:"0".repeat(64)});
        }
      }
      const reply=await send(...args);
      if(reply.headers.get('Content-Type')?.startsWith('application/x-ndjson')){
        const rows=(await reply.clone().text()).trim().split("\\n").map(JSON.parse);
        window.bursts.push(rows.slice(0,-1));
        if(window.damage){
          const how=window.damage;
          window.damage=null;
          if(how==='omit') rows.pop();
          if(how==='wrong') rows[0].action='retry';
          return new Response(rows.map(r=>JSON.stringify(r)).join("\\n")+"\\n",{headers:reply.headers});
        }
      }
      return reply;
    };
  })()`);
  const pick = n => move('[data-case="'+n+'"]');
  const deliver = n => move('[data-item="'+n+'"]');
  const wrong = await deliver(1);
  await shows("worklist","已保存到本机");
  assert.ok(await evaluate("document.getElementById('fromNote').hidden"));
  assert.equal(await evaluate("document.querySelector('.caseHistory li code').title"),wrong);
  assert.match(await text("workResume"),/desk --worklist .*退款工单' [a-f0-9]{64}$/);
  assert.match(await text("worklist"),/错件待查/);
  assert.match(await text("engine"),/查账 0 次/);
  assert.deepEqual(await evaluate("window.bursts.at(-1)"),[{step:2,action:"ask_operator"}]);
  await pick(2);
  const rollback = await deliver(2);
  assert.deepEqual(await evaluate("window.bursts.at(-1).map(s=>s.action)"),["state","receipts","rolled_back"]);
  await shows("stage","已回滚");
  await click("#shiftLabel",await label("#shiftLabel"));
  await click("#shiftBody button",await label("#shiftBody button"));
  await until("copy verified summary",()=>evaluate("handoffCopies.length===1"));
  assert.equal(await evaluate("handoffCopies[0]"),await text("shiftText"));
  assert.ok((await text("shiftText")).includes(rollback));
  await evaluate("window.stale=true");
  await click('[data-case="3"]',await label('[data-case="3"]'));
  await shows("notice","未提交");
  assert.equal(await text("pin"),rollback);
  assert.ok((await text("shiftText")).includes(rollback));
  for (const damage of ["omit","wrong"]) {
    await pick(1);
    if (damage === "wrong") await move("#repeat");
    await evaluate("window.damage="+JSON.stringify(damage));
    await click('[data-item="1"]',await label('[data-item="1"]'));
    await until("must reconcile",()=>evaluate("!document.getElementById('lost').hidden && document.getElementById('busy').hidden"));
    assert.equal(await text("pin"),"");
    assert.equal(await text("worklist"),"");
    await hit("readback");
    const recovered = await at(rollback);
    assert.notEqual(recovered,wrong);
    assert.equal(await pick(2),rollback);
  }
  await page("Page.reload",{ignoreCache:true});
  await until("a new document",()=>evaluate("!window.bursts && !!document.getElementById('pin')?.textContent"));
  assert.equal(await at(null),rollback);
  await shows("worklist","错件待查");
  assert.equal(await pick(3),wrong);
  assert.equal(await evaluate("document.querySelectorAll('.caseHistory li code').length"),2);
  assert.match(await text("worklist"),/排除 1 · 查账 0/);
  assert.equal(await text("shiftBody"),"");
  assert.match(await text("activity"),/复算了前 2 步/);
  const held = await deliver(3);
  assert.match(await text("stage"),/查不到/);
  assert.match(await text("shiftText"),/错件来源/);
  await size(320);
  await hit("lang");
  await evaluate("document.querySelector('.caseHistory').open=true");
  assert.match(await text("workResume"),/ --en$/);
  assert.equal(await evaluate("document.querySelector('.caseHistory li code').title"),held);
  assert.ok(await fit());
  await hit("lang");
  await size(1360);
  assert.equal(await pick(2),rollback);
  assert.match(await text("activity"),/新调用工具 0 次/);
  await pick(1);
  await shows("shiftText","增加 25 元");
  assert.ok(!(await text("shiftText")).includes(held));
  await hit("bundle");
  await shows("transferReceipt","desk-check");
  await until("handoff ready",()=>evaluate("document.getElementById('busy').hidden"));
  await hit("repeat");
  await until("waiting again",()=>evaluate("!!document.querySelector('[data-item]:enabled')"));
  await move("#declined");
  await shows("stage","缺原件");
  const pin = await text("pin");
  await hit("stop");
  return pin;
}
