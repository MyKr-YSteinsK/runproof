import assert from "node:assert/strict";

export async function checkVersionPractice(t, { page, evaluate, download, click, calls, run, python, until }) {
  const text = () => evaluate("document.querySelector('.cp-banner-result')?.innerText");
  const has = (phrase) => until(phrase, async () => (await text())?.includes(phrase));
  const choose = async (label) => {
    await click(".cp-banner .cp-choices label", label);
    assert.equal(await text(), undefined);
  };
  const runCheck = label => click(".cp-banner .cp-check button", label);
  const width = async (pixels) => {
    await page("Emulation.setDeviceMetricsOverride", { width: pixels, height: 950, deviceScaleFactor: 1, mobile: false });
  };
  const fits = async () => assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth && "
    + "document.querySelector('.cp-banner').scrollWidth <= document.querySelector('.cp-banner').clientWidth"));
  const offset = calls().length;
  await click(".cp-switch button", "Check version 3");
  await runCheck("Check original request");
  await has("Original save confirmed at version 2");
  await has("Matches the starting state, differs from the target");
  await has("cannot prove a rollback");
  await width(390);
  await fits();
  await choose("Keep the target");
  await runCheck("Check original request");
  await has("Matches the save target");
  await has("intervening changes");
  await choose("Include the original receipt in the snapshot");
  await runCheck("Check original request");
  await has("Missing original receipt");
  await has("Matches the save target");
  assert.ok(!(await text()).includes("Original save confirmed"));
  const missing = await evaluate("document.querySelector('.cp-banner-result pre').textContent");
  assert.match(missing, /^[a-f0-9]{64}$/);
  await click(".cp-banner-result button", "Copy handoff SHA-256");
  await has("Handoff SHA-256 copied.");
  assert.equal(await evaluate("handoffCopies.at(-1)"), missing);
  const filename = "config-practice-" + missing.slice(0, 16) + ".zip";
  const archive = await download("Download intent, snapshot and handoff", filename, bytes => assert.ok(bytes.length > 0),
    0, filename, ".cp-banner-result button");
  assert.equal(calls().length, offset + 3);
  const checked = run(python, ["-E", "-S", "-B", "-X", "utf8", "-c", `
import hashlib, sys, zipfile
from demo import config_save_fixture as fixture
from integrations.config_center import save_evidence as verify
from integrations.config_center.save_handoff import parse_handoff
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical
with zipfile.ZipFile(sys.argv[1]) as archive:
    assert sorted(archive.namelist()) == ["handoff.txt","intent.json","snapshot.json"]
    files = {name:archive.read(name) for name in archive.namelist()}
raw = files["handoff.txt"]
assert hashlib.sha256(raw).hexdigest() == sys.argv[2]
note = parse_handoff(raw)
result, checked, intent, snap = verify.recheck_handoff_details(
    note,"intent.json","snapshot.json",read_bytes=lambda p, cap: files[p])
assert checked == note and result["status"] == "NEEDS_REVIEW" and result["originalVersion"] is None
assert result["reason"] == "ORIGINAL_RECEIPT_MISSING" and verify.snapshot_settings(intent,result,snap) == "TARGET"
assert files["intent.json"] == canonical(fixture.inputs("6250"*8)[0])
assert snap["current"] == fixture.state(3,*fixture.GOAL)
`, archive, missing]);
  assert.equal(checked.exit, 0, checked.stderr);
  await click(".locale-switcher button", "中文");
  await has("缺原回执，请暂停写入");
  assert.equal(missing, await evaluate("document.querySelector('.cp-banner-result pre').textContent"));
  await width(320);
  await fits();
  await choose("交给核验器的快照含原请求回执");
  await choose("只改说明");
  await runCheck("核对原请求");
  await has("已确认原请求保存了第 2 版");
  await has("可能只改了说明");
  const note = await evaluate("document.querySelector('.cp-banner-result pre').textContent");
  assert.ok(!(await text()).includes("已复制交接说明指纹"));
  await fits();
  await width(1280);
  await choose("只换颜色");
  await runCheck("核对原请求");
  await has("可能只改了说明");
  assert.notEqual(note, await evaluate("document.querySelector('.cp-banner-result pre').textContent"));
  await fits();
  assert.equal(calls().length, offset + 5);
  await click(".cp-switch button", "核对两组材料");
  assert.equal(await text(), undefined);
  t.diagnostic("RPF-625 rechecked five settings captures in both languages and the downloaded missing receipt without resending");
}
