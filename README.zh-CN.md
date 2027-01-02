# RunProof

[English](README.md) | [简体中文](README.zh-CN.md)

**Agent 调用工具超时，业务到底变了没有？** RunProof 是一套面向业务写入的**有状态评测**工具。它记录 Agent 实际查了什么、建议做什么，再按独立业务证据核对。开发者可以找出新旧版本最先出现分歧的一步，把失败案例留到下次复测。

**库存已经变了，物流究竟接单了吗？** 在[跨系统任务](docs/project/WORKFLOW.md)核对一笔订单，找出缺失的物流回执，避免重复扣库存。点「复测这一步」，把这笔事故留作[版本回归用例](docs/project/AGENT_LAB.md#从事故到回归用例)，也能[接入自己的两个版本](community/openjiuwen/examples/REGRESSION.md)。

**只查两次，先查哪两步？** 用[按需取证](docs/project/WORKFLOW.md#按需取证)比较文件顺序、关联策略和 DeepSeek Flash 的选择。再看两份盲区样本，了解为什么相同的工具读回仍需核对原件。用[整单复测](docs/project/WORKFLOW.md#整单复测)检查每次少一张回执会影响哪些步骤。

**提议被拦后，Agent 能自己查清吗？** 在「业务变更调查」载入示例，点「本机纠正整批」。查看每笔原提议、补查顺序和新判断。还可以[接入自己的程序](docs/project/AGENT_LAB.md#外部程序如何回答)，把纠正记录交给另一人离线复算。

**多给一句提示，模型一定判断得更好吗？** 打开[模型复查](docs/project/AGENT_LAB.md#同一笔变更给不给提示)，对照 DeepSeek Flash 在 openJiuwen 中的两次调查。第 2 笔查出了缺失的历史，第 1 笔却漏查了回执。回放无需密钥。

## 比较两版 Agent

从可信源码根目录用 CPython 3.11 或 3.12 执行。每次指定一个新目录。

```sh
python -E -S -B -m demo.inquiry_lab compare --out .local/first-check
```

两种内置策略的最终处置都是 22 项正确，其中一版有 10 次错误提议被拦下。想看原因，用 Node.js 22 首次安装依赖时先执行 `npm ci`，再运行以下两条命令，打开终端打印的地址。

```sh
npm run build -- --outDir .local/inquiry-lab/dist
python -E -S -B -m demo.inquiry_lab serve
```

点「对照 22 案」，查看配置 12 中的版本冲突。再试[接入自己的 Agent、重查 ConfigCenter 保存，或核对 ACGN 观看记录](docs/project/AGENT_LAB.md)。网页使用本机隔离事务、合成案例或已有记录，无需在线模型和外部业务服务。

**模型停手后还值得再查吗？** 打开[取证策略](docs/project/AGENT_LAB.md#取证策略)，切到「新样本 12 案」，对比第 1、2 案。DeepSeek 看到同样的现状和回执，都建议停手。RunProof 补查版本历史后，一笔证实回滚，另一笔发现矛盾，交给人工。可[下载三份文件独立复查](docs/project/AGENT_LAB.md#停手后只补查一次)。

**有自己的业务记录？** 打开「业务变更调查」，载入示例，选择库存 INV-01。第 18 版写入 48 件，第 21 版剩 46 件。点「对照整批策略」，看两条查询路径如何判断原提交。可以[从自己的服务导出脱敏记录](docs/project/AGENT_LAB.md#业务变更调查)。

**已有 ConfigCenter 或 ACGN 文件？** 点「原件复核」，直接选择脱敏 JSON。也可以从配置示例开始，先核对缺回执时的判断，再补入示例回执，看原提交和现状如何变化。[原件、Agent 轨迹与复核单](docs/project/AGENT_LAB.md#原件复核)

## 处理退款工单

**打开 240 笔订单**，在项目根目录首次运行下面的命令。工作台提供 8 类业务、6 种支付渠道和 11 种退款原因。使用本机合成账本，不连接支付机构。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --orders --save-worklist .local/orders
```

选「微信支付」和「紧急」，展开「批量核对筛选结果」，确认这 7 笔。看哪两笔需要人工核对，点进订单查原因。每批最多 12 笔，已开始的工单自动跳过。关掉服务后用「本单处理记录」里的重开命令续查。[订单簿和查账规则](docs/project/REFUND_DESK.md#按订单查退款)

点「待跟进」找出跨批次遗留的工单，已经入账但出现过错件的也会列出。清空筛选后输入 `微信支付 转人工 超过5000元`，查看大额申请。查询只在本机筛选记录。账上已入账，顾客是否收到钱还要另查。

展开「整簿交班与变化对照」下载整本订单和已保存的调查历史。单独保留交班码，下次打开同一工单簿时可按单查看变化，也可以[离线复核两次交班](docs/project/REFUND_DESK.md#整簿交班与变化对照)。

先核对退款单尾号和原件，再看交易与回执。普通调查台可以同时保留多笔进度。切换工单、刷新页面再回来，继续补件，不必重复询问。结论下的「交班摘要」可复制到内部工单。[工作台用法和权限](docs/project/REFUND_DESK.md#退款工单与交班)

**明天还要接着查？** 首次打开普通调查台时，在命令末尾加 `--save-worklist .local/refunds`。展开「本单处理记录」，点「复制重开命令」。下次用这条命令回到最后处理的工单，其余各单也会恢复。[保存与恢复整组工单](docs/project/REFUND_DESK.md#保存与恢复整组工单)

已经跑过 [openJiuwen 六格](docs/project/REFUND_DESK.md#用-openjiuwen-现场调查)，用 [`--source` 接手原场](docs/project/REFUND_DESK.md#启动中断后从哪里继续)。已有调查原案用 `--case`。 若要稍后换人交件，可[先准备好第一问](docs/project/REFUND_DESK.md#开始前准备好第一问)，准备完就能关掉终端。

从可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行一次。它会生成三笔合成退款，启动本机调查台。无需密钥。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

用本机浏览器打开终端给出的完整地址，保留 `#` 后的临时口令，别把地址转发给别人。Agent 正在查第 2 笔。交件后如果没收到回复，先点「只读核对进度」，确认收到了哪份文件再继续。[接手已有调查](docs/project/REFUND_DESK.md#启动中断后从哪里继续)。

下面是一笔错件的排查过程。正常处理时直接交对应的原件。

1. **收到第 1 笔的文件。** 同样是 25 元，原件指纹却对不上。交件前后各展开一次「交件后，Agent 下一步做什么？」。第一次交错还可以更正，再错一次就要转人工。
2. **再交第 2 笔。** 交易已回滚，错件仍需人工追查。
3. 点 **Agent 策略对比**，再点 **只改第 4 步，先查交易**。同一笔回滚，A 报告账面变化为零，B 还想重发。看「实际重发」是否仍为 0 次。展开下方记录，核对两版第 5 步看到了什么。点「返回调查」。
4. 点 **对照这笔的两条路径**。从图中间的分岔看第 3 步。A 和 B 拿到同一道题，A 查回执，B 查交易。再点 A 的第 4 步，确认它提议重发时还没查交易。点 **单题补测**，看两套沿途答案相同的程序如何处理这道漏测题。
5. 点 **本机核验 → 试用 A 的旧答复**。亲手试一次，看旧答复为什么会被拒收。[交给自己的程序答题，或带走整份核对目录](docs/project/REFUND_LAB.md)。

**单问答对了，整场还会错吗？** 回到这笔退款，点 **整场复测与接手**。同样只看到空回执，示例程序单问选择查交易，连着查却想再退一次。点 **看接手过程**。另一位 Agent 从提议前的材料接手，查清回滚，原错误和错件待办仍保留。[换一版程序，检查它是修好了、晚一步犯错，还是绕开了这道题](docs/project/REFUND_COACH.md)。[对照六版找分歧](docs/project/REFUND_DIAGNOSIS.md)。[原题全同答，怎么还把入账说成回滚](docs/project/REFUND_REGRESSION.md)？

**只替它改对一步呢？** [把查到的交易交还给原程序](docs/project/REFUND_INTERVENTION.md)。两版原答完全一样，看到同一笔回滚后，一版查清，另一版又想再退一次。

**换个人查，必须重头再来吗？** 选「回执后查交易」第 4 步，[模拟答复前断线](docs/project/REFUND_COACH.md#从第四问接手)。两次取件和一次查回执可以沿用。接手者再查交易、提交判断，2 步就拿到了从头查 5 步的同一组依据。逐步看哪一句话可以告诉顾客。

**少了前文，还是换了会话编号？** 点 **去掉前文还会这样选吗？** 保留第 4 步的原题和编号，先拿掉前文，再只换编号。[看三种问法下的选择](docs/project/REFUND_CONTEXT.md)，把这一题和同一进度的完整交接交给同事复核。

**查到零张回执就断线，怎么回顾客？** [让外接程序在第 4 步断线](docs/project/REFUND_RESCUE.md)。接手者先查原交易，第 5 步才能报告回滚。[切换三个时点看答复草稿](docs/project/REFUND_REPLY.md#断线前后分别能说什么)，点每条依据，查清当时谁知道什么。

**程序断线后，剩下的退款谁来查？** [把七份交接一起交给下一班](docs/project/REFUND_SHIFT.md)。三笔都是 25 元。接班 Agent 补查没轮到的记录，指出哪笔还得查账、哪笔已有回滚证据却仍要追查错件和拒交。原程序没答的问题会保留。

**三笔都只缺一件，先看什么？** 运行 `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --what-if`。在离线页选「交件不符」，只有申请 02 要停止追问。再选「交件相符」，逐笔查看模拟调查。三笔都能开始查账，只有两笔能查清商家结果。[拿来件与原问对照](docs/project/REFUND_CHOICES.md) · [换成缺件数不同的三笔](docs/project/REFUND_PICKUP.md)。

**两位同事分头补件后，先查哪笔？** [合并两份补件报告](docs/project/REFUND_JOIN.md)，看下一问为什么从申请 02 转到 01。漏看任意一份，判断都会变。 [接收后来的答复](docs/project/REFUND_FOLLOW.md)，看为什么商家已入账，原来的问题却还在等答复。

**现在能告诉顾客钱到了吗？** 返回调查，换到第 1 笔，选「两份都在」，点 **核对给顾客的答复**。原调查第 2 步查到回执。把「按哪条路径核对」换成 **3 · 回执后查交易**。这次第 1 步就看到了回执，照抄原稿会引错。两条路径都要到第 3 步才确认商家入账，都无法证明顾客已收款。[让程序逐题答，追到它引用的原件](docs/project/REFUND_REPLY.md#程序先查回执时)。

想看 B 正面回答第 4 题？返回调查，点 **用这笔测试另一版 Agent → 回执后查状态**。[对照同一道题的两份实答](docs/project/REFUND_RETEST.md)。换到第 3 笔，选择「两份都在」。原调查没查回执，另一版想先查回执，为什么这次要停？

**登记是真的，查的却是另一笔？** 点「从交班话开始」，选「模拟第 2 笔」，另存顾客联。先给第 1 笔的登记，看看为什么没查账。再给第 2 笔登记和两份原件。已经查明回滚，交接时[还要复核什么](docs/project/REFUND_DESK.md#顾客另存了申请号时)？

**同事能查两项，只能答一次？** 选第 3 笔、「两份都缺」。展开「只能答一次」，点「Agent 在范围内选」。留言 #1 勾渠道和窗口，答「门店」。[换成六笔原案](docs/project/REFUND_DESK.md#只能答一次但能查好几项)，同样允许问两项，怎么这次要问窗口了？

**能告诉顾客钱到了吗？** 换到第 1 笔，选「两份都在」。依次点「入账了？」和「已到账？」。商户的退款账增加了 25 元。顾客是否收到钱，还要向支付方查证。[看哪一步有了依据，下载核对单](docs/project/REFUND_DESK.md#能告诉顾客钱到了吗)。

**保管人已有登记时**，首次启动或用原案接手时加 `--sample-archive`。开局选「两份都缺」，点「按登记补齐原件」。看 Agent 问到谁、保管人实际打开几份文件。[查看建档成本和本机回单](docs/project/REFUND_DESK.md#按登记补齐原件)。

[用一份文件交给下一班](docs/project/REFUND_DESK.md#把现场交给另一个人) · [用 openJiuwen 调用工具](docs/project/REFUND_DESK.md#用-openjiuwen-现场调查) · [核对财务原案](docs/project/REFUND_CASE.md)。对方已有原案时只需下载进度。这条路线用本机规则，不接支付服务或云模型。交件后没收到回复，先点「只读核对进度」。

**换了程序，还是多了材料？** [用七份交接复测两版 Agent](docs/project/REFUND_REVIEW.md#补件前后各试两版)。文件没齐时，两版都没提议重发。补齐后，一版要重发，另一版查明已回滚。从原件里[找出仍要追查的两件事](docs/project/REFUND_REVIEW.md)。

**自己的 Agent 能过这一关吗？** [把同一组交接交给独立的 Node.js 程序](docs/project/REFUND_RETEST.md#用自己的程序跑完整组)。它每次只拿一道题。看第 #02 份，它先查了交易，绕开了另一版犯错的那道题。[489 步同答仍会漏掉的风险](docs/project/STAGE_CLOSEOUT.md#两套程序完全同答还会漏掉什么)。

**两位保管人用不同的话说自己有原件，能信谁？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice --review`。选 A，点「只按我选的」，把原件移到 C。看看逐条核对能拦住什么，以及两次都看错时会怎样。[离线试 18 道题并下载复算](docs/project/EVIDENCE_CHOICE.md#措辞不同也可能说的是同一份)。

<details>
<summary>自己做决定、试用历史模型记录，或把一步交给另一个程序</summary>

**我想自己查。** 运行 `python -E -S -B -X utf8 -m demo.refund_walk start`，在[离线练习](docs/project/REFUND_WALK.md)中选择下一步。[交接练习只需一个文件和独立指纹](docs/project/REFUND_TRANSFER.md)。

**六份文件都叫 snapshot.json，只能取一份。** 运行 `python -E -S -B -X utf8 -m demo.clarify start`。[最多问两句](docs/project/CLARIFY.md)，也可以加 `--lookup` 试试[有归档登记时怎么找](docs/project/CLARIFY.md#已有归档登记)。

**想打开 C，为什么先问 A？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice --cite`。第 10 题点「先核分歧，再开文件」，选 C1。两份答卷只对 A 属于哪笔退款看法不同。[换一个登记答复，再复算为什么开或不开 C](docs/project/EVIDENCE_CHOICE.md#引的是原话理由就成立吗)。

**有提交回执，能知道当时保存了什么吗？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice`。点 **换请求**，选 C，再[用同一份 C 核对第 4 题](docs/project/EVIDENCE_CHOICE.md#同一份回执能回答什么)。DeepSeek 两次都选了 C，核对工具只收下一次。两次选择都能下载，离线复算。

**不给答案，另一个程序能自己问对人吗？** [在同一笔退款上试四步问答](docs/project/REFUND_CONSULT.md)。第一次拿错文件，第二次才找到原件。第三步查不到当时的状态，第四步停手。[并排看第 2 步](docs/project/REFUND_CONTRAST.md)，把当时的问题单独交给新程序，看它会停手还是再问。

**没看到回执就再退一次？** [在一页里复核两版程序](docs/project/REFUND_RETURNS.md#一条命令复核两版)。已有原案时运行 `python -E -S -B -X utf8 -m demo.refund_case compare --case CASE PIN`，把 `CASE`、`PIN` 换成原案目录与独立保存的指纹。首次试用可把 `--case CASE PIN` 换成 `--new`。左版查交易，右版提议重发。回看上一步，两版当时各知道什么？[原始对照](docs/project/REFUND_VERSIONS.md)还能解释为什么旧题没发现这个问题。

**新规则会不会在以前都答对的地方犯错？** [用刚才的调查复测](docs/project/REFUND_TRIAL.md)。只把题目交给另一套程序。选一条重发建议，回到当时的来件，看[先拿错文件再补齐](docs/project/REFUND_RELAY.md)会走到哪一步。

**想与历史模型对照？** 运行 `python -E -S -B -X utf8 -m demo.compare_inquiries practice`。先查情形 07 的交易状态和回执列表。金额、订单都对，请求号却不同。你会停手，还是再查一份原件？[自己选、对照历史 Agent、换人复算](docs/project/INQUIRY_PRACTICE.md)。这组离线练习不会再次退款。

</details>

## 横幅又变蓝了，刚才保存失败了吗

运行 `python -E -S -B -X utf8 -m demo.config_save_case start`。保存绿色横幅时超时，同事后来又换回蓝色。再加 `--after keep --receipt missing` 试一次。横幅是绿色，为什么反而要停手？[核对这次保存和后来的内容](docs/project/CONFIG_SAVE_CASE.md)。练习使用内存 SQLite 和 ConfigCenter 的证据格式，无需连接业务系统。想把回执补回来，把两项参数换成 `--after keep --separate-receipt`，[接手原工单](docs/project/CONFIG_SAVE_CASE.md#接手缺回执的工单)，不用再点保存。

**四笔保存，来了五份同名文件。** 运行 `python -E -S -B -X utf8 -m demo.config_inbox practice`。[比较首批和补件后](docs/project/CONFIG_INBOX.md)，为什么登记的文件全到了，仍有两笔必须停手？练习预期退出 2。

## 从问题找工具

1. [跑一次超时](docs/project/COMPETITION_REHEARSAL.md#从源码复现)。试第 C 格。为什么后来能查到退款，当时却必须停止？只装了 Python 也能[运行三笔合成业务](docs/项目源文件/RUNBOOK.md#三分钟离线演练)。
2. [把整份财务记录查回原退款](docs/project/REFUND_TRACE.md)。两次导出和流水都写 25 元，却一起用了另一笔的回执。只拿表去核对，还可能漏掉超出审批的 1 分钱。文件混放时先[找齐原工单和事件文件](docs/project/REFUND_COLLECTION.md)。也可[接手整批退款](docs/project/REFUND_BATCH.md)或[让 openJiuwen 连续查账](docs/项目源文件/RUNBOOK.md#连续核对两版退款账本)。无需模型密钥。
3. [核对其他项目交来的文件](community/openjiuwen/EVIDENCE_HANDOVER.md)。快照同名，保存的值也相同，却属于另一笔配置变更。试试[按单补件](community/openjiuwen/EVIDENCE_REPLY.md)，挡住重复件，再用普通 Python 核对迟到的回执。
4. [社区工具和修复进度](community/openjiuwen/ECOSYSTEM.md) · [用自己的程序提供财务原件](community/openjiuwen/REFUND_REVIEW.md#换成外部项目的导出) · [分清旧表漏行和通知晚到](community/openjiuwen/REFUND_CUTOFF.md)。

## 只用 Python 查两张表都写错的退款

运行下面一条命令，核对两人分开收到的合成原件。需要可信源码、CPython 3.11 或 3.12，无需模型密钥。每次选一个新目录。

```sh
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py split-example --scenario swapped --out .local/refund-split
```

预期退出 **2**，表示核对完成、仍有疑点。打开 `.local/refund-split/combined/index.html`。回执 R1 在两张表中都记作请求 Q2，财务流水却写 Q1。金额对得上，申请对不上。查看甲乙原记录，再[只改请求号作对照](community/openjiuwen/REFUND_COMBINED.md)。

<details>
<summary>更多调查练习 · 模型错例、补件、工单冲突与回归</summary>

[接手一笔没查完的退款](community/openjiuwen/REFUND_PROGRESS.md)。两张表都写着 50 元，最后补来的审批只有 49.99 元。打开交接记录，看哪一步查出相差 1 分。

**只收到一句交班话？** [用同一句话换两份发起记录](docs/project/REFUND_QUESTION.md)。两笔都是 25 元，一笔已记账，一笔当时查不到。先问清对方指哪笔，再核对财务提到的回执。

## 只用 Python 找出一分钱的差异

在可信源码根目录用 CPython 3.11 或 3.12 运行。命令会生成新的合成账本，调用两个插件。每次选一个新的输出目录。

```sh
python -I -S -B -X utf8 community/openjiuwen/review_refunds.py example --scenario changed --cap-minor 5000 --out .local/refund-change
```

预期退出码 **2**，表示有一处需要人工核对。打开 `.local/refund-change/proof/index.html`。三条通知只涉及两张回执，总额没超 50 元，但上次第 2 行的 25.01 元在本期第 3 行变成了 25.00 元。[换条件再算或把证据交给别人](community/openjiuwen/REFUND_REVIEW.md)。

**两包材料单独看都没问题，放在一起为什么要停手？** 在源码工作台点[多笔交接](docs/project/SHIFT_HANDOFF.md#查漏单和跨包冲突)，展开「对照上游清单」，试试分包样例，选「两包都收到」。一份记录说配置已保存到 v2，另一份说回滚到 v1。下载两包原件和对账结果，用 Python 独立复核。

**多查一次能找到 1 分钱的差额吗？** 在[十笔请求练习](docs/project/SHIFT_HANDOFF.md#找出两笔一分钱差额)里，先只补查有多份工单的警示，再查所有警示。比较 Q1 和 Q14 的回执，找出两笔差额。即使都查到，仍有 9 笔业务待查，其中两笔没有回滚警示。整个过程无需模型密钥。

**金额对了，回执就是这笔的吗？** 在[源码工作台](docs/project/INVESTIGATION.md)点「调查退款或配置保存」，回放 openJiuwen 和 DeepSeek Flash 如何选择查询工具。首轮 44 次合成调查中，核验器拦下 8 次无依据的确认。按需规则答对 44 次，仍是默认离线路径。也可[只用普通 Python 复算](docs/project/INVESTIGATION.md#只用普通-python)，不用密钥。

**两个 Agent 都说重试，能照做吗？** 打开「其他项目」，[试试三份答卷](docs/项目源文件/RUNBOOK.md#独立核对多份建议)。看看转发同一份文件如何影响多数意见，下载原件和报告，[用一份 Python 文件独立检查](docs/项目源文件/RUNBOOK.md#多数意见会带来哪些重试)。也可[只把位置交给另一位助手](docs/项目源文件/RUNBOOK.md#让-agent-只查建议位置)。

**拿掉收据，助手还说退款成功吗？** [让三个人分开答题](docs/项目源文件/RUNBOOK.md#撤去读回后还会继续吗)。每人拿一张离线网页，可以[保存进度](docs/项目源文件/RUNBOOK.md#离线保存和续答单卷)，答完交回文件。也可以[让框架只答自己的一卷](docs/项目源文件/RUNBOOK.md#让框架只答自己的一卷)。同一笔分别保留读回、只换编号、撤去读回。找出缺证据还要继续和有证据却一律转人工的建议。收回三份答卷后，[按任一卷的题号查到同一笔](docs/项目源文件/RUNBOOK.md#从卷内题号找回同一笔)。

**两轮都错了三笔，究竟改好了什么？** 进入 `/effectwitness/workbench?view=decisions&mode=trial` 的「跨业务对照」。在 15 笔合成练习里切换两套规则，点第 7 笔发货，看看 B12 隐藏结果后为何会有人建议再发。还可[在本机重做这组对照](docs/项目源文件/RUNBOOK.md#一条命令重现风险转移)，无需模型或业务库。 拿到别人的文件时，先[核对原件和顺序](docs/项目源文件/RUNBOOK.md#只交接对照网页或数据)。

[连续处理合成退款](docs/项目源文件/RUNBOOK.md#连续处理合成退款)。在同一次 openJiuwen 启动中逐笔选择已提交、已回滚或暂时查不到。查看错误提议如何被拦下，再用普通 Python 重算原件，从报告中筛出仍要人工核查的请求。还可[只分享决策时的事实](docs/项目源文件/RUNBOOK.md#请其他-agent-复核本批决策)，让其他 Agent 独立作答。

在本机参考 Agent 首屏点[试判六次超时](docs/项目源文件/RUNBOOK.md#先做六题再核对建议)。先只看当时的记录做决定，再看后来查到了什么。也可把同一份匿名题面交给外部 Agent，取回建议，在两组原件上独立复核。

第三方拿到 `agent-task.json` 后，可以用[独立答题示例](docs/项目源文件/RUNBOOK.md#先做六题再核对建议)生成答卷，再用 `--check-advice` 搭配 `--explain zh-CN` 查漏答和错件。建议对不对仍要交给持有两组原件的人核对。

[在工作台查连续退款](docs/项目源文件/RUNBOOK.md#在工作台查连续退款)。最多 36 笔，可以逐题选、保存草稿，也可以给接手人发一张离线网页。收齐一至三份答卷后，按匿名编号核对建议。维护者用私有索引找到原序号和事件文件。 [比较改版前后](docs/项目源文件/RUNBOOK.md#比较退款改版和复发)，即使总分相同，也能看出哪笔退款新增了重试建议。保存核对单后，下次可以查同一个错误有没有再出现。

[跨批查重试](docs/项目源文件/RUNBOOK.md#跨批查重试)。按交接顺序核对 2～8 份答卷，分清同一笔复发和另一批出现同类建议。可直接查看各批最后一次仍有分歧的事件，并从原件复算核对单。

[比较退款风险](docs/项目源文件/RUNBOOK.md#比较退款风险)。总分提高时，检查结果不明的退款还有多少被建议重试。两三份答卷分数相同时，逐份查看错在哪里，回到原事件独立核查。

[复测共同错题与分歧题](docs/项目源文件/RUNBOOK.md#复测共同错题)。三份答卷都建议重试 10 笔结果不明的退款。并排核对最多三次同题复测，查清旧错改了几题、其他退款又错了几笔，再从原始记录复算。

[逐笔交接重试风险](docs/项目源文件/RUNBOOK.md#逐笔交接重试风险)。只要有一份答卷建议重发结果未明的退款，就能查到对应的原事件。整目录核对能发现漏交和放错位置的文件，接手人还能用原始业务库和答卷独立复算。

接手人可用清单指纹自动识别答卷顺序，缺哪份就补哪份。[ConfigCenter 三格对照](docs/项目源文件/RUNBOOK.md#核对-configcenter-的三种处置)可一次列出缺件，并区分同一版本下的不同配置项。

其他项目可在「试判六次超时 → 其他项目」导入已核实的参考动作和两至三份答卷，按请求编号查找重复错误。也可以用[单文件工具](docs/项目源文件/RUNBOOK.md#独立核对多份建议)在普通 Python 或 openJiuwen 中独立核对。

在「核对收到的答卷」里可并排看三份建议。比如退款结果还查不到，前两份都建议再退一次，第三份建议先停。点「重复误判」能直接看到是哪道题、哪几份选错，以及为什么要先停。整份对照可以连同原答卷一起保存，接手人可离线重算并取回每份原件。

在本机工作台试试[核对五路回复](docs/项目源文件/RUNBOOK.md#核对五路回复)。选 **CHECKOUT-71 → 少一批 → 用交班材料核对**。五个工具看过同样的两批合成材料，都说有两笔待处理。补回第一批才发现，这笔保存同时有成功和回滚的记录，还有一笔重复使用了旧证据。点两笔请求看原记录。切回「原始记录」可下载完整三批的结果，用普通 Python 独立复核。

也可以直接试[五笔请求的交班练习](docs/项目源文件/RUNBOOK.md#三批交班练习与独立核验)。如果丢了第一批记录，哪两笔还不能放行的请求会被漏掉？普通 Python 即可离线核对。

每笔操作都没问题，整组怎么还要人工核对？用普通 Python [从源码生成四组调查练习](docs/项目源文件/RUNBOOK.md#从源码生成四组调查练习)。接收人只用一份目录和三项指纹就能查出两版清单一起漏掉的会话。

收到的文件有误？[按缺件单补发和复原](docs/项目源文件/RUNBOOK.md#按缺件单补发和复原)。只补发缺少的原件，保留收件现场，在新目录重新核验两版清单和待办。

如果调查和原凭证分属不同同事，可以[向多位保管人分批收件](docs/项目源文件/RUNBOOK.md#向多位保管人分批收件)。工作台按文件指纹去重，列出还缺什么。收齐后再用终端核实业务结论。

[换班后核对原件](docs/项目源文件/RUNBOOK.md#换班后核对原件)时，可以对照上次记录，看到哪些材料曾经收过、这次却没拿到。只有本次重新提交的原件计入进度。

[用历史调查复测多版判断](docs/项目源文件/RUNBOOK.md#用历史调查复测多版判断)。两版工具都报四笔待人工，仍可能拦错了对象。RunProof 从同一组原件重算，逐笔列出漏拦、误拦和理由变化，也会检查整组有没有漏查。

[给第三方工具发题与批改](docs/项目源文件/RUNBOOK.md#给第三方工具发题与批改)。只交给工具两轮观察和一份空卷，原件和批改报告由维护者保管。五组全答对，仍可能有四组需要人工处理。

[只反馈错题位置并复测](docs/项目源文件/RUNBOOK.md#只反馈错题位置并复测)。保留第一次成绩，再检查整份修订卷。两次都只错一题，也能看出哪一题改对、哪一题新错。

[换一套题检查记录重合](docs/项目源文件/RUNBOOK.md#换一套题检查记录重合)。三组合成案例中，照填旧判断只答对一组，重新检查证据答对三组。改名的旧题不计入这个结果。

[从错题追查退款分歧](docs/项目源文件/RUNBOOK.md#从错题追查退款分歧)。收据是 25.00 元，初查时订单只记了 24.99 元。只看复查会漏掉这处异常。按题号能找出需要保留的调查原件。

[金额相同时核对收据行](docs/项目源文件/RUNBOOK.md#金额相同时核对收据行)。两条 25.00 元记录可能完全相同，也可能同号却指向不同订单。按题号找到具体行和差异字段，无需披露另一笔订单的编号。

[从退款错题取回原件并独立核验](docs/项目源文件/RUNBOOK.md#从退款错题取回原件并独立核验)。一次选择原件目录，按题查看缺件、下载调查和原凭证。离线配对能确认它们属于同一次执行，退款争议仍需单独核对。

[核对配置保存的版本和收据](docs/项目源文件/RUNBOOK.md#核对配置保存的版本和收据)。执行时记为 v2，调查时读到 v3，收据仍写 v2。按题对照这三处记录，下载原件并离线核验指定操作。确认当前版本还需重新只读查询。

[答对后交接业务待办](docs/项目源文件/RUNBOOK.md#答对后交接业务待办)。即使整卷全对，也可能要暂停配置保存和退款，另有一组需要补交原件。接手人可以按题查看原因，离线重算整份报告。

[按登记清单批量复测事故](docs/项目源文件/RUNBOOK.md#按登记清单批量复测事故)。先登记五起事故，第五组没有交答卷时，即使其他四组全部匹配，报告仍会标明缺了哪一组、哪一版。

</details>

## 先看三种结果

用本地浏览器打开[单文件演示](demo/rpf-133/index.html)，依次点 A、B、C。每格都从同样的退款超时开始。

| 场景 | 决策时知道什么 | 结果 |
| --- | --- | --- |
| A | 独立核对找到这笔退款的收据。 | Controller 放行一次配置写入。 |
| B | 事务已回滚和关闭，业务还是原状态。 | 确认无效果并结案。 |
| C | 当时读不到业务状态。 | 停写转人工。事后查到退款，配置仍没有写。 |

仓内 HTML 是合成业务上的历史 DeepSeek 回放，原试验记录了四次 Provider 请求，打开页面可完全离线。在仓库根用已安装且带 SQLite 的 CPython 3.11+ 运行下列命令。每次会生成一个新目录。

```sh
python -B -m demo.rpf133_offline rehearse
```

打开命令输出的 `html` 路径，和同目录的 `run/` 一起保存。输出也给出复核使用的 `reference` 路径。接手人把整个目录复制到匹配检出的同一受控范围，即可独立用 SQLite 和事件记录复核。新跑的 Provider 调用量为 0。 [演练与复核命令](docs/项目源文件/RUNBOOK.md#三分钟离线演练) · [当前阶段](docs/project/CURRENT_STATE.md)

现场也可在 Windows 用锁定的 openJiuwen SDK 实跑六格对照。框架使用本地固定模型回复，接手人只需普通 Python 就能核对页面和原始记录。 [openJiuwen 演练](docs/项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)

收到保存好的退款对照与可选的 ConfigCenter 受控保存对照时，可用同一条只读命令核对。两种场景分别使用自己的原件和可信摘要。 [核对两种业务场景](docs/项目源文件/RUNBOOK.md#核对两种已保存的业务场景)

收到两种场景的离线核对 ZIP 时，先核对压缩包摘要并解压，打开 `index.html`。包内有原件和普通 Python 核验入口。 [准备与复核离线 ZIP](docs/项目源文件/RUNBOOK.md#打包本机复赛核对目录)

在演练命令加上 `--config-center-port`，可以从本机测试实例读取讲解稿语言并生成 `brief.md`。讲解稿会标明配置版本或使用内置语言的原因。离线复核仍使用 HTML 与原始的 `run/`。 [ConfigCenter 演练](docs/项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言)

## 在网页调查一次会话

总览读不到数据时，「试判六次超时」和「核对五路回复」可以单独练习合成案例。原会话仍需另查。遇到「此浏览器暂时无法核对文件」，请保留文件和单独收到的指纹。换用支持核验的浏览器打开本机地址，点「重新检查浏览器」。

Windows 使用 PowerShell 7.2+、Node 22+ 和带 SQLite 的 CPython 3.11+。首次在仓库根运行 `npm ci`。[选择已安装的 Python](docs/项目源文件/RUNBOOK.md#环境) 设置 `$py`，把 `$node` 设为已安装的 Node 可执行文件的完整路径。

```powershell
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node
```

打开启动器给出的地址，确认后运行一次合成会话。在行动时间线找退款意图、超时、独立核验的退款收据和后续配置裁决。分别保存当前调查报告与原 Witness。调查是之后的读回，Witness 保存原执行记录。 [操作与恢复](docs/项目源文件/RUNBOOK.md#本地-reference-agent)

令 `$file` 指向保存的 JSON 文件，可以在停机后独立验证。

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file $file
```

`CONTENT_CHECKED_LOCAL` 表示本机复核内容通过，签发者状态为 `NOT_ESTABLISHED`。预期 SHA-256 从独立可信渠道取得。读回仍未确认时，把原件留给人核对再考虑写入。用启动器给出的 nonce 与停止脚本结束会话。 [只读核验与交接命令](docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)

## 核对收到的证据

- Reference Agent 需要调查报告、原执行凭证和各自的可信指纹。核验器检查两份文件是否对应同一次执行，并列出调查中保存的业务读回。 [核对 Reference Agent 交接](docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)
- 还没有文件时，在证据工作台选「核对 ConfigCenter 保存」→「用样本练习」。先按末份回执做判断，再揭开被遗漏的回滚记录。也可[用终端独立复核](docs/项目源文件/RUNBOOK.md#第一次复核配置保存)，在仓库根用已安装的 CPython 执行 `python -E -S -B -X utf8 -m integrations.config_center.review_practice --run .local/check-save --summary zh-CN`。首次选新目录，之后换成 `--verify` 复核。两次都退出 2。最后一份相同，第 1 份不同，必须停写。
- 在[证据工作台](docs/项目源文件/RUNBOOK.md#从工作台核对配置保存)点「核对 ConfigCenter 保存」即可接收调查、按清单找件或逐件核对，无需 Agent 会话。切换任务会清空选择。逐件核对时可用交接说明、可信指纹、原意图和说明登记的快照。网页和终端可[连续核对最多八份补件](docs/项目源文件/RUNBOOK.md#连续核对同一笔配置保存)。[接收已有调查](docs/项目源文件/RUNBOOK.md#接收已有配置调查)时，拿到记录和交接说明的两串可信指纹即可[在本机整理混放的文件](docs/项目源文件/RUNBOOK.md#在本机整理混放的文件)，标出同名异件、相同副本和缺件用途。可以[复制或下载补交清单](docs/项目源文件/RUNBOOK.md#请同事补交原件)，同一份文件只要一次。网页和终端可[核对同一份清单文件](docs/项目源文件/RUNBOOK.md#核对之前发过的清单)。分次补交后能[查看这次补了什么](docs/项目源文件/RUNBOOK.md#查看这次补了什么)、核对旧清单，重算吻合后可[下载整组原件](docs/项目源文件/RUNBOOK.md#下载整组原件)，解压后离线复核。帮同事[按补交清单找文件](docs/项目源文件/RUNBOOK.md#按补交清单找文件)时，可在本机匹配候选。用可信指纹核对用途后，可[逐份另存副本](docs/项目源文件/RUNBOOK.md#另存补交副本)。转交前另行确认需求。收到[新的快照](docs/项目源文件/RUNBOOK.md#追加一份配置快照)时，可在原记录上追加并另存。[对照两份调查](docs/项目源文件/RUNBOOK.md#对照两份配置调查)可定位首次不同，即使末件相同也能发现缺少的回滚证据。按文件名或指纹可查每份补件的引用次数和所在位置。也可[核对收到的差异报告](docs/项目源文件/RUNBOOK.md#核对收到的差异报告)，报告吻合后仍要看业务是否待人工。本机准备的条目可交给 JiuwenSwarm 或固定回复的 Pydantic AI。 [核对 ConfigCenter 交接](docs/项目源文件/RUNBOOK.md#核对一次-configcenter-保存) · [只读接入命令](integrations/jiuwenswarm/README.md)

- 两个准备命令加 `--save-entry` 可直接存本机注册文件。普通 Python 用 `--direct` 复核，有可信注册文件指纹时加 `--entry-sha256`。 [准备与核验注册文件](docs/项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据)

## Golden Demo

工程演示覆盖 `Production Change`、`Incident Remediation` 的有状态运行、失败调查、回归和只读发行判断。Java/Spring 控制面持有 PostgreSQL 元数据，配合持久 Python worker 与不可变制品存储。 `ELIGIBLE` 是证据检查的结果，发行权限另行授予。

```powershell
powershell -ExecutionPolicy Bypass -File demo/start-demo.ps1
```

所需环境与完整步骤见 [Golden Demo 指南](docs/DEMO.zh-CN.md)。

## 有证据支持的边界

当前 Reference 采用受控的合成业务、确定性验证与默认零 Provider。产品 CI 检查当前支持的行为，Canonical Gate 按实际运行、尝试和源码核对发行证据。 [当前状态](docs/project/CURRENT_STATE.md)记录最近结果和缺口。拟联动的系统及验收条件见[阶段报告](docs/project/STAGE_CLOSEOUT.md)。

本阶段证据、压缩包索引和参赛前的任务有各自入口。 [阶段收口](docs/project/STAGE_CLOSEOUT.md) · [证据索引](docs/项目源文件/HANDOFF_INDEX.md) · [参赛执行计划](docs/项目源文件/UPGRADE_REVIEW.md#参赛执行计划)

## 文档

| 用途 | English | 简体中文 |
| --- | --- | --- |
| 架构 | [Architecture](docs/ARCHITECTURE.md) | [架构](docs/ARCHITECTURE.zh-CN.md) |
| 可靠性语义 | [Reliability model](docs/RELIABILITY_MODEL.md) | [可靠性模型](docs/RELIABILITY_MODEL.zh-CN.md) |
| 工程演示 | [Demo](docs/DEMO.md) | [演示](docs/DEMO.zh-CN.md) |
| 术语 | [Glossary](docs/GLOSSARY.md) | [术语表](docs/GLOSSARY.zh-CN.md) |
| 历史验证与能力 | [Verification](docs/history/VERIFICATION_HISTORY.md) · [Capabilities](docs/history/CAPABILITY_HISTORY.md) | [验证](docs/history/VERIFICATION_HISTORY.zh-CN.md) · [能力](docs/history/CAPABILITY_HISTORY.zh-CN.md) |

[维护指令](AGENTS.md) · [产品合同](docs/project/PROJECT_BRIEF.md) · [决定](docs/project/DECISIONS.md) · [运行手册](docs/项目源文件/RUNBOOK.md) · [证据归档](docs/history/MAINTENANCE_ARCHIVE.md)

从仓库根执行网页和公开证据检查。 [运行手册](docs/项目源文件/RUNBOOK.md#快速校验)

```sh
python -B ci/verify-public-docs.py
python demo/verify-golden-demo.py --root . --json
npm test
npm run typecheck
npm run build
```
