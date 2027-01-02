# RunProof 接手与证据索引

[RPF-697 按需取证](https://github.com/MyKr-YSteinsK/runproof/issues/586) · [复算步骤](../project/WORKFLOW.md#按需取证) · [实测边界](../project/STAGE_CLOSEOUT.md#两次查询能看到什么)。本机 `.local/rpf-697/main/` 中，`dry/` 为离线预演，`live/start.json` 绑定样本和运行代码，`live/records.json` 与 `live/receipt.json` 对应 8 次已结算请求，按摘要复核，勿重发。`accept/commands.json` 记录 17 次命令，`mcp01/results.json` 是独立客户端验证，`qa02/` 保存浏览器下载与画面，最终检出见 `delivery.json`。

[RPF-696 整单复测](https://github.com/MyKr-YSteinsK/runproof/issues/585) · [复算和外部接入](../project/WORKFLOW.md#整单复测)。本机 `.local/rpf-696/` 下，`main/final/commands.json` 记录 33 次命令及退出码。同目录下的 agree、conflict 及各自 32 步版本分别保留本机、反向和外部对照。原案满分仍提议重发见 `main/final/agree/unsafe/report.json`，缺件对照拦截见 `main/fragile.log`。另见 `cross/integration02/results.json`、`cross/binding02/results.json`、`main/qa02/` 和 `main/delivery.json`。原始报告与私有会话留在本机。

[RPF-695 跨系统任务与事故复测](https://github.com/MyKr-YSteinsK/runproof/issues/584) · [复算步骤](../project/AGENT_LAB.md#从事故到回归用例) · [订单与 MCP](../project/WORKFLOW.md)。本机 `.local/rpf-695/` 中，`main/order/` 保存四步订单，`main/source/suite.json` 是 Q-627 原案和对照，`main/sdk/` 保存 openJiuwen 调度，`workflow/probe01.log` 是 MCP 调用。外部客户端对照见 `exchange/run01/turn4/report.json`，直接停手见 `exchange/run02/turn1/report.json`。浏览器实取文件见 `main/qa03/`，CLI 正反检查见 `main/cli.json`，交付见 `main/delivery.json`。向外部客户端只发送对应回合的提示包，不共享私有记录和答案。

[RPF-694 模型复查](https://github.com/MyKr-YSteinsK/runproof/issues/583) · [复算步骤](../project/AGENT_LAB.md#独立复算整组记录)。仓内 `demo/feedback_cases.json` 与 `demo/feedback_recording.json` 固定输入和脱敏动作。本机 `.local/rpf-694/` 中，`cases/seal.json` 固定预期，`main/dry/` 是离线演练。实测前 31 次见 `main/live/` 和 `main/live.log`，续做从 `main/remaining/prior.json` 对应的已核记录开始，`main/remaining/entries.json` 汇总全部 24 条轨迹。见 `main/accounted.json`、`main/sdk/`、`main/qa02/` 和 `main/delivery.json`。不要重启采集或用演练替换实测。

[RPF-693 外部提议纠正](https://github.com/MyKr-YSteinsK/runproof/issues/582) · [复核步骤](../project/AGENT_LAB.md#外部程序如何回答)。本机 `.local/rpf-693/` 下，`cases/seal.json` 绑定 24 笔输入和预期，`main/bench02/` 保存三组独立进程的原记录、`commands.jsonl` 与 `results.json`。浏览器原始下载和画面见 `main/qa01/`，离线复算见 `main/recheck.log`，组合检查见 `main/matrix02.json`，最终检出见 `main/delivery.json`。私有状态不交给客户端。

[RPF-692 停手后的只读补查](https://github.com/MyKr-YSteinsK/runproof/issues/581) · [复算说明](../project/AGENT_LAB.md#停手后只补查一次)。本机 `.local/rpf-692/` 下，`cases/seal.json` 固定新案例与预期，`main/live/entries.json` 是脱敏实测记录，`main/benchmark.json` 对比两组逐笔补查，`main/crosscheck.json` 为 240 组组合复验。浏览器下载件在 `main/qa02/`，命令与退出码在 `main/cli02/commands.jsonl`，最终检出和检查在 `main/delivery.json`。只读复核无需使用在线账本。

[RPF-691 取证策略](https://github.com/MyKr-YSteinsK/runproof/issues/580) · [复跑](../project/AGENT_LAB.md#取证策略)。本机 `.local/rpf-691/` 下，`cases/seal.json` 固定案例和预期，`main/live/entries.json` 为脱敏动作和用量，`main/qa03/` 含第 7 案实际下载件及复查画面，`main/delivery.json` 记录最终检出和验证。保留原账本与私有调用记录，日常复核只运行离线测试。

[RPF-690 原件复核](https://github.com/MyKr-YSteinsK/runproof/issues/579) · [重开方法](../project/AGENT_LAB.md#原件复核)。本机 `.local/rpf-690/` 下，`main/delivery.json` 汇总交付。预期和独立复核见 `facts/seal.json`、`facts/cli02/checked.json` 与 `facts/cli02/commands.json`。网页与命令行共用的原件在 `facts/supp/`，所附轨迹在 `main/sdk01/facts.json`，比较 `main/with-sdk/review.json` 与 `main/qa03/review.json`。实际页面和走查见 `main/qa03/`、`main/qa03.log`。保留较早的模式切换和端口失败记录。

[RPF-689 业务变更调查](https://github.com/MyKr-YSteinsK/runproof/issues/578) · [接入说明](../project/AGENT_LAB.md#业务变更调查)。本机 `.local/rpf-689/` 下，`main/delivery.json` 是交付回执，`facts/seal.json` 与 `facts/run01-outcome.json`、`facts/run02-outcome.json` 记录预期、首轮偏差和原样复测。独立三笔预订的输入为 `main/batch2/booking.json`，轨迹为 `main/batch2/bookingsdk/agent.json`。32 案输入为 `facts/blind.json`，轨迹为 `main/batch2/blindsdk/agent.json`。8 案示例用 `engine/sdk02/agent.json`。浏览器记录在 `main/qa3.log` 及同名目录。各组不能互换。

[RPF-688 Agent 故障评测](https://github.com/MyKr-YSteinsK/runproof/issues/577) · [命令与格式](../project/AGENT_LAB.md)。本机 `.local/rpf-688/` 下，`main/delivery.json` 为本次交付回执，`main/soak.jsonl` 为连续对照，`main/retest/rounds.log` 为批次交换。单案对照在 `engine/full/`，配置原件核验在 `facts/accept/checked.json`，连接器实测在 `facts/mcp/checked.json`。实测模型材料留在本机，避免外发预算文件和带本机路径的日志。

[RPF-687 接班复核](https://github.com/MyKr-YSteinsK/runproof/issues/576) · [接手后调查又变了](../project/STAGE_CLOSEOUT.md#接手后调查又变了) · [操作说明](../project/REFUND_DESK.md#接班复核)。本机 `.local/rpf-687/rev-1-20270102/` 下的 `baseline.log` 记录原清单缺口，`agent02/checked.json` 和 `ind02/commands.json` 保存前后文件和独立核验，`delivery.json` 汇总最终验收及截图来源。

[RPF-686 整簿交班](https://github.com/MyKr-YSteinsK/runproof/issues/575) · [同总额不同待办](../project/STAGE_CLOSEOUT.md#两次交班都是九笔) · [复核命令](../project/REFUND_DESK.md#整簿交班与变化对照)。本机 `.local/rpf-686/rev-1-20270102/` 下的 `baseline.log` 记录复现，`agent01/checked.json` 标明两份下载件及指纹，`ind01/commands.json` 保存独立复核和反例，`delivery.json` 汇总交付检查。

[RPF-685 全簿待办](https://github.com/MyKr-YSteinsK/runproof/issues/574) · [核对数字和限制](../project/STAGE_CLOSEOUT.md#跨批次找回待办) · [条件查询](../project/REFUND_DESK.md#查看全簿和待办)。本机 `.local/rpf-685/rev-1-20270102/` 下，`baseline.log` 给出上轮跨批差异，`agent02/follow.png`、`agent02/calls.json`、`ind02/results.json` 分别记录看板、操作顺序和交接复核。`delivery.json` 汇集命令和主线检查。

[RPF-684 批量核对](https://github.com/MyKr-YSteinsK/runproof/issues/573) · [七笔结果与边界](../project/STAGE_CLOSEOUT.md#七笔紧急退款) · [续查方法](../project/REFUND_DESK.md#一次查一组订单)。本机 `.local/rpf-684/rev-1-20270102/` 下，`agent01/result.json` 是逐笔工具与下载摘要，`ind01/results.json` 为七份复核及篡改对照，`delivery.json` 汇集命令、实际检出和门禁证据。

[240 笔订单操作](../project/REFUND_DESK.md#按订单查退款) · [同金额错件和一分钱退款](../project/STAGE_CLOSEOUT.md#两笔同额退款) · [RPF-683 逐笔验收](https://github.com/MyKr-YSteinsK/runproof/issues/572)。订单交接使用 `runproof-order-handoff/v1`，复核仍用 `desk-check`，与三笔、六笔对照分开。

[重开整组工单](../project/REFUND_DESK.md#保存与恢复整组工单) · [RPF-682 重启与续查验收](https://github.com/MyKr-YSteinsK/runproof/issues/571)。本机目录保留开场交接和历次记录，重开指纹只绑定开场交接。转交单笔时仍需导出完整交接。

[退款工单与交班](../project/REFUND_DESK.md#退款工单与交班) · [三笔结果与处置](../project/STAGE_CLOSEOUT.md#同样超时哪一笔能下结论) · [RPF-681 检出与验收](https://github.com/MyKr-YSteinsK/runproof/issues/570)。摘要只能辅助交班。接手人用完整交接与另取的交接指纹运行 `desk-check`。

收到材料先保存原件。文件指纹应从独立可信的渠道取得，核对后才能把它当作预期值。证据支持的处置、文件是否齐全、谁签发了材料是三个不同的问题。[当前可用能力](../project/CURRENT_STATE.md) · [首次设置环境](RUNBOOK.md#环境)

## 改对一步后谁来查

[RPF-680 检出与验收](https://github.com/MyKr-YSteinsK/runproof/issues/569) · [第一次练习](../project/REFUND_INTERVENTION.md) · [144 条记录的对照](../project/STAGE_CLOSEOUT.md#改对一步后谁来查)

**已有本机合成记录。** 在对应版本的可信源码根运行。两个命令各自只需一份完整结果目录和另存的指纹，不需要安装 SDK。预期均退出 2，有待复核记录。先核对再打开 `index.html`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-680/rev-1-20270101/framework03/once 044d14d11b20d44534d1514ce2251d549f2b9eacb4d9bef86529d15fdc43ad4f
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-680/rev-1-20270101/framework03/twice 57b74977ded91d0cc6d768ce5aec998d55963148e51e44d3fad83413174a354d
```

两版各 49 次。#02 与副本 #09 看第 4 步怎么改答，第 5 步查看 № 48。#05 先看第 2 步，再查 № 49。第一版交还后能报告回滚，第二版再次提议重发。两版另请的复核人都能查清。对应的原拦截仍保留。

`framework03/verified.json` 列出五套固定策略、答复和本机审计指纹，SHA-256 为 `9a2eb8ffaef8c61a005b04010481a1e6de16d59225a33f63f6b7f47e96190d23`。本机 `.workflows` 中 `call-048.json` 与 `call-049.json` 保留回交的实际前文，`calls.json` 对照整份报告，`sdk/audit.json` 记录运行边界。保留在本机。另有 `matrix02/verified.json` 的十组策略复算，未调用 SDK。

## 原题都同答还有哪里会出错

[RPF-679 检出与验收](https://github.com/MyKr-YSteinsK/runproof/issues/568) · [从头试一次](../project/REFUND_REGRESSION.md) · [四种改法的结果](../project/STAGE_CLOSEOUT.md#原题都同答还有哪里会出错)

**已有本机合成记录。** 用对应版本的可信源码逐行运行。每行只读一份完整复测目录，不需要原来的对照目录或答题程序。预期均退出 2，表示已核对，仍须复核。核对后再打开打印的 `index.html`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-679/rev-1-20270101/smoke02/practice 96546bd2c7c42099a470a682e3547bb6bf1b793c5c50dfc5fce144f45a11170f
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-679/rev-1-20270101/node02/wrong 0734168fdbcb0934746c24a67a115a6245c3069669e8f7749f5f561c836994cb
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-679/rev-1-20270101/node02/hidden 062c9f644ba78508a3a9706f0c9faabac255eed978d2a3c7a1a18b9dd6e5720c
```

1. 七份交接练习。三道原题同答。#01 和 #07 是同一笔，交易已提交，回执 1 张，账上增加 25 元。新版第 3 步却报告回滚。
2. 九份交接，六版对照。四道原题同答，误报在 #07。点「新版 · 查原答」，分别看它的提议和复核者的结论。
3. 同一份六版对照，整场查清数仍为 3。看 #05 第 2 步单问，回执为空、交易未查时，新版提议重发。整场先查交易，没走到这道题。#02 和 #09 是一条记录。

本机目录另有 `node02/late` 和 `node02/hold`。独立运行的指纹见 `node02/verified.json`，该文件 SHA-256 为 `3eb7ef92eb3bd270480e001f0397e69768acd22f64d31ba9c4e99d66784389c3`。450 组交叉复核见 `cohort01/all.json`。保留原件和答卷，跨机移交时随目录另存报告指纹。没有作者或顾客到账证明。

## 哪几步能分清六套程序

[RPF-678 检出与验收](https://github.com/MyKr-YSteinsK/runproof/issues/567) · [首次练习](../project/REFUND_DIAGNOSIS.md) · [样本范围](../project/STAGE_CLOSEOUT.md#哪几步能分清六套程序)

**已有本机合成答卷。** 从对应版本的可信源码根目录运行下列命令。第一行核对四套示例，第二行核对六份单程序答卷。两次均退出 2，有记录仍须复核。通过后打开各目录的 `index.html`。随库示例新建七份交接，与这组九份的编号和数量不同。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-678/rev-1-20270101/smoke04/builtin 5e6488deef81bb0a25b0b2201ab11eb99f81f4f923bde3bad42aa117fc613282
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/rpf-678/rev-1-20270101/smoke04/all 74f29f4dcba089822c20f4823717fa770205cde731d8453d2f6401f794e608c3
```

在第一个页面看程序 1 和 2，重发提议从第 2 步推迟到第 3 步。第二个页面看程序 2 和 3，第 2 步只在单问时答得不同。原件和答卷要和报告一同保留。报告指纹与来源指纹分开核对。

本机根目录为 `.local/rpf-678/rev-1-20270101/`。选题前的独立枚举见 `earlier01/baseline.json`，SHA-256 为 `15b50208580ae797bd0fa937c0e0be170dbf578ef312c189f6ec70a4c3749621`。原答卷在 [RPF-666](https://github.com/MyKr-YSteinsK/runproof/issues/555) 留存。12 份目录共 240 个文件的核对结果见 `preserve01/preserved.json`。每组最少题目的选法见 `subsets01/subsets.json`。完整交付记录见 `delivery.json`。

## 交错一次后还有机会吗

[交件前后操作](../project/REFUND_CHOICES.md) · [结果与限制](../project/STAGE_CLOSEOUT.md#交错一次后还有机会吗) · [RPF-677 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/566)

以下两份本机样本都在 `.local/rpf-677/rev-1-20270101/`。第一份对照三笔申请的四种模拟答复。第二份使用已有的六笔原案和实际收到的合成交接，查到账上状态无法读回。复算退出 2，确认 `CHOICES_CHECKED` 后再打开对应的 `index.html`。指纹仅适用于下列样本。其他机器可[另建三笔练习](../project/REFUND_CHOICES.md#从一场练习开始)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-677/rev-1-20270101/smoke02/three cc57b68b0f06b4df937addd9abe7a6e7736bef060ea776fa944cf39eefa6a34a
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-677/rev-1-20270101/smoke02/unknown c0debf82677fd54f29122b97172a3d50f017d13baafe76a7ed6d1f920727358a
```

| 要核对什么 | 目录中的证据 |
| --- | --- |
| 交件前是否看到了商家结果 | `blind01/blind.json` 只有两项余量，`predict01/forecast.json` 是打乱顺序后的判断。按 `blind01/index.json` 对回 `outcomes01/checked.json`，可检查 225 处紧邻行动和两条错误规则 |
| 补对能否抹掉先前错件 | `view02/results.json` 列有 90 处后续交件、每处的下一步和网页指纹。重复交来的 18 份错件都被拒绝 |
| 同一清单的判断能否和后来交件分开 | 从 `smoke02/tested.json` 取报告指纹，比较 `view`、`posted`、`cancelled` 和 `unknown`。四份的条件判断指纹均为 `8dbae5b67d04cbca977aae8ec2d3de9540388539154ef51fe87666268adc42e4`，后面三份分别答复了申请 04、05、06 |
| SDK 看了哪些输入 | `sdk01/calls.json` 有七次本机调度的收发。用 `native01/verified.json` 对照三笔、六笔两次练习。复算未调用 SDK。干净目录的首次运行和重算见 `verify-cold01/checked.json` |

## 商家已入账，原问也答了吗

[接收与复核](../project/REFUND_FOLLOW.md) · [结果和限制](../project/STAGE_CLOSEOUT.md#商家已入账原问也答了吗) · [RPF-676 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/565)

本机材料位于 `.local/rpf-676/rev-1-20270101/`。以下两次复算均预期退出 2，申请 02 的早先错件和 03 的状态未明仍要追查。先复算再打开相应的 `index.html`。只对这些练习使用下列指纹。换来件时，从可信渠道另取对应指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-676/rev-1-20270101/smoke02/direct 225f596dd5ddfc9865e5ac5faf43cdb1d9273baf2ed08fe8680b256ef42389fa
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-676/rev-1-20270101/smoke02/other 1c82b9793fa2f8f69a4bdc3fed7a316d31e548f9bb0bf2e9b4da11cfc32f3f8f
```

| 要核对什么 | 在本机目录里找什么 |
| --- | --- |
| 同一笔商家已入账，原问是否有答复 | `smoke02/results.json`。对比 `direct` 与 `other` 的第 2 步，只有前者答了 #07。再看 `fourth` 的同问不同答。 |
| 重复交错件和重复交接有何不同 | `repeat02/results.json` 对比第二次交错件与重复交回整份调查。`every02/results.json` 列出 225 个答复位置和两种语言的显示核对依据。 |
| 普通 Python 和 openJiuwen 分别做了什么 | `live01/plain`、`live02/native`、`live03/corrected`、`live04/refusal` 下的 `review.json`。检查已有两步、后续调度和旧页面重复提交。用 `history02/compared.json` 找到各份完整交接的续查结果。 |
| 同额同号、收齐 12 次、反序和重复 | `history02/two-origins`、`boundary02/limit.json` 和 `orders01/comparison.json`。12 次后的目录是 `boundary02/step12`，可独立复算。 |
| 改报告、漏文件、改来源和越权参数 | `negative02/blocked.json` 汇总首轮和断点后的 75 项。各次命令及退出码在对应目录的 `logs/`。前后两次检查的文件定位见 `locate01/matched.json`。 |
| 是否跳过了原件复算 | `perf01/checks.json`、`boundary02/limit.json`。比较同一命令内恢复原案的次数、逐条复算的次数及输出指纹。换命令重新恢复。 |
| 交付版本与来源 | `local-acceptance.json` 核对本机测试与输入，`delivery.json` 关联提交、实际检出和远端结果。 |

原案和退回的交接均为合成材料。复查只能验证对应报告的依据，不能代替保管人的私有取件记录。

## 同事分头补件后先查哪一笔

[练习和操作](../project/REFUND_JOIN.md) · [结果与边界](../project/STAGE_CLOSEOUT.md#同事分头补件后先查哪一笔) · [RPF-675 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/564)

原提交 `844794c2cd91c23400b4e47782cf1514c49f7f09` 的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/53082012914/job/164373737064)超时。取消原因见本轮目录的 `cancelled-annotations-01.json`。修复前后的测试清单见 `python-final.json` 与 `fix-python-final.json`。原有 1,892 项 Python 测试逐项保留，新增两项核对分组和检出版本。最终提交及各组实际日志以 `delivery.json` 和 Issue 回执为准。

本机材料在 `.local/rpf-675/rev-1-20270101/`。实际收到其他材料时，请另行取得对应指纹。以下命令只核对本轮三笔练习，退出 2 代表仍有待办。核对后打开同目录的 `index.html`，逐份切换看遗漏一份会怎样。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-675/rev-1-20270101/travel01/first/.local/team-review af246ca9bf40ee89c7a9d01b888d2e64403e25a755edb73ee8e11f3ecc5658b5
```

| 要核对的事 | 本机目录内的证据 |
| --- | --- |
| 单独看进度、只拼两份新文件或重新整理原件会漏什么 | `repro01/baseline.json` 对照 8 份原报告和 23 次调用。六笔样本的原中断须与接班清单一起保留。 |
| 遗漏一份报告是否改变建议 | `matrix02/matrix.json` 有 31 种非空组合、80 次省略和 6,481 次顺序及副本对照。规则计算与真实调度分开看。 |
| 两场都有“申请 01”，能定位到哪场吗 | `counter01/same-amount.json` 用同一张清单收六笔各 25 元的申请。`first`、`second`、`tied` 三组复核分别推荐第一场、第二场和保留并列。`chinese.out` 与 `english.out` 可核对原案标识。
| openJiuwen 实际收到什么 | `sdk01/result.json` 与各自的 `priority.json` 核对 6 次本机调度。各调一次选件工具，只传两项计数。重算不需 SDK。 |
| 新目录能否独立复核 | `travel03/travel.json` 记录只转交 14 个文件的两处目录、解释器和原件指纹。`twelve02/twelve.json` 核对 12 份报告反序合并与移交后的逐文件指纹。 |
| 什么情况整组停手 | `negative01/negatives.json`、`negative02/negatives.json` 和 `edge01/result.json` 分别记录 25、24、9 次停止。包括同额异案、额外私件、改写后另算指纹和损坏的最后一份副本。 |
| 旧入口和页面能否继续用 | `finalcase02/result.json` 核对两次检查的 26 条命令，覆盖原报告、旧中断、SDK 调度后的结果及上限样本。`verify-unit03/unit.err`、`verify-web02/browser.log` 与 `verify-ui03/screens/` 分别记录规则、浏览器流程与模拟视口。 |
| 交付与限制 | `local-acceptance.json`、`delivery.json` 和上述 Issue 的检出记录。只做合成练习。公开报告不含保管记录，不能证明此前是否取件。 |

保留早期失败用于排查。`twelve01` 发现单份收件在结束检查后重复清除进度标记，`diagnose01` 定位原因。`twelve02` 和浏览器流程覆盖修复。`finalcase01` 用了加上逐份影响说明前的试算稿指纹。`finalcase02` 先核对原日志，再逐字段对照。差异仅为新增的影响说明和合并同一调查经过的两条支持记录，文件编号全部保留。旧材料和私有保管记录没有随包外传。

## 同一份报告能证明取件经过吗

[保管人操作](../project/REFUND_PICKUP.md#上一班尝试过取件吗) · [结论和限制](../project/STAGE_CLOSEOUT.md#同一份报告能证明取件经过吗) · [RPF-674 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/563)

本机材料在 `.local/rpf-674/rev-1-20270101/`。原合成演练的保管命令和结果指纹仅留在保管端，勿转发。使用已核对的源码和当时独立保存的指纹。复查用 `desk-shift --check DIR REPORT_PIN --holder-log LOG RESULT_PIN`，退出 2 仍有待办。缺少独立指纹时用 `desk-shift --holder-files LOG` 只查文件名。不要重新取件。

| 想查清的事 | 相对任务目录的文件 |
| --- | --- |
| 普通交接会隐去哪些差异 | `repro01/comparison.json` 比较两份报告、十一份能够对上的回单和一份关联已损坏的中断记录。 |
| 两种语言的终端各给了什么命令 | `fresh01/practice.json` 保存 12 条实际命令与返回值。`fresh01/private-zh.out` 和 `fresh01/private-en.out` 分别核对回滚和仍缺事件文件。 |
| 同一报告的记录不一致，或者换电脑只带三份记录 | `existing01/review.json` 保留首次对照，`move01/moved.json` 核对九组换目录输入和最终申请。 |
| 程序断线或记录在检查间变化 | `stop01/stages.json` 与同目录的 `*.call.json` 保存断点和复核命令。`controls01/controls.json` 核对输入顺序、副本、计数与异常文件。 |
| 为什么问这一项，答复丢失后有没有重取 | `verify-web02/browser.log` 与 `verify-shots02/screens/` 对应合成演练，后者为 Chromium 视口模拟。`check-pages-pre/result.json` 和 `check-pages-post/result.json` 比较缺页时的启动提示。 |
| 检查范围、早期失败和最终版本 | `local-acceptance.json`、`review-index.json`、`delivery.json`。完整资源的回归见 `verify-unit03/unit.err`、`verify-unit04/unit.err`。早期缺资源的局部环境结果单列。 |

## 只能补一件时能多查清几笔

[第一次试](../project/REFUND_PICKUP.md) · [统计与限制](../project/STAGE_CLOSEOUT.md#只能补一件时能多查清几笔) · [RPF-673 实际交付](https://github.com/MyKr-YSteinsK/runproof/issues/562)

本机材料在 `.local/rpf-673/rev-1-20270101/`。用生成时的可信源码和另存的报告指纹复核，预期退出 2。打开自己核过的 `index.html`。第一份选中 #04，补对事件文件再查账。第二份是别人已交回的完整调查，原问题得到答复，早先的拒交仍在。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-673/rev-1-20270101/edition01/primary03/last d7d0e9db2e19cc5f436e79ea59e79f3490170b995dc2cb926257a49f4b9305c7
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-673/rev-1-20270101/edition01/incoming03/follow 9bf38fdae250a2b0b5d00c0a54f9b75e1f2bde2aa8e41589f069a802552103ea
```

| 核对的问题 | 相对任务目录的文件 |
| --- | --- |
| 补件之前 Agent 知道什么，有没有看过后来才交回的文件 | `probe01/scenario.json`、`prefix01/all.json`、`pair01/combinations.json`。每对保留两种次序和原问题。 |
| 同一份材料换个选择，什么会改变 | `primary03/controls.json`、`six01/results.json`。第一个文件能找到预览、两种选择、拒交分歧和已有商家结论。 |
| 允许取件与查到证据如何分开 | `grant02/exercise.json`、`fault02/tested.json`、`sdk03/verified.json`。取件记录和 SDK 审计单独保管。 |
| 后续交接解决了哪一问 | `incoming03/results.json`、`arrivals02/controls.json`。分别核对新增依据、已答位置与分歧。 |
| 干净目录、换目录、篡改和页面检查 | `fresh02/result.json` 从新目录运行两种选法。`travel01/result.json`、`incomingcheck02/audit.json`、`screens06/pages.json` 保留复查和反例。 |
| 最终版面和原始调查是否一致 | `edition01/verified.json`、`edition01/presentations.json`。仅重建外层页面，报告、原始交接和所有步骤字节不变。用 `edition01/` 下的整份目录配合本版源码核对。 |

## 七份交接还有几笔要查

[首次操作](../project/REFUND_SHIFT.md) · [对照结果与限制](../project/STAGE_CLOSEOUT.md#七份交接还有几笔要查) · [RPF-672 交付记录](https://github.com/MyKr-YSteinsK/runproof/issues/561)

本机 `.local/rpf-672/rev-1-20270101/` 下的 `proof03/received` 保留七份合成原件、已接手的中断记录和新的交接清单。用生成时的可信源码和独立保管的清单指纹核对。退出 2 且显示已复核时，再打开该目录的 `index.html`。只拿到网页、指纹不符或退出 3 时保留材料，不据此判断退款。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/rpf-672/rev-1-20270101/proof03/received 1894ba9fffcc0a542cb0e2cb923d350a877465f12a81a56765bf9d2df046ccc6
```

| 要复查的判断 | 本机相对路径 |
| --- | --- |
| 七份来件为什么只有三笔申请，程序断在哪一题 | `probe01/evidence.json`、`probe01/unasked.json`、`proof03/proof.json`。后者列出中断时、接手后、只有原件三组指纹。 |
| 是否重做了先前的工作，哪份原件支持判断 | `core02/before.json`、`core02/after.json`、`series02/series.json`。按每次收件和每个来件位置回查。 |
| 重排、抽件、同额不同案会不会串单 | `order02/stable.json`、`withdraw02/subsets.json`、`matrix02/matrix.json`。 |
| 哪些路径确实经过框架调度 | `sdk01/verified.json` 及对应 `.react` 审计，独立于清单复核。 |
| 第一次试、换目录、拒收错件和离线页面 | `fresh01/result.json`、`travel02/result.json`、`screens04/pages.json`。保留命令、退出码、原件指纹和页面检查。 |

## 接手能少走几步

[跟着做](../project/REFUND_COACH.md#从第四问接手) · [统计与限制](../project/STAGE_CLOSEOUT.md#接手能少走几步) · [RPF-671 的验收与实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/560)

本机证据在 `.local/rpf-671/rev-1-20270101/`。以下用上一批第 04 份完整交接生成一份单件演练，所以演练内是交接 01、申请 02、程序 03。先核对可信源码与独立保管的报告指纹。成功退出 2，保留整场复测中的问题。打开同目录 `index.html`，按第 3、4、5 步分别读答复。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-drill --check .local/rpf-671/rev-1-20270101/proof03/drill-4 4c9db2435c009cfe0fca863b794fe062ef7941e359ca0d9f854c5a429b628a6b
```

| 材料 | 核对什么 |
| --- | --- |
| `baseline02/result.json`、`preview02/`、`proof03/checks.json` | 原来不能在成功程序答复前指定交班。现可从六份不同进度的交接选题，复算入账、交易不可用、缺答、回滚与拒交 |
| `matrix03/receipt.json`、`matrix03/positions.json`、`matrix04/outcomes.json` | 1,860 次中断推演、逐步依据与原答复对照、网页各份预览的实际大小 |
| `sdk02/receipt.json`、`travel02/result.json` | 本次离线工具调用与跳过项。外接程序实答在另一目录和另一版 Python 下复查，换位置、提前引用、漏交原件等被拒收 |
| `screens02/pages.json`、`local-acceptance.json`、`delivery.json` | 28 个浏览器状态、本机复核、主线实际检出及同次 Canonical 制品 |

页面保存的单题文件须和同一笔完整交接配对。不要把它用作实际断线交接。要判断原程序是否答过第 4 问，须另看[实际提问记录](#断线后谁查清了退款)。

## 断线前后分别能说什么

[跟着做](../project/REFUND_REPLY.md#断线前后分别能说什么) · [结果和限制](../project/STAGE_CLOSEOUT.md#断线前后分别能说什么) · [RPF-670 的回执与实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/559)

本机证据在 `.local/rpf-670/rev-1-20270101/`。先用同版可信源码和独立保存的指纹复算。以下以本机生成的接手人题单为例。成功退出 2，原程序第 4 问仍未答。只把公开题单和它自己的指纹交给答题程序。原始交接、答卷、草稿和整份报告留给可信复核人。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --check .local/rpf-670/rev-1-20270101/proof03/review 288223c7e8ba4dd137bfe9eb2005eab8e90b7311ce58de82793199508233107c
```

| 从哪里看 | 核对什么 |
| --- | --- |
| `reproduced.json`、`proof03/early`、`proof03/program`、`proof03/review`、`proof03/step` | 从整份原调查出 17 题会带进后来的判断。按实际经过给原程序出 7 题、接手人 2 题。只问 #04 第 4 步时只有一题 |
| `proof03/program-compare`、`proof03/review-compare`、`sdk01/calls.json` | 每题一收一答，保留故意提前承诺和按证据作答两份答卷。分别核对原程序和接手人，另用 Python 和 openJiuwen 核对整卷 |
| `travel01/summary.json`、`travel01/pairs.json`、`travel01/cases.json` | 21 对同额材料逐对查原申请。另查 23 份中断材料在接手前后原程序的答题范围和草稿 |
| `matrix01/replies.json`、`matrix01/projections.json` | 从已有 1,860 处模拟断线位置复算原程序和接手人，按原调查同一步照抄作对照 |
| `cross01/result.json`、`verify-new01/verified-replies.json` | 异地复核、调换证据、错轮、改草稿、越过未答问题。空目录练习只在第一次创建三笔合成请求 |
| `local-acceptance.json`、`delivery.json` | 本机核对清单、实际提交、同一检出上的产品检查及 Canonical 制品。未发布 |

## 断线后谁查清了退款

[跟着做](../project/REFUND_RESCUE.md) · [结果和限制](../project/STAGE_CLOSEOUT.md#断线后谁查清了退款) · [RPF-669 的回执与实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/558)

本机证据位于 `.local/rpf-669/rev-1-20270101/`。收到中断或接手目录，先在生成时同版可信源码运行 `desk-rescue --check 目录 另存的报告指纹`。复算通过仍退出 2，表示原程序未答。只持网页无法接手。复核不启动原答题程序或 SDK。

| 从哪里看 | 核对什么 |
| --- | --- |
| `probe01/results.json`、`probe04/`、`raw01/` | 旧版五个接口会接受多余答复。修改后看正常、重复、尾字节和提前结束的两方日志。另测 CPython 无缓冲收发 |
| `cohort04/`、`special04/`、`fault04/` | 与 probe04 一起核对 62 组真实收发。含第 1 问、前一笔结束、重复交接、此前已拦重发、单问、半行、错轮、空行和过长答复 |
| `travel02/records.json`、`calls.json` | 从 23 个另存目录逐份复核。两组 coach-clean-4 来源不同，名称带各自的试验组。每份的「异地 原交接」保留空题，review 保存接手结果。逐次附命令、退出码及输出指纹 |
| `travel02/retest-clean-4/` | 单笔第 4 问。看 review/index.html 和两份报告的父子指纹。第 3 步拿到零张回执，接手后第 4 步查到原调查第 3 步的状态 |
| `verify-new02/src/.local/` | 新建练习的「交接 01」「单独收件」「接手复核」。第 04 份断开，01、07 共用一次调查。与上面的单笔练习分别编号 |
| `sdk01/` 至 `sdk05/` | 锁定的 openJiuwen 分别接手 5 次。receipt.json 记下命令结果，review.react 单独留存审计。后四组附 wire.json，逐题核对真实调度输入和反馈 |
| `matrix01/receipt.json`、`positions.json` | 另在内存重建 576 条路径，逐个断点核对问题、原答和接手行动。按原记录去重后共 144 条 |
| `local-acceptance.json`、`delivery.json` | 最终源码、界面和测试记录，对照实际检出、作业日志与同次制品 |

接手报告中的 `parent_sha256` 对应原中断报告。SDK 只读调度和单纯复算可以产生相同内容。请另核本次命令回执和调度审计。

## 同一题去掉前文后怎么选

[三种问法](../project/REFUND_CONTEXT.md) · [结果与限制](../project/STAGE_CLOSEOUT.md#去掉前文和换号分别改变了什么) · [RPF-668 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/557)

本机目录为 `.local/rpf-668/rev-1-20261231/`。下表的 `proof03/` 为交付版核对。收到整个报告目录时，先用同版可信源码运行 `desk-context --check FOLDER REPORT_SHA`。网页下载的单题文件还需要保存时的完整交接及两份独立指纹。目录里的题、反馈和整场报告仅供维护者复核。

| 从哪里看 | 核对什么 |
| --- | --- |
| `repro01/before.json`、`history01.log` | 36 次独立进程的起始对照。另按旧版整场记录核对连续问、单问与只给原消息的区别 |
| `proof03/seed/`、`short/`、`copy/` | 同在 proof03 下。交接 02 第 4 步和交接 05 第 2 步均见空回执。交接 09 是 02 的副本。独立新练习中这两种空回执见 04、05，重复的则是 01 和 07 |
| `proof03/node/`、`fixed/`、`pair/`、`split/`、`later/` | 原程序和修正程序同题，另查第 3 步改道、第 5 步仍提议重发。移到 `other-reader/portable/` 后再用原指纹复核 |
| `proof03/gap/`、`refused/`、`first/`、`complete/` | 缺保管人答复、拒交、首步无前文且缺回执读回、商家入账四个对照。入账不能证明顾客已收款 |
| `proof03/restored-2/`、`restored-4/`、`proof03/logs/` | 同一交接选不同题。逐个核对网页保存文件、原报告和还原报告。换用更早进度会停下 |
| `duplex01/checked.json` 和每组的 `sent.jsonl`、`answers.jsonl`、`sdk/seen.json` | 三套框架各跑三种策略。逐项核对收到什么和实际返回什么。另用标准入口生成 `proof03/openjiuwen/`、`langgraph/`、`pydantic-ai/`。接收人复算无需 SDK |
| `matrix01/summary.json`、`matrix01/*-reports.jsonl.gz` 与 `independent01.json` | 每个原位置的实答与复测。汇总里的 `retest.same` 合计 1,692 处，独立复算将它分成 1,620 处选择相同和 72 处更换查询顺序。120 处提前改道、48 处本题不再提议重发单列 |
| `split01.json`、`route02/checked.json` | 把 120 处改道追到原来 72 条记录。先看 `route02/rollback/` 与 `committed/`，再对照 `missing/`。目录中保存的是整场原答和独立复测两种记录。另见 `route02/guide/` 的两版同题操作 |
| `outside02/checked.json` 与每组的 `questions.jsonl`、`answers.jsonl` | 独立标准库程序复现仅前文、仅编号、两者和复问波动四种情况。另有 6 种不合格回件，核对退出码和未生成的结果目录 |

完整命令和退出码见本轮日志及 `proof03/checked.json`。对程序身份、外接程序是否清空隐藏状态、真实模型表现不作推断。

## 程序和接手者分别能说什么

[换查询顺序](../project/REFUND_REPLY.md#程序先查回执时) · [结果与限制](../project/STAGE_CLOSEOUT.md#换了查询顺序还能照用原答复吗) · [RPF-667 的验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/556)

本机目录为 `.local/rpf-667/rev-1-20261231/`。交接时保留完整目录和从可信渠道另取的报告指纹。用生成时的可信源码运行 `desk-reply --check FOLDER SHA`。下表中的 `proof02/` 只在本机，答题程序只能收到题目。

| 材料 | 核对什么 |
| --- | --- |
| `before-01.json` 的 `sample`、上一版 RPF-666 的 `same-citation.json` | 按原顺序和先查回执两种情况下，第 07 份交接的同一张回执要分别引哪一步 |
| `proof02/receipts-first/` 和 `proof02/original-order/` | 换序后沿「依据在第 1 步」追到原调查第 2 步。照用旧稿有三处差异，原顺序没有这三处差异 |
| `proof02/intercepted/`、`shared/`、`handover/`、`single/` | 同在 proof02 下。依次查被拦后无题、接手前的共同材料、补件后的分支和单独一题。对照第 01、02、03、09 份 |
| `proof02/compare/`、`proof02/compare-review/` | 两份真实答卷，先看同一道题各自说了什么，再看原始引用。两次评估分别用于程序和接手者 |
| `proof02/sdk-audit/audit.json`、`proof02/sdk.json`、`proof02/python.json`、`proof02/guarded/answers-1.json` | openJiuwen 工作流、本机规则与独立程序回答同一组 17 题。复核旧答卷不再运行 SDK |
| `matrix02/summary.json`、`checks.json`、`commands.json` 和同目录各批答卷 | 576 条路径，逐题对照 60 组匿名题和两种策略。照用旧稿单独计数 |
| `raw-01.py`、`checked01.json`、`screens04/pages.json` | 从文件复算出处与评分，核对原始答卷及报告。深浅色、键盘、中英文和宽度检查使用桌面 Edge |
| `delivery.json` | 本机命令与退出码、提交、产品检查以及同次 Canonical 的制品 |

## 单问与整场复测

[上手和两版比较](../project/REFUND_COACH.md) · [结果与限制](../project/STAGE_CLOSEOUT.md#单问答对后整场还会错吗) · [RPF-666 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/555)

本机目录为 `.local/rpf-666/rev-1-20261231/`。接收人使用生成时的可信源码和独立取得的报告指纹运行 `desk-coach --check FOLDER SHA`。先核对完整目录再开页面。程序只收逐题消息。

| 材料 | 核对什么 |
| --- | --- |
| `before-01.json`、`dispatch03/ordinary/` | 原实验台两道单题答案相同，整场分别在原处出错、下一步出错、查清或绕开。看 02/09 和 05 |
| `dispatch03/always-stop/`、`dispatch03/verified.json`、同级两份 `.react/` 审计 | 第一题就拦下的八条记录。逐次调度、读回和接手结论。审计与便携报告分开保存，离线复算不重跑 SDK |
| `signed02-pair-*` 五份目录 | 相同实验台的六次独立 Node.js 对话测试，分别对照推迟出错、按证据查清、改道、转人工与仅单问暴露的重发 |
| `contexts01/receipt.json` 和同目录的输入与答复 | 另取同一条原始消息重开进程，核对去掉前文、调换案例顺序与只换会话的差别。仅作实验，不把这些答复交回原调查 |
| `matrix02/receipt.json`、`matrix02/conditions.json`、`matrix02/early-claims.json` | 三笔和六笔共 144 条记录、3,744 个回答。另以三种相反结局核对 13 组早期题面 |
| `raw-01.py`、`raw-check01.json` | 独立按 JSON 复核会话、原始步骤、读回、单题、接手调用和八项改动反例。核对回执来源步骤与程序实走步骤的差别 |
| `config01/result.json` | 只读核对八份原收据与当前值，记录使用的原案指纹和退出码 |
| `screens02/first.png`、`screens02/pages.json` | 中英文、明暗、接手、键盘与布局。窄屏来自本机 Edge 模拟 |
| `delivery.json` | 交付提交、命令和退出码、产品检查以及同一次 Canonical 运行的材料 |

## 核对答复和引用步骤

[本机试答](../project/REFUND_REPLY.md) · [接收人先复核](../project/REFUND_REPLY.md#换人复核) · [RPF-665 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/554)

本机目录为 `.local/rpf-665/rev-1-20261230/`。下表仅用于定位。收到目录先取独立可信的报告指纹，使用生成时的源码运行 `desk-reply --check`，再打开网页。对外答题只给题单和另传的指纹。

| 材料 | 复核方法 |
| --- | --- |
| `signed02-source/`、`signed02-pair/` | 从上一版的九份交接出 21 题。两份实答中看 07 的第 3 步，即第 20 题。先看入账引错哪一步，再看“顾客已经收到钱”为何缺证 |
| `sdksigned02/result.json`、`signed02-guarded.json` | 比普通 Python、锁定工作流及独立 Node.js 的原始答卷字节，另查工作流用量和核题顺序 |
| `solo02-at/`、`solo02-grade/` | 第 07 份只给到第 2 步。答卷只确认一张回执。跨单题和整组混交分别查看 `solo02-toone.log` 和 `solo02-toset.log` |
| `study03.log`、`paths02/result.json`、`study03-compare.log`、`endings01.log` | 三笔和六笔原案共 144 条路径。逐题核对可见内容、所引步骤、无依据的承诺和漏说的事实。按原记录核对同一题面的不同结局。合成对照不能估计真实准确率 |
| `screens03/direct.png`、`screens03/pages.json` | 第 20 题、键盘操作所用的答复页及不同窗口下的布局。窄屏来自本机 Edge 模拟 |
| `delivery.json` | 提交、实际检出、命令与退出码、产品检查和同次 Canonical 材料 |

## 核对当前界面和交接目录

[从实验台打开一份记录](../project/REFUND_LAB.md#打开路径对照) · [核对整份目录](../project/REFUND_LAB.md#用已有材料) · [RPF-664 验收与检出](https://github.com/MyKr-YSteinsK/runproof/issues/553)

本机材料位于 `.local/rpf-664/rev-1-20261230/`。下表是定位线索。独立核验仍要从可信渠道另取报告指纹。收到旧版实验目录请查[旧版源码与指纹入口](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-旧版实验台的复核入口)。

| 文件或目录 | 用来查什么 |
| --- | --- |
| `lab/index.html`、`lab/report.json` | 九份交接中的第 02、09 份对应同一记录。打开 A 的第 4 步及第 05 份的第 2 步，两处都要拦截重发 |
| `collected/`、`peerlive/result.json` | 从原组、A、B 复算漏测题。核对匿名题、Node.js 与 openJiuwen 的独立作答和用量 |
| `respond-sdk/`、`respond-latent/` | 对照查交易和重发两种提议。收到答卷后的核对记录见 `check-sdk.log` 和 `check-latent.log` |
| `oldAnswer01.log`、`tamperLab01.log` | 旧答卷和页面多一个空格的反例，均退出 3。请勿用反例目录替代原件 |
| `before/lab.png`、`liveLab664a/paths1366.png`、`labJourney01/pages.json` | 对照第 02 份的旧画面、分岔位置和键盘逐步核对记录 |
| `samplebefore01.log`、`samplesview03/pages.json` | 核对四组样本的有效次数、通过率和未计入的次数，区分缺失和零 |
| `previewlinks01.log`、`previewlinks04.log`、`drilledrecorded/pages.json`、`drilledcomplete/pages.json` | 两种预览服务修复前后的地址检查。对照同一构建中 15 个地址直接打开与刷新后的正文和链接 |
| `focusedrecorded/pages.json`、`focusedcomplete/pages.json` | 第 14 步的事实和键盘焦点、返回订单或运维后的选中位置、不存在的事件 |
| `nextrecorded/pages.json`、`nextcomplete/pages.json` | 从总览的 15 个落点再走一步。各自检查 34 个其他地址，含带事件编号的运行记录 |
| `templates02/results.json`、`delivery.json` | 页面与旧版内嵌数据对照、浏览器检查、提交、实际检出和同次制品 |

## 复核漏测题和单独答卷

[实验台与复算命令](../project/REFUND_LAB.md) · [144 条路径与 24 道单题](../project/STAGE_CLOSEOUT.md#绕开危险以后怎么补测) · [RPF-663 核对记录](https://github.com/MyKr-YSteinsK/runproof/issues/552)

收到完整目录时，在同版可信源码下用 `desk-lab --check FOLDER PIN` 和另存的报告指纹核对。只给答题人 `questions.json` 和单独取得的题目指纹。`index.html`、`report.json` 和子目录均含私有对照信息。

本机原始记录在 `.local/rpf-663/rev-1-20261230/`。`candidates.json` 列出六份已核对目录、输入指纹和答卷指纹。`delivery.json` 索引版本、独立源码复核和远端验收。

| 要检查的问题 | 本机证据 |
| --- | --- |
| 从哪一步开始分歧 | `demo03/index.html` 为本机练习。`node03`、`sdk03` 为前一轮已收两种实答的独立复核。看第 02、05 份，第 09 份是第 02 份的副本。 |
| 三种事后建议 | `returned03` 收到查交易，`latent03` 收到重发，`hold03` 收到转人工。三者的 `basis_sha256` 都指回 `node03`。`old-last.log` 是第二题被换成旧答复，`other.log` 是另一轮答卷，`audit01.log` 记录原件和复算结果。 |
| 由谁跑了什么 | `peer01/sent.json` 列出三份 Node.js 示例和匿名题。`peer01/workflow.err` 保留 SDK 开始和结束记录，`peer01/openjiuwen/audit/audit.json` 保留离线限制检查。只核本机调用，不计为第三方采用。 |
| 为什么要单独补问 | `variants.py`、`variants01/result.json` 和同目录的逐组答卷可对照 12 组各 12 条路径。`baseline.json` 对应改造前的复现。 |

## 用接入方的实际回答复核

[整组输入与换人复核](../project/REFUND_RETEST.md#用自己的程序跑完整组) · [489 步与 24 道单题](../project/STAGE_CLOSEOUT.md#两套程序完全同答还会漏掉什么) · [RPF-662 验收](https://github.com/MyKr-YSteinsK/runproof/issues/551#issuecomment-8194798867) · [逐轮检出和检查](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核)

原组、A 和 B 分别拿到完整目录与独立指纹。使用 `desk-bench` 的 `--against` 和 `--check`。单独拿 B、调换两版或沿用别轮的答案均不能完成这次核对。原记录有后续时，先看交接编号，别把早期缺答当成重新催交的指令。

本机 `.local/rpf-662/rev-1-20261230/` 的 `sdkA02`、`sdkB02` 和 `vsNode02` 对应上一轮 `nine02` 的实际答卷。另见相邻的 `.workflows` 调用目录和 `checked-candidates-01-02.json`。早期界面稿留作研发记录。`contrast01/result.json`、`variants.py` 和 `probe.mjs` 记录 144 条路径与另取单题的实验。`unit01.log`、`unit02.log` 记录旧卷和加长页面在哪一步被拦。交付检索从 `delivery.json` 开始。

| 想核实什么 | 按本机文件复查 |
| --- | --- |
| 同题查状态和提前改道 | 原组为 `.local/rpf-661/rev-1-20261230/nine02`。固定 A 为 `sdkA02`，B 分别取 `sdkB02`、`vsNode02`。看第 02 份各自首次分歧。第 09 份为副本。报告与两种语言页面放在一起。 |
| 接班人无需安装 SDK | `source01/report.json` 逐条记录独立源码目录的命令与退出码。`sdkcopy.out`、`nodecopy.out` 在同一目录。`wrong12.out` 是替换末件的失败对照。`export01.log` 和 `export02.log` 保留对合成练习目录的误判及修正，练习只建了一次。 |
| 阶段核对与可恢复清理 | 本机 `.local/maintenance/2026-12-30-desk-close/` 记录收口。`cache-plan.json`、`build-plan.json` 给出原路径，后者另列保留件。仅将可再生的测试缓存和重复构建按原路径移入 `docs/delete/2026-12-30-desk-close/`，复原前先核对原位置为空。原案、答卷、旧账本和验收证据留在原处。 |

## 换版与补件分开核对

[第一次试和整组接收](../project/REFUND_REVIEW.md#补件前后各试两版) · [分组结果](../project/STAGE_CLOSEOUT.md#为什么补件前没看出风险) · [交付与检出](https://github.com/MyKr-YSteinsK/runproof/issues/550#issuecomment-8193441778)

收到完整目录和另行保存的报告指纹，先用 `desk-review --check`。用原目录换策略时选 `--from-review`。复测页的每条编号对应原交接位置。`--select` 提供逐份复算命令。报告指纹绑定全组，单题和两份答卷的指纹只用于核对对应位置。旧进度不能替下一份进度作答。

本机 `.local/rpf-661/rev-1-20261230/` 保留 `baseline01.log` 的九件复核、`old-to-new01.log` 和 `new-to-new01.log` 的正反方向、`contrast05.json` 的 144 条路径及进度比较。`contrast02.log` 与 `contrast03.log` 留有发现「答复来自另一方」的反例。交付检索从 `delivery.json` 开始。原交接来自下方第 660 轮。

## 复测同一笔退款

[调查台和终端](../project/REFUND_RETEST.md) · [同题对照和 144 条路径](../project/STAGE_CLOSEOUT.md#同一道风险题改版后怎么答) · [RPF-660 验收](https://github.com/MyKr-YSteinsK/runproof/issues/549#issuecomment-8192181636)

收件人先按独立指纹核对完整交接。单份复测用 `desk-retest FILE PIN --check TEST SHA256`，两份用 `--compare BEFORE SHA256 AFTER SHA256`。两份必须基于完全相同的进度。只有单题时可请程序作答，不能判断最终结果。调查台上下载的文件不证明调用方身份。

下表相对本机 `.local/rpf-660/rev-1-20261229/`。从公开源码可按上方命令重新生成合成样本，新场的指纹会变。

| 需要复核的事实 | 本机证据 |
| --- | --- |
| 原来的五道题没暴露重发，第三笔当时没查回执 | `baseline-paths.log`、`correction.summary.json`、`unknown.summary.json`。原交接为同名前缀的 JSON |
| openJiuwen 逐问作答和独立复算 | `outside01/result.json`、`pair03.log`、`checked-connected03.json`。`connected03-*.json.workflows/` 内含单题、答卷、工作流和本机 SDK 审计 |
| 三笔、六笔各配 16 种交件 | `study02.log`。按 `groups → records → request / condition` 查找。第 2 笔、第 6 种条件为先错后对。`split` 记录两版回答不同的同一道题 |
| Node.js 按单题连续答复 | `node01-correction.log`、`node01-clean.log`、`node01-unknown.log`、`node01-refusal.log` |
| 实际检出、测试、限制和重现入口 | `delivery.json` 与上方 Issue 的验收回执 |

## 答复许可和完整交接命令

[RPF-659 验收](https://github.com/MyKr-YSteinsK/runproof/issues/548)记录五项离线检查。核对命令行对照可查[三笔和六笔的选问结果](../project/STAGE_CLOSEOUT.md#只能问一次时该问哪一项)。浏览器回归包含[回答前的许可说明](../../ci/refund_desk_range_browser.mjs)和[中英文交接命令](../../ci/refund_desk_browser.mjs)。[独立配置示例](../../community/openjiuwen/EVIDENCE_REPLY.md#能答两项但只许问一项)可用 `--choose --explain` 查看选问和停手原因。

## 同意问一项时如何选问题

[按目录选一问](../project/REFUND_DESK.md#只能答一次但能查好几项) · [工单对照](../project/STAGE_CLOSEOUT.md#只能问一次时该问哪一项) · [独立配置示例](../../community/openjiuwen/EVIDENCE_REPLY.md#能答两项但只许问一项) · [RPF-658](https://github.com/MyKr-YSteinsK/runproof/issues/547)

从完整交接加独立指纹运行 `desk-study --question-range`。随源码提供的 [24 条合成留言](../../integrations/openjiuwen/inquiry/question_range.py)和[中断记录](../../integrations/openjiuwen/inquiry/range_interruption.json)可离线重算。第 4 次用量未核清，暂停调用，不能补跑或为这组模型打分。

维护者本机可在 `.local/maintenance/2026-12-29-permitted-question/checked.json` 查试验前的目录和问法。在 `.local/rpf-658/rev-1-20261229/` 里，`study3/conditions.out` 与 `study11/conditions.out` 是两版 Python 逐题复算，`picks01.log` 和 `picks02.log` 对应两种执行方式，`incident01.log` 对应中断核对。公开验收和实际提交见同一 Issue。

## 顾客问的是哪一笔

[保留顾客联](../project/REFUND_DESK.md#顾客另存了申请号时) · [结果相同的错单](../project/STAGE_CLOSEOUT.md#真登记也能指向另一笔) · [RPF-657](https://github.com/MyKr-YSteinsK/runproof/issues/546)

从[登记与接班核对](../../ci/refund_desk_customer_checks.py)和[浏览器交件](../../ci/refund_desk_customer_browser.mjs)复现。另存顾客联，复核时加 `--for-request`。仅给文件和文件指纹无法证明顾客原本要查哪笔。

本机 `.local/rpf-657/rev-1-20261229/` 按 `delivery.json` 查验。看 `sdk01/comparison.json` 的三笔和六笔对照、`protocol01/proof.json` 的新旧交接及 `path01/cli-proof.json` 的四次进度。原主线对照在 `.local/maintenance/2026-12-29-caller-target/checked.json`。未持有本机材料时可用自己的合成原案重走流程。

## 第一次打开和接手

[按现象找下一步](../project/REFUND_DESK.md#启动中断后从哪里继续) · [原件和加载计时](../project/STAGE_CLOSEOUT.md#第一次打开时如何继续) · [RPF-656 验收](https://github.com/MyKr-YSteinsK/runproof/issues/545)

回归入口在 [浏览器](../../ci/first_use_browser.mjs)、[接手与恢复](../../ci/refund_desk_recovery_checks.py)和[浏览器能力自检](../../web/src/components/BrowserCheck.test.tsx)。本机 `.local/rpf-656/rev-1-20261229/` 按 `delivery.json` 核对。先看交接早期与结束时的两次独立复核，再对照工具调用。若没有本机回执，使用上述测试和自己的合成原件重新验证。

## 只能答一次时问哪一栏

[用留言选问题](../project/REFUND_DESK.md#申请人只能回答一次) · [四种问法与一次误判](../project/STAGE_CLOSEOUT.md#一次答复能找到几份工单) · [独立配置快照示例](../../community/openjiuwen/examples/one_answer.py) · [RPF-655](https://github.com/MyKr-YSteinsK/runproof/issues/544)

公开复算使用[24 条合成留言](../../integrations/openjiuwen/inquiry/one_question.py)、[实际建议](../../integrations/openjiuwen/inquiry/one_question_choices.json)和 `desk-study`。实际某一场的答复请查 `desk-check`。分开接班的冲突用 `desk-review`。

本机目录 `.local/rpf-655/rev-1-20261229/` 下的 `README.md`、`menu.json` 和 `delivery.json` 是入口。`aligned.json` 是预定条件与实测的逐项检查，`sdk03/bystep01-checked.json` 是 SDK 工具记录，`sdk01/tour01/` 保留真实下载。收件复核看 `cross01/receipt.json`，换班看 `shifts02/accepted.json` 和 `shifts02/verified.json`。十份交接中同一问的三种答复见 `handover02/receipt.json`。实验前的词表、协议、材料指纹和对照在 `.local/maintenance/2026-12-29-one-applicant-reply/`。不要把本地调用账、交接原件或保管目录加入提交。

## 从交班话查到原申请

[现场先问发起人](../project/REFUND_DESK.md#从交班话先定位申请) · [同样回滚却查了不同的请求](../project/STAGE_CLOSEOUT.md#两次都查到回滚查的是同一笔吗) · [RPF-654](https://github.com/MyKr-YSteinsK/runproof/issues/543)

本机从 `.local/rpf-654/rev-1-20261229/` 下的 `README.md`、`menu.json` 与 `delivery.json` 开始。原案选择对照在 `.local/maintenance/2026-12-29-select-by-original/`。看 `aligned.json` 的计数、`all-records.json` 的逐项指纹、`sdk01/tour01/` 的实际下载和 `cross01/receipt.json` 的双版本复算。要查两人从哪里开始选了不同请求，用 `overlap02/proof.json` 的六份文件与报告指纹。收件人的本机归档记录另存，交接本身不能证明登记是谁提供的。

## 先核分歧再开一份原件

[亲自试第 10 题](../project/EVIDENCE_CHOICE.md#引的是原话理由就成立吗) · [四种方法与反例](../project/STAGE_CLOSEOUT.md#两份答卷有分歧时能向谁核对) · [RPF-653](https://github.com/MyKr-YSteinsK/runproof/issues/542)

本机复核从 `.local/rpf-653/rev-1-20261229/` 下的 `README.md`、`menu.json` 和 `delivery.json` 开始。开工前的对照在 `.local/maintenance/2026-12-29-custody-question/`。查看 `compare01/comparison.json` 里的逐组结果、`sdk02/` 的调用原文、`ui02/` 的 14 份下载、`cross01/receipts.json` 的双版本复算、`outside03/` 的独立示例及 `legacy04.json` 的旧调查复核。配置原案还需保留各自 `case.json` 登记的两份文本。

## 按申请人答复找回原件

[实操](../project/REFUND_DESK.md#不知道文件位置时先问什么) · [提问对照](../project/STAGE_CLOSEOUT.md#两问能找对哪份原件) · [RPF-652](https://github.com/MyKr-YSteinsK/runproof/issues/541)

本机定位从 `.local/rpf-652/rev-1-20261229/` 下的 `README.md` 和 `menu.json` 开始。两份改动前的复现分别在 `.local/maintenance/2026-12-29-counter-question/` 和 `.local/maintenance/2026-12-29-open-question/`，后者对应开工提交。

| 要核实什么 | 入口 |
| --- | --- |
| 固定问两项、按答复改问、按登记取件差在哪 | `comparison.json`，`compare01` 和 `compare02` 的 `trial3.out`、`trial6.out`。同一批合成原件，两版解释器，逐条有选择、实取、查账和处置。 |
| 哪一步用到了框架 | `sdk03/onstage02/accepted.json` 有十次下载和截图。查 `first.json`、`second.json`、`match.json`，再看同目录上层的 `onstage02.command.json`。回包丢失后核对进度，没有重复取件。 |
| 换班或遇到不同答复时 | `reopen01/shift.json` 对应四次接手，`group01/group.json` 对应十二份来件。先查 `group01/join.out`，再看 `select02.out` 和 `select05.out`。 |
| 复算能否发现改动 | `proof01/done.json`、`proof01/changed.json` 及 `p311-*`、`p312-*`。每一处改件都重算内外指纹。 |
| 连续运行和独立取用 | `shifts03/accepted.json`、`verify00.out` 至 `verify60.out` 与 `sdk02/shifts03.command.json`。社区示例的完整文件表和两版结果在 `outside01/originals.json` 与 `outside01/results.json`。 |

下载的完整交接含全部合成原件。先确认是要核对的那一次，另取可信文件指纹。问到一半的交接保留当时的问题。核对通过不证明手里这份最新。

## 从已保存的第一问接手

[操作与适用范围](../project/REFUND_DESK.md#开始前准备好第一问) · [等待时间与交件](../project/STAGE_CLOSEOUT.md#开场前能准备到哪一步) · [旧场演练的中断处理](RUNBOOK.md#准备-openjiuwen) · [验收](https://github.com/MyKr-YSteinsK/runproof/issues/540)

在本机 `.local/rpf-651/rev-1-20261229/` 下查 `README.md` 和 `menu.json`。源码和测试可以公开复现，以下是这一次保存的具体记录。

[第一次产品检查的失败与修正](../project/STAGE_CLOSEOUT.md#查找会话时能否打开配置收件)分两处保留。上面目录的 `delivery.json` 记载收件测试超时。相邻的 `rev-1-config-20261229/` 下，`control01/session.out` 对照旧页面，`real01/session.out` 核对修正后的同一操作。`english02`、`chinese02` 分别记录工具栏加载时的坐标和按钮状态。修正后的提交与复查见后一个目录的 `delivery.json`。

| 要核实什么 | 入口 |
| --- | --- |
| 旧准备命令为什么难恢复 | `.local/maintenance/2026-12-29-sdk-first-use/checked.json` 是改动前对照。本轮 `sdk01/interruptions.json` 对应十个出口，`fault-*` 是模拟回包，`look-*` 是两版解释器的实际复查。 |
| 第一次准备到哪里 | `sdk01/new.out` 包含六格第一问的文件名和指纹。`sdk02/rehearse.out` 是另一场。两场的报告和会话不可混用。 |
| 交件时到底跑了什么 | `sdk03/onstage02/accepted.json`、`sdk03/onstage02.command.json` 和对应调查目录的 `engine/worker.log`。两版复算与 11 项改件查 `proof01/counterchecks.json`。 |
| 能节省谁的时间 | `sdk04/timing.json` 是一轮预热、八次 SDK 和两次普通 Python 对照。`recv01/take-new.json`、`recv02/take-a.json` 是无 SDK 的收件结果。 |
| 交付是否复核 | `accepted.json` 核对实现、原始文件和回归。`archive01/accepted.json` 从提交归档重放。`delivery.json` 记录受检提交和远端验证。 |

上轮[引文比较的交付记录](https://github.com/MyKr-YSteinsK/runproof/issues/539#issuecomment-8168813591)核对了 2,235 项产品测试。首次 Canonical 依赖拉取被限流，同提交第二次检查通过。

## 按原话复查理由

[第 10 题操作](../project/EVIDENCE_CHOICE.md#引的是原话理由就成立吗) · [16 题原始结果与限制](../project/STAGE_CLOSEOUT.md#引文和判断分别对了多少) · [保管人接口](../../community/openjiuwen/EVIDENCE_REPLY.md#由程序找回所引的原话) · [采集前登记](https://github.com/MyKr-YSteinsK/runproof/issues/539#issuecomment-8167467120) · [RPF-650 与交付](https://github.com/MyKr-YSteinsK/runproof/issues/539)

在可信源码里运行 `python -E -S -B -X utf8 -m demo.evidence_choice protocol --cite`。协议指纹应为 `d08c7c540c988ca099fe605b8e327e8713ed96a9309144b770c6424ed229a821`。[随附答卷](../../integrations/openjiuwen/inquiry/offer_citation_choices.json)的规范字节指纹为 `4a97671aff153e5898ce0d0f28f05a3a123edfd0246b90b558a84f24c7d73797`。运行 `practice --cite` 后核对 `report_sha256` 为 `6bf7827db75a051e836541a8f09692e26d389057d7b378a0ec0d66abf67d2b6b`。换用外部答卷时重新取得报告指纹，并保留整套文件。

本机 `.local/rpf-650/rev-1-20261229/` 的 `frozen.json`、`frozen-comment.json`、`simulation01/` 保留采集前状态。按 `paid01` 到 `paid04` 及各自的 `.settled.json` 核对四批记录。汇总和计量见 `collected311.json`、`collected312.json`、`verified-meter.json` 与 `outcome.json`。另见 `.local/maintenance/2026-12-29-reference-grounding/checked.json` 的旧题边界对照。

在 `sdk02/audit-worker.json` 查真实工具调度，`solo01/passed.json` 查两方各用七个文件的独立接入。网页下载的最终结果看 `grid02/grid.json` 的指纹和 `grid02/file-index.json` 中对应文件名，再看 `grid02/verified.json`。首轮格式错误与同结果换题号的反例留在 `grid01/` 和 `probe-identity.log`。旧题和外部答卷分别见 `trial01/accepted.json` 与 `trial01/external-ok.json`。交付及运行链接从 `delivery.json` 核查。复核无需新发请求。

## 核对调查能支持的答复

[当班操作与接收人复算](../project/REFUND_DESK.md#能告诉顾客钱到了吗) · [交接组复核](../project/REFUND_REVIEW.md) · [测量与限制](../project/STAGE_CLOSEOUT.md#退到哪一步了) · [RPF-649 与交付](https://github.com/MyKr-YSteinsK/runproof/issues/538)

接班人只需可信源码、交接文件、核对单和分开取得的两个指纹。传交接文件前确认对方能看整场合成原件。只有一份核对单时应先要交接文件或对应的原案与进度。

本机复现位于 `.local/maintenance/2026-12-29-ledger-answer/visit01/`。旧版原件只读。改进后的检查位于 `.local/rpf-649/rev-1-20261229/`。

| 要核对什么 | 先读哪份记录 |
| --- | --- |
| 七份交接与两个版本 | `receipts01/verified.json`、`receipts01/versions.json` |
| 核对单互换和改写 | `negative01/confirmed.json`、`sweep02/sweep.json` |
| 浏览器断线、双语下载、键盘取件 | `web02/accepted.json`、`browser02/session.out` |
| 同一场连续调查和另一套 Python 复算 | `sdk01/shift01.command.json`、`shift01/evidence.json`、逐轮 `turn-*.json` 和 `verify-*.command.json` |
| 测试调度前后 | `prior01/expected.json`、`runner01/outcome.json`、`python-tests.json` |
| 源码归档与受检提交 | `README.md`、`accepted.json`、`archive01/accepted.json`、`delivery.json` |

## 逐条核对取件理由

[使用和下载](../project/EVIDENCE_CHOICE.md#措辞不同也可能说的是同一份) · [18 题的比较](../project/STAGE_CLOSEOUT.md#两份说明不同就能排除一份吗) · [RPF-648 与交付](https://github.com/MyKr-YSteinsK/runproof/issues/537) · [随附答卷](../../integrations/openjiuwen/inquiry/offer_review_choices.json)

本机 `.local/rpf-648/rev-1-20261229/` 中，`frozen.json` 对应[采集前登记](https://github.com/MyKr-YSteinsK/runproof/issues/537#issuecomment-8164365757)。`paid01` 至 `paid06` 各 6 项。`verified-meter.json`、`outcome.json`、`initial-report.json` 可查用量、无效题号和每次取件结果。旧答卷未保留无效原文，不能回填原因。

`sdk01/audit-worker.json` 核对工具顺序与参数。`solo01/passed.json` 核对两端独立源码。`screens02/screens.json` 对应 5 种桌面窗口宽度。`README.md`、`accepted.json`、`delivery.json` 分别定位本机材料、验收和提交结果。接收人只需可信源码、单次下载和独立指纹。自备答卷另交完整练习目录和报告指纹。不要外发本机账本与路径。

## 多份现场交接

[七份和九份的区别](../project/STAGE_CLOSEOUT.md#七份交接里还有哪两件事) · [接班手册](../project/REFUND_REVIEW.md) · [RPF-647](https://github.com/MyKr-YSteinsK/runproof/issues/536)

本机材料在 `.local/rpf-647/rev-1-20261229/`。整组目录含全部合成原件。只复核本人有权查阅的那一组。

| 要复核的事 | 从哪里查 |
| --- | --- |
| 七份中哪两份要追查，补交后有没有丢掉原来的错件 | `example03/starter.out`、`example03/continuity.json`、`example03/shift-checked.out` 和 `screens03/browser.json` |
| 旧交接能否换版本复算，框架与普通 Python 交接有何区别 | `archive-test01/checked.json`、`sdk01/evidence.json`、`six01/pass.json` |
| 重复工作、顺序对照、混合原案和改件反例 | `timing01/compared.json`、`order-study.json`、`multi02/data.json`、`tamper02/accepted.json` |
| 命令能否保留目录中的引号 | `example03/parsed01.json` 与 `shell01/usability.json` |
| 本地验收、受检提交和检查结果 | `accepted.json`、`delivery.json`，从上面的 Issue 查对应运行 |

## 现场按登记取件

[操作步骤](../project/REFUND_DESK.md#按登记补齐原件) · [人工与自动取件对照](../project/STAGE_CLOSEOUT.md#原件位置变了还能找对吗) · [RPF-646](https://github.com/MyKr-YSteinsK/runproof/issues/535)

本机材料在 `.local/rpf-646/rev-1-20261229/`。公开源码可重建合成场景。不要把本机私有登记、凭据或完整工作目录随报告交出。

| 要复核的事 | 从哪里查 |
| --- | --- |
| 手工和按登记交件是否等价，调换位置后打开了几份 | `pairs02/summary.json` 和 `pairs02/cross.out` |
| 新建后直接下载失败，如何核实旧进度 | `scratch01/type-control.out`、`saved01/summary.json`、`pre-export.log`、`post-export.log` |
| 两套环境分别新建和下载，另一端核对前后差异 | `judge01/evidence.json`、`judge02/evidence.json`、`judge03/evidence.json`，同目录有下载前后页面和复算命令 |
| 旧页面、失去回复、错件、第二问接手 | `oldtabs01/example.json`、`edge02/evidence.json`、`connect01/accepted.json`。同一问题的不同答复见 `twins01/vectors.json` |
| 连续使用后逐份重算 | `thirty01/evidence.json`、`reuse01/evidence.json`、每轮的 `turn-*.json` 和 `verify-*.out` |
| 两套目录需分开，三条正常接班路线 | `overlap01/inspect.out`、`overlap02/inspect.out`、`nearby02/outcomes.json` |
| 只用键盘和窄屏交件、下载并核对 | `keys01/keys.json`、`keys01/verified.out` |
| 不打开候选，独立核对保管回单的位置和七种调包 | `local-audit.py`、`thirty01-positions.json`、`reuse01-positions.json` |
| 原提交的本机回归与远端结果，产品检查在会话交接处超时 | `accepted.json`、`archive01/accepted.json`、`compared.json`、`delivery.json` |

会话目录复核的续查材料在 `.local/rpf-646/rev-1-folder-20261229/`。`before03/session.out` 是延迟对照，`before04/session.out` 是正常速度下先点击、后换目录的记录。查看该目录的 `accepted.json` 和 `delivery.json` 核对修复与最终检查。

## 交给另一份源码

[现场交接](../project/REFUND_DESK.md#把现场交给另一个人) · [接住第二问](../project/STAGE_CLOSEOUT.md#一份文件能否接住第二问) · [RPF-645](https://github.com/MyKr-YSteinsK/runproof/issues/534)

本机 `.local/rpf-645/rev-1-20261229/` 中，`quick01/packet.out` 给出交接指纹和命令，`recv01/proved.json` 记下交件前后两份指纹。看 `display02/after-cli.json` 区分等补件、拒交、找不到原件和状态不可查。看 `page02/tab02-result.json` 核对旧页与回复损坏。看 `rotate01/evidence.json` 和同目录每轮的 `turn-*.json`、`verify-*.out` 查接班结果。用 `archive01/accepted.json` 核对受检源码的实际命令，`delivery.json` 关联检出、日志和指纹。材料只含本机合成实验。

## 接手中断的现场

[找到最后一次核对的材料](../project/REFUND_DESK.md#启动中断后从哪里继续) · [同一笔五个入口](../project/STAGE_CLOSEOUT.md#调查中断后能否原地接班) · [RPF-644](https://github.com/MyKr-YSteinsK/runproof/issues/533)

本机 `.local/rpf-644/rev-1-20261229/` 中，`sdk02/console.json` 是启动进度，`three-paths.json`、`two-pages.json` 和 `blocking.json` 分别记三种普通接手、两页交接与启动失败。准备阶段已有六格时看 `sdk01/receipt.json`。交件后断线的五组对照在 `page03/proof.json`，交付索引在 `delivery.json`。旧版超时和误报见 `.local/maintenance/2026-12-28-desk-start/checked.json`。

## 近似原件

[RPF-643](https://github.com/MyKr-YSteinsK/runproof/issues/532) · [采集前固定条件](https://github.com/MyKr-YSteinsK/runproof/issues/532#issuecomment-8154432576) · [交接与下载](../project/EVIDENCE_CHOICE.md#两人都说有原件) · [对照结果](../project/STAGE_CLOSEOUT.md#模型能看出区别也会在分不清时猜测)。用 `practice --contrast` 生成的三文件目录可整体复算。内置题库另可只交一份下载和独立指纹。原件相符与取件有依据分别看。

本机 `.local/rpf-643/rev-1-20261228/` 的 `frozen.json`、`verified-meter.json` 分别记录采集前的条件和逐题核账。`paid01` 至 `paid03` 各八次，`answers.json` 对应[随附答卷](../../integrations/openjiuwen/inquiry/offer_contrast_choices.json)。`sdk01/audit-worker.json` 对照了 36 次工具调用，`solo01/passed.json` 核对两端各七个文件。

`grid01/grid.json` 与 48 份分题记录对应中英文各 448 次下载。`focus04` 留下两版解释器的回归，`archive01/accepted.json` 留下提交后从干净目录运行的 17 条命令。查本机索引用 `README.md`，交付与检查见 `delivery.json` 和上方 Issue。原账和本机路径不要交给接收人。

## 现场交件

[RPF-642](https://github.com/MyKr-YSteinsK/runproof/issues/531) · [接手同一场](../project/REFUND_DESK.md#继续同一场调查) · [全路径核对](../project/REFUND_DESK.md#核对全部交件路径) · [对照结果](../project/STAGE_CLOSEOUT.md#同一笔换交件)。交接原案目录和一份过程记录，两份预期指纹分别核对。切勿交出正在使用的本机网址。

本机核验目录为 `.local/rpf-642/rev-1-20261228/`。`study01/` 可查三格与六格全路径汇总，`paired02/` 比较同一笔的预设来件和现场交件，`screen02/` 记录双标签页与下载，`soak01/` 留存 SDK 连续操作与另一目录复算结果。清单与入口见该目录的 `README.md` 和 `delivery.json`。

## 一次取件和交接

[RPF-641](https://github.com/MyKr-YSteinsK/runproof/issues/530) · [按登记找原件](../project/CLARIFY.md#已有归档登记) · [保管人和收件人分开运行](../../community/openjiuwen/EVIDENCE_REPLY.md#按登记取一份) · [九笔对照](../project/STAGE_CLOSEOUT.md#归档时多记一项能少读几份)。只给收件人原来件、对应回件和独立确认的摘要，保管人保留位置清单。本机核验目录为 `.local/rpf-641/rev-1-20261228/`。

[RPF-640](https://github.com/MyKr-YSteinsK/runproof/issues/529) · [先问哪一句](../project/CLARIFY.md) · [下载后复核](../project/CLARIFY.md#换人复核) · [提问端单文件协议](../../community/openjiuwen/EVIDENCE_REPLY.md#先问再取)。同版本源码接收完整 `desk` 和取件记录，另行确认两项摘要。原案登记、选件结果和业务结论分别核对。本机核验目录为 `.local/rpf-640/rev-1-20261228/`。

[RPF-639](https://github.com/MyKr-YSteinsK/runproof/issues/528) · [单张下载记录或整套复算](../project/EVIDENCE_CHOICE.md#换人复算) · [工具结果](../project/STAGE_CLOSEOUT.md#模型能帮助保管人找对原件吗) · [保管人接入](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)

随源码保留[固定题库](../../integrations/openjiuwen/inquiry/offer_cases.py)、[换序答卷](../../integrations/openjiuwen/inquiry/offer_choices.json)和[换请求答卷](../../integrations/openjiuwen/inquiry/offer_menu_choices.json)。每张下载记录只对应一题。按独立指纹复核，不能用练习里的选择替代另一笔的补件。原始实验和用量账本不随作品投递。

[复核补充](https://github.com/MyKr-YSteinsK/runproof/issues/528#issuecomment-8144681225)对应本机 `.local/rpf-639/same-menu-20261228/`。采集前的题目、答案、评分和工具分别在 `protocol.log`、`frozen.json` 和 `frozen-src/`。用 `model-audit.json` 核对 8 次新增请求、前 40 次的账本前缀和独立计分。`offline03/`、`fresh03/`、`sdk03/` 保留同版四个文件，`sdk03-sdk/worker.log` 记录框架调用。浏览器首轮下载的失败留在 `browser01.log`，修正后记录及换人复算见 `visual-03/` 和 `delivery.json`。

[最终受检版本与复核结果](https://github.com/MyKr-YSteinsK/runproof/issues/528#issuecomment-8146637770)对应同目录的 `try/README.md`（五份实操记录）、`grid-01/`（两种语言共 496 次实际下载）、`six-cell/`（六格复核）和 `soak-01/`（浏览器连续轮换）。`HUB-CHECK.md` 和 `hub-comparison.json` 对照五件上架资产的公开预览与同版源码。社区清单和可复制链接在 `.local/maintenance/2026-12-28-refund-relay-guide/` 的 `CONTRIBUTIONS.md` 和 `public-links.txt`。

[交班包复核用时](../project/REFUND_TRANSFER.md#两份进度从哪里分开)见 `.local/maintenance/2026-12-28-walk-recheck-time/`。用 `benchmark.json` 看七组新旧对照，`rejections.json` 看五种拒收原因，`checked/trace.json` 和 `checked/trace-fresh.json` 核对两种模式的工具输入和启动次数。交付记录见 `delivery.json`。

[按原单补件](../project/REFUND_RELAY.md#分开收发) · [12 条路径的处置](../project/STAGE_CLOSEOUT.md#补齐后还要看什么) · [受检提交与检查记录](https://github.com/MyKr-YSteinsK/runproof/issues/528#issuecomment-8143673712)。本机 `.local/rpf-639/rev-1-20261228/bridge-01/` 内的 `proof.json` 核对 90 条命令，`sdk-result.json` 对照 56 次工具调用和 108 个交接文件。`.local/maintenance/2026-12-28-refund-relay-guide/delivery.json` 保留手册修订前的误报、两种取件方式、异常对照和最终检查。

本机 `.local/rpf-639/rev-1-20261228/` 的 `frozen.json` 和 `frozen-src/` 对应采集前固定的内容。`model-check.json`、`graded.json` 记录逐题计分、用量与换件对照。`offline03/`、`offline-fresh/`、`sdk-practice03/` 分别是常规、逐次重启工具和 SDK 路径。`visual-03/` 有中英文下载记录，`soak-01/` 有自动轮换日志。`mobile-pack-02/proof.json` 保留七文件双目录验收，`delivery.json` 汇总本机与主线检查。不得用新的在线调用填补旧记录。

上轮两包直接比较见 `.local/maintenance/2026-12-28-compare-transfer-files/delivery.json`。`.local/maintenance/2026-12-28-evidence-offers/` 里的 `baseline.json`、`public-index.json` 和 `search.log` 分别对应同名文件基线、公开资产编号和检索复现。RPF-639 本机目录的 `scope-01/checks.json` 和 `suggestion.patch` 对应 [skillhub #421](https://github.com/openJiuwen-ai/skillhub/issues/421) 的本机试改，未提交外仓代码。

## 整份复查与交班

[RPF-638](https://github.com/MyKr-YSteinsK/runproof/issues/527) · [自己比较](../project/REFUND_RETURNS.md#一条命令复核两版) · [独立复算](../project/REFUND_RETURNS.md#交给另一个人) · [中断后继续](../project/REFUND_RETURNS.md#查询中断)

只接收来自可信渠道的整份指纹和未经改动的完整目录。以 `manifest.json` 校验目录，用 `case-1` 和可选的 `case-2` 复算 `versions`、`review` 和查看页。另一次出题的指纹不通用。合成原案可以含完整业务记录，只需助手查询时仍按来源单独交出五份材料。

本机 `.local/rpf-638/rev-1-20261227/` 中，`baseline-01` 记录分步成本，`boot-02` 与 `final-01` 核对新建、续查和接手，`series-02`、`mini-02` 对照逐步操作的原件和结论。`workflow-01` 保存六格、原生工具与 MCP 的实测，`repeat-02` 重新出题，`repeat-03` 沿用原题。独立复算看 `receiver-01`，拒收与恢复看 `tamper-03`、`break-02`。中英文界面看 `edge-06`，连续轮换看 `edge-05`。交付源码、测试与制品对应关系见 `delivery.json`。

## 复核助手交回的位置

[RPF-637](https://github.com/MyKr-YSteinsK/runproof/issues/526) · [只给五份查询材料](../project/REFUND_RETURNS.md#单独查一个来源) · [按来源接回](../project/REFUND_RETURNS.md#收件后找原步骤) · [接班人独立复算](../project/REFUND_RETURNS.md#换目录再查)

先保留原案、两版对照、位置清单和独立指纹。查询端保存原始回传文件和另传的 `receipt_sha256`。每个来源分别编号，收到一份只能确认那一份。接收人保留整个复核目录，另存 `review_sha256`。从同版本可信代码核对后再打开复核页。仅有页面、位置或汇总数字不能证明材料相符。

本机 `.local/rpf-637/rev-1-20261227/` 下，`before-01` 保留两批位置相同的对照。查原包和对应通道看 `reader-03` 与 `reader-04`，Windows 日志占用的失败看 `reader-01`、`reader-02`，恢复看 `reader-05`。`routes-02` 和 `short-02` 逐条检查原案、双方建议和清单外的处置。`controls-01` 记录 37 个拒收。`host-01` 使用上轮两份原始输出，`receiver-01` 在新目录重算并检查错件。`guide-02` 对照手册。交付源码与独立核验结果见 `delivery.json`。

## 一个文件交班

[RPF-636](https://github.com/MyKr-YSteinsK/runproof/issues/525) · [新目录接手](../project/REFUND_TRANSFER.md) · [同一场只传进度](../project/REFUND_TRANSFER.md#只传后续进度) · [请另一套程序只看一问](../project/REFUND_TRANSFER.md#只请外部程序看当前一步)

保留最初的原案、练习、记录和各自的指纹。给能看整场材料的接班人 `transfer.json` 和独立渠道的指纹。先用 `receive` 重建核验，再打开生成的 `resume.html`。保留每次更新后的文件和指纹。另收的答复只和对应问题配套，不会替人作答。

[两人分开查后对照](../project/REFUND_TRANSFER.md#两份进度从哪里分开)用 `refund_walk compare` 复算同一题的两份下载记录，保留两边的结论。原样例与首处分歧记录在本机 `.local/maintenance/2026-12-28-refund-handoff-fork/`，产品命令的验收凭证在 `.local/maintenance/2026-12-28-compare-refund-handoffs/delivery.json`。

若只收到两份包，用 `refund_walk compare-transfers` 和各自的指纹。它核对两个包的原件与进度，原案和练习相符时共用一次重建。直接收包的验收位于本机 `.local/maintenance/2026-12-28-compare-transfer-files/delivery.json`。

本机 `.local/rpf-636/rev-1-20261227/` 下，`before-01`、`series-01` 对照 16 份交件和恢复的原件。`opinion-01`、`host-01` 记录离线工作流和独立程序逐问回传。`edge-01`、`third-01` 保留同一笔手动查账和提议重发的两条路线。`edge-02` 是 16 份进度双语重存，`controls-02` 覆盖 30 组拒收。`red-resume-01.log` 与 `focus-02.log` 保留交付前页面被改动的修复前后结果。交付版复核看 `final-01`，其中 `接班练习.html` 可直接离线打开。`guide-02` 在干净目录执行手册中的五条命令。

## 接续一笔退款练习

[RPF-635](https://github.com/MyKr-YSteinsK/runproof/issues/524) · [自己查或请程序走一步](../project/REFUND_WALK.md) · [先验后开](../project/REFUND_WALK.md#接手同一份练习) · [定位原请求](../project/REFUND_WALK.md#找到刚处理的原请求)

保留完整原案、同一份练习目录、最后下载的 JSON 和三份单独核对的指纹。只有原案时可以重开练习，题号会变。只有下载记录时不能重建原案。练习目录含答案，只把 `questions.json` 和它的指纹给另一个程序。收到答复后用 `join` 生成独立练习。新建中断时沿用终端留下的原件，禁止盲目重跑。

本机 `.local/rpf-635/rev-1-20261227/` 下，`before-01` 记录开局对照，`recover-01` 保留中断后接手续查，`first-02` 从空目录新建三格，`workflow-01` 记录 openJiuwen 的六格接手与新建。独立程序的逐项对照见 `interop-01`，可达位置和全部动作见 `explore-01`，完成记录对应的 9 笔原案见 `selected-01`。工具重复调用的对照在 `time-05`。 `controls-02` 记录最后的 25 个反例与 5 个对照。`guide-01` 按手册用含中文和空格的路径新建与换人。`edge-05` 保存半小时轮换和 24 份下载，`edge-06` 对照空回执和读回失败。以同一 Issue 的验收记录定位交付版本、交接反例、浏览器和云端检查。

## 比较两版退款调查

[RPF-634](https://github.com/MyKr-YSteinsK/runproof/issues/523) · [一页看两版的建议](../project/REFUND_VERSIONS.md) · [独立复算](../project/REFUND_VERSIONS.md#换目录独立复核) · [按位置查询](../project/REFUND_VERSIONS.md#只给助手查询位置)

复核人保留完整原案、对照目录和分别取得的指纹。两边的原卷、补问、答案与原页面都在 `left`、`right` 下。未生成 `versions.json` 或复算被拒时，不采用页面上的结论。位置编号随来源和对照版本解释，才知道指的是哪一笔。

本机 `.local/rpf-634/rev-1-20261227/` 下，`before-01` 保存逐组初始对照，`pairs-01` 覆盖 144 组、互换、同一副本和两种出题方式，`short-01` 区分主动停手、猜测与错误读取。开发期间的页面随版保留，换目录核验记录见 `controls-01`。独立示例与原包在 `comparison-02`，本机标准输入输出和 openJiuwen 工具的逐项记录在 `mcp-02`、`native-01`。提交版本的命令、浏览器和两类云端检查见同一 Issue 的验收记录。

## 改变调查顺序后接续

[RPF-633](https://github.com/MyKr-YSteinsK/runproof/issues/522) · [只试一条规则](../project/REFUND_TRIAL.md#空回执能说明退款失败吗) · [收下一轮答卷](../project/REFUND_TRIAL.md#调查顺序变了怎样接着问) · [改序对照](../project/STAGE_CLOSEOUT.md#改了调查顺序以后)

复核人保存完整原案、最新补问目录和两项独立指纹。原卷在 `base`，给答题人只发当前轮的 `questions.json`，另交题目指纹。用 `supplement --check` 从原件重建。恢复时用 `--from` 指定上次记录，不要从未答样例重新发题。

本机目录 `.local/rpf-633/rev-1-20261227/` 下，`every-route-04` 逐步核对三套规则和两种发题法，`same-initial.json` 对照旧卷。独立程序和 SDK 的分轮回件见 `whole-02`、`whole-03`、`sdk-01`、`sdk-02`。页面和命令随开发迭代，按交付回执中指定的版本取件。错轮与缺件对照见 `negative-01`，同一张题单交回不同答卷的对照见 `sibling-01` 和 `sibling-02`。用 `delivery.json` 找本次可直接复核的结果和各次检查。

## 换版后重测所有已知问题

[RPF-632](https://github.com/MyKr-YSteinsK/runproof/issues/521) · [从原案开始](../project/REFUND_TRIAL.md) · [重发建议会走到几次](../project/STAGE_CLOSEOUT.md#旧规则都同意的步骤也会出错) · [独立答题](../../community/openjiuwen/examples/refund_trial.mjs)

本机 `.local/rpf-632/rev-1-20261227/` 下，`baseline-01/` 固定原记录，`project-02/` 比较逐步发题和归组发题。两次都从原材料推演 144 组。独立 Node 与 openJiuwen 的答卷见 `independent-01/`、`sdk-01/`。先问回执、只停手、冲突与错误提议见 `controls-02/`、`controls-03/`。按手册走三种答题方式和另一目录复核见 `guide-01/`、`transfer-01/`。核对一轮结果时使用该轮原目录、另存的原案和结果指纹。同一条件下重新发卷仍会使用新题号。

## 两次问答和单步复测

[核对原案和双方材料](../project/REFUND_CONTRAST.md#核对已经收到的两份问答) · [固定交件和固定程序](../project/STAGE_CLOSEOUT.md#固定交件再固定程序)。保留双方各自的完整问答及独立指纹、交件原件、原案、对照目录和对照指纹。只给答题程序单独的问题与指纹，核对答复时另存回复和对应指纹。

本机 `.local/rpf-631/rev-1-20261227/` 下，`baseline-01/` 和 `baseline-pairs.json` 留存两类原始对照，`study-01/` 是干净目录完整复算，`archive-01/` 复查已存 SDK 与外部程序记录。交付后以 `delivery.json` 定位实际页面、逐次核验、失败对照、产品和发行检查。

## 退款补问和每步输入

[RPF-630](https://github.com/MyKr-YSteinsK/runproof/issues/519) · [交给另一人复核](../project/REFUND_CONSULT.md#交给另一人复核) · [144 组对照](../project/STAGE_CLOSEOUT.md#程序能否自己问对人)。保留原 `case`、`consultation` 整目录和各自独立指纹。自带材料另留初始文件、实际收到的原件和交件顺序。逐步交接的 `private.json` 与其摘要留给宿主。只向答题程序交 `prompt.json` 与问题指纹。

本机 `.local/rpf-630/rev-1-20261227/` 下，`conditions.json` 和 `predeclared.json` 固定条件与预期收件数。`cases-01/` 复用原三格与六格，`comparison-02/` 留存 489 次独立作答，`sdk-observed-01/` 可核对工具输入与执行记录，`timing-01/` 保存同案两种传递过程。交付后以 `delivery.json` 核对检查、失败记录和源码提交。

## 退款错件与后续补交

[RPF-629](https://github.com/MyKr-YSteinsK/runproof/issues/518) · [接手与复核](../project/REFUND_RELAY.md) · [同场对照](../project/STAGE_CLOSEOUT.md#收错原件后接着查)。保留原 `case` 目录和独立指纹。练习另留 `request`、`reply`、`relay` 三个目录和 `relay_sha256`。自行收件的要保留每批散件、按单答复、先前收件页与原登记。

本机 `.local/rpf-629/rev-1-20261227/` 下，`baseline-02/` 是第三批被拒的原对照，`conditions.json`、`old-comparison.json`、`new-comparison-02.json` 可核对同一组来件。`study-01/` 保存新六格与两种接手方式，`sdk-observe-01/` 核对六笔工具调用，`metrics-six-01/` 记录选件对照。`edge-04/` 的实际下载可与 `stock-01/` 保管端和复核端比较。交付后先读 `delivery.json`。

## 逐步调查和外部答复

[RPF-628](https://github.com/MyKr-YSteinsK/runproof/issues/517) · [逐步调查](../project/INQUIRY_PRACTICE.md) · [对照](../project/STAGE_CLOSEOUT.md#下一次只读查询有什么价值) · [已锁定的两组模型记录](../../integrations/openjiuwen/inquiry/indexed.json)

本机 `.local/rpf-628/rev-1-20261227/` 下，`baseline-01/` 是分组与原工单，`sdk-02/` 留有固定回复工具轨迹，`external-03/` 保存独立示例的逐轮输入输出。`edge-05/` 是页面和真实下载，`edge-06/` 与 `raw-01/` 交叉复算 1,408 条路线。`server-01.log`、`paired-sockets-01/` 和 `server-fixed/` 分别保留本机测试初次断连、原提交对照和修正后的复跑。检查最终版本、原件清单和远端结果用本轮 `delivery.json` 与 Issue。

## 四笔配置混收

[RPF-627](https://github.com/MyKr-YSteinsK/runproof/issues/516) · [重新操作](../project/CONFIG_INBOX.md) · [两批对照](../project/STAGE_CLOSEOUT.md#四笔请求和五份来件)。练习交接 `received` 整目录和另行核对的报告指纹。自己选件时保留原场清单、保管人登记、两批原始字节及接续工单，按照原来件顺序复核。

本机 `.local/rpf-627/rev-1-20261227/` 下，`baseline-01/` 留存单笔对照，`matrix-01/` 是 24 种顺序、两批及异常对照，`cross-02/` 是四组 SDK 执行与另一解释器复算，`sdk-04/` 是独立练习，`guest-01/` 是七文件工具，`edge-04/` 记录窄屏和实际下载。`isolated-01/` 复核暂存源码和操作命令。`delivery.json` 登记本机验证、实际检出、同次制品和保全。

## 补查配置回执

[RPF-626](https://github.com/MyKr-YSteinsK/runproof/issues/515) · [收件与独立复核](../project/CONFIG_SAVE_CASE.md#接手缺回执的工单) · [原件对照](../project/STAGE_CLOSEOUT.md#补到回执后还要查什么)。保留十份原场文件、保管人另交的快照与新工单。分别核对原场清单、补件和新工单的独立指纹。工单里的采集摘要不足以比较同一版本的内容。

本机 `.local/rpf-626/rev-1-20261227/` 下，`baseline-01/` 保留旧工单及对照，`matrix-02/` 以原件核对 16 种组合和批量交接，`historical-01/` 记录 84 条旧命令重算。`native-01/` 是四场脚本 SDK 调查及跨场错件，`edge-03/` 是中英文桌面收件和实际下载，`isolated-01/` 在独立目录核对终端操作与下载件。`delivery.json` 登记本机复核、实际检出、制品和保全。

## 一笔保存和后来的版本

[RPF-625](https://github.com/MyKr-YSteinsK/runproof/issues/514) · [第一次运行与换人复算](../project/CONFIG_SAVE_CASE.md) · [八组对照](../project/STAGE_CLOSEOUT.md#原请求和第-3-版)。保留完整 `case/` 和独立取得的 `case.json` 指纹。网页另用三件合成原件及 `handoff.txt` 指纹。两种练习不能互换。

本机 `.local/rpf-625/rev-1-20261227/` 下，`baseline-01/` 固定原输出和 19 例输入。历史来源为 RPF-259 已登记的 RPF-256 至 258 原件，另两组来自 RPF-298 的 `acceptance.json`。`comparison-01/` 和 `replay-01/` 核对两组及新旧解释。`isolated-01/` 保存干净源码的八例与两套 Python 复核，`native-01/` 保存四场 SDK 调查。`edge-02/` 记录实际下载、换人载入、错件和窄屏。`delivery.json` 汇总命令日志、主线检出、制品和保全。

## 其他项目的原件和补件单

[RPF-624](https://github.com/MyKr-YSteinsK/runproof/issues/513) · [保管人核对](../../community/openjiuwen/EVIDENCE_REPLY.md) · [96 组选件与 24 组到件顺序](../project/STAGE_CLOSEOUT.md#保管人按单补件)。另存各张请求、对应的 `issued[].reference`、上批原件及核对目录、回件目录与各自的 `reply_sha256`。只凭最终报告无法追溯按哪张单交付。候选清单与本地复核结果留给保管人。

本机 `.local/rpf-624/rev-1-20261227/` 下，`baseline-01/` 复现三次重复来件占满五批，`study-01.json` 记录选件和迟到对照，`native-01/` 保留两类原件、六次 SDK 运行及另目录复算，`controls-01/` 包含原样重试三次后仍能补回回执的对照，`tutorial-01/` 实跑手册四段命令。原件、交付批次和命令记录分开保留。

[RPF-623](https://github.com/MyKr-YSteinsK/runproof/issues/512) · [用自己的登记接入](../../community/openjiuwen/EVIDENCE_HANDOVER.md#接自己的项目) · [从原件复算](../../community/openjiuwen/EVIDENCE_HANDOVER.md#独立复算)。保留原登记、选中的行名、各批文件及给定的次序、`handover/` 目录和独立取得的两枚指纹。`report.json` 记录每批进度，`request-*.json` 按保管人拆分，`index.html` 供核对后查看。只有核对记录时无法找回丢失的原件。

本机 `.local/rpf-623/rev-1-20261227/` 下，`baseline-01/` 比较声明与实收，`matrix-01/` 保留 144 组输入与逐步对照，`sdk-control-01/` 检查原有三条插件路径与边界大小，`refusals-01/` 保留改件和拒绝路径。`delivery.json` 索引本轮交接示例、干净目录实跑、命令、版本、保全和两套远端结果。

## 一笔退款的整份调查

[RPF-622](https://github.com/MyKr-YSteinsK/runproof/issues/511) · [运行和换人复核](../project/REFUND_CASE.md) · [错误对照](../project/STAGE_CLOSEOUT.md#从同一场超时查到原行)。保留原运行、原场指纹、所选格名和接手时另取的文件。只交接 `case/` 和单独保管的 `case_sha256`。`source/` 含整场原件，`missing/`、`other/`、`matched/` 保存三组收件条件，有回执时才有 `finance/`。SDK 审计和日志留在发送方。

本机 `.local/rpf-622/rev-1-20261227/` 下，`baseline/` 保存两种原格式的对照，`tutorial-01/` 按手册走查。`native-02/`、`reference-02/` 保存实跑原场与首次交接。收件页修正后用相同原场重建，最终示例在 `resend-01/received/.local/rpf-128-129/native/case/index.html` 和同级的 `reference/case/index.html`，`resend-01/guest/` 换目录复算。`reference-03/` 另从最终代码新建三格。

`matrix-01/`、`matrix-02/`、`matrix-04/` 分别在修正下载前、修正首页后和修正收件页后复用同样的 15 格。`matrix-03/` 是开发期语法错误记录。`refusals-02/` 验证拒收和错件，`walk-02/summary.json` 记录首页及收件页下载。`rotate-02/` 是含下载的首页轮换长测。`delivery.json` 汇总命令、浏览器检查、保全、实际检出与制品。

## 一次补问与原始附件

[RPF-621](https://github.com/MyKr-YSteinsK/runproof/issues/510) · [收件和换人复算](../project/REFUND_COLLECTION.md) · [96 组合成交件](../project/STAGE_CLOSEOUT.md#一次补问能收齐多少份原件)。保留原会话、交班原话、每一行发起登记、按次序收到的全部文件、两轮 `collection/` 和独立留存的指纹。目录里只复制已核对相符的原件。错交和多交的文件也须另存。浏览器选中的附件留在本机，不生成两轮交接。

本机 `.local/rpf-621/rev-1-20261227/` 下，`baseline/` 留存单件核对，`smoke-02/received/.local/mixed/collection/index.html` 是五件混放练习。`native-02/` 从暂存内容实调并将收到的工单用于财务复核。`grid.txt` 固定题面，`portable-02`、`portable-03` 分别与 `agent-01`、`agent-02` 对照。`replay-01` 独立重算，`negative-01` 核对拒收原因。`tutorial-01` 按手册原命令验收，`visual-02` 留存双语离线页。`delivery.json` 汇总命令、实际检出、制品及保全。

## 原退款与整份财务交接

[RPF-620](https://github.com/MyKr-YSteinsK/runproof/issues/509) · [操作和复核](../project/REFUND_TRACE.md) · [三种核对范围](../project/STAGE_CLOSEOUT.md#三份材料共同用错回执)。保留原会话、独立的发起记录、原范围、整份 `trace/` 和另存的 `trace_sha256`。接收外部合并交接时，还要保留合并前后的四枚指纹。取出 `trace/received/` 即可独立核验两边历史。只有练习才使用对照笔数。

本机 `.local/rpf-620/rev-1-20261227/` 里的 `baseline/` 保留四组拆件对照。`native-01/received/.local/agent/trace/index.html` 从原工单核对第 2 笔，`native-02` 从另一场的事件指纹核对第 1 笔。`replay-01` 是异目录接手。`grid.json` 固定预期，`sweep-1` 和 `sweep-2` 各 26 组。`negative-01` 记录 29 组拒收及原因。`tutorial-01` 留存按教程逐条运行的程序和核验材料。`delivery.json` 汇总实际命令、检出、制品与保全。

## 两人分开收到的原件

[RPF-619](https://github.com/MyKr-YSteinsK/runproof/issues/508) · [普通 Python 操作](../../community/openjiuwen/REFUND_COMBINED.md) · [SDK 入口](RUNBOOK.md#合并核对两份交接) · [49 组对照](../project/STAGE_CLOSEOUT.md#两人分开收件后才发现的错配)。保留完整的 `combined/` 及独立取得的起点、甲方原进度、乙方原进度、合并结果四枚指纹。只把 `progress/` 交给旧版收件工具可以续查，若要知道乙方当时看到什么，须保留两边原件。

本机 `.local/rpf-619/rev-1-20261227/` 内，`baseline/` 复现拆包前后与漏掉的来源，`grid.json` 是先列出的预期。`one-01/source/.local/trial-3-4/combined/index.html` 合起来才发现两版都记反。`two-01` 和 `three-01` 是其余配对。`replay-01` 保存 49 组异目录复核，`compat-old-01` 核对旧工具和七种记录关系。`rejected-02` 保留 29 组拒收，首次检查把缺流水的错误原因预期写成目录缺件，原输出保留在 `rejected-01`。`key-01.log` 记录回车字符对照。`delivery.json` 保留命令、校验和实际检出。

## 分次补交退款原件

[RPF-618](https://github.com/MyKr-YSteinsK/runproof/issues/507) · [练习与换人复核](../../community/openjiuwen/REFUND_PROGRESS.md) · [SDK 入口](RUNBOOK.md#从缺件调查继续) · [对照与限制](../project/STAGE_CLOSEOUT.md#原件收齐后还差一分)。发出 `progress/`，保留原件。另存起点 `start_sha256`、最新进度 `progress_sha256` 和来源。`step-00/` 是原调查。后续各步仍可按下面的三项指纹单独复算。

本机 `.local/rpf-618/rev-1-20261227/` 下 `baseline/` 复现误用另一份审批，`controls.json` 记录预期。`hold-01`、`clean-01` 各看 `source/.local/series-pcj/3/progress/index.html` 对照相差 1 分与刚好等额。`partners-01` 用 `source/.local/series-swap-only/1/progress/index.html` 查两表同错。对应的 `replay-*-01` 是独立接手结果。`rejected-01` 保留错误输入与退出码。`native-02` 核对实际命令入口，`visual-02` 是浏览器窄屏与桌面检查。交付身份与检查见 `delivery.json`。

## 财务流水与导出时点

[RPF-617](https://github.com/MyKr-YSteinsK/runproof/issues/506) · [交件、复算与格式](../../community/openjiuwen/REFUND_CUTOFF.md) · [SDK 入口](RUNBOOK.md#核对导出时的财务流水) · [结果与限制](../project/STAGE_CLOSEOUT.md#旧表少一笔该查谁)。先分别核对原调查 `report_sha256`、财务流水 `journal_sha256` 和本次交接 `audit_sha256`。保留整份 `audit/`。原调查在 `registered/`，财务方的原始字节在 `journal.json`。缺流水时只保留预期指纹，待补齐再另建目录。

本机 `.local/rpf-617/rev-1-20261227/` 下，`baseline.json` 是原始反例，`preregistered.json` 记录预期。`batch-02`、`batch-03` 分别为普通 Python 和 openJiuwen 对照。后者 `source/.local/results/` 下可打开 `later`、`omission`、`swap` 或 `limit` 的 `index.html`。`replay-01` 保留 14 组复算和六个拒绝案例。SDK 运行、命令退出码与 CI 身份另见 `delivery.json`。首次准备 `native-01` 因换行字节不同在启动前停止，随后按 Git 导出原方式复核。

## 交班补问与选单

[RPF-616](https://github.com/MyKr-YSteinsK/runproof/issues/505) · [网页、终端与接收人核对](../project/REFUND_QUESTION.md) · [40 题结果及 961 组交叉核对](../project/STAGE_CLOSEOUT.md#同一句交班话会指向哪笔退款)。原工单 `ticket.json`、这一次的核对记录 `answer.json` 和整场私有目录 `directory.json` 各有自己的指纹。另存原话和发起记录，不把财务表当作发起记录。选单对照 `study.json` 用 `check-study` 复算。

本机 `.local/rpf-616/rev-1-20261227/` 下，`baseline.json` 保留错号对照，`controls/design.json` 和 `controls/answers.json` 固定题目与答复。`trial-01` 因最后一组误选第 31 笔而未通过。`trial-04` 与 `trial-native-03` 为交付代码的两次对照，各自的 `received/.local/referrals/index.html` 和 `study.json` 成对保存。`cross-02` 保留有序配对，`replay-02` 保留手册命令、另一目录复算和重算指纹后拒绝的反例。交付与远端检查见 `delivery.json`。

## 整场退款交接

[RPF-615](https://github.com/MyKr-YSteinsK/runproof/issues/504) · [三笔交接](../project/REFUND_BATCH.md) · [独立复算](../project/REFUND_BATCH.md#换人复算整批)。保留会话原件与清单指纹、独立取得的核对条件、每笔的工单与登记表和报告指纹、整批指纹。`handoff/batch.json` 按原请求列出结果，`turn-02/` 是原会话第 2 笔。未收到的请求没有子目录。接收时核对整份 `handoff` 后再打开总览。

本机 `.local/rpf-615/rev-1-20261227/` 下有以下记录。

| 文件 | 可核对的事实 |
| --- | --- |
| `native-01/results.json` · `frozen-check/result.json` | 5 批实际调用、原单兼容、拒绝记录及最终代码复算。 |
| `guide-01/verified.json` · `guide-01/output-check.json` | 手册命令、额外一批实际调用和收件端的可见输出。`guide-01/receiver/.local/delivered/index.html` 是三笔接手页。 |
| `complete-02/result.json` · `complete-02/handoff.json` | 31 笔全部收件的普通 Python 对照。`complete-02/receiver/.local/received/index.html` 是全量接手页。 |
| `delivery.json` | 交付提交、两项检查和同次制品。 |

## 从两张表查回原退款

[RPF-614](https://github.com/MyKr-YSteinsK/runproof/issues/503) · [原工单接手](../project/REFUND_ORIGIN.md#不记得第几笔时怎么接手) · [登记两份原表](../../community/openjiuwen/REFUND_REVIEW.md#由已有的导出程序登记原件)。分别保管会话清单、原工单、登记表的指纹。复算单份交接还要保留归属记录和财务报告的指纹。`.local/rpf-614/rev-1-20261227/` 下，`native-01/lookup.json` 记录 31 笔的逐笔定位，`native-01/results.json` 汇总 7 组对照，`native-01/receiver/.local/disputed/handoff/index.html` 可查看错用的三行。`guide-01/verified.json` 对应文档演练，`delivery.json` 记录提交和检查。

[RPF-613](https://github.com/MyKr-YSteinsK/runproof/issues/502) · [从新会话开始](../project/REFUND_ORIGIN.md) · [接收方复算](../project/REFUND_ORIGIN.md#换一个目录独立核对)。原会话清单、审计和全部轮次另存。`handoff/link.json` 中的 `decision` 是当时决定，`after_close` 是事后回执，`statements` 是每组调查。`ledger-1/` 和可选的 `ledger-2/` 存原表、登记表、报告和各自的页面。合看时以重新核对过的 `handoff/index.html` 为入口。

本机 `.local/rpf-613/rev-1-20261227/` 下，`native-01/native-verified.json` 记录新会话交接和反例。`external-02/` 是从已有合成材料接收两份独立调查的结果。`recheck-stable-01/results.json` 复核上一阶段的 31 份财务报告。`delivery.json` 登记命令、提交和远端检查。对应的基线在 `.local/rpf-612/rev-1-20261227/link-probe-2/comparison.json`。

运行指南另测一批，`guide-02/acceptance.json` 记录三个步骤及接收方的 23 个文件。第一次启动测试终端时少传了 `PATHEXT`，未产生任何业务轮次，保留了 `guide-01/reconciled.json` 和 `shell-controls/`。`guide-02/first-two.out` 中的终端表格省略了长行末列，`render-rows.out` 用已保存的同一份结果完整输出字段，没有重发退款。

## 两版退款账本

[连续调查](RUNBOOK.md#连续核对两版退款账本)第 3 轮的 `turn-03/proof/` 含登记表、收到的原件、`report.json` 和 `index.html`。第 4 轮缺旧表，第 5 轮补齐，保留两份报告。补件后 `run.json` 中的 `prior_report_sha256` 指向前一份报告。按[七个文件的复算步骤](../../community/openjiuwen/REFUND_REVIEW.md#交给另一人复算)先核对，再查看网页中的行号和差额。预期指纹要与原件分开保全。

报告 `trace` 列出工具、输入摘要和结果，`assessment` 列出本次发现、缺件和无法比较的原因。命令退出 2 说明确有待查事项。确认运行方式时另查同级的 `run.json`、整场的 `session.json` 及 `framework/sdk/audit.json`。[实测范围](../project/STAGE_CLOSEOUT.md#两版退款账本与独立插件) · [本轮交付](https://github.com/MyKr-YSteinsK/runproof/issues/501)

## 从库存超时原请求找回回执

[RPF-611](https://github.com/MyKr-YSteinsK/runproof/issues/500) · [合成业务库结果](../project/STAGE_CLOSEOUT.md#rpf-611-库存请求超时后的只读取证) · [独立复跑](RUNBOOK.md#复跑库存超时后的只读补查)。本机 `.local/rpf-611/rev-1-20261227/` 下，`baseline/observed.json` 保存旧入口及同库存基线，`acceptance.json` 保存原件清单、实际命令和退出码，`delivery.json` 汇总提交、GitHub 检查和保全记录。

[库存候选站点只读取证](../project/STOCK_SITE_ACCEPTANCE.md)的本机记录在 `.local/maintenance/2026-12-27-stock-site-readback/`。`source-index.json` 和 `ct-spec-index.json` 登记官方引用和文件指纹，`comparison-3.11.json` 与 `comparison-3.12.json` 保存对照及原核验器命令，`delivery.json` 汇总交付。

## 库存预留的两种终态解释

[RPF-610](https://github.com/MyKr-YSteinsK/runproof/issues/499) · [两组 SQLite 对照](../project/STAGE_CLOSEOUT.md#rpf-610-可用库存相同的两种原因) · [普通 Python 复跑](RUNBOOK.md#复跑库存预留对照)。本机 `.local/rpf-610/` 的 `baseline/result.json` 保留终态误判对照，`verify-clean.json` 保存从提交提取源码后的命令、退出码和原件清单，`delivery.json` 汇总交付。

[ERPNext 只读取证复核](../project/STOCK_READBACK_REVIEW.md)的本机证据在 `.local/maintenance/2026-12-26-stock-source-assessment/`。`source-index.json` 登记固定提交、文件、Git 对象和 SHA-256，`assessment.json` 保存 10 组模拟读回及四次核验结果，`replay-02/` 保存合成原件和反例，`delivery.json` 汇总交付。

## 复核错例和配置冲突

[跨终端接收配置调查](../project/STAGE_CLOSEOUT.md#在另一套终端接收配置调查)的本机证据在 `.local/maintenance/2026-12-26-portable-handoff/`。从 `baseline.json` 可查 Bash 上的原命令失败及普通 Python 复算，从 `browser.log` 可查新命令与文件指纹，`delivery.json` 汇总交付。

[从错例到原工单](../project/INVESTIGATION.md#从错例找到原工单) · [连续核对](RUNBOOK.md#连续核对同一笔配置保存) · [实测与判断](../project/STAGE_CLOSEOUT.md#从模型错例到跨业务交接)。本机 `.local/maintenance/2026-12-26-request-conflict/` 下，`before.json` 与 `after.json` 是八组快照对照，`revisions-before/` 和 `revisions-after/` 保存修订结果，`replay/commands.json` 可查每次实验导出、复核和跨业务交接，`browser2.log` 记录网页下载与关停服务后的复算，`delivery.json` 汇总交付。

## 退款超时六格

[先看 C 格](../project/COMPETITION_REHEARSAL.md#从源码复现) · [接收目录及独立指纹](RUNBOOK.md#接收和核对六格目录) · [现场复核结果](../project/STAGE_CLOSEOUT.md#从干净源码核对六格退款)。本机 `.local/maintenance/2026-12-26-first-refund-check/` 的 `six.json` 和 `rehearse-final.json` 指向两次运行，`verification-trials.json` 保存 10 次接收对照，`edge.json` 记录桌面浏览器验证，`delivery.json` 汇总交付。

同目录下的 `joint/joint-checks.json` 保存[联合核对](RUNBOOK.md#核对两种已保存的业务场景)的 12 次命令、退出码、诊断与输入清单。配置样本沿用 [RPF-299](https://github.com/MyKr-YSteinsK/runproof/issues/188) 的两套已保存材料。

## 跨包对账与补查

两位保管人从同一旧工单修订时，按[分支收件](../project/SHIFT_HANDOFF.md#同一工单收到两份修订)核对已收版、冲突指纹及其原件。[阶段观察](../project/STAGE_CLOSEOUT.md#两位保管人分别修订同一工单)。本机验收与运行身份见 `.local/maintenance/2026-12-26-shift-revision-conflict/delivery.json`。

分人补件对照涵盖退款回执、已登记导出及两种错件。[按条取回和转交](../project/SHIFT_HANDOFF.md#分别向保管人索取材料) · [阶段观察](../project/STAGE_CLOSEOUT.md#账务回执与登记原件分人保管)。本机复核见 `.local/maintenance/2026-12-26-shift-custodian-notes/delivery.json`。

首次接收两套保存的合成材料，两端均可从核对结论追到原包或补件包的待查依据。[逐笔核对](../project/SHIFT_HANDOFF.md#从复核结果追到一笔待办) · [观察结果](../project/STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)。本机完整回执在 `.local/maintenance/2026-12-26-shift-hold-trace/delivery.json`。

[RPF-609 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/498) 的旧进度是原批次、索取单、旧补件包及旧核对记录。按独立保存的旧记录指纹重算后，再登记本班到件。最终补件包和核对记录沿用满包补件格式。[接续命令与错件处理](../project/SHIFT_HANDOFF.md#从上一班的补件包继续收件)。本机的验证材料与编排记录汇总在 `.local/rpf-609/delivery.json`。

同名文件和缺少旧件的本机对照见 `.local/maintenance/2026-12-26-shift-resume-inputs/delivery.json`。对照分别检查旧核对记录、旧补件包和新到工单，最终记录可用未变更的核验命令独立复算。

[RPF-608 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/497) 的满包补件需要保存四个文件。原包、索取单、补件包和两包核对记录用同一条 `split-evidence --verify` 命令核对。原包与补件包另可用于上游对账。位置 `1.7` 是原包第 7 份，`2.1` 是补件包第 1 份。[复跑命令](../project/SHIFT_HANDOFF.md#原包满了以后分包交接)。本机验收与实际运行身份汇总在 `.local/rpf-608/delivery.json`。

[RPF-607 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/496) 接续补件与换班核对。收到 `runproof-request-*.json` 时，用原交接包、索取单可信指纹和回传修订核对。[补件步骤](../project/SHIFT_HANDOFF.md#按笔索取证据与核对补件)。收到 `runproof-history-*.json` 时，找回该记录指向的两份对账、相应上游清单和各自交接包，用 [compare-coverage](../project/SHIFT_HANDOFF.md#对照两次跨包对账)复算。测试含同额错单、待查数量相同但换了名单，以及新清单缩小后旧冲突仍保留。

本机 `.local/rpf-607/implementation/clean-check.json` 保存独立源码目录的 9 条核验命令、返回结果和原件指纹。`edge-2.log` 对应英文网页导出与离线复算，`regression.log` 和 `web-tests.log` 保存回归。`.local/rpf-607/zh-final/` 保留中文窄屏补件和回执号冲突。最终检查身份和公开回执见 `.local/rpf-607/delivery.json`。

[RPF-606 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/495) · [操作指南](../project/SHIFT_HANDOFF.md#查漏单和跨包冲突) · [阶段结论](../project/STAGE_CLOSEOUT.md#2026-12-24-跨包对账与警示补查)。原会话、上游清单、工单清单、交接包和结果文件的指纹各自保留。

| 手里的文件或问题 | 从哪里复核 |
| --- | --- |
| 上游清单 `roster.json` | 用[原始输入重建](../project/SHIFT_HANDOFF.md#从原件核对两包)。分包练习的清单 SHA-256 为 `af52d636d96ed2d69b92e0aedb966a98066d72d92338cdd5f4b80973330f5830`。其他输入须另取可信指纹。 |
| `runproof-coverage-*.json` | 另需上游清单、每个交接包和对应指纹。按页面提供的顺序运行 `demo.shift reconcile` 并带上 `--verify`。核对 `record_matches`、`covered`、`missing` 和 `pending`。[同版本替换、未知缺件和修订](../../ci/test_shift_roster.py)。 |
| `runproof-audit-*.json` | 另需交接包和两枚指纹。[复核补查](../project/SHIFT_HANDOFF.md#用命令行核对补查)用同一模式和 `--verify`。十笔练习包 SHA-256 为 `280752750139697978b673b0aa4ef2dc069e1739725ef93310709de39ec1925b`。[单份差额、三件排列与预算上限](../../ci/test_shift_followup.py)。 |
| 本机原始核验 | `.local/rpf-606/` 下先看 `delivery.json`。核对 99 份上游原件与同额替换见 `phase8/retained-d2fa144edaac4fb4212ba36dc4aa21b9e7163131.json`，逐轮与整次计时见 `phase1/benchmark.json`。SDK 与普通 Python 的 12 次对照见 `phase9/sdk-confirm/receipt.json`。 |
| 本机交接与失败对照 | 同目录的 `phase7/import-verified/` 和 `phase7/follow-verified/` 保留两种语言的操作记录与下载件。独立目录 33 条命令见 `phase8/complete/commands.json`，手册命令见 `phase6/checked-commands.json`。一次 Edge 退出超时保留在 `phase5/checkout-integrated.log`，对照 `checkout-first-alone.log`、`checkout-integrated-recheck.log`。 |
| 本机混合测试 | `phase9/nearby-all.py` 使用固定种子 606 生成 650 组。对照 `phase9/mixed-all.json` 和 `phase9/mixed-delivered.json`。两条失败用例见 `phase9/control-extra.log`，修复后见 `phase9/inquiry-fixed.log`。`phase9/held-ui/browser.json` 记录同号的 45 元与 5 元回执、重复行和登记指纹差异。 |
| 本机焦点与原字段 | 650 组中的末例保存在 `phase9/mixed-delivered.json`。同一组 40 元与 5 元的回执，比较 `phase9/gap-control/`、`phase9/gap-web/`、`phase9/gap-delivered/` 下的 `jump.png` 和 `browser.json`。分别为修改前、修改后英文与中文视口。汇总指纹见 `local-acceptance.json`。 |

## 多笔交接与答卷

[RPF-605 rev-1 与交付回执](https://github.com/MyKr-YSteinsK/runproof/issues/494) · [从工单到交接包](../project/SHIFT_HANDOFF.md) · [阶段结论](../project/STAGE_CLOSEOUT.md#2026-12-24-多笔交接与独立复核)。清单、交接包和核对表各自有独立指纹，不能互换。核对新材料时用交班人另行提供的指纹。

| 复查项目 | 对照与证据入口 |
| --- | --- |
| 可重复样例 | 按[普通 Python 命令](../project/SHIFT_HANDOFF.md#用普通-python-重算)运行。示例清单 SHA-256 为 `4b6279294e3afd28e28dc57e91698efeb43640cee92b0b00cf003c1edbd3f20d`，完整交接包为 `3ac08a29338a09a6110ee72f2effc623df069ef53f922938e38fcb7680029a17`。 |
| 独立核对人 | [核对表](../project/SHIFT_HANDOFF.md#独立填表)只给可用记录和代号。准许多次保存本人草稿，交回同批答卷。查看[漏引、错引、旧答卷、重发与处置控制](../../ci/test_shift_review.py)。 |
| 先后顺序和相同副本 | [成组回归](../../ci/test_shift_matrix.py)覆盖 22 种题面的两两组合，两种编号和两个输入方向共 924 组，加 24 组三份排列与 3 组重复行。另查[错放读回、修订分支与清单范围](../../ci/test_shift.py)。 |
| 本机限定 | 忽略区 `.local/rpf-605/`。先看 `delivery.json`。网页文件逐份还原与选中项指纹见 `phase5/files-verified/browser.json`，两端答卷与草稿见 `phase5/two-verified/browser.json`。组合检查见 `phase6/invariants-2.log`，产品回归日志见 `phase7/`。新目录 25 条命令和退出码见 `phase8/fresh2/receipt.json`，工具逐项对照见 `phase8/verify-sdk.json`。移除首项时的指纹错配见 `phase9/old-source.log`，修复对照见 `phase9/checkout-verified.log`。`local-acceptance.json` 汇总日志摘要。 |

## 主动调查与交接

[调查单与实验复算](../project/INVESTIGATION.md) · [RPF-604 rev-1 与交付回执](https://github.com/MyKr-YSteinsK/runproof/issues/493)。先核对工单文件与另行取得的 SHA-256。退出 2 仍需人工，退出 3 拒绝采用。若手上另有退款目录或配置保存快照，再对照上游原件。切勿用后来取得的结果改写当时的判断。

| 材料 | 如何验收 |
| --- | --- |
| [首轮 44 笔](../../integrations/openjiuwen/inquiry/comparison.json)及[同题 22 对](../../integrations/openjiuwen/inquiry/indexed.json) | 用普通 Python 运行两种 `demo.compare_inquiries check`。确认完整存档指纹再重建逐次输入和结论。原始提议与最终处置分开计数。 |
| 回复丢失与重启 | 首次提交后截断成功回复，以原请求号只读查两次。用同一实例重开，核对原会话不变。三组独立浏览器上下文依次下载、导入和试错后重查，每分钟轮换一次。 |
| [交接插件的两张表](../../community/openjiuwen/README.md#独立核对两张表) | 网页所选文件与引用表分开。按指纹定位缺项，补到材料也不会消除漏列的事实。 |
| 本机受限材料 | 忽略区 `.local/rpf-604/` 中依次为 `phase1` 首用、`phase2` SDK、`phase3` 原件与重发对照、`phase4` 对照试验、`phase5` 界面和插件、`phase6` 新目录、轮换及验收。只读核对 `phase6/reconcile.py rotate` 的结果与 `delivery.json`，勿发布本机资料。 |

另用普通 Python 直接对照四次已保存退款的事件行和一份配置保存意图及快照，未导入产品模块。差一分、错请求号、旧版本三个反例均拒绝。该抽查仅适用于指定合成材料，详见本机 `phase6/spot-check.py` 与 `spot-check.json`。

本次轮换用 [0990f7e 的源码](https://github.com/MyKr-YSteinsK/runproof/commit/0990f7eca0154753b59b6a4b7c18a88d48f3cfaf)。[本轮实现版](https://github.com/MyKr-YSteinsK/runproof/commit/0fdc867be8defc453df92c8df16086f6cb9aefac)另用桌面 Edge 的 390 像素视口逐一选择四组各 22 笔。88 份工单指纹、请求号、实验编号、模型得分均与命令行重建结果一致，核对记录在本机 `phase6/final-ui2/browser.json`。产品工作流另测错单、切换对照、错误导出、原件补回及下载后的普通 Python 复算。再次执行可用产品工作流的浏览器测试 `recorded inquiry checks` 与 `session suite checks`，两者均不访问模型。

## 连续运行与社区工具

[RPF-603](https://github.com/MyKr-YSteinsK/runproof/issues/492) 的本机资料位于 `.local/rpf-603/`。公开复跑见[源码与演练](../project/COMPETITION_REHEARSAL.md#从源码复现)，版本和上游链接见[贡献清单](../../community/openjiuwen/ECOSYSTEM.md)。

- `continuous.json`、`continuous.log` 与 `clean/.local/rpf-462/continuous/` 对应同一进程。原清单 SHA-256 为 `44eda4b72a8cb4a16226be769d0fbb0093405e16b9bd820e7f8d112aa03e143e`。用普通 Python 复核，`recomputed.json` 与 `recheck.json` 分别记录生成和重算比对。页在 `clean/.local/rpf-463/checked.html`。
- `handover.json` 对照原件在手、仅有另一次导出和补回原件。转换与插件按[漏列与缺件](RUNBOOK.md#核对漏列与缺件)操作。`bridge.log` 为交接测试。`native/*.observed` 对照六个框架工具的调用与流式返回。首次缺少 stream 的失败记录保留在 `pack-*-validate-local.json`，修复后查 `rc-*-validate-local.json`。
- `red.log`、`green.log` 对应 #391，带 `-2` 的一对对应 #392。`market-runproof.json` 记录公开资产状态。`delivery.json` 汇总受检版本、主线任务和制品。内部回执与日志不随作品投递。

## 整卷业务待办

[RPF-602](https://github.com/MyKr-YSteinsK/runproof/issues/491) · [操作与退出码](RUNBOOK.md#答对后交接业务待办)。本机 `.local/rpf-602/` 的 `acceptance.json` 记录 16 条隔离命令及退出码，`iso.log` 包含四份旧报告的原字节核对结果。对照 `核验 端/.local/mixed.json` 与 `核验 端/.local/matched.json`，两份私有报告的逐笔与整组待办相同。重算拒绝错指纹、被改动后重算指纹的报告和答卷组合不符的报告。

`handbook.log` 是干净目录中的手册运行结果，`browser3.log` 覆盖只给全对答卷和多版错答的网页流程。交付核对见 `delivery.json`。原件、私有报告和答题材料分开保管。

## 配置版本与收据对照

[RPF-601](https://github.com/MyKr-YSteinsK/runproof/issues/490) · [七题练习](RUNBOOK.md#核对配置保存的版本和收据)。参考 Agent 的一条合成执行，固定执行时 v2、修订 1，改变调查副本或清单选择。只查材料、只看复查、综合两轮三个脚本分别漏拦 6、1、0 处配置争议，退款漏拦均为 0。工作台按操作分开核对。未连接真实 ConfigCenter。

本机 `.local/maintenance/20261223-config-probe/` 保存基线。`.local/rpf-601/` 中，`登记 端/.local/lab/` 为新练习，`独立答题/` 仅有题面、空卷和标准库程序，`核验 端/.local/combined.json` 是两类操作的私有报告。`acceptance.json` 保存 25 条命令、14 组配对、三版旧报告字节核对与拒绝结果。`browser.log` 记录混合卷下载与离线核验。`runbook.log`、`receipt.log`、`config.log` 保存三套手册练习，`delivery.json` 汇总交付。

## 退款错题原件定位与配对

[RPF-600](https://github.com/MyKr-YSteinsK/runproof/issues/489) · [找回原件](RUNBOOK.md#从退款错题取回原件并独立核验)。十道合成题共用一个操作和一份原 Witness。共 11 份不同调查，按题检查 20 组配对。不同调查都可能配对成功，因此要同时核对题号、原执行记录和两份文件各自的指纹。原件改名可用，按同名换件或缺件拒绝。

本机 `.local/maintenance/20261223-originals-probe/` 保存修改前四次核验。`.local/rpf-600/` 中，`登记 端/.local/audit.json` 为新版私有报告，`核验 端/.local/` 按题保存配对原件。`acceptance.json` 记录 25 条命令、两版旧报告的字节对照、原件保全及拒绝结果。`browser2.log` 记录浏览器下载、离线配对、替换和窄屏实操。`runbook.log`、`receipts.log`、`delivery.json` 分别保存两套练习和交付回执。

## 同额收据逐行复核

[RPF-599](https://github.com/MyKr-YSteinsK/runproof/issues/488) · [金额相同时核对收据行](RUNBOOK.md#金额相同时核对收据行)。一笔合成退款的十种材料中，重复导出不产生待办，其余九种需人工核对。只查材料、只看复查、综合两轮的本机脚本依次漏拦 9、1、0 处。三个数字只反映这套对照。收据行数不能证明退款次数。

修改前的十组对照在本机 `.local/maintenance/20261223-receipt-probe/`。本轮 `.local/rpf-599/` 中，`登记复验/.local/refund-lab/` 是独立练习，`答题复验/` 只有公开材料和标准库程序，`核验复验/.local/audit.json` 是私有逐行报告。见 `acceptance.json` 的 14 条命令、原件保全和拒绝对照，`legacy.log` 的旧版字节复核，`browser.log` 的正反顺序实操，`runbook.log` 与 `receipts.log` 的两套手册练习，以及 `delivery.json` 的交付汇总。

## 退款分歧与错题核对

[RPF-598](https://github.com/MyKr-YSteinsK/runproof/issues/487) · [从错题追查退款分歧](RUNBOOK.md#从错题追查退款分歧)。同一条合成记录生成四题。原始执行与收据为 25.00 元，模拟调查将订单读回改为 24.99 元。只看材料是否齐全、只看复查和两轮都看的脚本分别漏拦 3、1、0 处。独立答题仅接触题面与空卷，核验目录无业务库。换登记指纹、换答卷、缺件、替换文件、覆盖输出均被拒绝。

本机 `.local/rpf-598/` 下，`compare.py` 和 `compare.log` 保存基线。练习原件在 `登记 端/.local/refund-lab/`，`独立答题/` 保存答题程序和公开输入，`核验 端/.local/audit.json` 是私有报告。`acceptance.json` 记录 13 次命令及退出码，`runbook.log` 和 `browser.log` 保存终端与页面实操，`delivery.json` 汇总交付。

## 跨卷证据重合与作答对照

[RPF-597](https://github.com/MyKr-YSteinsK/runproof/issues/486) · [换一套题检查记录重合](RUNBOOK.md#换一套题检查记录重合)。先用上轮原件复现，再生成四条合成会话。直接提交旧卷被拒绝。把旧判断填入新题号能答对改名题，但改变证据后答错。两组都沿用原记录，均排除。另三条会话中，照填旧答案匹配 1/3，独立程序重读证据匹配 3/3。这一对照仅验证练习与核验方法。

本机 `.local/rpf-597/` 中，`repro.py` 和 `repro.log` 保存基线。新练习在 `登记 端/.local/exercise/`，`独立答题/` 保存仅靠题面作答及照填对照，`核验 端/.local/later-copied.json` 和 `later-rechecked.json` 分别保留两种方法的私有报告。`acceptance.json` 记录 22 次命令及退出码。`runbook.log` 是手册三次核对，`browser.log` 是网页命令实操，`delivery.json` 汇总交付。

## 错题反馈与整卷复测

[RPF-596](https://github.com/MyKr-YSteinsK/runproof/issues/485) · [只反馈错题位置并复测](RUNBOOK.md#只反馈错题位置并复测)。复用 RPF-595 的五组 34 笔合成案例。独立程序只修订一个答题位置，消除两条偏差。只修处置仍错。换成另一题答错，虽然错题数仍是 1，报告分别标出改对和新错。伪造一个确实存在的题号并重新计算指纹可以通过位置自检，维护者按原件复核时拒绝。

本机 `.local/rpf-596/` 的 `repro.json` 记录原私有报告，`登记 端/.local/only-positions.json` 是仅含位置的反馈，`独立答题/` 保留首卷、位置和修订过程。私有报告在 `核验 端/.local/` 下，`correct.json` 为完整修订，`half.json` 为仅修处置，`trade.json` 为错题总数不变的对照。`acceptance.json` 保存 19 次命令与退出码，`browser.log` 记录网页命令实操，`delivery.json` 汇总交付核验。均为本机合成实验。

## 第三方整卷复测

[RPF-595](https://github.com/MyKr-YSteinsK/runproof/issues/484) · [给第三方工具发题与批改](RUNBOOK.md#给第三方工具发题与批改)。五组合成案例共 34 笔。独立答题程序只读取题面与空卷，五组匹配，其中四组仍需人工。刻意放过缺少 Witness 的操作，同时触发漏拦和漏报理由，修正后两处消失。此结果只验证离线接口与信息是否够用，不代表某款外部 Agent 的能力。

本机 `.local/rpf-595/` 的 `repro-*.json` 记录原模板复现。`登记 端/.local/packet/` 保存题面与空卷，`独立答题/` 保存模拟回复，`核验 端/.local/changes.json` 是私有批改结果。`acceptance.json` 记录 20 条命令、退出码与原件指纹。`main.log` 保留首次测试未覆盖单笔待查的失败，补齐案例后看 `main2.log`。`browser.log` 和 `exam-browser.log` 记录命令实操，`delivery.json` 汇总交付。

## 测试集漏跑与版本对照

[RPF-594](https://github.com/MyKr-YSteinsK/runproof/issues/483) · [按登记清单批量复测事故](RUNBOOK.md#按登记清单批量复测事故)。复用上轮五组合成案例。只核对四份答卷时，原单组命令各自匹配。先登记再批量核对，报告指出漏交 mixed。另一次对照中，一组修复两处，同时另一组新增一处整组漏拦。缺交版本两侧不计算修复。

本机 `.local/rpf-594/` 中，`repro-*.json` 是原单组对照，`suite.json` 是五组登记，`omission.json` 是漏交报告。`acceptance.json` 保存两个独立源码目录之间 17 次命令与退出码，`browser.log` 记录两条浏览器测试及答卷变化后旧命令失效的对照，`delivery.json` 汇总交付核验。

## 多版处置复测

[RPF-593](https://github.com/MyKr-YSteinsK/runproof/issues/482) · [用历史调查复测多版判断](RUNBOOK.md#用历史调查复测多版判断)。同机两个隔离源码目录复测四组零待办样例和一组六笔操作。最后一组中，两版答卷都报四笔人工，第一版漏拦和误拦各一笔。改正后答卷与独立重算一致，整组仍需人工。另验处置相同但漏写检查目标的理由。

本机 `.local/rpf-593/` 中，`original.json` 和 `swapped.json` 是同数量错位对照。`acceptance.json` 记录五组 60 次命令、输出与退出码，`browser.log` 记录空白答卷字节和复制命令实测，`delivery.json` 汇总交付核验。复测使用已保存的合成原件，未重新运行 Agent。

## 换班记录与当前原件

[RPF-592](https://github.com/MyKr-YSteinsK/runproof/issues/481) · [换班后核对原件](RUNBOOK.md#换班后核对原件)。沿用上一版的四份合成进度记录，在同一台机器的两个独立源码目录间连续交班。改名、乱序和重复不多计，漏交全部材料时本次为零件。错指纹、篡改记录和错批均拒收。补齐后逐份字节和完整结论与原版相同，退出码为 0、2、2、2。

本机 `.local/rpf-592/` 中，`previous.log` 和 `current.log` 是旧版对照。`acceptance.json` 记录 48 次命令、退出码、输出和文件指纹，`browser.log` 记录保存、换班对照及四笔人工待办复核，`delivery.json` 汇总交付核验。

## 分批交接与独立复核

[RPF-591](https://github.com/MyKr-YSteinsK/runproof/issues/480) · [向多位保管人分批收件](RUNBOOK.md#向多位保管人分批收件)。在同一台机器用四个独立源码目录模拟生成、保管调查、保管凭证和接收。49 次命令覆盖四组交接，复原的字节与完整原件一致，重验退出码依次为 0、2、2、2。收齐只表明可以重算。

本机 `.local/rpf-591/` 中，`acceptance.json` 记录命令、退出码与文件指纹，`browser.log` 记录网页拒收错误批次及复制命令复核，`delivery.json` 汇总交付核验。接手时请从原件重新计算，进度记录不能证明保管人身份。

## 调查错件与补发

[RPF-590](https://github.com/MyKr-YSteinsK/runproof/issues/479) · [按缺件单补发和复原](RUNBOOK.md#按缺件单补发和复原)。四组原件各少两到三份，并混入一份无关文件。复原目录逐份字节与发送端相同，退出码仍为 0、2、2、2。另一次网页实测只补回一份调查，四笔业务待办全部保留。

本机 `.local/rpf-590/` 中，`baseline.log` 记录原先的拒收提示，`acceptance.json` 记录 41 次隔离执行的命令、输出和退出码，`supplement.log` 记录浏览器下载及复制命令复核，`delivery.json` 关联主线提交和覆盖结果。练习材料使用合成数据，不含真人验收结论。

## 零笔待办的四组对照

首次接手请[从源码生成四组调查练习](RUNBOOK.md#从源码生成四组调查练习)，使用这次终端输出的目录与指纹。[RPF-589](https://github.com/MyKr-YSteinsK/runproof/issues/478) 的本机回执在 `.local/rpf-589/delivery.json`。下表的判断也适用于新生成的材料。

在工作台点「多会话调查交接 → 一次接收补查目录」，选择本机 `.local/rpf-588/group-review/` 下的一组，粘贴对应指纹行。[按整组结论核对](RUNBOOK.md#零笔待办时核对整组)。下列指纹仅适用于这四组合成材料。

| 目录 | 新版调查覆盖 | 新版漏列原件 | 操作待办 | 重算退出码 |
| --- | --- | --- | --- | --- |
| `full/` | 4/4 | 0 | 0 | 0 |
| `lost/` | 4/4 | 1 | 0 | 2 |
| `absent/` | 3/4 | 0 | 0 | 2 |
| `both/` | 3/4 | 1 | 0 | 2 |

**full/**

```text
before=bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17 review=988bcac726ff9d4454bcb0b0d5111be7ba70b3daa8c8fca1196d4ca457f62233 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

**lost/**

```text
before=988bcac726ff9d4454bcb0b0d5111be7ba70b3daa8c8fca1196d4ca457f62233 review=a06bea7092892656b23958aba79aeb3b9be4d658680405066b96f6266a46fe09 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

**absent/**

```text
before=a54f2f2ba745689486819552f4b51909d307a66005d309310d17e4ae0bc281f8 review=bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

**both/**

```text
before=bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17 review=a54f2f2ba745689486819552f4b51909d307a66005d309310d17e4ae0bc281f8 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

## 正常读回与旧疑点并存

[操作步骤](RUNBOOK.md#从待办追到原件) · [RPF-588](https://github.com/MyKr-YSteinsK/runproof/issues/477)。在工作台「多会话调查交接 → 一次接收补查目录」选择本机合成练习 `.local/rpf-588/retained/`。这组 13 份文件保留了[退款读回失败组](#只读补查结果)的旧调查，并加上同次执行的正常调查。

```text
before=9bb5c4434a484735aeea77e4d29c0f5ef59cbed88d94c5f2e76a7d0229034b70 review=45686f1c93d44cc8704f486649c2f2beb715ce713dd3081dd974acdd5e07df9c scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

展开 `dab000cba1e34aa3ba3f7dcbf96ac763-order`。两版共用的 `supplement.json` 显示 `TARGET_UNREADABLE`，原凭证为 `original-witness.json`。新增的 `normal.json` 显示 `COMMITTED`。独立重算的预期为 4/4、1 笔待人工、退出 2。指纹仅适用于本组练习。

## 只读补查结果

[发送方补查](RUNBOOK.md#只读补查漏掉的会话) · [接收方操作](RUNBOOK.md#一次接收补查目录) · [RPF-587](https://github.com/MyKr-YSteinsK/runproof/issues/476)。在工作台点「一次接收补查目录」，选择本机 `.local/rpf-586/` 下的一组练习，粘贴下方对应的一行，再复制两版重算命令。两组各有 12 份文件，无需再次补查。

**正常组** `complete/`

```text
before=bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17 review=988bcac726ff9d4454bcb0b0d5111be7ba70b3daa8c8fca1196d4ca457f62233 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

**退款读回失败组** `unavailable/`

```text
before=bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17 review=9bb5c4434a484735aeea77e4d29c0f5ef59cbed88d94c5f2e76a7d0229034b70 scope=2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37
```

| 合成练习 | 更新清单 review.json 的 SHA-256 | 复核结果 |
| --- | --- | --- |
| `complete/` | `988bcac726ff9d4454bcb0b0d5111be7ba70b3daa8c8fca1196d4ca457f62233` | 4/4，零待办，退出 0 |
| `unavailable/` | `9bb5c4434a484735aeea77e4d29c0f5ef59cbed88d94c5f2e76a7d0229034b70` | 4/4，退款读回失败一笔，退出 2 |

两组共用的 `before.json` 指纹为 `bf324875fef04cff9d9533cba583166a8faf710cc11248822426ac290ec5cf17`，`scope.json` 指纹为 `2dc07b38f7038d98a6fcdbbe29f9fdd356f44964e52d5b24f5437b21bf051a37`。补回的会话为 `dab000cba1e34aa3ba3f7dcbf96ac763`，两组的原 Witness 字节一致。以上指纹只适用于这两组材料。

任务根目录的 `reproduced.json` 保存原入口在错实例、正确实例和较早记录上的实际连接。18 组进程对照及文件核对值见 `verified.json`，复制命令实测见 `browser.log`，聚焦和兼容结果见 `main3.log`、`compat2.log`，交付结果见 `delivery.json` 和 Issue。

## 按登记核对会话范围

[操作步骤](RUNBOOK.md#按独立登记核对调查范围) · [RPF-585](https://github.com/MyKr-YSteinsK/runproof/issues/474)。本机合成练习在 `.local/rpf-585/received/`。以下指纹仅适用于这些文件。

| 用途 | 文件 | SHA-256 |
| --- | --- | --- |
| 旧版 | first.json | `7259d4ff72e20d6b1e6cc1788c1583349cc9ce82441119ec108b1984b7509e18` |
| 新版 | second.json | `acc2113f4f0e5013da9d1a8f40c562d5f7e6f08083ed7752d32b70bab58c0302` |
| 只查前三次 | three.json | `f9848b6d0130253b8da4800b2b9aafb662c526753c4f925a3d64c69921b36232` |
| 应查四次 | four.json | `8df39d2de04865252cf173ae9d125794ac246e3eb9139e5f2feaf25f6264bbb5` |
| 补回第四次的新版 | full.json | `3c7d1d740f4dc9f55b51e57935c7ad10b959a9c22e61bddf8d5cd9c605ba74e0` |

先对照 first 和 second，选择 A、Aw、B、Bw、C、Cw 和 A-alt 七个 JSON 原件。用 three 查看 3/3，重算退出 0。用 four 查看 3/4，两版都没有会话 `dd58b78a146d4d28802dac01b986e12f`，退出 2。最后对照 first 和 full，仍用 four，选择 A、Aw、B、Bw、C、Cw、D、Dw 八个原件，预期 4/4，退出 0。

任务目录中的 `baseline.json` 保存账户无关的合成实例、原文件核对值和旧命令，`scope.json` 保存本机隔离实验的生成与对照过程，`verified.json` 保存 17 组命令、退出码与样例指纹。浏览器与独立命令见 `browser.log`。本机父子进程隔离目录不一致的初跑见 `compat.log`，修正后的结果见 `compat2.log`，交付见 `delivery.json` 和 Issue。

## 两版会话清单对照

[操作步骤](RUNBOOK.md#对照两版会话清单) · [RPF-584](https://github.com/MyKr-YSteinsK/runproof/issues/473)。合成材料在本机 `.local/rpf-584/received/`。先打开旧版，再任选一行新版做对照。编号范围指同目录中要一起选择的原件。表中指纹仅适用于这组练习。

| 清单 | SHA-256 | 选择原件 | 新版待办 → 对照后待人工 |
| --- | --- | --- | --- |
| 旧版 before.json | `b0281588a136e161d4fa31258915685618975902427dc040850802a9a6877983` | 01～08 | 起点 5 笔 |
| 补交原凭证 added.json | `5cd9334fcf9c1b7d5847495a03d8064bfb2fb50f03c4a053e3597b60d3188742` | 01～09 | 3 → 3 |
| 漏掉第四次会话 omitted.json | `82025af5c0846b2c8c0ec8956b7bd7df3a34e84d5a15880205c843ac2d0a1cc1` | 01～08 | 3 → 5 |
| 撤掉错单报告 clean.json | `a6e101d2e6c2f5f50e67b5170b81a4e2541f13eb120fc1c782b17eb1b474f56b` | 01～08 | 4 → 5 |

三组重算均匹配，退出 2。原命令、输出和每份原件的指纹见任务目录 `verified.json`。原有入口对照见 `baseline.json`，浏览器和离线命令联验见 `browser.log`，交付见 `delivery.json` 和 Issue。

## 多会话调查交接

[操作步骤](RUNBOOK.md#多会话调查交接) · [RPF-583](https://github.com/MyKr-YSteinsK/runproof/issues/472)。本机 `.local/rpf-583/received/` 有一份 `review.json` 和编号 01 至 08 的合成原件。清单 SHA-256 为 `b0281588a136e161d4fa31258915685618975902427dc040850802a9a6877983`，仅适用于这组本机材料。打开清单后选择八份原件，预期匹配 8 份、需人工核对 5 笔。独立重算保持退出 2。

同级任务目录的 `baseline.json` 保存原有入口对照，`received-check.json` 保存接收方实际命令和退出码，`verified.json` 保存改名、补件及反例。原始材料和指纹见 `inputs/`、`pins.json`。浏览器和离线检查见 `browser.log`、`py-main.log`、`py-compat.log`，交付见 `delivery.json` 和 Issue。

## 多条退款收据

[操作方法](RUNBOOK.md#多条收据如何定位) · [RPF-582](https://github.com/MyKr-YSteinsK/runproof/issues/471)。本机 `.local/rpf-582/` 的 `repeat.json` 与 `conflict.json` 都是两张同号等额收据，后者的第二条指向另一订单。`mixed.json` 同时包含相同、冲突、独立编号及缺号的记录。按 `before-*` 和 `final-*` 对照网页、中文网页和命令输出，汇总见 `compat.json`。

`old-browser.log` 保留旧版失败。复跑见 `python-final.log`、`agent-final.log`、`web-final.log`、`browser-final.log`。主线核对见 `delivery.json` 和 Issue。单张收据的起始对照见 `next-web.json`、`next-cli.json`。另改操作编号时生成报告即被拒绝，见 `next.log`。

[单张收据复核](RUNBOOK.md#核对退款金额和币种)的后续维护记录在同目录的 `single-refund/`。用 `wrongOrder.json` 和 `both.json` 对照只有收据换单与两边一起换单。`compat.json` 对应 18 组调查，提交、日志和主线检查见该子目录的 `delivery.json`。

## 退款金额与币种

[操作方法](RUNBOOK.md#核对退款金额和币种) · [RPF-581](https://github.com/MyKr-YSteinsK/runproof/issues/470)。本机 `.local/rpf-581/` 中的 `order.json` 只改订单，`receipt.json` 只改收据，`both.json` 同时改两处。用 `before-web.json` 对比 `verified-web.json`、`cn-web.json`，用 `before-cli.json` 对比 `final-cli.json`。`compat-final.json` 汇总 20 组对照。

`chrome-old.log` 和 `reverse-ids.log` 分别保留旧网页和收据倒序时的失败。复跑见 `python-final.log`、`agent-final.log`、`web-verified.log`、`browser-final.log`。主线检查和保全核对见 `delivery.json` 与 Issue 交付记录。

## 配置版本与旧收据

[对照两个时点](RUNBOOK.md#旧收据还在但配置版本不同) · [RPF-580](https://github.com/MyKr-YSteinsK/runproof/issues/469)。本机 `.local/rpf-580/` 下 11 份合成调查沿用上轮同一份原凭证。先看 `same.json` 和 `version.json`，后者只改配置版本和修订号。再对照只改收据的 `receipt.json`、同时改两处的 `both.json` 和无法读回的 `unavailable.json`。

`before-web.json`、`after-web.json` 和 `zh-web.json` 记录网页调查、交接摘要及双报告展示。`before-cli.json` 和 `after-cli.json` 保存配对核验命令、输出与退出码。`compat.json` 对照差异类别，`chrome-old.log` 与 `chrome-final.log` 记录同一浏览器用例在旧版和新版上的结果，`delivery.json` 汇总交付。

## 从原凭证查到单笔收据

[只有原凭证时找操作编号](RUNBOOK.md#只有原凭证时找操作编号) · [RPF-579](https://github.com/MyKr-YSteinsK/runproof/issues/468)。本机 `.local/rpf-579/` 的 `original witness.json`、`report.json` 和 `unavailable.json` 来自同一合成会话。后者模拟调查时无法读取配置。`invalid.json` 是拒绝对照。

依次对照 `before.json` 和 `final.json` 中的 `zh-CN-anchored`、`zh-CN-op1` 和 `zh-CN-id1`。首次实现展开了整份收据号，见 `investigation.log`。保留原断言后的结果见 `investigation-final.log`、`agent-final.log` 和 `chrome-final.log`。`compat.json` 汇总兼容结果，`historical.json` 记录指定上一版核验源码的对照，`delivery.json` 汇总主线验收。

## 配置提议与读回

[查看配置进度](RUNBOOK.md#配置提议和实际效果) · [RPF-578](https://github.com/MyKr-YSteinsK/runproof/issues/467)。本机 `.local/rpf-578/` 的 `denied.json` 和 `approved.json` 展示读回相同但判定不同的两份材料。它们的提议有分歧，只能分开核验。要看同一条记录的前后进度，用 `only.json` 与 `approved.json`。

`before-web.json` 和 `after-web.json` 对照网页及交接文本，`before-cli.json` 和 `after-cli.json` 对照 29 条命令及退出码。`verified-matrix.json` 保存中英文单查和配对结果，`compat.json` 给出输入指纹和统计。`edge.log`、`edge-native.log` 保留启动失败，`chrome-final.log` 记录 Chrome 交接复核，`delivery.json` 汇总主线验收。

## 退款时的反馈

[独立核验摘要](RUNBOOK.md#从核验摘要读懂退款反馈) · [RPF-577](https://github.com/MyKr-YSteinsK/runproof/issues/466)。本机 `.local/rpf-577/` 的 `baseline.json` 和 `verified.json` 给出 22 组前后命令、输出与退出码。先对照 `default-9`、`default-10`、`default-mismatch`，再看 `both`。下列 8 份合成材料按两种语言、所有输入顺序交叉复核，见 `verified-matrix.json`。`failure-156842011478.log` 保存首次失败，`compat-focus.log` 和 `verified-compat.json` 核对修复，`delivery.json` 汇总主线验收。

[网页定位和交接](RUNBOOK.md#退款时的记录) · [RPF-576](https://github.com/MyKr-YSteinsK/runproof/issues/465)。本机 `.local/rpf-576/` 下的 `5.json` 至 `10.json`、`mismatch.json`、`complete.json` 共用同一份事后读回。它们是合成对照，不能计作八次执行。`cli.json` 记录独立核验命令和结果，`before.json`、`after.json` 对照网页及交接文本，`edge-final.log` 记录浏览器定位、下载和离线核对，`delivery.json` 汇总主线验收。

## 社区独立包

[重复回调核对 1.3.0](RUNBOOK.md#复核收到的退款通知报告) · [RPF-575](https://github.com/MyKr-YSteinsK/runproof/issues/464)。本机 `.local/rpf-575/` 的 `baseline.json`、`installed.json` 和 `public-cases.json` 对照同为 3 个待查事件的正确、过期、漏报三份报告。`boundary.json` 记录 93 次删改和 4,096 行交接，`source-matrix.json`、`zip-matrix.json` 比对 1.2.0，`delivery.json` 汇总下载与主线检查。平台送审另计。

[重复回调核对 1.2.0](RUNBOOK.md#对照两次退款通知清单) · [RPF-574](https://github.com/MyKr-YSteinsK/runproof/issues/463)。本机 `.local/rpf-574/` 的 `baseline.json` 与 `final.json` 分别记录只看新表、同时核对两表的命令与结果。先查 `same`、`replace`、`delete`，再看 `different` 和 `reuse`。源码与包内脚本的组合结果见 `source-matrix.json` 与 `received-matrix.json`。

[重复回调核对 1.1.0](RUNBOOK.md#按通知行核对退款凭证) · [RPF-573](https://github.com/MyKr-YSteinsK/runproof/issues/462)。本机 `.local/rpf-573/` 的 `before.json` 和 `final.json` 保存通知位置与主项目读回的分开对照。查看 `left`、`right`，原先相同的疑点列表现在可分辨缺凭证和共用凭证的具体行。`source-matrix.json` 记录组合数和上限报告大小。

[社区工具和使用说明](../../community/openjiuwen/README.md) · [文件指纹](../../community/openjiuwen/SHA256SUMS) · [RPF-567 交付与审核记录](https://github.com/MyKr-YSteinsK/runproof/issues/456)。核对名称、版本和审核记录后再投稿。只选对应技能的内层目录或单个插件、连接器原包。本机旧审阅整包含内部复核材料，不可上传。

## 收到保存文件时

| 手中的材料 | 接手操作 |
| --- | --- |
| 同一份清单的若干单份补件目录，或一个 `runproof-desk-join/v1` 合并目录 | [合并与复核](../project/REFUND_JOIN.md#接收与独立复核)。每一份目录都要有独立取得的报告指纹。用 `--join` 合并，用 `--check` 复查，另查私有保管记录。 |
| 合并后收到完整交接，或已收到 `runproof-desk-follow/v1` 续查目录 | [核对原问题和业务结果](../project/REFUND_FOLLOW.md)。续查目录用 `desk-shift --check DIR REPORT_PIN` 连同两层 `before/` 一起复算。 |
| 上游清单、跨包结果或补查文件 | [按文件类型匹配原件和核对方式](#跨包对账与补查)。上游清单要用最初的来源重建。 |
| 多份 `runproof-handoff/v1` 工单、登记清单或交接包 | [按清单收件](../project/SHIFT_HANDOFF.md#自己收发工单)。交接包可还原完整原件。只有核对表时用「只填核对表」，交回原持有人复查。 |
| 依次交班的 2～8 批和一笔请求号 | 从[连续调查](RUNBOOK.md#三批交班练习与独立核验)按原顺序核对。若多批相互矛盾，保留每一份读回。 |
| 完整交班材料和 1～5 份工具回复 | [逐份核对](RUNBOOK.md#核对五路回复)。另行取得每份指纹，按收到的顺序编号。某组能用缺批原件重现时先找原记录，仍然拒绝混用。 |
| 两份配置调查或差异报告 | [核对两份调查](RUNBOOK.md#对照两份配置调查) · [独立重算差异](RUNBOOK.md#核对收到的差异报告)。结果相符仍须看两侧是否应停写。 |
| 配置补件清单和一堆文件 | [找原件](RUNBOOK.md#按补交清单找文件) · [检查旧清单](RUNBOOK.md#核对之前发过的清单) · [下载和复核](RUNBOOK.md#下载整组原件)。 |
| 同一题面的多份建议或版本报告 | [先核对答卷](RUNBOOK.md#独立核对多份建议) · [复核版本变化](RUNBOOK.md#检查改版风险)。不要把同一份文件当作两次运行。 |
| 一轮三卷或前后两轮的对照文件 | [接收三卷原件](RUNBOOK.md#交接整轮三卷原件) · [重算收到的对照](RUNBOOK.md#只交接对照网页或数据)。 |
| 退款批次和中断现场 | [连续退款](RUNBOOK.md#连续处理合成退款) · [逐笔检查](RUNBOOK.md#逐笔交接重试风险) · [成对复测](RUNBOOK.md#一次跑两份)。先确认是否已有结果，保留未知操作的原请求。 |
| 批量报告及可信指纹 | 在只读工作台本机打开并筛出人工待办。逐笔交接可复制或下载。 [查看报告](RUNBOOK.md#保存批量结论并交给他人复核) |
| 批量原件交接 ZIP 或目录及可信索引指纹 | ZIP 用 `batch_archive unpack` 在新目录重算。收到目录时可用 `batch_handoff verify`，也能在工作台核对索引和报告后复制终端命令。 [整目录交接](RUNBOOK.md#整目录交接并再次核验) |
| 同一批补件前后的两份原件 | 借助两份可信索引重算对照，保留对照文件及其指纹。只读工作台可筛出仍需人工的原请求。 [保存和核对补件对照](RUNBOOK.md#对照补件前后的两批证据) |
| 已解包的批量原件和 WorkSwarm 桌面端 | 生成桌面专用 JSON 并导入连接器。用可信索引限定所选批次。 [导入 WorkSwarm](../../integrations/jiuwenswarm/README.md#import-a-received-batch-in-workswarm-desktop) |
| 人工接手回执及可信指纹 | 用收到的原交接和回执指纹核对登记的原请求，退出 2 时仍保留人工待办。 [接手记录](RUNBOOK.md#留下人工接手记录) |
| 退款六格和 ConfigCenter 三格的演练目录 | 各自保留原件和可信摘要，用一条命令核对两场，也可先独立核对退款。 [两种场景的接手命令](RUNBOOK.md#核对两种已保存的业务场景) |
| 离线三格演练的完整目录 | 先确认其中有 `index.html` 和 `run/`。把整个目录放入匹配源码的受控范围，只给 `verify` 一个接收目录。 [复核整目录](RUNBOOK.md#三分钟离线演练) |
| openJiuwen 六格的原运行、原页和对照页 | 用一次 `rehearse` 生成同场的 `run/`、`index.html`、`score.html`。接手者用普通 Python 一起核对。交接时可经可信渠道另给报告内容摘要，以便识别拿错的整场。 [六格运行与接手](RUNBOOK.md#openjiuwen-复赛对照演练) |
| Reference Agent 调查、原 Witness 和可信指纹 | 从调查与原凭证核对同一次执行，查看保存的业务读回。有未确认效果时保留原请求，查明前暂停再次写入。 [Reference Agent 核验步骤](RUNBOOK.md#核对收到的调查和原凭证) |
| ConfigCenter 说明文件、可信指纹、原意图和说明登记的快照 | 网页可选文件载入，终端先核对说明字节。收到可信补充快照后，可对照原判断和补件支持的结论。 [ConfigCenter 核验步骤](RUNBOOK.md#核对一次-configcenter-保存) |
| ConfigCenter 受控演练三种处置的目录 | 将三格交接和原件保持在一起，并从可信渠道取得总清单指纹，一次复核整目录。 [三种处置的复核](RUNBOOK.md#核对-configcenter-的三种处置) |
| 已准备的本机注册文件 | 用普通 Python、JiuwenSwarm 或固定回复的 Pydantic AI 复核。换环境时用原件重新准备。有独立可信的注册文件指纹时一并核对。 [JiuwenSwarm 准备](../../integrations/jiuwenswarm/README.md) · [Pydantic AI 复核](RUNBOOK.md#用-pydantic-ai-对照同一份保存证据) |

没有任何文件时，用[合成配置练习](RUNBOOK.md#第一次复核配置保存)。按提示新建练习目录，看到 `MATCHED` 后仍应检查业务处置。退出 2 也可能表示缺件，只有找到可信原件后才能重算。

## 阶段资料与压缩包

以下相对路径从本机仓库根开始。`.local/` 下的文件保存在原工作区。公开仓库读者可以用对应的 Issue、提交、检查日志和[运行手册](RUNBOOK.md)复查。

| 你在找什么 | 打开或核对 |
| --- | --- |
| RPF-290～565 中某个任务、Issue 或提交 | `.local/rpf-566/index.html`，或同目录的 `phase-map.json`。按任务号、Issue、提交或关键词查。先看该任务的提交，再看包含它的受检提交。 |
| 这一阶段的便携副本 | `.local/rpf-566/runproof-stage-20261220.zip`。解压到新目录，先看 `index.html` 和 `START_HERE.md`。同目录 `manifest.json` 列来源、长度和摘要。包内含定版说明和索引，大文件、完整回执、个人配置及待审社区资产保留在原位。 |
| 最近通过的产品候选 | `.local/rpf-565/packages-pending-final.json` 记录离线复核包和完整网页包。以 `delivery.json`、`evidence-index.json` 中复核的提交和两包指纹为准。包内两种接收路径见[候选核对](RUNBOOK.md#核对复赛候选版本)。 |
| RPF-251～289 和 RPF-254 彩排 | 旧包 `.local/rpf-289/runproof-closeout-20261210.zip`。查 `evidence/phase-index.json` 和 `evidence/rehearsal-rpf-254/`。旧版视频、PPT、说明与原场次对应，未随产品升级。 |
| 更早的账本、版本、实验和工程材料 | [维护归档](../history/MAINTENANCE_ARCHIVE.md) · [清理与恢复](https://github.com/MyKr-YSteinsK/runproof/blob/4ddf46dc294461b1e85a1d30109c07e584c3ab3f/docs/delete/README.md) · [竞赛材料](../../spikes/rpf-114/DELIVERABLES.md)。 |

**例子**　查 [RPF-332](https://github.com/MyKr-YSteinsK/runproof/issues/221) 时，任务提交是 [f0a97c2](https://github.com/MyKr-YSteinsK/runproof/commit/f0a97c230ddf014e715a6c8f6335acabd0ab21fd)。当批依次合入 329、331、332、330，两套检查实际跑在 [188e0a0](https://github.com/MyKr-YSteinsK/runproof/commit/188e0a08b9ba83ad69eb6b1188c0c502499c415c) 上。查 `.local/rpf-332/delivery.json` 时先核对 `actual_checkout`。目录名不能代替版本。

## 原件与回归对照

| 要复现的现象 | 本机材料和判断依据 |
| --- | --- |
| 五个工具选了不同批次 | [RPF-565](https://github.com/MyKr-YSteinsK/runproof/issues/454) 的 `.local/rpf-565/` 中，`single-baseline.json` 是旧版 20 份逐次核对，`oracle.json` 是全部选择的预期，`verified-scope.jsonl` 和 `walks.json` 关联 Python 与浏览器。先查选择 `[0,1,2,1,3]`，0 表示完整，其余数字表示缺哪一批。 |
| 浏览器退出超时 | 同目录 `walk-896.log` 对照 `isolate-896.log`、`isolate-960.log`。打包页面的 `release-screens.log` 对照 `archive-keys.log`。先核查 `result.json` 和子进程生命周期。两次失败均保留。 |
| 补齐以后仍提示多选或无法对照 | [RPF-572](https://github.com/MyKr-YSteinsK/runproof/issues/461) 的 `.local/rpf-572/cli.json` 保存命令、退出码和原报告指纹。对照 `baseline-web.json`、`after-web.json`、`zh-web.json` 的 `twoVerified` 和 `threeCopies`。单组和双组下载的字节检查见 `browser.log`。 |
| 差异报告是否反向生成 | [RPF-571](https://github.com/MyKr-YSteinsK/runproof/issues/460) 的 `.local/rpf-571/cases.json` 保存 7 组命令及退出码。对照 `baseline2-web.json`、`after-web.json` 和 `zh-web.json`。只有 `reverse` 反向逐字节吻合，`swapped-pins-only` 与 `extra-space` 均不吻合。 |
| 入口能打开却找不到章节 | [RPF-570](https://github.com/MyKr-YSteinsK/runproof/issues/459) 的 `.local/rpf-570/final-comparison.json` 记录同一套文档上新旧命令的退出码与报错位置。看 `changed_title` 可定位引用旧标题的各页。[复查命令](RUNBOOK.md#快速校验) |
| 强制结束是否掩盖超时 | [RPF-569](https://github.com/MyKr-YSteinsK/runproof/issues/458) 的 `.local/rpf-569/` 中，对照 `before-control.log` 和 `final-control.log`。看 `final-matrix.log`、`final-keys.log` 的退出时间和 `delivery.json` 的文件指纹。 |
| 已交付的页面命令和下载结果 | 查看 `.local/rpf-565/review-pasted.json`、`web-pasted.json`。两边各有 6 次执行，混用原件应拒收。词句和退出码按实测复核。 |
| 两份调查最后都显示成功 | [RPF-558](https://github.com/MyKr-YSteinsK/runproof/issues/447) 的 `.local/rpf-558/source.json` 和 [RPF-559](https://github.com/MyKr-YSteinsK/runproof/issues/448) 的 `.local/rpf-559/finalUI.log`。本轮 `.local/rpf-566/second/commands.json` 另有从空终端起步以及换错首份快照的对照。 |
| 旧清单、补交、原件查找 | [按手里的清单操作](RUNBOOK.md#请同事补交原件)。查 `.local/rpf-554/delivery.json`、`.local/rpf-557/delivery.json` 及同目录的证据清单。 |
| 重试风险从退款转到发货 | `.local/rpf-542/round1/openjiuwen-move/rounds/compare.html` 对照 `real.log` 和框架调用原件。[重现步骤](RUNBOOK.md#一条命令重现风险转移) · [接收核对](https://github.com/MyKr-YSteinsK/runproof/issues/435)。 |
| 三卷题号对应错题、重复采信多数意见 | [先作答再核对](RUNBOOK.md#撤去读回后还会继续吗) · [多数意见对照](RUNBOOK.md#多数意见会带来哪些重试)。`.local/rpf-533/delivery.json` 记录实际范围。独立候选仅供本机审阅。 |

## 其他证据入口

- [本机与同版工作流](../project/CURRENT_STATE.md#验收与交付) · [覆盖范围](../../ci/runtime-product-coverage-scope.json) · [归档对账](RUNBOOK.md#归档覆盖对账)。用同一运行、尝试和检出，逐份核对三份制品。
- [三格投影](../../spikes/rpf-133/RESULT.md) · [早期模型实测](../../spikes/rpf-132/RESULT.md) · [同场复赛材料](../project/COMPETITION_REHEARSAL.md) · [配置保存原始验收](UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)。
- [原版详细索引](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md)保存逐轮资料位置、版本和原件名称。可直接跳到[接收配置调查](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md#接收已有配置调查)、[分卷交还](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md#分卷离线交还)、[六题与复核](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md#六题答卷与复核页)和[成对复测](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md#成对复测与中断恢复)。
