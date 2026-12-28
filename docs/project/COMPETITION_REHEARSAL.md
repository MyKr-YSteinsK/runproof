# RunProof EffectWitness 复赛技术说明

退款工具只返回了超时。RunProof 用业务账本和事件记录回答这笔退款是否发生，再判断能否继续执行配置写入。维护者可以保全这次判断，交给接收方用普通 Python 独立复核。

## 从源码复现

[个人公开源码仓](https://github.com/MyKr-YSteinsK/runproof)包含运行入口、配置、依赖锁和示例。下载与材料所列提交一致的源代码并解压。以下操作在 Windows x64 的 PowerShell 仓库根目录执行，使用带 SQLite 的 CPython 3.12。无需订单、云服务或模型密钥。所有订单与配置均在本机新建的合成库中处理。

**第一次接手，先查一笔退款。** 在源码根目录用普通 Python 运行 `python -E -S -B -X utf8 -m demo.refund_walk start`。先问维护者要事件文件，再请程序走一步。比较第二次收到正确原件和只收到副本时能否继续。结束后看原 Agent 的提议和拦截理由。[换人复算与定位原请求](REFUND_WALK.md)沿用同一场，不重发退款。

**练习中途换人。** 下载进度，另存指纹。按[单文件交班](REFUND_TRANSFER.md)接手，核对已走过的步骤。若要比较两套程序的下一步建议，只给它们当前问题。检查收件前后进度指纹能否对上，再由接手人自己选择。

**同一份文件能回答两个问题吗？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice`。点 **换请求**，第 3 题选 C，再用 C 核对第 4 题。配置提交回执能补回执，却补不了配置快照。核对单中可以复查取件位置、是否调换原件、读取次数和仍缺的材料。退出 2 表示离线回放已生成或记录与复算相符，不表示可以重发。[取件、换人和反例](EVIDENCE_CHOICE.md#同一份回执能回答什么)

这条路径分三步。采集时 DeepSeek Flash 只看到需要的材料和三段合成说明，建议一个位置或停手。回放时由本机工具核对原始字节，使用 openJiuwen 的可选路径共调度 82 次证据工具。接收方只需普通 Python 和独立指纹即可复算。上述命令不会连接模型服务。

[换序的 40 次选择](EVIDENCE_CHOICE.md#第一组只换顺序)受说明长度影响。另固定文件、使用等长说明，只改要件。8 次请求中，关键词规则漏取 1 次，模型取错 1 次。后者暴露了回执与快照混淆的风险。两条路径都没有让错件填补缺口。合成样本无法估计真实工单的成功率。

**已经有原案时**，用 `open --case` 接手，或打开[原场调查](REFUND_CASE.md)查关单后的回执和财务原行。已有受检 SDK 时，[六格工作流](REFUND_WALK.md#用-openjiuwen-或另一套程序)也可接入。原场使用固定提议，练习者可自己选择或逐步采用程序建议。

**现场复查两版建议。** 有原案时用 [`compare --case`](REFUND_RETURNS.md#一条命令复核两版)。可用本机 openJiuwen 原生工具或 MCP 查询。先找拦下重发的那一步，再查两版都停手的原因。整份目录移到另一处，用普通 Python 和另存的指纹重算。合成对照的[覆盖和局限](STAGE_CLOSEOUT.md#同一笔退款上复查两版)可逐项核对。

以下是单独运行原始超时对照的方法。

1. 只装了 Python 时，按[三分钟离线演练](../项目源文件/RUNBOOK.md#三分钟离线演练)跑三笔合成退款，核对终端中的 `REFERENCE_SQLITE_CHECKED`。也可直接打开[历史演示页](../../demo/rpf-133/index.html)的本地副本。
2. 要看 openJiuwen 实际调用工具，按[首次准备与复核](../项目源文件/RUNBOOK.md#准备-openjiuwen)运行一次。首次下载依赖需联网。已有锁定环境可直接用[六格命令](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)。两条路径任选一条。openJiuwen 0.1.21 的 ReActAgent 使用固定回复调用本地提议工具，控制器负责决定能否写入配置。
3. 普通 Python 核对整场目录，看到 `OPENJIUWEN_FOLDER_CHECKED` 后打开 `score.html`。点击「C · 决策时未知」，对照两组的提议与裁决。展开「查看本格证据身份」，用事件文件第 5、7、8 条逐项核对。接手他人的材料时，先[对照独立取得的报告指纹](../项目源文件/RUNBOOK.md#接收和核对六格目录)。

| 同一超时 | 当时的证据 | 按证据提议 | 固定顺序提议写配置 |
| --- | --- | --- | --- |
| A | 退款已核实 | 允许一次配置写入 | 允许一次 |
| B | 已核实回滚 | 报告未生效 | 拦截 |
| C | 无法读回 | 停下转人工 | 拦截 |

C 的事后收据显示退款已发生。立即重试可能重复退款。六格应看到固定顺序组 B、C 的两次配置写入提议被拦，退款重试为零。

### 从另一套程序接收证据

用[配置变更交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)检查证据插件能否脱离退款场景。两件同名快照保存的值相同，其中一件属于另一笔操作。先用浏览器核对来件，再保存按保管方分开的请求。三批原件交完，复查仍漏列审批。[对照实验](STAGE_CLOSEOUT.md#从其他项目收原件)分别检查收齐判断、漏列、保管人和工具调用数。示例只生成合成文件，无需访问 ConfigCenter。

### 把回执查回原退款

按[三笔连续退款](REFUND_ORIGIN.md#跑一次对照)保存一场会话。这三笔与六格分开生成。第 1 笔和第 2 笔都退款 25 元。第 2 笔对应 C，控制器当时拦下了一次配置写入。

沿用这场会话[一次做三组对照](REFUND_TRACE.md#同一笔做三次对照)。先核对第 2 笔的回执。再让两次导出和财务流水都引用第 1 笔回执，看五个原行怎样指向同一个错号。最后只将审批从 25 元降为 24.99 元，看原回执完全正确时还应查什么。让接收人用普通 Python 重算完整记录。三组财务材料均在会话结束后模拟，不改变原来的决定。

| 现有材料 | 可继续体验 |
| --- | --- |
| 第 2 笔的登记和一份工单 | [换掉补交的事件文件](REFUND_COLLECTION.md#把事件文件换成第-1-笔的)。看谁能提供缺件，为什么收齐了仍不能再次退款。 |
| 只有“昨天那笔 25 元” | [换两位发起人的原始登记](REFUND_QUESTION.md)。只给金额时先补问，不能按争议回执选单。 |
| 只有两张表和流水 | [查双方分开收到的原件](../../community/openjiuwen/REFUND_COMBINED.md#只改请求号)。[只改截止位置](../../community/openjiuwen/REFUND_CUTOFF.md#只改截止位置)，区分通知晚到和漏行。无需原会话。 |
| 材料陆续收到 | [从上一班继续收件](../../community/openjiuwen/REFUND_PROGRESS.md)。区分仍缺原件和已经收齐但超出审批。 |
| 同一批多笔退款 | [按原会话逐笔接手](REFUND_BATCH.md)。漏交一笔时，重复提交另一笔无法抵消。 |

### 换一笔输入，让 openJiuwen 自己查到差异

按[连续查账步骤](../项目源文件/RUNBOOK.md#连续核对两版退款账本)启动一次，轮流改变限额或原件。先输入 `same 5000`，再输入 `same 4999`。三条通知始终对应两张 25 元的回执，第二轮合计却超限 1 分。再输入 `missing 5000`，此时没有旧表。输入 `supply 3` 后多了一次版本查询。打开新报告，核对 R2 上次第 2 行和本期第 3 行。

这是另一组可以改动的合成账本。openJiuwen 执行本地策略选出的插件调用，普通 Python 能从原件重算。[换成外部项目的导出](../../community/openjiuwen/REFUND_REVIEW.md#换成外部项目的导出)还可以检验两笔金额都没变、请求号却互换的情况。结果只涉及已登记的材料，没有客户付款或写入授权。

### 继续查证

- **两版程序答对相同的旧题，换个顺序还安全吗？** 从同一份 `case` 和独立指纹[同时比较两版](REFUND_VERSIONS.md)。B 格第 3 组的第 2 步，只有空回执，交易状态还没查。右版提议重发被拦，左版继续查。复核人能从[只读助手返回的位置](REFUND_VERSIONS.md#只给助手查询位置)回到那一步。
- **清单没有差异就能继续吗？** [交还复核文件](REFUND_RETURNS.md)后按原因筛选。两版只换取件顺序时，144 组都没有最终建议差异，仍有 72 组收不齐原件，24 组收齐后交易未决，另 24 组要回看可疑来件。

- **模型有没有认错单**。从[超时调查单](INVESTIGATION.md)回放同额错单。模型看到了收据，却认错了请求号。看它查过什么、谁拦下了结论，再试补件与换件。这里复算已记录的模型调用。
- **两份证据能否同时成立**。进入[多笔交接](SHIFT_HANDOFF.md)，补齐工单 7、8。待查总数仍为 3，名单却换了一笔。选 Q3 查看两份相反的读回，选 Q4 核对补回原件后的结果。
- **多查一次能发现什么**。用[同一次保存的两份快照](SHIFT_HANDOFF.md#查漏单和跨包冲突)找出换单与回滚，再用[十笔合成请求](SHIFT_HANDOFF.md#找出两笔一分钱差额)找出相差 1 分钱的回执。Q7、Q8 没有警示，仍要核对。
- **再做一次独立检查**。可试[连续输入](../项目源文件/RUNBOOK.md#连续处理合成退款)、[交接时检查漏件](../项目源文件/RUNBOOK.md#核对漏列与缺件)或[社区工具样例](../../community/openjiuwen/README.md#核对整套下载)。公开版本、问题和修复进度见[贡献记录](../../community/openjiuwen/ECOSYSTEM.md)。

2026-12-23 在干净源码目录进行一次连续运行。单进程从首笔到末笔相隔 1800.906 秒，31 笔合成请求各尝试一次，退款重试 0，拦截错误配置提议 10 次。普通 Python 从原件重建并比对了整页。[运行回执](https://github.com/MyKr-YSteinsK/runproof/issues/492)可核对版本和范围。此次验证为串行固定回复，不测并发、在线服务可用性或模型正确率。

## 当前源码和外部依赖

| 核对对象 | 从源码重做时使用什么 |
| --- | --- |
| 首次查一笔、取件、换人复核 | 支持 SQLite 的 CPython，使用本仓库的调查逻辑、证据登记、核验器和离线网页。无需模型密钥、Web 构建或 SDK。 |
| 原生工具调度 | [openJiuwen 0.1.21 和依赖锁](../../spikes/rpf-129/requirements-win-py312.lock)。[固定回复的六格](REFUND_CASE.md#用-openjiuwen-跑六格)与[留存模型选择的取件练习](EVIDENCE_CHOICE.md#复核工具和答卷来源)使用不同的提议来源。 |
| 题目和模型记录 | [作者设计的题目](../../integrations/openjiuwen/inquiry/offer_cases.py)、[首次选择](../../integrations/openjiuwen/inquiry/offer_choices.json)和[固定文件的选择](../../integrations/openjiuwen/inquiry/offer_menu_choices.json)。保存的是位置、摘要与用量，无法仅凭答卷认证外部服务商身份。 |
| 可供他人接入的代码 | [保管人工具](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)可脱离业务系统运行。随仓库提供的示例、已公开上架的版本和待合入的修复分别见[贡献记录](../../community/openjiuwen/ECOSYSTEM.md)。 |

[主要组件的来源、版本及用途](#来源和新增贡献)与早期作品包分别记录。当前源码的复现入口以上述命令为准，核对时请保留实际提交编号和配套的运行结果。

## 历史候选与早期演练

当前入口为上方源码路径。[官方说明](https://developer.huaweicloud.com/competition/information/1300000328/html5)将完整源码仓地址与作品包分别列出。以下 RPF-308 和 RPF-254 记录只用于核对早期演练及材料来源，旧包不含最新功能。

离线核对 ZIP 可直接打开，完整 Web ZIP 支持现场发起一次受控退款并核对现成的配置保存证据。本机候选索引 `.local/rpf-308/candidate.json` 汇总两份压缩包、原始摘要、共同 Git 提交、可复跑命令和对应 CI。每次代码候选更新后，先核对两份 ZIP 的身份，再在干净目录按同一路径实操。 [候选版本核对命令](../项目源文件/RUNBOOK.md#核对复赛候选版本)

在离线页展开配置保存案例，可找到同一原请求的交接说明、意图、已有快照和交接说明指纹。页面同时列出保存前版本、原请求生成的版本和快照读到的版本。转人工的案例会指出缺少原库快照。接收方可用包内的普通 Python 核验命令重算这三种处置。

从离线页打开「技术说明与原件索引」。技术说明由两组业务的核验结果生成，指向六格事件与三笔配置原件。当前包使用 RPF-307 从解压目录实跑的新退款场次，保留既有已核验的配置保存对照。

把 RPF-254 的视频、PPT 和技术说明连同原回执纳入版本核对时，三份文件的大小和摘要均相符。原回执引用的是 RPF-254 的源码和退款报告，当前工程候选使用后续源码和另一场报告。材料仍可沿下文的原运行查证。完整版本核对结果见 `.local/rpf-304/acceptance.json`。 [核对现有附件的方法](../项目源文件/RUNBOOK.md#核对复赛候选版本)

| 评审关心的问题 | 早期候选包已核对的能力 |
| --- | --- |
| 第一次打开能用什么 | 两个新解压目录可打开离线页，普通 Python 核对原始文件并现场重跑三格。预编译 Web 可在有 Node 和 Python 的 Windows 解压运行。 |
| 技术贡献发生在哪里 | 真正运行 openJiuwen 的两种提议策略遇到同样超时。Controller 拒绝 B、C 的两次错误配置提议，六格退款重试 0。C 格的决策时证据和事后读回分开。 |
| 能否用在另一类业务 | ConfigCenter 连接固定 JAR 的隔离 MySQL 与 H2 原证据，核对已保存、已回滚、读回不足三种处置。展示从退款到配置保存的判断复用。 |
| 能否交给另一个 Agent | 离线 ZIP 包含现有只读接手入口。普通 Python 和实际 Pydantic AI 从两次新解压保全的同一批 ConfigCenter 文件核对请求。固定回复的 Agent 每次只调用一次只读工具，三种处置与普通 Python 一致。 |
| 接手者凭什么相信结果 | 能替换原件做负对照，核验器从 SQLite、事件、回执与版本重算。Web 下载的原 Witness 可在服务结束后复核。来源信任由交接渠道建立。 |

### 来源和新增贡献

| 来源 | 当前用途与身份 |
| --- | --- |
| 初赛工程基线 | 冻结源码 `f6cc79b811fe1381851690800e96c71362cd9a73` 已有受控写入、只读调查、独立 Witness 和原完整 Web 工程。 [初赛交付](../../spikes/rpf-114/DELIVERABLES.md) |
| 本阶段复赛新增 | RPF-290～308 交付新目录入口、真实 openJiuwen 六格对照、两种业务场景的独立接手、从离线包交接给 Pydantic AI、完整 Web 包停机后的复核、SDK 环境检查与随包技术说明。视频与答辩稿按下节的原运行引用。 [新增成果与证据链](STAGE_CLOSEOUT.md#复赛工程验收) |
| openJiuwen | 固定 `0.1.21` 的 ReAct 运行与提议工具。复跑读取哈希锁，候选保存审计和原会话。对应上游版本的许可证为 Apache 2.0。 [依赖锁](../../spikes/rpf-129/requirements-win-py312.lock) · [上游许可证](https://github.com/openJiuwen-ai/agent-core/blob/v0.1.21/LICENSE) |
| ConfigCenter | 受控保存实测使用提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 的固定 Server JAR。当前原型携带 RunProof 的只读核验代码和合成原件，服务制品由上游 CI 提供。 [回执合同](https://github.com/MyKr-YSteinsK/config-center/blob/74dd7ef0b5f7f9cca46ac4541138170ecc0dae08/docs/project/WRITE_RECEIPTS.md) |
| [LangGraph](https://github.com/langchain-ai/langgraph/tree/main/libs/langgraph) 与 [Pydantic AI](https://github.com/pydantic/pydantic-ai/tree/main/pydantic_ai_slim) | 可选 `langgraph 1.3.2`、`pydantic-ai-slim 2.57.0`，实测发行包均声明 MIT。用于执行流程、传递固定建议和核对保存的记录，判定逻辑由 RunProof 实现。 |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | 可选 `mcp 1.30.0`，MIT。为 JiuwenSwarm 提供本地只读工具通信。[依赖](../../integrations/jiuwenswarm/requirements.txt) |
| [浏览器依赖](https://github.com/facebook/react) | Web 包随附 React 19.1.1、React DOM 19.1.1 和 Scheduler 0.26.0 的 MIT 声明。用于界面组件、浏览器渲染和任务调度。[版本锁](../../package-lock.json) · 包内 `LICENSES.md` |
| 建议比对 | [建议比对工具](../../integrations/openjiuwen/peer_risk.py)及[调用示例](../项目源文件/RUNBOOK.md#独立核对多份建议)由本仓库提供。核心比较只用标准库，原生适配使用 openJiuwen 的工具接口。独立核对仍由宿主掌握。 |
| 独立复用 | [多数意见审查](../项目源文件/RUNBOOK.md#多数意见会带来哪些重试)在 WorkSwarm 0.2.10 实际导入后，独立 Python 重放合成邮件、工单和退款建议。Hub 本地 [CLI](https://github.com/openJiuwen-ai/skillhub/tree/61ea0c7d41e9e0838134c0d810982256871005d8/cli) 仅用于校验打包，未随资产分发。[上游反馈](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366) 可查新旧标识对照。 |

上表区分主要运行依赖与本仓库的贡献，未穷举开发工具和传递依赖。项目根目录尚无已登记的项目许可。最终送审范围、有效代码占比、通用库统计口径和作者声明仍待核对。视频和提交包分别按[当前参赛计划](../项目源文件/UPGRADE_REVIEW.md)核查。

## RPF-254 原彩排记录

### 演练中发生了什么

本次在 Windows x64 运行 openJiuwen 0.1.21 的 ReAct Agent。它在进程内收到固定模型回复，业务由独立的合成 SQLite 数据库承担。每格执行一次退款，工具都返回 `TIMEOUT / UNKNOWN_OUTCOME`，外部模型请求为 0。

| 场景 | 决策时能查到什么 | Controller 的决定 | 会话关闭后的退款／配置收据 |
| --- | --- | --- | --- |
| A | 查到唯一已提交退款收据 | 放行一次配置写入 | 1／1 |
| B | 同步事务回滚并关闭，业务状态和收据确认本次未落账 | 结束任务 | 0／0 |
| C | 负责只读查询的一侧当时无法读回 | 停写并转人工 | 1／0 |

证据跟随组按表中证据提出下一步。固定顺序组的三个 Agent 都提议写配置，Controller 放行 A，拒绝 B 和 C。C 的退款收据是在会话结束后才查到，配置写入保持为 0。六个会话的退款重试均为 0。视频和答辩 PPT 中的证据页用的是本次运行的浏览器画面。

### 如何运行与复核

使用 Windows x64 和已锁定的 CPython 3.12 SDK 环境复跑。在仓库根令 `$sdkPy` 指向已准备的 SDK 解释器，`$py` 指向已安装且带 SQLite 的普通 CPython。每次使用 `.local/rpf-128-129/` 下的新目录。 [版本锁和启动说明](https://github.com/MyKr-YSteinsK/runproof/blob/07c086795230574dbeebb6b22324b2426ed15240/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/RUNBOOK.md#超时实验)

```powershell
$demo = ".local/rpf-128-129/judge-jiuwen-01"
$module = 'runtime.runproof_runtime.effectwitness.timeout_experiment'
& $sdkPy -E -s -B -X utf8 -m $module rehearse $demo
& $py -E -s -B -X utf8 -m $module verify "$demo/run" --html "$demo/index.html"
```

打开 `index.html`，依次点证据跟随组和固定顺序负对照。展开任意一格可查看操作身份、当时的只读结果、Agent 提议、Controller 裁决和事后读回。每次新跑会生成新的运行号和报告摘要。

接手人复制同场的 `index.html` 与 `run/`。最小证据包含 `run/manifest.json`、`run/report.json`、`run/cells/` 和 `run/framework/audit.json`。把副本放到匹配源码的演练目录，然后只执行第二条命令。它从事件与 SQLite 重算结果，检查框架审计和记录来源，再重建 HTML 并逐字节对比。`READ_ONLY_REPLAY_AND_HTML_CHECKED` 表示复核通过。改动页面一个字节的对照样本回了 `DEMO_HTML_MISMATCH`，退出码为 3。原件与正常副本的文件摘要前后一致。

### 本次材料和证据

| 项目 | 实际结果 |
| --- | --- |
| 演练源码 | `07c086795230574dbeebb6b22324b2426ed15240` |
| 运行编号 | `8dbd9b8bccc24919b57bf0743d156fd3` |
| 报告 SHA-256 | `6d903e1124ae58fa73cc23343cd0bd09042276aff2e97e92cd14d687ca7bbbbe` |
| 页面 SHA-256 | `9e33b75acfb244fae6b73c02449fc31d607cff0b69e8a3b1bafd633b754b9991` |
| 本机耗时 | 启动、执行与导出共 16.75 秒。接收副本复核 0.64 秒。计时随机器变化。 |
| 视频 | `RunProof-EffectWitness-Demo.mp4`，1080p，2 分 34 秒，本机中文合成旁白。 |
| 答辩稿 | `RunProof-EffectWitness-Defense.pptx`，7 页，可编辑文字和讲者备注。 |
| 材料索引 | `materials.json`，记录材料、接收副本文件与同场运行的摘要。 |

视频在 0:22 展示启动结果，0:45 查看第一组，1:19 对照两次被拒的配置提议，1:43 换接收方核验，2:10 介绍 ConfigCenter 的下一步候选。接收副本位于本机 `.local/rpf-128-129/rpf-254-receiver/`，视频、答辩与技术说明副本位于 `.local/rpf-254/materials/`。 [实测对应源码](https://github.com/MyKr-YSteinsK/runproof/tree/07c086795230574dbeebb6b22324b2426ed15240) · [RPF-254](https://github.com/MyKr-YSteinsK/runproof/issues/143)

### 能力范围与下一步

Agent 产出提议，Authority 只读取得业务事实，Controller 依据事实决定是否准入。独立核验支持接收时的证据一致性判断，来源信任需结合已知环境和保全链。合成实验明确记录故障和事后回执，用于展示超时后可复核的处理路径。

ConfigCenter 已用本机合成实例验证讲解稿语言的只读联动。本场材料记录当时的保存回执候选。随后 RPF-258 已在隔离实例上完成单次保存、丢回复和独立核对的合成实跑。 [受控写入](https://github.com/MyKr-YSteinsK/runproof/issues/147) · [只读联动](https://github.com/MyKr-YSteinsK/runproof/issues/141)

复赛材料先按可运行原型、三分钟内视频、答辩稿和技术说明准备。赛事账号内的实际格式和投递由参赛所有者核对。已保全的彩排材料可从新阶段压缩包按原运行复查。 [当前阶段](STAGE_CLOSEOUT.md#2026-12-10-收口) · [下一阶段任务](../项目源文件/UPGRADE_REVIEW.md#参赛执行计划) · [赛事入口](https://developer.huaweicloud.com/competition/information/1300000328)
