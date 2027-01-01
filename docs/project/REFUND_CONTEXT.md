# 去掉前文，Agent 还会建议再退一次吗？

[English](#english) · [调查台](REFUND_DESK.md#第一次试) · [整场复测](REFUND_COACH.md) · [实测和限制](STAGE_CLOSEOUT.md#去掉前文和换号分别改变了什么)

想看程序下一步会怎么做，可以[只代入一次改答，再把调查交还给它](REFUND_INTERVENTION.md)。

第 2 笔 25 元退款超时。Agent 先拿错文件，后来拿对。查到 **0 张退款回执** 时，还不知道交易有没有回滚。示例程序连续查到这里想再退一次。把最后一题单独交给它，它却选择查交易。少看了前文，还是换了会话编号？两个条件可以分开试。

## 先看同一题的三种问法

**已在调查台**，给第 2 笔先交第 1 笔的事件文件，再交第 2 笔。点「去掉前文还会这样选吗？」。选第 4 步。只有已定位的调查能复测。**初次独立练习**可在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行一次下列命令。它会生成三笔合成请求，自动选中交接 04 第 4 步。已有文件用[接收人核对](#接收人核对)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-context --new --out .local/one-question
```

打开终端给出的本机页面。每个格子都测两次，第二轮从下往上。此练习预期退出码为 2，保留原调查中的问题。

| 给程序看的材料 | A 记忆干扰示例 | B 回执后查交易 |
| --- | --- | --- |
| 从头重走，带此前的实际问答 | 再退一次，被拦截 | 查交易 |
| 只给第 4 步原题，保留编号、步数和上一步答复指纹 | 查交易 | 查交易 |
| 只把原题的会话编号换成原复测的单问编号 | 查交易 | 查交易 |

1. 选 A 的「带前文」，看第 3 步读到的回执，再看第 4 步**提议之前**能知道什么。切换正序、倒序或展开原文。程序收到的输入、实际选择、主机核对结果分别列出。
2. 比较前两行可见 A 在去掉前文后改答。后两行选择相同。更改输入可以复现这个现象。两轮一致仍无法证明一个外接程序怎样管理内部记忆。
3. 看下方的原整场记录。「延后重发」在第 4 步也选查交易，第 5 步仍提议重发。「先查交易」在第 3 步已经改道。**改掉这一步、整场没有重发提议、结论有依据要分别核对。** 想查当时能对顾客说什么，用[答复核对](REFUND_REPLY.md#程序先查回执时)。

**程序提前改道，还能查清吗？** 在原整场记录里分别展开两条路径的「查原记录」，找到第一次选择不同的题。先看它们当时拿到的材料，再分别看各自的最后一步。第 2 笔先查交易或先查回执都能查到回滚。换第 3 笔，选「两份都在」。先查交易时有一条「状态查不到」的反馈，程序转人工。先查回执时缺那次查询记录，连回执有几张都不知道。新接入的程序若只答过这道题，仍需要另做整场测试。

首步没有前文。同一种问法重复得到不同答案，先排查波动。从头重走时，第一次选得不同就停下，不把原路径的后续读回接到新路径上。单独问原题仍可进行，结果另记。缺少查询记录和查询返回空列表也要分开看。所有程序只能提议，复测不会再次退款。

## 把网页上这一题交给同事

1. 在调查台的复测窗口选好步骤，点「保存本题复测」。确认下载后点「返回」。**先别继续交件**。在同一进度下载完整交接。请分别另存两个文件的 64 位 SHA-256 指纹。
2. 把两份文件放进可信源码下的 `.local/`。按页面的「复制前文复测命令」核对实际文件名，也可替换下列大写占位符。完整交接包含同一原案的其他合成请求，只交给获准查看全部材料的同事。文件与指纹分开传。
3. 两份都匹配才还原原题、原编号和原报告。加 `--json` 可查 `CONTEXT_RESTORED` 及 `report_sha256`。单用 `--entry` 会从已存材料另起一轮，无法代替这一份。只有答卷时无法确定改答条件。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-context --entry HANDOFF HANDOFF_SHA --snapshot TEST TEST_SHA
```

## 让另一个程序答同一题

从一份已核对的 [desk-coach](REFUND_COACH.md#接收人先核对目录) 或它的两版对照出发，用 `--coach FOLDER SHA --program 1 --at 4 4` 选第 1 套程序、第 4 份交接的第 4 步。编号从 1 开始，取这份报告里程序确实走到的位置。外接来源必须明确指定 `--rule` 或连接 `--stdio`。另起练习可用 `--entry HANDOFF SHA`（最多 12 份）或 `--example-case CASE SHA`。这些入口接在 `desk-context` 后，替换 `--new`。

已有上方 `.local/one-question` 时，取它的**报告**指纹替换 `PIN`，将 `PYTHON` 换成可信 CPython 的绝对路径。第一行用独立 Node.js 示例从头逐题回答，第二行用 Python 示例改答。最后一行分别填两次返回的报告指纹。每个输出都要用 `.local` 下的新目录。比较时必须只有一套实答、来自同一原题、轮次不同。

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --context PYTHON .local/one-question PIN .local/before-fix example-memory-retry
node community/openjiuwen/examples/refund_consult_pair.mjs --context PYTHON .local/one-question PIN .local/after-fix receipts-first --engine python
python -E -S -B -X utf8 -m demo.refund_walk desk-context --compare .local/before-fix BEFORE_SHA .local/after-fix AFTER_SHA
```

只用 Python 时可以分别运行 `desk-context --reuse .local/one-question PIN --rule example-memory-retry` 和 `--rule receipts-first`。要验证提前改道，改用 `--rule by-evidence`。同一条命令也可指定两次 `--rule` 直接生成对照。

**已备好框架时**，把第二行的 `--engine python` 换成 `--engine openjiuwen SDK_PYTHON`、`--engine langgraph SDK_PYTHON` 或 `--engine pydantic-ai SDK_PYTHON`。最后一个参数是装有对应版本的可信解释器绝对路径。当前核对 openJiuwen 0.1.21、LangGraph 1.3.2、pydantic-ai-slim 2.57.0。每次由本机工作流读取匿名输入、按固定策略提议并核对返回。缺少依赖或版本不符就停下。openJiuwen 的本机审计另存到输出目录旁的 `.workflow` 目录。报告本身无法认证框架和执行者。

### 自己写接入程序

参考[独立示例](../../community/openjiuwen/examples/refund_context.mjs)、[工作流入口](../../integrations/openjiuwen/answer_context.py)和[消息校验](../../integrations/openjiuwen/inquiry/refund_context.py)。只连接核对过的本机程序，进程之间没有沙箱。不要交出私有目录或将原件放入题面。

- 主机运行 `desk-context --reuse FOLDER SHA --stdio`。也可选择已有 `--coach` 的题。标准输出逐行发题，标准输入逐行收答，最终报告走标准错误。先等一题、回一答并立即刷新。主机关闭发题流后，答题程序结束输出。末尾多余内容会中止整场。需要保存外接程序断线前的实答时，请用[单笔、整组或整场接口](REFUND_RESCUE.md#让自己的程序参加)。
- 题为 `{prompt, prompt_sha256}`。只把 `prompt.messages` 交给策略。其中 `history` 是空数组或完整前文，每项有 `prompt` 和 `reply`。`current` 是当步消息。`ticket` 只用于把回件和本轮题目对应。单问可以直接从第 4 步开始。
- 答为 `{reply, reply_sha256}`。自有程序用 `engine="external"`，`version` 和 `rule` 都为 `null`。用当前题允许的动作和 `refund_sheet.propose` 构造 `answer`，用 `refund_context.receipt` 绑定整题及消息的两个指纹。每题只能回答一次。
- 采用仓库的 `canonical` JSON 字节，帧尾加一个 LF。指纹按对应对象计算，不含换行。题含换行至多 128 KiB，答含换行至多 4,096 字节。每条路径至多 7 步，每套程序最多收 18 题。外接程序应只使用本次给出的上下文，不能向后面的测试抄答案。

## 接收人核对

将整目录放入 `.local/`，保留 `review/`、`a/`、`b/`、`coach.json`、`report.json` 和 `index.html`。用生成时的可信源码和独立取得的报告指纹先运行下列命令。核对通过后再开收到的网页。页面按钮只核对本页的问答对应关系，不能替代整目录重算。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-context --check .local/received REPORT_SHA
```

**0** 表示核对完成且没有待复核项。**2** 表示核对完成但原调查或本轮仍有待处理事项。**3** 表示中止，检查提示中的文件、轮次和步骤。中断后保留原件、残件和日志，先按已知指纹只读核对。验证无需原答题程序、SDK、云模型或新退款。报告不能证明材料签发者身份或授予操作权限。

## English

[Change one decision and give the next step back to the same policy](REFUND_INTERVENTION.md#english) to check for a second mistake.

For a fresh offline exercise, run the [first command](#先看同一题的三种问法) with `--en` on trusted source using CPython 3.11 or 3.12 with SQLite. Open handoff 04, step 4. On the [live desk](REFUND_DESK.md#english), give request 2 the wrong event file and then the correct one. Choose **Would the answer change without history?**

Read down each column. Replay from the start. Then ask the exact last question alone, keeping its ID. Finally change just the ID. Each condition runs twice, in reverse order on the second pass. A proposes a retry only with history. B checks the transaction all three ways. Neither can retry the refund. Select a cell and step to inspect the input and recorded feedback. A different choice earlier stops that path. Isolated answers do not prove the target was reached. Check the original full runs below for a later retry. Repeated answers describe these inputs only. They cannot establish hidden memory or a third party's identity.

**Save this test** and **Download full handoff** at the same desk position. Keep both digests separately. Use [both files](#把网页上这一题交给同事) to restore the exact test. Using the handoff alone starts a different round. To try a candidate, follow the [two-program example](#让另一个程序答同一题) with the report digest, trusted absolute interpreter paths and new directories. Use `--engine openjiuwen SDK_PYTHON` to run a pinned local workflow with a fixed policy. No cloud model is required.

Share the whole output privately. Use the [folder check](#接收人核对) with matching trusted source and an independent report digest before opening a received page. Exit 0 means checked, 2 means checked with issues remaining and 3 means stop and inspect. The check requires neither the participant nor its SDK. It cannot authorize a write.
