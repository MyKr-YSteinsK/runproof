# 七份交接里，接班人先查哪一笔

[English](#english) · [断线经过](REFUND_RESCUE.md) · [逐份比较](REFUND_REVIEW.md) · [实测与限制](STAGE_CLOSEOUT.md#七份交接还有几笔要查)

三笔退款都是 25 元，交到下一班的文件却有七份。**先查申请 03 的交易状态。** 申请 02 的商家交易已有回滚证据，另有错件和拒交要追查。申请 01 的两份文件只算一次。

手头已经有接班清单和独立指纹时，可[只看交对、交错或未答有什么区别](REFUND_CHOICES.md#已有接班清单)，不用另起练习或访问保管目录。

## 第一次接班

在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12 和 Node.js 22 或 24。按[运行手册](../项目源文件/RUNBOOK.md#环境)设置好 `$py`。用新目录做一次练习。有中断原件可以直接[接收材料](#接收材料)。

```powershell
node community/openjiuwen/examples/refund_consult_pair.mjs --disconnect $py --new .local/stop-01
```

这场练习创建三笔合成请求，外接程序在第 04 份交接第 4 问主动断开。退出 **3** 是预期结果，前提是终端明确写出已保存中断交接、15 答、未答位置和报告指纹。缺任意一项就保留现场，按[断线说明](REFUND_RESCUE.md)核对，别再运行 `--new`。

从终端复制带有 **`desk-shift --rescue`** 的一行。Windows 上把开头的 `python` 换成 `& $py`。也可以照下面写，把 `PIN` 换成上一步的 64 位报告指纹。

```powershell
& $py -E -S -B -X utf8 -m demo.refund_walk desk-shift --rescue .local/stop-01 PIN --out .local/shift-01
```

命令退出 **2**，表示生成了交接，仍有事要处理。打开自己刚生成的 `.local/shift-01/index.html`。点「只看待办」应剩两笔，点「查看原程序的空题」能跳回 #04。原程序共答过 9 个连续步骤，另有 6 次单独补问。补问不推进原调查。

| 清单里的申请 | 从哪份文件核对 | 下一步 |
| --- | --- | --- |
| 03 · 先查账 | #02 原程序想看回执，原件没有记录这次查询。另查交易时有查询记录，状态却读不到。 | 找交易系统值班人核对这笔申请。两次都没有可用的交易结论，停手，勿重发。 |
| 02 · 追查异常 | 点 #04 第 5 步或 #05 第 3 步看原始回滚依据。切到 #06，原记录只有拒交经过。 | 让事件文件维护者追查 #04 的错件和 #06 的拒交。展开同问的不同答复，分别核对 #03、#04、#06。 |
| 01 · 已查清 | 关闭筛选。#01 与 #07 是同一条记录，支持商家已记账。 | 如要告诉顾客钱已到账，还要向支付方核实。 |

**点「原调查」与「Agent 接班」比较。** #04 的原调查有完整结果。外接程序实际只走到查完空回执，没答第 4 问。新 Agent 只沿用当时已知的三步，读回交易后才提交判断。它也会补查没轮到的 #05 和 #06。#03 没有下一份答复，原问题保留。另有后续的材料能解释进展，不能补写原程序的成绩。

从中断目录开始，本轮 Agent 查 4 条路径，共 9 步。若已经用 [`desk-rescue --take-over`](REFUND_RESCUE.md#复核和接手)查完 #04，把**接手目录及其独立指纹**交给同一命令，本轮只需查 3 条，共 7 步。先前的两步仍归接手人。两个目录的待办一致。

### 接班后只能补一件怎么办

本例的 #03 正在等文件，#06 却记录了拒交，先复核分歧，不再催交。用终端的 `desk-shift --next` 只查看建议。已经收到完整交接时，加 `--received FILE FILE_PIN`，核对它改变了哪笔账、有没有回答当时那一问。[从三笔尚未查清的退款试选一件](REFUND_PICKUP.md)。

## 接收材料

一组最多 12 份完整交接。始终在生成时同版可信源码下核对。通过另一条可信渠道取得每个来源的指纹，保留输入次序。所有目录放在项目 `.local` 下。先核对收到的目录，再打开其中的页面。不要把私有目录交给答题程序。

| 已有材料 | 使用方式 |
| --- | --- |
| 原中断或接手目录 | `desk-shift --rescue DIR PIN` 先验整组，再用只读 Agent 补查未完成的连续调查。中断演练不能充当真实的空题。 |
| 整组交接 | `desk-shift --review DIR PIN` 使用 `review.json` 的指纹。按原始记录查待办，不补造程序经历。 |
| 一份或多份完整交接 | `desk-shift --entry FILE PIN --entry FILE PIN`。每份文件各用一个指纹。 |
| 已保存的交接清单 | `desk-shift --check DIR PIN` 使用清单 `report.json` 的独立指纹，重建每份交接、原答、补查、待办和网页，不启动答题程序或 SDK。 |
| 同一清单上的两份或更多补件报告 | 每份各给出 `--join DIR REPORT_PIN`。[看漏掉哪份会改变建议](REFUND_JOIN.md)。保管记录各自另存。 |
| 合并或续查后又收到一份完整交接 | [核对原问和商家账](REFUND_FOLLOW.md)。给出上个目录和新文件各自的指纹，使用 `--next DIR PIN --received FILE FILE_PIN`。 |

每行前面加 `python -E -S -B -X utf8 -m demo.refund_walk`。可加 `--en` 或 `--json`。生成时可加 `--out 新目录`。退出 **0** 表示本组未发现待复核项，**2** 表示核对通过但有待办或保留了原问题，**3** 表示停止，须检查原件、指定的文件和独立指纹。不认识的额外文件也会阻止接收。参数写错时按终端提示修正，不能只凭退出码判断成功。

没有 Node.js 时可以用 `desk-coach --new` 单独创建一次三笔合成练习，复制其终端输出的 `desk-shift --review` 命令。已有整场目录则用 `desk-coach --check DIR PIN` 取得同一入口。这个入口只看七份原始交接，不会制造断线。

需要实测框架时，按[锁定环境说明](../项目源文件/RUNBOOK.md#准备-openjiuwen)准备 openJiuwen。在 `--rescue` 生成命令末尾加 `--sdk-python $sdkPy` 并指定新的输出位置。ReActAgent 以固定策略逐步调度只读工具。与主机核对输入、返回、会话和结束原因。没有对应原答或读回的路径跳过 SDK，不能算成功调用。运行审计单独保存在相邻的 `.react` 目录。全程不调用云模型。

## 结论的边界

- 先按原案指纹和案内申请位置分组。相同金额、同名文件、相同会话号或另一案的相同编号都不足以合并。没定位的登记单列。
- 副本保留每个来件位置。先前进度可追到后续。不同回答并列核对，不按票数或文件顺序选真相。原调查、程序实答、单独提问和策略对照分开。
- 只用原始调查中核验通过的结论确认商家账。移除 #04 与 #05，只凭 #03 和 #06 就不能说回滚。该对照需要把剩余完整原件作为**另一组**重新提交。直接删改现有目录会使整组复核失败。
- 结果只覆盖收到的材料。不能据此证明材料齐全、签发人身份、当前最新状态或顾客到账。不会联系顾客或重发退款。

## English

Use trusted source with CPython 3.11 or 3.12, SQLite and Node.js 22 or 24. Replace `PYTHON` with the interpreter path. Use a fresh folder for the synthetic exercise.

```sh
node community/openjiuwen/examples/refund_consult_pair.mjs --disconnect PYTHON --new .local/stop-01 --en
```

Expect exit 3 **with a saved interruption**, 15 answers and a missing reply at handoff #04, step 4. Keep the digest separately. If any of these are absent, preserve the files and investigate first. Run the printed `desk-shift --rescue` command. Expect exit 2 with a new private directory. Open your own generated page and choose **Open only**.

1. Check request 03 with the transaction operator. File #02 lacks the requested receipt read. The state lookup exists but returned no usable value. Do not retry.
2. Trace request 02 to #04 step 5 and #05 step 3. They support rollback. The wrong file in #04 and refusal in #06 still require attention. Compare the original, the unanswered question and the separate agent's steps.
3. Clear the filter. Files #01 and #07 support one merchant posting. Customer settlement needs separate proof.

With only Python, run `desk-coach --new --en` and follow its `desk-shift --review` command to inspect the original handoffs without creating a disconnect. Use `--entry FILE PIN` once per separate handoff. Prefix these commands with `python -E -S -B -X utf8 -m demo.refund_walk`.

Use [one-file triage](REFUND_PICKUP.md#english) to inspect open requests or reconcile another handoff. A refusal stays on record even after the merchant outcome becomes known. If several colleagues worked from the same shift, [check all their reports together](REFUND_JOIN.md#english). Check [later handoffs](REFUND_FOLLOW.md#english) without reconstructing a shift by hand.

For a received shift, use the original trusted source and a separately trusted report digest **before opening any page**. Run `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR PIN --en`. Exit 0 means no review flag in these inputs, 2 retains outstanding work or earlier findings, and 3 stops verification. Keep all original files. No network, model request, participant, SDK or refund retry is needed for this check. The result establishes neither issuer nor completeness.
