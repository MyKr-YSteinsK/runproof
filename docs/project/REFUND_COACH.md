# 单独答对的 Agent，连续调查会怎么做？

[English](#english) · [现场交件](REFUND_DESK.md#第一次试) · [从原件复算](#接收人先核对目录) · [实测和限制](STAGE_CLOSEOUT.md#单问答对后整场还会错吗) · [对照多版，先看哪几步](REFUND_DIAGNOSIS.md) · [用原题和全部退款复测新版](REFUND_REGRESSION.md)

想知道同一程序收到查账结果还会不会再犯错，试[只换一步后交还原程序](REFUND_INTERVENTION.md)。下面的「接手」会把这笔交给另外的复核人。

**先看一笔 25 元退款。** Agent 刚查过回执，结果是 0 张。把这份材料单独交给它，它说要查交易。从第一步连续查过来，同一个示例程序却建议再退一次。RunProof 在这一步拦住它。另一位只读 Agent 能接过哪些材料？它能独立查到什么？

## 看一次接手

在调查台给第 2 笔先交第 1 笔的事件文件，再交第 2 笔的。选 **整场复测与接手**。随时能回到原调查。想留存结果，下载完整交接，复制交接区的整场复测命令。

也可以直接打开离线练习。第一次在可信源码根目录，用带 SQLite 的 CPython 3.11 或 3.12 运行下面一条命令。它新建三笔合成退款，生成七份交接和一份私有复测目录。退出码 2 表示已完成，仍有问题须复核。打开终端给出的 `index.html`。手头已有原件请直接[沿用原件](#用同一份材料换版)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --new
```

1. **第 04 份，记忆干扰。** 第 4 步提议前，登记原件 2/2，回执 0 张，交易未查。展开「核对两份题答及指纹」。题面、步数、上一答的 SHA-256 指纹相同，单问换了会话标识。旧答复不能拿来交新题。
2. **点「看接手过程」。** 复核 Agent 从第 4 步提议前接手，先查交易。原调查第 3 步有当时的交易记录，显示回滚。点「看下一步」，此时才有依据判定回滚。回到拦截点，原提议仍在。错件还需追查，复核不能批准重发。
3. **换一套程序。** 选「查完仍提议重发」，第 4 步也查交易，第 5 步才犯错。「回执后查交易」走到同一处并查清。「先查交易」直接绕开了原题，只能另外单问。选第 05 份，原件一开始已齐，同一个风险提前到第 2 步。
4. **看查不清的情况。** 第 02 份先查交易会得到“查不到”，先查回执则缺那次查询记录。第 06 份保管人拒交，必须停手。两者都不能借用别处的结局。第 01、07 份是同一份记录，只计一次。同一笔退款在不同进度可有多条记录。

宽屏从左栏选交接，窄屏用顶部选择框。Tab 移动，Enter 确认。点步骤可看提议前的事实、当步取得的结果和来源。展开「本组结果与核对依据」可在本机检查题答指纹。收到他人提供的目录，请先做下面的完整核对。

## 从第四问接手

**调查做了一半，换人后要不要从头重查？** 用同一份记录做两次只读推演。一次从待答问题开始，另一次回到第一问。两边采用同一套复核规则，使用各自的会话。原程序最后怎么答，单独留作对照。

1. 在[调查台](REFUND_DESK.md#第一次试)给第 2 笔先交错件再交对件。选「整场复测与接手」→「回执后查交易」→ 第 4 步 →「模拟第 4 步答复前断线」。如果正在看被拦后的接手过程，先回到原程序。演练可用键盘操作，Tab 移动，Enter 确认。
2. **先读给顾客的草稿。** 前三步已经取过两次文件、查过一次回执。匹配回执为零，交易还没查。点「交给复核 Agent」查到回滚记录，再点「看下一步」核验判断。现在草稿才能报告商家交易已回滚。点引用回看证据，第 4 步的交易来自原调查第 3 步。
3. **看两条路径。** 接手需要查交易和提交判断，共 2 步。从头查需要 5 步。按每次取件和查账的动作、原始步骤和次数逐项核对，允许调换查询顺序。结论相同、依据相同才计算少做的步骤。找不到记录、查不到结果或有人拒交时，保留原因。步数不能换算成耗时或费用。
4. 「回到断线时」能再看一次。「返回整场」可以换程序，或改为从第一问开始。逐步查看只切换本地内容。选用「记忆干扰」还可以看到原重发提议和拦截结果。演练不能证明发生过[实际断线](REFUND_RESCUE.md)，也不能确认顾客到账。

**保留这道题。** 在结果区点「保存本轮演练」，确认浏览器已下载文件。点「去取完整交接」，下载同一笔的完整交接，把两个文件放入可信源码下的 `.local`。复制页面给出的「中断演练命令」。交接是原始材料，演练文件记录程序、步号和当次题答，各自需要独立核对的指纹。两份文件都只交给可信复核人。

**已有整场目录或外接程序答卷。** 直接用第一行选题，无须运行该程序。示例取上面七份交接中的第 04 份，第 3 套程序的第 4 步。网页只交接一份时编号为 1。用实际目录、自己的 64 位指纹替换占位符。第二行是收到浏览器两个文件时的另一种入口。两行任选其一，目标目录必须尚未创建。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-drill --coach COACH_DIR COACH_SHA --program 3 --at 4 4 --out .local/drill
python -E -S -B -X utf8 -m demo.refund_walk desk-drill --entry HANDOFF HANDOFF_SHA --snapshot SNAPSHOT SNAPSHOT_SHA --out .local/drill
```

**收到完整演练目录。** 用生成时的可信源码和演练报告自己的指纹核对原件、两条路径、答复与页面。成功后再打开 `index.html`。退出 0 表示核对完成，2 表示核对完成但原复测或演练仍有待复核事项，3 表示未能完成。写入中断时保留原件，按提示只读核对，勿覆盖。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-drill --check .local/drill DRILL_SHA
```

在 Windows 上按[运行手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得锁定解释器的绝对路径 `$sdkPy` 后，可在**生成时**另加 `--sdk-python $sdkPy`。openJiuwen 的 ReActAgent 使用离线固定策略逐步调用工具。只接收当步问题，取件后才给下一问。缺必要记录的路径跳过，调用次数另看本次输出和旁边的 `.react` 记录。`--check` 不启动 SDK，也不能证明原程序的身份或历史上用过什么模型。

## 用同一份材料换版

只跑一版时，`desk-coach` 可接 `--entry FILE SHA`（完整交接，可重复至 12 份）、`--review FOLDER SHA`（整组）、`--example-case CASE SHA`（已保存的三笔或六笔原案）或 `--lab LAB SHA`（已核验的路径实验台）。不指定程序会跑上面四个对照。每条最多 7 步。每个输出目录须在 `.local` 下，父目录存在且目标尚未创建。

**比较两版时先固定一份[路径实验台](REFUND_LAB.md)。** 已有实验台就跳过第一行，用实际目录替换 `.local/one-lab`。只有完整交接时，用交接路径和另存的 64 位指纹替换 `FILE SHA`。后面两行使用同一个实验台报告指纹 `LAB_SHA`。每行完成后保留对应的核对命令，其中有报告指纹。分别新建的实验台即便来自同一笔退款也不能混比。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-lab --entry FILE SHA --out .local/one-lab
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --lab .local/one-lab LAB_SHA --rule example-memory-retry --out .local/before
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --lab .local/one-lab LAB_SHA --rule example-late-retry --out .local/after
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --compare .local/before BEFORE_SHA .local/after AFTER_SHA --out .local/comparison
```

两版各只接一个程序，使用不同轮次。按实际回答逐步比较，先核对从头到这里的题面和此前选择，再定位第一次不同。上面的错件练习会标出重发提议从第 4 步推迟到第 5 步。即使新版整场没有提议重发，仍要看是否绕开、单问是否暴露风险、调查是否真的查清。

## 让另一个程序来答

本仓[独立 Node.js 示例](../../community/openjiuwen/examples/refund_coach.mjs)可替换上面任意一版。把 `PYTHON` 换成可信 CPython 的绝对路径。换不同程序时分别用新的目标目录。示例在每个新会话另起一个本机进程。试 `example-hidden-retry`，整场先查交易，单问绕开的题才提议重发。

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --coach PYTHON .local/one-lab LAB_SHA .local/independent example-hidden-retry
```

自行接入用 `desk-coach --lab LAB LAB_SHA --stdio`。宿主只经标准输出逐行发送 `{prompt, prompt_sha256}`，程序用标准输入逐行交回 `{reply, reply_sha256}`。字段和原始字节规则见[逐题示例](../../community/openjiuwen/examples/refund_consult.mjs)。每行一个 UTF-8 JSON 对象，回件含换行最多 4,096 字节。最终报告走标准错误。会话变更时清空程序状态。单题可以直接从第 4 步开始。勿把私有目录、原案、其他题或后续答案交给程序。只运行已核对的本机代码。这个接口不会沙箱化外部程序。

要保留断线前的实答，加 `--on-disconnect 新目录`。最后一答后，宿主结束发题，答题方随即关闭输出。多回一个字节也不能出完整报告。查看[第 4 步断线练习](REFUND_RESCUE.md)可区分三种情况，整场中断、单独补问缺答和最后多答。

需要核对真实框架调度时，用[已准备好的本机 openJiuwen](REFUND_DESK.md#用-openjiuwen-现场调查)，生成复测时加 `--sdk-python SDK_PYTHON`，填项目固定的解释器路径。只重走被拦截后的可复算路径。固定策略驱动 ReActAgent，向保管人要原件、查交易、查回执、提交建议。每次反馈和本机复算逐项核对。没有记录的读回不能用空结果补齐，这类分支不送进 SDK。审计另存到输出目录同级的 `.react` 目录。普通网页和默认命令只用本机固定规则。以上均无需云模型。

## 接收人先核对目录

把完整目录放在 `.local` 下。保留 `review/`、`a/`、`b/`、`report.json` 和 `index.html`。从另一可信渠道取得报告指纹 `REPORT_SHA`，使用生成时的可信源码。不要先打开收到的网页。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/received REPORT_SHA
```

0 表示核对完成且没有待复核项。2 表示核对完成，保留原调查、实验台或程序留下的问题。3 表示本次未通过，请保留原件和日志。写盘中断时只读核对最后一次尝试，勿覆盖或重发。成功复算后再打开页面。加 `--json` 可取机器可读的报告和检查命令。

复算会从原始交接重建实验台、逐步验证实答和单题，再算接手及两版差异，核对完整目录。它不会再次询问程序、启动 SDK 或创建退款。报告不能证明答题者身份、外部程序真的清空了记忆或曾用过某个 SDK。原因需要单独对照，随机性和会话标识也可能影响答案。

**程序改道后，该怎么回复顾客？** 用刚核对的整场目录和同一报告指纹接着[检查答复](REFUND_REPLY.md#程序先查回执时)。用 `--program 1` 选列表里的第一套程序，另加 `--reviewer` 只问它被拦后接手的步骤。没有接手的记录不会出题。两版对照目录按对照顺序选 1 或 2。

**同一道题改答，和前文有关吗？** 保留本轮的整场目录和报告指纹，运行 `desk-context --coach FOLDER SHA --program 1 --at 4 4`。这里选独立练习中的交接 04 第 4 步。各自测试[去掉前文和更换编号](REFUND_CONTEXT.md#让另一个程序答同一题)。如果候选程序提前改道，先回到第一次选择不同的位置。

## English

[Change one decision and give the next step back to the same policy](REFUND_INTERVENTION.md#english) to check for a second mistake.

**Try a handover before the fourth answer.** In the live desk, supply file 1 then file 2 for request 2. Open **Full replay and handover → Receipts then state → step 4 → Simulate a pause before step 4**. Read the draft, hand over to the reviewer and advance once more. A zero receipt count leaves the outcome open. A transaction check followed by a verified decision supports a merchant rollback. Customer settlement remains unknown.

The reviewer takes two steps from that point and five from the beginning. Only count a difference if both paths reach the same verified finding using the same original observations, including repetitions. A missing read or a refusal earns no saving. The original participant's choice remains on record.

Choose **Save this drill**, then **Go to full handoff**. Download the matching handoff and copy the command for the two files. Alternatively, use a verified full replay and pick a reached position with `desk-drill --coach FOLDER SHA --program 3 --at 4 4`. The first 4 is the handoff number, the second the step. Verify a complete drill directory with the matching trusted source and a separately received digest using `desk-drill --check FOLDER DRILL_SHA` before opening the page. [Commands and offline SDK option](#从第四问接手). This exercise does not establish an actual disconnect, SDK run, payment or authority to retry.

To check a revision against a fixed set of questions and all other handoffs, see [Retest a revision](REFUND_REGRESSION.md#english).

With `--stdio`, close the answer pipe when the host ends the question stream. To preserve a verified prefix after a clean disconnect, use [a separate handoff folder](REFUND_RESCUE.md#english).

To separate a changed session ID from a missing history, [repeat a single decision](REFUND_CONTEXT.md#english) with the checked coach folder, its digest, the program number, handoff number and actual step.

After checking the replay, use [reply review](REFUND_REPLY.md#english) with `--coach FOLDER REPORT_SHA --program 1` to test statements against the first program's actual path. Add `--reviewer` for the separate handover. Program numbers follow the order in this replay or comparison.

On the [desk](REFUND_DESK.md#english), supply the wrong event file and then the right one for request 2. Choose **Full replay and handover**. For a standalone local exercise on trusted source with CPython 3.11 or 3.12 and SQLite, run this once.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --new --en
```

Open the local page and select handoff 04. Step 4 shows an empty receipt list and no transaction read. The isolated example checks the transaction. In conversation it proposes another refund. **Inspect continuation** starts a separate reviewer just before the blocked action. It reuses a recorded read and supports rollback at step 5. The block and the stray-file review stand. Check **Late retry** at step 5 and **State first**, which skips the question. In handoff 02 an unavailable state and a missing receipt read are distinct. A refusal in 06 ends contact. Record counts include different stages of a request, with duplicate copies counted once.

For the [two-run example](#用同一份材料换版) use a single lab and digest for both programs, fresh output directories and a separate round for each. Replace the uppercase placeholders. Append `--en` to each command. The [Node example](#让另一个程序来答) starts one process per session. A [custom respondent](../../community/openjiuwen/examples/refund_consult.mjs) gets one public prompt at a time, never the private report. A single question may start above turn 1. Use only trusted offline programs. Session IDs cannot prove isolation or causality.

Transfer the entire output privately. On the same trusted revision use `desk-coach --check .local/received REPORT_SHA --en` with an independent report digest before opening a received page. Exit 0 means checked, 2 means checked with review items, 3 means stop and inspect. Verification replays saved answers without relaunching the participant, SDK or refund. The optional pinned local SDK runs a scripted reviewer during creation only. Its separate audit is not authenticated by the portable report. No retry or write is authorized.
