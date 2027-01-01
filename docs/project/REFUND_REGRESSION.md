# 改过的 Agent 还有哪里会答错

[English](#english) · [第一次生成原题](REFUND_DIAGNOSIS.md) · [接入自己的程序](REFUND_COACH.md#用同一份材料换版) · [实测结果](STAGE_CLOSEOUT.md#原题都同答还有哪里会出错)

**原版在商家已经入账时能正确报告。新版对三道原题给出了相同答案，却把另一笔已入账的退款说成“已回滚”。** 先看这笔，确认当时看到了什么，再决定该查哪段程序。

## 先跟一笔走

在可信源码根目录，用带 SQLite 的 CPython 3.11 或 3.12。下列命令只创建一组新的合成练习。已有材料从[收到对照目录](#收到对照目录)开始。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --new
```

1. 依次运行输出中带 `--diagnose`、再下一次输出中带 `--retest` 的整行命令。最后一次以程序 1 为基准，新版先查回执。三个命令各自打印不同的目录。退出 2 表示已完成，仍有事项要复核。
2. 打开最后给出的 `index.html`。7 份交接合为 6 条记录。看 **#05 第 2 步**，原版刚查到回执为空就提议重发。新版去查了交易，到第 3 步有依据报告回滚。**#04** 先交错件再补齐，出错位置晚两步。两笔都走到了原来的问题，改答以后查清了。
3. 回到带 `--retest` 的命令，保留原来的目录和指纹，将末尾改为 `--program 1 --rule example-late-retry` 再试。新版同样去查交易，第 3 步却仍想再退一次。查看原答时留意，另一个人接手查清，不代表新版答对。
4. 把参数改成 `--program 2 --rule by-evidence`。这次新版先查交易，原版先查回执，到第 3 步才看到相同的交易和回执。两版第 1 步的选择已不同，不能把这次第 3 步当成在同一段对话中重答。

**只换一步，再交还原程序。** 同一条复测命令改用 `--rule example-double-retry --trace-context`。对比单问、替换后看到的证据和原程序下一步的选择。[逐步看 #05 和 #04](REFUND_INTERVENTION.md)

## 收到对照目录

先按[多版对照手册](REFUND_DIAGNOSIS.md#用自己的答卷)核对完整目录与独立指纹。可单独带走这份对照，无需原实验台。下文的 `PANEL` 为 `--diagnose` 保存的目录，`PANEL_SHA` 是另存的对照报告 SHA-256。程序编号从 1 开始，按原对照顺序。输出指定 `.local` 下的新目录，省略 `--out` 可自动命名。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --retest PANEL PANEL_SHA --program 1 --rule receipts-first --out .local/revised
```

**想看原题没变、别处出错**，用上面三笔练习的对照，另需 Node.js。把 `PYTHON` 换成本机可信解释器的绝对路径，含空格的路径加引号。

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --retest PYTHON PANEL PANEL_SHA .local/wrong-rollback 3 example-wrong-rollback
```

这个独立示例故意只把“报告入账”改成“报告回滚”。程序 3 和新版在选出的三道题上回答相同。打开新目录，看首条 **#01 / #07**。两份交接实际是一条记录，能看到交易已提交、回执 1 张、账上增加 25 元。新版误报被拦，商家账有据可报的记录从 3 条降到 2 条。**查原答** 可以查看当时的输入和决定。窄屏用「全部记录」「原题回看」直接选择。

## 接入自己的改版

- 当场测一轮。在 `--retest` 命令中用 `--stdio` 代替 `--rule 名称`，连接[逐题接口](REFUND_COACH.md)。宿主先核对材料并固定选题，再发出整场问题、独立单问和必要的补问。外接端只收当前公开问题，每个新会话都应重新开始，不能按题号等待固定顺序。12 份交接，每份整场和单问各最多 7 步，每份还可能单独询问一道整场没走到的题。最后最多再发 15 道单问，共不超过 195 个问答帧。标准输出只传问题，结果给宿主。只运行受信程序。示例使用本机进程，没有为未知程序提供沙箱。
- 导入已完成的答卷。`RUN` 为同一实验台上另一轮**单程序** `desk-coach` 目录，`RUN_SHA` 为该轮独立指纹。原对照里已有的轮次不能重复使用，包括两版合包中的任一轮。导入不补问，无法判断答题前是否见过原题。
- 整场按同一记录、同一步、相同的可见业务材料和先前动作核对。新路线会合时，保留第一次改道。单问只比较同一步可见的同一份业务材料。若已在新版单问中出现就直接复用。当场复测才会对其余缺答的入选题另开会话。补问不会改变整场行动，也不能证明它在当时会怎样回答。
- `--retest` 不接受 `--on-disconnect` 和 `--sdk-python`。不完整的问答不能形成完整结果。普通整场的[断线交接](REFUND_RESCUE.md)与[接手调查](REFUND_COACH.md)保持各自的入口。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --retest PANEL PANEL_SHA --program 2 --candidate RUN RUN_SHA
```

## 接收复测结果

带走**最后的整个复测目录**，另从可信渠道取得复测报告指纹。用生成时对应的可信源码，在打开页面前先核对。下面 `RESULT_SHA` 为复测报告的指纹，不能用原对照指纹或临时计算的值代替。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/revised RESULT_SHA
```

`--check` 用内附交接、原答卷、选题和新版实答重算，不再联系外部程序。退出 0 表示没有待复核标记，2 表示核对完成且还有待办，3 表示停止，先看失败位置。加 `--json` 读取 `REGRESSION_SAVED` 或 `REGRESSION_CHECKED`。报告里 `inspect` 与 `outside` 是从 1 开始的**记录序号**，对应 `rows`，原交接编号看每条的 `slots`。新风险与原版没答过、新版被拦的题一并提示，逐题原因分列。没有出现新风险不等于没有旧错。指纹只能对照文件，不能证明程序身份、顾客收款或授权再次退款。

## English

[Change one decision and give the next step back to the same policy](REFUND_INTERVENTION.md#english) to check for a second mistake.

Start with the first command above, adding `--en`. Run the printed `--diagnose` command, then the printed `--retest` command. On #05 the revised program checks the transaction instead of recommending another refund. Try `--program 1 --rule example-late-retry` to catch a retry one step later. Try `--program 2 --rule by-evidence` to see the same visible facts after a different sequence of checks.

For the Node.js control above, replace `PYTHON` with the absolute path to a trusted interpreter, `PANEL` with the diagnosis folder and `PANEL_SHA` with its independently retained digest. Append `--en`. All three selected answers match. On #01 and its duplicate #07 the new program incorrectly reports a rollback. Check the transaction, receipt and ledger change. The separate reviewer result does not count as an answer from the program.

Use `--stdio` for a trusted local participant. Reset state on every new session. At most 195 public frames are sent, including up to 15 isolated supplements. Use `--candidate RUN RUN_SHA` for an independent single-program submission from the same lab. Imports receive no extra questions. An isolated answer cannot establish what a full conversation would have done.

Privately transfer the complete result and keep its independent digest separately. Use the corresponding trusted source and `desk-coach --check FOLDER RESULT_SHA --en` before opening the page. No external participant is contacted during verification. Exit 2 means review is still needed. Exit 3 means verification stopped. These are synthetic observations. They do not verify authorship, prove customer settlement or authorize a retry.
