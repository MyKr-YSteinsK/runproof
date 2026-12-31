# 第四问断线，哪些事已经查清

一笔 25 元退款超时。外接程序先拿到别人的事件文件，补对原件后查到零张回执。主机发出第 4 问，答题程序关掉了回复通道。**零张回执还不足以说明交易回滚。** 接手人能用当时留存的材料继续查，但不能替原程序补写答案。

[English](#english) · [接入自己的程序](#让自己的程序参加) · [核对记录](../项目源文件/HANDOFF_INDEX.md#断线后谁查清了退款)

只想预演中途换人，可以直接[从第四问接手](REFUND_COACH.md#从第四问接手)。那份演练文件不能证明发生过断线。下面的步骤会实际关闭合成答题程序的回复通道，留下未答问题。

## 在本机试一次

需要带 SQLite 的 CPython 3.11 或 3.12 和 Node.js 22 或 24。在可信源码根目录按[运行手册](../项目源文件/RUNBOOK.md#环境)选好 `$py`。只用合成资料。下面第一条命令会新建三笔合成请求。已有中断目录，直接去[复核](#复核和接手)。

```powershell
node community/openjiuwen/examples/refund_consult_pair.mjs --disconnect $py --new .local/stop-01
```

命令故意让程序在 **#04 的第 4 步**断开。预期退出码为 **3**。看终端是否明确写出「只保存了中断交接」、15 答、#04、第 4 步和目录指纹。拿不到这些信息，请保留现场，先查主机输出。不要再执行 `--new`。

打开自己刚生成的 `.local/stop-01/index.html`。选中「未收到答复」。此时两份原件都已匹配，查过回执，交易状态还没查。前 3 答属于 #04，另外 12 答包括其他调查和单独补问。一项完整交接有副本时并列显示位置，例如 #01 和 #07 共用一次答题过程。

## 复核和接手

把整个中断目录交给可信的维护者。报告指纹通过独立渠道交付，可以换目录名。先在**生成这份记录的同版可信源码**下运行下面的核对命令。不要先打开他人发来的网页，也不要从收到的目录里给自己找一个指纹。以下以原目录名为例。

```powershell
$pin = (Read-Host '另存的中断报告 SHA-256').Trim()
& $py -E -S -B -X utf8 -m demo.refund_walk desk-rescue --check .local/stop-01 $pin
```

只有看到「已从原件复算」再继续。退出 **2** 表示复核成功，原题仍空着。退出 **3** 表示未通过。保存目录中的原件、进度、问题、回答、交接位置、报告、页面和文件清单都要对得上。少文件、多文件或只改页面均不能通过。

接手是单独的选择。下面的命令会另开一个会话，使用固定策略，从缺答那一问再查。原目录不变。

```powershell
& $py -E -S -B -X utf8 -m demo.refund_walk desk-rescue --take-over .local/stop-01 $pin --out .local/review-01
```

预期退出 **2**。在 `.local/review-01/index.html` 点这几行。键盘可用上下方向键、Home 和 End，窄屏可用「查看依据」和「回到所选步骤」。

| 选哪一步 | 看什么 |
| --- | --- |
| 原程序第 3 步 | 回执为零，取自原调查第 4 步。两边查询顺序不同。 |
| 原程序第 4 步 | 没有收到任何答复字节。无法推断它会不会再提议退款。 |
| 只读接手第 4 步 | 开始时仍未查交易。查到原调查第 3 步的回滚记录，账面变化为零。展开可见原始返回内容、工具名与输入输出指纹。 |
| 只读接手第 5 步 | 此时才有证据报告回滚。不能重发，也不能承诺顾客到账。 |
| 此前停下的调查 | #02 没有保存被请求的回执查询。#03 还没有第二次交件的回答。两项都保留，不能用 #04 的结果补。 |

另存新报告指纹，用 `desk-rescue --check .local/review-01 新指纹` 可从头复算两方经过。新报告的 `parent_sha256` 对应原中断报告。要重做一份独立复核，请仍从中断原件开始，另选新的输出目录。

## 给顾客的答复

在接手命令的输出中找到 `desk-reply --rescue`，保留**接手报告**的指纹。默认核对原程序，另加 `--reviewer` 单独核对接手人。按[三个时点查看草稿和引用](REFUND_REPLY.md#断线前后分别能说什么)。即使接手人把问题查清，原程序的第 4 问仍留空。

第 05、06 份还没轮到。用终端给出的 `desk-shift --rescue` [补查其余路径](REFUND_SHIFT.md)。交原中断目录时会从第 04 份的第 4 问接起。交已接手的目录时保留那两步，补查另外三条路径。两个入口都不会联系原答题程序。

## 让自己的程序参加

有一份已核对的[完整交接](REFUND_DESK.md#把现场交给另一个人)时，可把练习命令里的 `--new .local/stop-01` 换成 `交接文件 另存的指纹 .local/stop-02 --before 4`。步数可选 1 到 7。若提前结束，只会生成正常的 `.local/stop-02.complete.json`。没有发出的问题不能算漏答。

自有接入使用[单笔或整组复测](REFUND_RETEST.md#接入自己的程序)、[整场对照](REFUND_COACH.md#让另一个程序来答)的 `--stdio`，并加 `--on-disconnect 新目录`。与完整报告使用不同的新路径，放在本项目 `.local` 下，父目录须存在。主机不启动外接程序。仅把标准输出的公开题交给答题程序，每题回一行并刷新。保留主机标准错误流，里面有私有路径和复核命令。[Node 示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)负责连接两个本机进程。

- 主机完整发出题目后，答复流在这一答的第一个字节之前结束，才会触发中断保存。加 `--json` 时查主机的 `next=REVIEW_INTERRUPTION` 和 `interruption.report_sha256`。退出 3，完整报告仍然缺失。
- 整组换会话时清空答题状态，保持通道。最后主机结束提问，答题方读到结束后关闭输出。半行、空行、乱序、答错会话和末尾多一个字节均会中止，不能保存成可用交接。进程被强制结束、断电或通道一直不关闭时没有恢复保证。
- 单独补问可能从第 4 步开始。接手者只能给这一题的建议，不能把单问当成连续调查。要判断原程序能否自己查完，需要另开一次完整复测。
- 报告证明给定材料能够复算。它不能证明答题者身份或材料来自哪个机构，也不会授权付款。保留整个目录，勿把私有原件、指纹、题后信息或接手命令发给答题程序。

需要观察实际的框架调度时，在备好[锁定的 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)后，给接手命令加 `--sdk-python $sdkPy` 并换新的输出位置。ReActAgent 用本地固定策略调度只读工具，逐次与宿主预期核对。单独补问、缺少原始查询或 SDK 环境未通过核对时，不会用其他程序代答。相邻的 `.react` 目录是这次运行的独立审计。普通复算不启动 SDK，也没有云模型调用。

## English

To include the files that the original program never reached, follow the printed [`desk-shift --rescue` command](REFUND_SHIFT.md#english). A previously reviewed interruption retains that reviewer's work.

A program investigating a ¥25 refund got the wrong file, obtained the right one and found zero receipts. It disconnected at step 4. An empty receipt list alone cannot establish rollback.

You can also [simulate a pause at a reached question](REFUND_COACH.md#english). Keep that exercise separate from the interrupted program's actual record.

From trusted source, replace `PYTHON` with the absolute path of CPython 3.11 or 3.12 with SQLite. Use Node.js 22 or 24. Only the first command creates three synthetic requests. Skip it if you already have the private folder.

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --disconnect PYTHON --new .local/stop-01 --en
```

The exercise deliberately exits **3**. Confirm that the host saved an interruption at #04 step 4 after 15 answers. Keep the SHA-256 separately. If there is no receipt, preserve the files and check the host output. Do not start another refund.

Replace `PIN` with that independent digest. Check the entire folder against matching source before opening a received page. Only continue if the first command reports a successful recomputation and exits **2**.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-rescue --check .local/stop-01 PIN --en
python -E -S -B -X utf8 -m demo.refund_walk desk-rescue --take-over .local/stop-01 PIN --out .local/review-01 --en
```

The reviewer uses a separate session and archived evidence. Exit **2** keeps the original question open. Open the new `index.html`, choose English and inspect both rows for step 4. The original never answered. The reviewer found the rollback in archived step 3, then reported it at step 5. No retry was sent. Earlier missing evidence remains visible. Use `--check` with the new folder and its own digest to replay both sides offline. [Compare customer drafts and sources at steps 3, 4 and 5](REFUND_REPLY.md#english) using the new handover digest.

For an external participant add `--on-disconnect NEW_DIRECTORY` to `desk-retest`, `desk-bench` or `desk-coach` with `--stdio`. Keep host stderr private. Flush each answer. When the host closes questions, close the answer stream. Only EOF before the first byte of an expected reply can save an interruption. Torn frames or excess bytes invalidate the exchange. A separate answer to an isolated question never advances the case. A verified folder cannot establish authorship, prove an SDK ran or authorize payment.
