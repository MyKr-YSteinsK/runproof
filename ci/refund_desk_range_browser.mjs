import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

export async function checkRange({ page, evaluate, click, until, label, move, text, at, save, download,
  scratch, relay }) {
  const open = async () => {
    await click("#oneChoice summary", await label("#oneChoice summary"));
    await click("#rangeMode", "Agent 在范围内选");
  };
  const choose = number => evaluate(`(() => {
    const menu = document.getElementById("rangeSource");
    menu.value = ${JSON.stringify(String(number))};
    menu.dispatchEvent(new Event("change"));
    return menu.value;
  })()`);
  const press = async name => {
    assert.ok(await evaluate(`(() => {
      const item = document.getElementById(${JSON.stringify(name)});
      item.focus();
      return item === document.activeElement;
    })()`));
    for (const type of ["keyDown","keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, code:"Space", key:" ", windowsVirtualKeyCode:32 });
    }
  };
  const checked = () => evaluate("Array.from(document.querySelectorAll('#rangeForm input:checked'), i => i.id)");
  const scope = () => text("clueReplyScope");
  const checkScope = async (pin, zh, en) => {
    const visibleBeforeReplies = () => evaluate(`(() => {
      const notice = document.getElementById('clueReplyScope');
      const button = document.querySelector('[data-clue]');
      return !!notice && !!button && notice.getBoundingClientRect().height > 0 &&
        notice.getBoundingClientRect().bottom <= button.getBoundingClientRect().top &&
        document.documentElement.scrollWidth <= innerWidth;
    })()`);
    assert.match(await scope(), zh);
    assert.ok(await visibleBeforeReplies());
    await click("#lang", "English");
    assert.match(await scope(), en);
    assert.ok(await visibleBeforeReplies());
    await click("#lang", "中文");
    await page("Page.reload", { ignoreCache:true });
    await until("same reply permission after reload", async () =>
      await text("pin") === pin && !!await scope());
    assert.match(await scope(), zh);
    assert.ok(await visibleBeforeReplies());
  };
  await click("#fromNote", "从交班话开始");
  await evaluate("document.getElementById('customer').value = '3'; document.getElementById('customer').dispatchEvent(new Event('change'))");
  await move("#askForRegister");
  const customer = await text("customerReference");
  const initial = await move("#supply-3");
  await open();
  assert.match(await text("rangeNote"), /字段未通过核对/);
  assert.deepEqual(await checked(), []);
  await choose(7);
  assert.equal(await evaluate("document.querySelectorAll('.scopeRows input:disabled').length"), 3);
  await choose(4);
  assert.match(await text("rangeNote"), /用量待查/);
  await choose(2);
  assert.match(await label("#rangeNote mark"), /I have time for one/);
  assert.ok(await evaluate("document.getElementById('allow-batch').disabled"));
  await press("allow-station");
  assert.match(await text("rangeDecision"), /即使回答/);
  await press("allow-channel");
  assert.match(await text("rangeDecision"), /只问.*办理渠道.*3 份里有 1 份/);
  await press("rangeShare");
  await choose(0);
  assert.deepEqual(await checked(), []);
  await choose(2);
  await press("allow-channel");
  await press("allow-station");
  await press("rangeShare");
  await page("Emulation.setDeviceMetricsOverride", {width:320, height:820, deviceScaleFactor:1, mobile:false});
  await click("#lang", "English");
  assert.deepEqual(await checked(), ["allow-channel","allow-station","rangeShare"]);
  assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  assert.match(await text("rangeDecision"), /Channel.*1 of 3/);
  await click("#lang", "中文");
  assert.equal(await text("pin"), initial);
  const waiting = await move("#rangeApply");
  assert.match(await text("stage"), /在哪里办理/);
  assert.match(await text("clueCue"), /门店/);
  assert.doesNotMatch(await text("clueCue"), /窗口|上午/);
  await checkScope(waiting, /第一份原件通过后.*第二位保管人才可沿用/,
    /second holder.*after the first file is verified/);
  const before = await text("pin");
  await evaluate(`(() => {
    const send = window.fetch;
    window.rangeOps = [];
    window.fetch = async (url, options) => {
      const op = JSON.parse(options.body).op;
      window.rangeOps.push(op);
      const result = await send(url, options);
      if (window.rangeOps.length === 1 && op === "answer" && result.ok) {
        await result.arrayBuffer();
        throw Error("LOST_PICKUP");
      }
      return result;
    };
    return true;
  })()`);
  await evaluate("document.querySelector('[data-clue=shop]').focus()");
  assert.equal(await evaluate("document.activeElement.dataset.clue"), "shop");
  for (const type of ["keyDown","keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, code:"Space", key:" ", windowsVirtualKeyCode:32 });
  }
  await until("lost first pickup", () => evaluate("!document.getElementById('lost').hidden"));
  await click("#readback", "只读核对进度");
  await at(before);
  assert.equal(await scope(), undefined);
  assert.equal(await evaluate("document.querySelectorAll('#clueStart,#rangeMode,[data-clue]').length"), 0);
  const pin = await move("#clueReuse");
  assert.deepEqual(await evaluate("window.rangeOps"), ["answer","sync","reuse"]);
  assert.match(await text("clueLog"), /已问 1 次.*沿用答复，未重问/);
  const [file, record] = await save(3, pin, "round-002-2-intake-" + pin.slice(0, 16));
  assert.equal(record.schema, "runproof-refund-desk/v6");
  assert.deepEqual(record.clues.map(q => q.public.fields), [["channel","station"],["channel"]]);
  assert.equal(record.intake.customer.reference, customer);
  const checkedRecord = relay(2, "desk-check", file, pin, "--for-request", customer);
  assert.equal(checkedRecord.request_check, "FROM_OPENING");
  assert.deepEqual(checkedRecord.clues.map(q => [q.questions,q.position,q.reads]), [[1,1,1],[0,2,1]]);
  const packet = relay(0, "desk-send", file, pin, "--out", join(scratch,"approved.json"));
  const name = "refund-desk-3-" + packet.sha256.slice(0,12) + ".json";
  await download("下载完整交接", name, await readFile(packet.file), 0, name, "#bundle");
  assert.ok((await text("studyCommand")).endsWith("desk-study .local/" + name + " " + packet.sha256 + " --question-range"));
  await click("#switch", await label("#switch"));
  await evaluate("document.getElementById('turn').value = '3'; document.getElementById('start').value = 'none'");
  await move("#begin");
  assert.equal(await scope(), undefined);
  await open();
  assert.deepEqual(await checked(), []);
  await choose(0);
  await press("allow-channel");
  const privateReply = await move("#rangeApply");
  await checkScope(privateReply, /仅用于本次取件/, /this pickup only/);
  await move('[data-clue="shop"]');
  assert.equal(await scope(), undefined);
  assert.match(await text("clueRoute"), /未获准沿用/);
  assert.equal(await evaluate("document.querySelectorAll('#clueStart,#clueReuse,#oneChoice').length"), 0);
  assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  await click("#switch", await label("#switch"));
  await evaluate("document.getElementById('turn').value = '3'; document.getElementById('start').value = 'none'");
  await move("#begin");
  await click("#oneChoice summary", await label("#oneChoice summary"));
  await click("#singleMode", await label("#singleMode"));
  await evaluate(`(() => {
    const field = document.getElementById('oneField');
    field.value = 'channel';
    field.dispatchEvent(new Event('change'));
  })()`);
  await move("#oneApply");
  assert.ok(await evaluate("!!document.querySelector('[data-clue]')"));
  assert.equal(await scope(), undefined);
  await click("#switch", await label("#switch"));
  await evaluate("document.getElementById('turn').value = '3'; document.getElementById('start').value = 'none'");
  await move("#begin");
  const held = await move("#clueStart");
  assert.ok(await evaluate("!!document.querySelector('[data-clue]')"));
  assert.equal(await scope(), undefined);
  await click("#stop", "结束");
  return held;
}
