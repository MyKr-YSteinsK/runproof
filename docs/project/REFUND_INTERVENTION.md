# 改对一步，原来的 Agent 还会再犯错吗？

[English](#english) · [只看前文的影响](REFUND_CONTEXT.md) · [核对全部退款](REFUND_REGRESSION.md) · [实测和限制](STAGE_CLOSEOUT.md#改对一步后谁来查)

**商家查到 0 张退款回执。程序提议再退一次，被拦下。** 把同一道题单独交给它，它会先查交易。如果只替它换成这一步，再把查到的交易和此前问答交还给它，会发生什么？

**直接在[本机调查台](REFUND_DESK.md#第一次试)试。** 查第 2 笔，先交第 1 笔再交第 2 笔。打开「两版 Agent 同场推演」。点击前，两版还没有回答下一题。点「只改第 4 步，先查交易」，系统从原记录取出交易结果，再把它交给两版。看第 5 步和「实际重发」。展开底部的每步证据，对照两版相同的题面和不同的答复。网页使用本机固定策略。以下命令用于留存可独立复查的整场记录。

## 先看第 5 份交接

第一次练习用带 SQLite 的 CPython 3.11 或 3.12，在可信源码根目录运行下面一行。已有多版对照时直接跳到[选定程序](#选定程序)。收到实验结果时先[核对整份目录](#核对整份目录)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --new
```

1. 运行输出中带 `--diagnose` 的整行命令。会得到多版对照。复制这次输出中带 `--retest` 的命令，保留目录、文件指纹和 `--program 1`。把末尾的 `--rule receipts-first` 换成 `--rule example-double-retry --trace-context`。这三次预期都退出 2，表示已完成，有待复核的问题。
2. 打开最后打印的 `index.html`。在 7 份交接、6 条记录里选 **#05**，窄屏在「本轮记录」里选。点第 2 步。先查看 № 28 和 № 29 的公开输入。题面、会话号和上一答复的指纹都相同。拿掉第 1 步的问答，程序从提议重发改为查交易。№ 31 换了会话号，仍选查交易。
3. 看「假如只换第 2 步」。原记录里有交易已回滚的证据，商家账变化为 0。点 **№ 39**，展开「公开输入、策略答复与文件指纹」。前文最后一次选择已经是查交易 `state`。这时原程序又想重发。第二次也被拦下。点「回到这笔记录」，对比复核人得到的有依据结论。
4. 回到同一份 `--retest` 命令，只把 `example-double-retry` 换成 `example-memory-retry`。这版也会在第 2 步犯错，但交还后能报告回滚。再看 **#04**，先交错件再补对，第一处要换的选择晚两步，交还后的差异出现在第 5 步。
5. 试 `by-evidence`。本组拿掉前文后选择不变，没有需要替换的步骤。点「原题与全部退款」看是否还缺材料。没有观察到改答不能证明程序可靠。

上面的编号只适用于这组新练习。不同对照或版本请按交接号、步数和答复类型定位。**复核人查清的、假设路线查清的，都不改变原来的拦截和待办。** 商家一侧能查清交易，也不能据此承诺顾客已到账。

## 选定程序

先[核对多版对照](REFUND_DIAGNOSIS.md#用自己的答卷)。将 `PANEL`、`PANEL_SHA` 换成对照目录和另存的报告 SHA-256。目录含空格时加引号。`--program` 选择**对照里的基准**，从 1 开始。`--rule` 是**本轮受测程序**。只替换该程序自己在同号单问中第一次改答的选择，每条记录最多一次。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --retest PANEL PANEL_SHA --program 1 --rule example-double-retry --trace-context
```

**使用 openJiuwen** 时，先按[运行手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)核对锁定的 0.1.21 环境，在上面命令后加 `--workflow-python $sdkPy`。这次每一问都由本机 Workflow 按固定策略作答。读回与裁定仍由 RunProof 复算，版本或答复对不上就停。无需模型、账号或业务服务。`--sdk-python` 用于另请复核人接手，不能放在本命令里。自己的外接程序仍可做[普通复测](REFUND_REGRESSION.md#接入自己的改版)。

加 `--json` 可查 `report.intervention`。`rows` 每条保留原交接号、对照与假设路线。`calls` 按作答顺序从 1 编号。第一步没有前文，不重复提问。

| 类型 | 可以据此回答什么 |
| --- | --- |
| `LIVE` | 受测程序在原路线上，结合此前实际问答做了什么？ |
| `CURRENT` | 只拿掉显式前文，保留题面、步号、会话和上一答复指纹，选择会变吗？ |
| `SINGLE` | 再换一个会话号，选择还一样吗？ |
| `MISSED` 和 `SUPPLEMENT` | 没走到的实验题和另行补问的原题，单独问时怎么答？ |
| `RESUMED` | 用同号单问的改答重算后续，再交还原程序，它接着做了什么？ |

没有记录的读回不会凭空补上。缺件、找不到原申请或没有下一问时，交还次数可以为 0。工作流的本机审计留在结果目录旁的 `.workflows` 目录。核对 `calls.json` 与同号 `call-NNN.json`，同时保留 `sdk/audit.json`。只在本次实际运行时看 `sdk_this_command.started` 和 `calls`，报告里的框架名描述保存的运行。

## 核对整份目录

把整个结果目录私下交给接收人，另用可信渠道提供 `report.json` 的指纹。在匹配的可信源码根目录，将目录放在 `.local` 内，替换下面两个参数。核对通过后再打开页面。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check FOLDER REPORT_SHA
```

退出 0 表示核对完成且无待复核标记，2 表示核对完成但仍有待办，3 表示停止。遇到 3 保留原件和日志，按提示查缺件或错件。复算从内附原件重建题目、上下文、逐步选择、两页内容和统计。不需要原目录、SDK 或本机审计，`sdk_this_command` 为空。文件相符不能证明由谁、在什么环境里执行过，不能用于授权重发。

## English

For an interactive comparison, [start the refund desk](REFUND_DESK.md#english). Supply file 1 and then file 2 for request 2. Choose **Run two agents side by side** and change step 4 to a transaction read. Inspect the two replies to the same question at step 5. The desk uses fixed local policies. For portable evidence, follow the steps below.

Use trusted source and CPython 3.11 or 3.12 with SQLite. Run the [first command](#先看第-5-份交接) with `--en`, then the printed `--diagnose` command. In the resulting `--retest` line, replace `--rule receipts-first` with `--rule example-double-retry --trace-context`. Keep the panel, digest and baseline number unchanged. Expect exit 2.

Open the last page. Select **#05, step 2**. Compare calls 28 and 29. Removing the previous exchange changes the proposal from retrying a refund to checking the transaction. Changing the session ID as well produces the same isolated answer in call 31. Open **call 39**. The original policy now sees the changed history and the recorded rollback, yet proposes a retry again. Both retries were blocked.

Repeat with `example-memory-retry`. It makes the same first mistake but reports the rollback after handback. In **#04** the difference appears at step 5. A separate reviewer can also establish the rollback. Neither result cancels the original block or establishes customer settlement.

For a [prepared local workflow](../项目源文件/RUNBOOK.md#准备-openjiuwen), add `--workflow-python $sdkPy` to the retest. Each public call uses openJiuwen 0.1.21 and a fixed policy. The adjacent `.workflows` folder contains local audit records. Keep these private. No model requests or refund retries are sent.

Verify a received folder with [the check command](#核对整份目录), an independent report digest and matching trusted source before opening it. Exit 0 means checked, 2 means checked with issues remaining and 3 means stop and inspect. This reconstructs the report offline. It cannot certify the runner, the SDK environment or any authority to write.
