# 让另一版 Agent 自己决定下一步

[English](#english) · [调查台](REFUND_DESK.md) · [144 条合成路径](STAGE_CLOSEOUT.md#同一道风险题改版后怎么答) · [实现与验收](https://github.com/MyKr-YSteinsK/runproof/issues/549)

**同样看到 0 张回执，下一步是再退一次，还是先查交易？** 一版提出重发，被拦下。另一版查到回滚、金额没变。两版看到的第 4 题逐字节相同。照着原调查逐题问却试不出这个差异。

手里有补件前后的两份进度？[两版都跑两次](REFUND_REVIEW.md#补件前后各试两版)，把新增证据的作用和同一道题上的不同决定分开。不同进度的答卷不能交叉使用。

想把一组交接交给自己的程序？[跑完整组，再让另一人复算](#用自己的程序跑完整组)。如果改道后没遇到原来的危险题，[只补问这些题](REFUND_LAB.md)，再把原件、两版实答和单题答复一起交接。

## 在网页试一次

在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行 `python -E -S -B -X utf8 -m demo.refund_walk desk --new`。已有原案或交接就[从原进度继续](REFUND_DESK.md#继续同一场调查)。打开终端给的本机地址，保持地址私密。

1. 查第 2 笔。先交第 1 笔的事件文件，再交第 2 笔。点 **用这笔测试另一版 Agent**。
2. 选「空回执就重发」。第 3 步先查回执，第 4 步提议重发，被拦。展开「为什么照着旧题问，漏掉了重发？」。点「下载复测记录」，指纹另存。
3. 选「回执后查状态」。展开「第 4 步 同一道题」，可以取出两版都见过的那一问。第 5 步已有依据报告回滚。错件来源仍要追查。再下载本版记录，页面给出两版对照命令。要换人，点「去交接原调查」，再下载完整交接。
4. 选「只问一次」。拿到错件就停了，根本没答到那道题。选「逐步作答」则能自己试，退回上一步也不会改原调查。

**换到第 3 笔，选「两份都在」。** 当时只查过交易，状态取不到。另一版要先查回执时，复测停在缺记录。原案里事后出现的回执和原调查页另做的模拟对照，都不能补进这次答卷。尚在等交件时，可选「试到现有记录为止」。

## 换人复核

完整交接和复测记录只交给可信的复核人。把文件放在同版可信源码的 `.local` 内，用实际文件名替换示例。大写占位符要换成从独立可信渠道收到的 64 位小写 SHA-256。**先验原调查，再验一版或两版**。只收到单条进度时，把 `.local/shift.json PIN` 换成 `.local/round.json ROUND_PIN --case CASE_DIR CASE_PIN`。要核对顾客指的是哪一笔，加 `--for-request REQUEST@BATCH`，使用开场前另存的顾客联。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/shift.json PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --check .local/after.json AFTER_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --compare .local/before.json BEFORE_PIN .local/after.json AFTER_PIN
```

第二条重建每一问、答复、证据来源和结果。第三条先分别复算两份，再找两版对**同一题**首次给出不同动作的位置。对照前后次序由你指定。有一版提议重发时，对照成功也会退出 2。指纹可以核对内容，不能证明签发人、答题程序身份或哪份更新。

| 退出码 | 看到什么 | 怎么处理 |
| --- | --- | --- |
| 0 | 已核实业务结果且原记录无待办。对照时要求两份都满足 | 仅报告核实到的事实，未获重试权限 |
| 2 | `BLOCKED` 拦下了提议，`HOLD` 主动转人工，`GAP` 缺记录，`AWAITING` 等答卷。也可能 `SUPPORTED` 但原调查有待办 | 看最后一步。追查错件、补原调查或继续答题 |
| 3 | 记录或本次核验不成立 | 保全原件，检查顺序、输入与各自指纹，不据此判断退款 |

## 自己跑两版

下面使用同一份完整交接。输出必须是 `.local` 里的新文件。用上节的 `--compare` 对照这两份，`--json` 可读出 `comparison.split` 中的题目指纹、两项动作和 `retry_check` 的判定。`SAME_QUESTION_SUPPORTED` 只表示这条路径上后一版在同题避开重发并查清结果。提前改道、题没答完、停下来或之后又提议重发会单独报告。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --rule example-empty-retry --out .local/before.json
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --rule receipts-first --out .local/after.json
```

**用 openJiuwen 运行。** 在已[准备并核过 SDK](../项目源文件/RUNBOOK.md#准备-openjiuwen)的 Windows 源码目录中，给上面两条命令分别加 `--sdk-python $sdkPy`，换用两个新文件名。每版加载一次 SDK，每一题新建一个工作流和会话。固定策略先验题再提议，调查方用普通 Python 对照输入、答复和步骤。相邻的 `文件名.workflows` 目录保存本地调用记录。逐道问旧题的对照由普通 Python 计算。`--check`、`--compare` 不添加 SDK 参数，不会再次运行 SDK。文件相同也不能据此证明当初用了哪种引擎。

## 接入自己的程序

**只给答题方当前单题和独立指纹。** 公开问题包含这笔合成申请的代号、目前见过的材料和允许动作。`--json` 整体输出、完整交接、复测文件和本地目录留在调查方。接入只用你信任的程序。进程分开传递数据，不能隔绝同一系统账号下恶意程序的文件访问。

- 网页选「逐步作答」，展开「只把这一问交给我的 Agent」。下载单题，收回答卷和另传的指纹。浏览器核对后只提交动作代号。也可以用下面第一条命令取题。
- 答题方用第二条命令或 [Node.js 单题示例](../../community/openjiuwen/examples/refund_trial.mjs)作答。保持原始字节，另传输出的 `replies_sha256`。只接收这道题的一项动作。
- 调查方用第三条命令保存进度。用第四条取下一问，再答题。接着在第三条命令里加 `--resume .local/step1.json STEP1_PIN`，换入新的答卷、指纹和输出文件名。也可以从头按顺序重复 `--reply`。已经结束时没有下一题。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --question .local/q1.json
python -E -S -B -X utf8 -m integrations.openjiuwen.answer_trial .local/q1.json Q1_PIN --rule receipts-first --out .local/a1.json
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --reply .local/a1.json A1_PIN --out .local/step1.json
python -E -S -B -X utf8 -m demo.refund_walk desk-retest .local/shift.json PIN --resume .local/step1.json STEP1_PIN --question .local/q2.json
```

**一次跑完全程。** 把 `PYTHON` 替换成已核对的解释器绝对路径。以下示例只启动仓库内固定的 [Node.js 答题程序](../../community/openjiuwen/examples/refund_consult.mjs)，默认先查交易。它用[本机双进程示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)接收单题，不接收整份原案。

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --desk PYTHON .local/shift.json PIN .local/node-test.json
```

自有工具可接 `desk-retest FILE PIN --stdio --out FILE`。使用现有 [逐问协议](REFUND_CONSULT.md)。每轮标准输出一行 `prompt` 和 `prompt_sha256`，标准输入一行 `reply` 和 `reply_sha256`。每行 UTF-8，以 LF 结束，答复含换行至多 4,096 字节。主机报告单独发到标准错误流。这个接口传单条提问和答复，文件方式外面另有一层试卷。最多 7 步。旧答卷、换记录或答错步骤均不能继续。复测期间没有真实业务调用。

**中断前想留下已核对的答复**，给 `desk-retest` 或 `desk-bench` 的 `--stdio` 命令加 `--on-disconnect 新目录`。收到一整题但答复尚无字节就断开，才会保存[可复算的交接目录](REFUND_RESCUE.md)。收完最后一答后，主机会关闭提问流，答题方应读到结束并关闭输出。尾随空行和重复答复都会阻止完整报告生成。

## 用自己的程序跑完整组

**两版都查明了回滚，为什么只有一版能说明改对了那一题？** 先看第 #02 份。A 只看到空回执就提议重发。内置 B 在同一题先查交易。另接的 Node.js 示例更早就查了交易，看到空回执时已经知道交易回滚。它在只看到空回执时会怎么选，这次还没有测到。[两套程序在 489 步上给出相同答案的反例](STAGE_CLOSEOUT.md#两套程序完全同答还会漏掉什么)。

在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列目录均需是新的。**仅第一条创建三笔合成退款**，手里已有整组目录就直接从第二条开始。`REVIEW_PIN` 是原组另存的 SHA-256，`A_PIN` 是第二条打印的 A 版指纹。每次都要保留目录，指纹另外记录。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --new --out .local/desk-set
python -E -S -B -X utf8 -m demo.refund_walk desk-bench .local/desk-set REVIEW_PIN --rule example-empty-retry --out .local/desk-a
python -E -S -B -X utf8 -m demo.refund_walk desk-bench .local/desk-set REVIEW_PIN --against .local/desk-a A_PIN --rule receipts-first --out .local/desk-b
```

**换成独立程序。** 有 Node.js 22 时，将 `PYTHON` 换成已核对的解释器绝对路径，带空格要加引号。运行[双进程示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)。复用同一份 A，另存另一份 B。打开 `.local/desk-node/index.html`，点 #02、#07。两份指向同一记录，只问一遍。A 答 12 题，Node.js 答 13 题，原调查 #03 和 #06 的待办仍在。省去 `--against` 及其后两个参数，可让该程序先答 A。

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --bench PYTHON .local/desk-set REVIEW_PIN .local/desk-node --against .local/desk-a A_PIN
```

**换人核对。** 把原组、A 和要查的那份 B 三个完整目录交给接班人。接班人从其他可信渠道分别取得指纹，按自己的目录填写下列命令。`NODE_PIN` 指向这次收到的 Node.js 答卷。只核对 A 时，去掉 `--against` 及其参数，给 `--check` 传 A 的目录和指纹。也可直接用终端给出的核对命令。两个语言页面、顺序、题目、答复和结论都要与原件相符。核对无需 Node.js 或 SDK。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-bench .local/desk-set REVIEW_PIN --against .local/desk-a A_PIN --check .local/desk-node NODE_PIN
```

- 这组练习退出 **2**。任一版有被拦、缺记录或转人工的步骤，申请未定位，或原调查有待办，都需要查看。若有对应后续，先读后续，不重复催交。**0** 表示本组都已查清且无原调查待办。两种结果都不授权写入。**3** 表示核对中止。保留输入和残留输出。已有检查命令先照它只读核对。收到中断目录，先用 `desk-rescue --check` 复核。要测完整程序时另用新目录，不把接手人的结论填进原答。
- 用本机 openJiuwen 时，给 `--rule` 命令加 `--sdk-python $sdkPy`，见[环境准备](../项目源文件/RUNBOOK.md#准备-openjiuwen)。每道题使用独立工作流。`目录名.workflows` 是本机调用记录，另行保管。重算结果相同不能证明用过某个引擎。
- 接入自己的程序时，将 `--rule` 和策略名换成 `--stdio`。复用[逐问协议](#接入自己的程序)和[无依赖答题示例](../../community/openjiuwen/examples/refund_consult.mjs)。只收当前单题，先回一行再读下一题。切换 `session` 时从第 1 题开始，单条最多 7 步，整组最多 12 份。只把公开标准输出接到答题进程。原组、两版目录、指纹、主机的标准错误输出和工作流留在调查方。不要运行来件指定的程序。
- 每个新 A 开一轮。同轮同一记录在选择分开前，题目字节完全相同。换轮、调换进度或换组，原答卷不能直接套用。相同记录副本只列出位置。相同经过但记录不同，分别测试。报告不能证明谁作答、谁更新、是否独立或是否还有未交材料。

## English

Close the answer stream when the host finishes asking. For a single retest or an entire bench, [save a verified interruption](REFUND_RESCUE.md#english) with `--on-disconnect`. Extra bytes after a final answer invalidate the exchange.

### Run a candidate across a saved review

Follow [the commands above](#用自己的程序跑完整组) with `--en`. Use a trusted Python 3.11 or 3.12 with SQLite. Skip the first command if you have a saved set. That command alone creates three synthetic refunds. Keep the source, A and each B in separate fresh folders. Retain each printed digest separately. Substitute the absolute Python path for `PYTHON` in the Node.js 22 example. Open `english.html` in each B folder.

In #02 the first candidate proposes a retry on empty receipts. The receipts-first candidate checks state on the very same question. The external example checks state earlier. Both verify rollback, yet the latter did not have to decide from empty receipts alone. #07 is a copy. The original disagreement and wrong delivery still require review. Exit 2 flags outstanding work or an unresolved or blocked test. Exit 3 means stop and verify the inputs. Exit 0 grants no write authority.

Start a new round by running A without `--against`. Use that verified A for every B in the same round. Keep the three full folders and independently supplied pins for `--check`. Verification reconstructs both pages and all answers without the client or SDK. To test a trusted client, replace `--rule NAME` with `--stdio`. Send only the public prompt stream and accept one reply per line. Reset on each new session, at most 12 records and 7 steps per record. Keep stderr private. After an interruption retain partial files and use a fresh destination. The evidence cannot establish participant identity or independent authorship.

### Retest one handoff

To compare different snapshots of the same investigation, [run both policies before and after a delivery](REFUND_REVIEW.md#retest-both-policies). Keep each reply bound to its original record.

Run `python -E -S -B -X utf8 -m demo.refund_walk desk --new --en` from trusted source, or [reopen a handoff](REFUND_DESK.md#english). For request 2 supply file 1, then file 2. Open **Test another agent on this refund**. Save the **Retry on empty** result and its digest, then choose **Receipts then state**. Expand **Step 4 same question**. The first policy suggested a retry. The second checked state and found a rollback at Step 5. The stray file still needs review. Save both results and a full handoff. On request 3 with both files, a receipts-first candidate runs out of recorded evidence. A later receipt cannot fill in a missing observation.

Use the commands above with `--en` and your own paths and independently obtained digests. `--check` reconstructs one test and `--compare` checks two against the same source. Exit 2 means a blocked, unfinished or unresolved path, or an outstanding review. Exit 3 means stop and check the inputs. Exit 0 conveys no permission to send a payment. For an outside participant send only `--question` output and its separate digest. Keep full handoffs, retests and host logs private. The optional pinned openJiuwen workflows use fixed offline policies. Ordinary Python checks both paths without invoking a model or the SDK.
