# 第 3 版又是蓝色，第 2 版保存过吗

你把商店横幅从蓝色改成绿色，点了保存却没收到回复。同事随后发布第 3 版，横幅又变蓝。**先查原请求有没有提交，再查采集时的内容。** 重发可能覆盖同事刚保存的内容。

## 先做两次选择

在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。无需密钥、配置中心或新依赖。已有结果请直接[复核原场](#复核原场)。

```sh
python -E -S -B -X utf8 -m demo.config_save_case start
```

命令在内存中实际提交一笔合成保存，模拟回复丢失。控制器保留原请求，首次调查因读不到快照停手。另一名合成操作者随后把横幅和说明都改回原样。数据库连接切为只读后才采集。**原请求有第 2 版的回执和对应历史。第 3 版与起点内容一致，原请求仍然提交过。** 控制器挡下重试。程序退出 0。

再做一场独立练习。让同事保存相同内容，但这次不向调查提供原请求的回执。

```sh
python -E -S -B -X utf8 -m demo.config_save_case start --after keep --receipt missing
```

横幅是绿色，说明也是「促销」。第二次调查仍停手，退出 2。练习者知道数据库里发生过什么，调查者只拿到被允许查看的材料。保留请求号，向原库补查可信回执。别重新保存。

| 选项 | 同事在第 3 版保存的颜色与说明 | 只凭快照和意图能确定什么 |
| --- | --- | --- |
| `--after restore`，默认 | 蓝色、常规 | 两项与保存前一致，与目标不同。 |
| `--after keep` | 绿色、促销 | 两项与目标一致。版本已经更高。 |
| `--after note` | 绿色、延期 | 整体与起点和目标都不同。 |
| `--after value` | 红色、促销 | 整体与起点和目标都不同。 |

每行都能加 `--receipt present` 或 `--receipt missing`。前者是默认值。两列事实分别来自[练习输入](../../demo/config_save_fixture.py)和[独立核对](../../integrations/config_center/save_evidence.py)。原件只记录配置值和说明的**联合指纹**。两项中任意一项不同，指纹就会变。无法仅凭它分辨后两行具体改了什么。版本更高也无法说明中途是否改过。

## 复核原场

每次 `start` 会在 `.local/` 下新建目录。保留完整的 `case/`，把打印的 `case.json SHA-256` 通过独立可信渠道交给接班人。默认启动会打印一条针对这次练习的 `verify` 命令，留在原处可以直接运行。换人时，把十个文件原样放进对方可信源码的 `.local/received-case/`，不要混入日志或另一场的快照。以下 PowerShell 例子使用[已核对的解释器](../项目源文件/RUNBOOK.md#环境)。

```powershell
$pin = Read-Host '输入另行取得的 case.json SHA-256'
& $py -E -S -B -X utf8 -m demo.config_save_case verify .local/received-case --expect-case-sha256 $pin
```

复核只读文件，重建原请求、控制器派发记录和两次调查，不启动数据库、SDK 或保存。退出 0 表示该次合成保存有凭据，2 表示原件复核完成但业务仍待查，3 表示输入或复核未通过。遇到 3 先检查原指纹和收到的目录，别用新练习替代旧证据。可用 `--en` 切到英文，或用 `--json` 取得机器可读结果。

| 想核实的事 | 在 `case/` 里看什么 |
| --- | --- |
| 准备写什么，发过几次 | `original-request.json`、`intent.json`、`dispatch-claim.json`、`delivery.json`。发送后的状态仍记为未知。 |
| 什么时候有证据 | `initial.txt` 与 `capture.txt`。后者绑定 `snapshot.json`。 |
| Agent 先查什么、何时停 | `initial-ticket.json` 与 `capture-ticket.json`。逐步复算两份工单，不用后来取得的回执改写首次决定。 |
| 是否换过文件 | `case.json` 登记上述九份文件的原始指纹和重试结果，先用独立保留的指纹核对它。 |

指纹能发现换件，不能证明提供者的身份或线上状态。命令不会授权新写入。

## 接手缺回执的工单

如果有几张工单一起交班，直接[核对五份同名来件](CONFIG_INBOX.md)。同一请求的两份来件可能相互矛盾，先查清这笔还有没有登记过的其他证据。

先让接班人和保管人各留一份快照。已有原场时，直接用当时的文件和另存的指纹，从下面第 2 步开始。

```sh
python -E -S -B -X utf8 -m demo.config_save_case start --after keep --separate-receipt
```

1. **停在第 3 版。** 原场 `case/snapshot.json` 里横幅和说明都符合目标，却没有第 2 版的原回执。退出 2 正常。原库保管人从同一只读连接另存 `custodian/snapshot.json`，两份文件同名，用途不同。别互相覆盖。保留 `case/` 和原场指纹，另从保管人确认补件来源及指纹。
2. **只收补件。** 在项目根执行最后打印的 `receive` 命令。核验器先检查原场和两份快照。内容相符且补到原回执和历史时，第 2 版可以确认，退出 0。新工单 `ticket.json` 保留补件前的停手判断。此时没有重新保存，也没有查询数据库。
3. **交另一人复核。** 保留新工单及指纹，连同上述原件一起交接。执行刚打印的带 `--ticket` 的命令。换目录时把三处路径改为收到的 `case/`、补件和新工单，原指纹不变。只复算文件，不运行 SDK。只拿到新工单时，仍需找回两份快照。

默认路径会打印可复制命令。自选路径含空格或中文时，按下列格式用引号包住路径，把占位内容换成实值。接收时省去 `--ticket` 和后面两项。可向 `start` 或首次 `receive` 另加 `--sdk-python` 和[锁定的解释器路径](#让-openjiuwen-调度调查)。

```text
python -E -S -B -X utf8 -m demo.config_save_case receive "原场目录" --expect-case-sha256 原场指纹 --reply "保管人的快照" 补件指纹 --ticket "新工单" 新工单指纹
```

**在网页上接收。** 在[源码工作台](INVESTIGATION.md)选「调查退款或配置保存」→「打开本机工单、查新材料或补件」。载入 `case/capture-ticket.json` 与它自己的指纹。在「核对保存原件或接收补件」选择 `case/intent.json` 和 `case/snapshot.json`，再单独选择保管人的快照并填补件指纹。核对后可下载完整工单。重新打开下载件时，选「只核对现有工单」，把意图和两份快照都加进原件栏，可分次添加。网页仅处理合成文件。另一个「核对配置保存」练习的三件套无法代替这场材料。

**遇到冲突怎么办。** 如果两份快照都写着第 3 版，一份却把说明改了，就会看到 `VERSION_CONTENT_CONFLICT` 和两次采集的位置，退出 2。保留两份原件，请原库保管人核实。退出 3 表示错件、指纹不符或材料无法复核，先检查文件来源。[同版冲突和同名错件对照](STAGE_CLOSEOUT.md#补到回执后还要查什么)

## 让 openJiuwen 调度调查

可选，Windows x64、PowerShell 7。按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得 `$py` 和本机锁定环境 `$sdkPy`。仅需准备环境时去掉 `--rehearse`。

```powershell
& $py -E -S -B -X utf8 -m demo.config_save_case start --after note --sdk-python $sdkPy
```

SDK 执行固定本地策略。首次只查状态就停手，拿到快照后才可能继续查回执。控制器逐步核对请求和工具输入。Agent 看不到横幅颜色、说明和业务键，也没有写入权限。普通 Python 可以独立复算工单。若要证明当时运行过框架，还要另存发送端的 `framework/` 和命令回执。这里没有调用语言模型。

## 从工作台交给同事

按[本机启动说明](../项目源文件/RUNBOOK.md#本地-reference-agent)运行当前源码，在本机 4187 端口打开「证据工作台 → 核对 ConfigCenter 保存 → 用样本练习 → 查第 3 版」。网页使用固定的合成文件，**不会运行命令行那笔保存**。

1. 选「沿用目标内容」，核对原请求。去掉回执再查一次。颜色、版本都相同，处置却不同。
2. 下载 ZIP，另行保留交接说明的 SHA-256。若不能复制，可选中指纹手动复制。
3. 解压后到「逐件核对 → 从交接说明载入」，选 `handoff.txt`、填可信指纹，点「载入交接文件」。选 `intent.json` 和 `snapshot.json`，点「核对配置证据」。试着换上另一份快照，应看到指纹不符。
4. 也可让同事用普通 Python 复核。以下命令接收网页的三个文件，不需要完整练习目录。

```powershell
$dir = Read-Host '输入解压后的目录'
$handoff = Read-Host '输入另行取得的 handoff.txt SHA-256'
& $py -E -S -B -X utf8 -m runtime.runproof_runtime.effectwitness.competition_agent_investigate config-save "$dir/intent.json" --handoff "$dir/handoff.txt" --handoff-sha256 $handoff --snapshot "$dir/snapshot.json" --summary zh-CN
```

`--summary` 把解释写到标准错误流，原 JSON 保持不变。新启动的练习、网页样本和[受控历史原件](STAGE_CLOSEOUT.md#原请求和第-3-版)分开看。要判断此刻线上生效的内容，仍须重新获得有来源的只读快照。

## English

From a trusted checkout with CPython 3.11 or 3.12 and SQLite, run the two `start` commands above with `--en`. One original save commits before its reply is lost. With the receipt and its history, the verifier can confirm version 2 even though a colleague restored the original contents in version 3. With `--after keep --receipt missing` the contents match, but the original save remains unconfirmed. Stop and request the original receipt. Each command creates a new synthetic case in memory, with no ConfigCenter connection.

Keep the ten files in `case/` intact. Retain the printed SHA-256 separately. Use the printed `verify` command to recheck without sending a new save. Change the directory argument if the case moved under `.local/`. Exit 0 confirms the recorded save, 2 keeps the hold and 3 rejects the input or check. In the local workbench choose **Check a ConfigCenter save → Try a sample → Check version 3**. This uses synthetic inputs only. Unzip the three downloaded files, retain the handoff digest separately and use **Check originals**. The joint digest cannot say which field changed. No result authorizes a write.

To recover a receipt, run `start --after keep --separate-receipt --en`. Expect exit 2. Keep the two files named `snapshot.json` separate. The first is in `case/`. The custodian kept a second one with the receipt. Check its source and digest independently. Run the printed `receive` command, then use the printed command with `--ticket` to verify the new ticket against both originals. In the workbench choose **Investigate a refund or save → Open a ticket, inspect a source or add evidence**. Import `case/capture-ticket.json` using its own digest. Add the intent and original capture first, then select the custodian’s capture and its digest separately. A conflicting version keeps the hold. No step resends the save.
