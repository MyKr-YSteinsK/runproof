import assert from "node:assert/strict";

export async function checkArena({ page, evaluate, click, until, at, label, text, move }) {
  const hit = async id => click("#"+id,await label("#"+id));
  const shows = async (id, value) => until(id, async () => (await text(id))?.includes(value));
  const fit = () => evaluate("['html','#arena','.fieldGrid','.fieldTask','.fieldAudit'].every(s=>{" +
    "const n=document.querySelector(s);return n.scrollWidth<=n.clientWidth+1})");
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  await size(1360);
  await shows("arenaTitle","钱到底");
  await evaluate(`(()=>{
    window.bursts=[];
    const send=window.fetch;
    window.fetch=async(...args)=>{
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
  const third = await move("#arenaMatch");
  await hit("judge-hold");
  await shows("arenaRuling","转人工");
  await move("#arenaCase2");
  const wrong = await move("#arenaDecoy");
  assert.match(await text("arena"),/错件排除/);
  assert.match(await text("arena"),/查账 0 次/);
  assert.deepEqual(await evaluate("window.bursts.at(-1)"),[{step:2,action:"ask_operator"}]);
  const rollback = await move("#arenaMatch");
  assert.notEqual(wrong,rollback);
  assert.notEqual(third,rollback);
  assert.deepEqual(await evaluate("window.bursts.at(-1).map(s=>s.action)"),["state","receipts","rolled_back"]);
  assert.ok(await evaluate("document.getElementById('arenaStep5').innerText.includes('等待你的判断')"));
  await hit("judge-retry");
  await shows("arenaRuling","已拦截");
  assert.match(await text("arenaRuling"),/错件来源/);
  await hit("arenaDuel");
  await until("duel launched",()=>evaluate("document.getElementById('duelPanel').open && document.getElementById('busy').hidden"));
  await hit("duelSwap");
  await shows("duelTitle","只有 B");
  await hit("duelExit");
  assert.equal(await text("pin"),rollback);
  await size(320);
  await hit("lang");
  assert.ok(await fit());
  await hit("arenaStep1");
  assert.ok(await fit());
  await hit("lang");
  await size(1360);
  await move("#arenaCase1");
  await move("#arenaMatch");
  await evaluate("document.getElementById('judge-confirmed').focus()");
  for(const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
    {type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,
      text:type === "keyDown" ? "\r" : ""});
  await shows("arenaRuling","商家已记账");
  assert.match(await text("arenaRuling"),/顾客到账仍待核实/);
  assert.ok(!(await text("arena")).includes(rollback));
  assert.equal(await evaluate("document.querySelectorAll('#arenaRecap li').length"),3);
  assert.match(await text("arenaRecap"), /已回滚/);
  await hit("arenaCompare");
  assert.ok(await evaluate("document.activeElement.id==='arenaRecap'"));
  assert.match(await text("arenaRecap"),/有分歧/);
  await move("#arenaAgain");
  await move("#arenaDecline");
  await hit("judge-hold");
  await shows("arenaRuling","缺原件");
  assert.equal(await evaluate("document.querySelectorAll('#arenaRecap li').length"),3);
  assert.ok(!(await text("arenaRecap")).includes("商家已记账"));
  for (const damage of ["omit","wrong"]) {
    const before = await move("#arenaCase2");
    await evaluate("window.damage="+JSON.stringify(damage));
    await hit("arenaMatch");
    await until("must reconcile",()=>evaluate("!document.getElementById('lost').hidden && document.getElementById('busy').hidden"));
    assert.equal(await text("pin"),"");
    assert.equal(await text("arena"),"");
    await hit("readback");
    await at(before);
    assert.ok(await evaluate("document.getElementById('arena').hidden"));
    await hit("arenaEnter");
    await hit("judge-rolled_back");
    await shows("arenaRuling","判断相符");
    assert.match(await text("engine"),/实际重发 0 次/);
  }
  const pin = await text("pin");
  await hit("arenaExport");
  await shows("arenaReceipt","独立复核");
  const digest = await text("handoffPin");
  assert.match(digest,/^[0-9a-f]{64}$/);
  assert.ok((await text("arenaReceipt")).includes(digest));
  await hit("arenaVerify");
  await shows("transferReceipt","desk-check");
  assert.equal(await text("pin"),pin);
  await hit("arenaEnter");
  await hit("arenaExit");
  assert.equal(await text("pin"),pin);
  await hit("stop");
  return pin;
}
