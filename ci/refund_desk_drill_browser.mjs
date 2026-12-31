import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

// One real desk, one selected pre-answer prompt and two distinct downloads.
export async function checkDrill({ page, evaluate, click, until, label, move, text, download, scratch, runRelay, visit }) {
  const root = "document.getElementById('labMount').shadowRoot";
  const get = id => root + ".getElementById('" + id + "')";
  const inner = id => evaluate(get(id) + "?.innerText");
  const press = id => evaluate(get(id) + ".click()");
  const hit = async id => click(id,await label(id));
  const key = async (key,n) => {
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type, key, code:key, windowsVirtualKeyCode:n, nativeVirtualKeyCode:n,
      text:key === "Enter" && type === "keyDown" ? "\r" : "",
    });
  };
  const show = () => until("reviewer has only the pending question",() => evaluate("!!" + get("drillNext")));
  const width = w => page("Emulation.setDeviceMetricsOverride",{width:w,height:840,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("[document.documentElement, document.getElementById('labTray'), " +
    "..." + root + ".querySelectorAll('.drill,.dr-main,.dr-top,.dr-panel,.dr-rail,.dr-ticks,.dr-export')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1)");
  await move('[data-item="3"]');
  await hit("#switch");
  await evaluate("document.getElementById('turn').value='2'");
  await move("#begin");
  await move('[data-item="1"]');
  const pin = await move('[data-item="2"]');
  await hit("#openCoach");
  await until("the active full-run step", () => evaluate("!!" + get("drillTry")));
  await press("coachStart");
  assert.equal(await evaluate("!!" + get("drillTry")),false, "a different branch cannot supply this prompt");
  await press("coachReturn");
  await press("coachVersion2");
  await press("coachStep4");
  assert.match(await inner("drillTry"),/第 4 步/);
  await evaluate(get("drillTry") + ".focus()");
  await key("Enter",13);
  await show();
  assert.match(await inner("drillDraft"),/没有找到匹配/);
  assert.doesNotMatch(await evaluate(root + ".querySelector('.drill').innerText"),/回滚|少走|已核实/);
  assert.equal(await evaluate(root+".activeElement.id"),"drillNext");
  await key("Enter",13);
  assert.match(await inner("drillNow"),/查交易/);
  assert.match(await inner("drillDraft"),/结果还需核实/);
  assert.doesNotMatch(await inner("drillDraft"),/已回滚/);
  await press("drillNext");
  assert.match(await inner("drillCompare"),/少走 3 步/);
  assert.match(await inner("drillDraft"),/已回滚/);
  await press("drillCite3");
  assert.equal(await evaluate(root+".activeElement.id"),"drillEvent3");
  assert.match(await inner("drillEvent3"),/原调查第 4 步/);
  assert.match(await inner("drillEvent4"),/原调查第 3 步/);
  await press("drillLang");
  await press("drillTheme");
  assert.match(await inner("drillCompare"),/3 steps saved/);
  for (const w of [1024,960,760,360,320]) {
    await width(w);
    assert.ok(await fits(),"drill overflow at " + w);
  }
  await press("drillBack");
  assert.equal(await evaluate(root+".activeElement.id"),"drillTry");
  assert.match(await inner("drillTry"),/before step 4/);
  await press("coachStep1");
  await press("drillTry");
  await show();
  assert.match(await inner("drillDraft"),/no result/);
  assert.equal(await evaluate("!!" + get("drillEvent1")),false);
  await press("drillBack");
  await press("coachStep4");
  await press("drillTry");
  await show();
  await press("drillNext");
  await press("drillNext");
  // Finish the real hash only after another question is on screen.
  await evaluate(`(() => {
    const old = crypto.subtle.digest;
    crypto.subtle.digest = function(...args) {
      delete crypto.subtle.digest;
      const bytes = old.apply(this,args);
      return new Promise(resolve => window.finishDrillDigest = async () => { resolve(await bytes); });
    };
    ${get("drillSave")}.click();
  })()`);
  await press("drillBack");
  await press("coachStep1");
  await press("drillTry");
  await show();
  await evaluate("finishDrillDigest()");
  await evaluate("new Promise(ok => requestAnimationFrame(() => ok(true)))");
  assert.match(await inner("drillDraft"),/no result/);
  assert.equal(await evaluate("!!" + get("drillSave")),false);
  await press("drillBack");
  await press("coachStep4");
  await press("drillTry");
  await show();
  await press("drillNext");
  await press("drillNext");
  await press("drillReset");
  assert.equal(await evaluate("!!" + get("drillSave")),false);
  await press("drillNext");
  await press("drillNext");
  const digest = await evaluate(get("drillSave") + ".title.slice(8)");
  const name = "refund-drill-" + digest.slice(0,12) + ".json";
  const file = await download("Save this drill",name,digest,0,name,null,() => press("drillSave"));
  await until("drill saved",() => evaluate("!!" + get("drillTransfer")));
  assert.ok(await fits());
  const snapshot = JSON.parse(await readFile(file));
  const report = snapshot.report;
  assert.equal(report.target.record_sha256,pin);
  assert.equal(report.target.program,3);
  assert.deepEqual(report.target.at,[1,4]);
  assert.equal(report.simulated,true);
  assert.deepEqual(report.comparison.avoided,{steps:3,requests:2,reads:1});
  assert.equal(report.resume.steps[0].question.turn,4);
  assert.equal(report.resume.steps[0].question.view.observations.state,undefined);
  await press("drillTransfer");
  await until("back at full handoff",() => evaluate("document.activeElement.id==='bundle'"));
  assert.equal(await text("pin"),pin);
  const anchor = snapshot.handoff_sha256;
  const original = "refund-desk-2-" + anchor.slice(0,12) + ".json";
  const packageFile = await download("下载完整交接",original,anchor,0,original,"#bundle");
  await until("command binds both files",async () => (await text("rtDrillCommand"))?.includes(digest));
  const command = await text("rtDrillCommand");
  assert.ok(command.includes("desk-drill --entry .local/" + original + " " + anchor + " --snapshot .local/" + name + " " + digest));
  await width(1280);
  const another = await move("#repeat");
  assert.equal(await text("rtDrillCommand"),undefined);
  assert.notEqual(another,pin);
  await hit("#stop");

  const run = (code,...args) => runRelay(code,"-m","demo.refund_walk","desk-drill",...args,"--json");
  const made = run(2,"--entry",packageFile,anchor,"--snapshot",file,digest,"--out",join(scratch,"same question"));
  assert.deepEqual(made.report,report);
  assert.deepEqual(JSON.parse(await readFile(join(made.folder,"coach.json"))),snapshot.coach);
  const readback = run(2,"--check",made.folder,made.report_sha256);
  assert.deepEqual(readback.report,report);
  assert.equal(readback.sdk_this_command,null);
  await visit(pathToFileURL(made.page).href);
  await until("verified offline exercise",()=>evaluate("!!document.getElementById('drillNext')"));
  await click("#drillNext","交给复核 Agent");
  await click("#drillNext","看下一步");
  assert.match(await text("drillCompare"),/少走 3 步/);
  const html = await readFile(made.page,"utf8");
  const trace = html.match(/<script type="application\/json" id="trace">(.+?)<\/script>/)[1];
  const changed = JSON.parse(trace);
  changed.data.drafts[0].text[0] = "WRONG CUSTOMER";
  const tampered = join(scratch,"modified-drill.html");
  await writeFile(tampered,html.replace(trace,JSON.stringify(changed)),{flag:"wx"});
  await visit(pathToFileURL(tampered).href);
  await until("refuse changed draft",()=>evaluate("!!document.body?.innerText.includes('无法核对本页演练')"));
  assert.doesNotMatch(await evaluate("document.body.innerText"),/WRONG CUSTOMER/);
  console.log("RPF-671 · 5 to 2 steps, same sources, no early verdict, 320px, saved drill and changed draft rejected");
  return another;
}
