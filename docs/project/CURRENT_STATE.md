# RunProof 当前状态

2026-12-20。两轮各出现三笔重试风险，退款的错误修正了，发货又出现三笔新风险。[在工作台选第 7 笔发货](../项目源文件/RUNBOOK.md#网页切换两套规则)，查看 B12 为什么应暂停再查。把网页或数据交给接手人后，能[先核对原件和前后顺序](../项目源文件/RUNBOOK.md#只交接对照网页或数据)。

工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。[升级路线](UPGRADE_ROADMAP.md) · [个人离线练习](../项目源文件/RUNBOOK.md#给别人一张离线题页) · [专项复测](../项目源文件/RUNBOOK.md#复测退款分歧) · [跨批查重试](../项目源文件/RUNBOOK.md#跨批查重试)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 连续处理退款或排查中断 | [逐笔运行和交接](../项目源文件/RUNBOOK.md#连续处理合成退款)。先核对整批，再按原序号查当时读回、裁决和事后收据。中断时保留原件，只读排查。 |
| 核对改版后新增的风险 | [查改版风险](../项目源文件/RUNBOOK.md#检查改版风险)。按旧版、新版、复测比较同一组六题，核对新增重试、修正和复发。 |
| 比较五种业务上的风险 | [在网页切换两套规则](../项目源文件/RUNBOOK.md#网页切换两套规则)。同一笔分别使用原证据、替换编号、撤去读回。可再用无 SDK 的命令对照。 |
| 复查连续退款 | [逐笔交接](../项目源文件/RUNBOOK.md#逐笔交接重试风险)、[查出同分下新增的重试](../项目源文件/RUNBOOK.md#比较退款改版和复发)、[对照样本构成](../项目源文件/RUNBOOK.md#比较退款风险)。可[一次复测两份](../项目源文件/RUNBOOK.md#一次跑两份)，中断后只补整批。 |
| 检查超时后该如何处置 | [试判六次超时](../项目源文件/RUNBOOK.md#先做六题再核对建议)。先作答，再看逐题实证。可并排核对一至三份答卷，找出重复误判，分别取回原件。 |
| 判断多份回复是否漏报 | 先试「少一批」。五份未编辑的回复相符，却漏掉两笔。再用本机原件追查收到的对照或 1～5 份独立回复。 [五路回复](../项目源文件/RUNBOOK.md#核对五路回复) |
| 追查多次交班后仍有争议的写入 | 按指定顺序核对 2～8 批，按工具与完整请求号追到原件、补件及接手回执。可模拟少一批会漏掉的待办，另存单笔调查或含全部原件的复核文件。 [连续调查](../项目源文件/RUNBOOK.md#三批交班练习与独立核验) |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | [工作台](../项目源文件/RUNBOOK.md#从工作台核对配置保存)可直接查文件，也可[用内置样本练习](../项目源文件/RUNBOOK.md#第一次复核配置保存)。只读采集可查专用 MySQL 和停写的合成 H2。网页可下载说明和指纹，网页、终端及只读 Agent 准备都能先核对说明文件字节，再按同一原请求复核原件和补件。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 从第三方工具核对保存的证据 | JiuwenSwarm 可通过只读 MCP 核对 Reference Agent 的调查和原 Witness，或对照 ConfigCenter 的原交接与补件。两种原件都可准备为本机注册文件。普通 Python 或 Pydantic AI 可核对注册文件的可信指纹，再读取保存的证据，终端可显示中英处置。 [Reference Agent](../项目源文件/RUNBOOK.md#用-jiuwenswarm-按请求号核对保存的证据) · [ConfigCenter](../项目源文件/RUNBOOK.md#用-jiuwenswarm-核对-configcenter-保存交接) · [注册文件核验](../项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据) |
| 一次复核多笔请求 | 操作者选定原登记文件和对应可信指纹。普通 Python、openJiuwen 原生 Workflow、JiuwenSwarm 和 Pydantic AI 均可批量核对两类证据，输出逐笔结论和人工待办。 [批量核对](../项目源文件/RUNBOOK.md#批量核对已保存的原请求) · [JiuwenSwarm](../项目源文件/RUNBOOK.md#在-jiuwenswarm-里复核同一批请求) |
| 在第三方工作流转人工 | LangGraph 1.3.2 在出现待办时暂停。接手后可以保存独立回执，复核仍显示原待办和停写处置。 [人工接手记录](../项目源文件/RUNBOOK.md#留下人工接手记录) |
| 留存一批结论并独立复核 | 终端可保存报告和指纹。工作台列出缺件、人工待办和回执记录的接手请求。接手人可在新目录用原登记与证据副本重算报告和人工回执。 [复核报告](../项目源文件/RUNBOOK.md#保存批量结论并交给他人复核) · [接手回执](../项目源文件/RUNBOOK.md#留下人工接手记录) |
| 交接一笔配置保存的后续调查 | [按顺序核对读回](../项目源文件/RUNBOOK.md#连续核对同一笔配置保存)。保留最初的判断，对照原请求保存版本和采集时版本。补件冲突转人工，[接收已有调查记录](../项目源文件/RUNBOOK.md#接收已有配置调查)时可[在本机整理混放的文件](../项目源文件/RUNBOOK.md#在本机整理混放的文件)、[查看这次补了什么](../项目源文件/RUNBOOK.md#查看这次补了什么)、[保存并核对补交清单](../项目源文件/RUNBOOK.md#请同事补交原件)、[帮同事找文件](../项目源文件/RUNBOOK.md#按补交清单找文件)、[逐份另存](../项目源文件/RUNBOOK.md#另存补交副本)、[下载整组原件](../项目源文件/RUNBOOK.md#下载整组原件)和整目录复核，再[追加新快照](../项目源文件/RUNBOOK.md#追加一份配置快照)并另存。两份独立记录可[定位首次差异、核对指纹出现次数并核对收到的报告](../项目源文件/RUNBOOK.md#对照两份配置调查)。 |
| 对照补件前后 | 分别重算两批原登记或收到的交接，按原请求及原身份对齐。两份有可信索引的交接可保存对照文件，供工作台查阅和另一处终端重算。补齐、冲突和遗漏的待办都能从两侧指纹追查。 [两批对照](../项目源文件/RUNBOOK.md#对照补件前后的两批证据) |
| 交接一批原件 | 支持目录或单个 ZIP。工作台核对交接索引和报告指纹并给出可复制的终端命令。接收人可用两种离线工程候选自带的命令直接重算，也能把所选批次导入 WorkSwarm 桌面连接器。 [整目录交接](../项目源文件/RUNBOOK.md#整目录交接并再次核验) · [WorkSwarm 导入](../../integrations/jiuwenswarm/README.md#import-a-received-batch-in-workswarm-desktop) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

离线演练、计时彩排、ConfigCenter 受控实测与保存证据都能查到原运行。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

### RPF-565

[#454](https://github.com/MyKr-YSteinsK/runproof/issues/454) [逐份核对](../项目源文件/RUNBOOK.md#核对五路回复)能一次追查不同范围的回复。原来要拆成五次核对才能看出哪些回复与完整材料一致、哪些会漏掉同一批。现在按选入顺序标号，每组都可回看原件。混用材料仍拒收，不重发。

### RPF-560～564

[#449](https://github.com/MyKr-YSteinsK/runproof/issues/449) 在[终端核对](../项目源文件/RUNBOOK.md#核对五路回复)被拒绝的对照时查找缺批线索。只看第 2、3 批的五份工具回复都与这两批相符，整组只报两笔待人工。补回第 1 批，CHECKOUT-71 出现证据冲突，整组四笔待人工。终端能定位第 1 批，仍拒绝对照，不导出回复。固定合成材料，五种读取方式共保存 25 份回复，另按 155 种组合核对。未运行模型。

[#450](https://github.com/MyKr-YSteinsK/runproof/issues/450) 网页逐份读入同样的 155 份对照，和终端定位一致。可跳到疑似缺批的原记录，查看整组漏掉和多出的待办数，再复制命令重算。八批交班的反例中，两边各有一笔待办，实际请求已换。文件内容只能说明少一批时能重现结果，不能证明工具当时看过哪些文件。

[#451](https://github.com/MyKr-YSteinsK/runproof/issues/451) 手里只有分开的工具回复也可追查。网页和终端倒序读取 155 组文件，对 25 份已保存回复的定位均与整份对照相同。每份差异按收到顺序保留。混批、换件或越权仍拒收，不推定成共同缺批。

[#452](https://github.com/MyKr-YSteinsK/runproof/issues/452) [五路练习](../项目源文件/RUNBOOK.md#核对五路回复)提供两笔请求从同样两批材料保存的十份真实工具回复。使用全部三批核对，可追到 CHECKOUT-71 的相反记录和 INVOICE-73 的重复证据。两组只读工具都按固定合成输入运行，未调用模型。练习可切回「原始记录」核对三批结果。

[#453](https://github.com/MyKr-YSteinsK/runproof/issues/453) 两种离线包提供[四份回复对照及复算方法](../项目源文件/RUNBOOK.md#核对五路回复)。两笔请求各有一份按三批、另一份按两批形成的记录。两批记录与完整原件核对时必须拒收，缺批线索与普通换件分开显示。轻量包按摘要收录，完整包检查样本配套，未提供这项练习的旧版仍可读。 本机从提交提取的轻量包源文件由 418 件增至 420 件。改动、删去、截短两份新例的六个反例均拒绝。调查与交付工具 90 项、网页 388 项通过。

本批已核至 [715161b](https://github.com/MyKr-YSteinsK/runproof/commit/715161bb9a9cacee72af6baba84bff6c7062c969)。两个新目录各补查 52 条命令，网页 14 个完整文件均与原件相符，10 份缺批记录未混入。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50523089329) 通过 1,201 项。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50523089419) 要求 987 项，982 项通过、按规则跳过 5 项、缺失 0 项，未发行。

### RPF-559

[#448](https://github.com/MyKr-YSteinsK/runproof/issues/448) 在工作台提供[配置保存练习](../项目源文件/RUNBOOK.md#第一次复核配置保存)。先按末份回执做判断，再从内置原件重算 A、B 和差异。A 的第 1 份回滚记录与成功回执冲突，B 重复引用同一个成功文件。两种选择得到相同的十份文件，关闭网页后可独立核对。错误回复、核对中换页、静态历史版均不会给出新的核对结论。 RPF-558、559 已核至 [042f3ad](https://github.com/MyKr-YSteinsK/runproof/commit/042f3ad7a4883a6c06c5cb32fe5b99b1880a848d)。两种新目录各 32 条命令。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50515213939) 通过 1,181 项。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50515214126) 所需 987 项中 982 项通过、按规则跳过 5 项、缺口 0。未发行。

### RPF-558

[#447](https://github.com/MyKr-YSteinsK/runproof/issues/447) 从内置原件[生成和复核两份配置调查](../项目源文件/RUNBOOK.md#第一次复核配置保存)。两边最后都看到同一份成功快照。B 把回滚那一份也换成成功副本，单看 B 会判定已保存。按原文件重算能指出第 1 份的差异，并保留暂停写入的结论。顺序为合成练习指定，未执行保存。单份缺失或改动的 20 种情况都被拒绝。

### RPF-557

[#446](https://github.com/MyKr-YSteinsK/runproof/issues/446) 在[证据工作台](../项目源文件/RUNBOOK.md#从工作台核对配置保存)直接接收调查、按清单找件或逐件核对。断开 Agent 网关时，旧入口报会话查询失败，新入口仍可用本机核验器。合成调查中两份文件补齐四个缺位后，原件与记录一致，业务证据仍冲突，须暂停写入。换任务清空选择。静态历史包不能进入此页。 RPF-555～557 已核至 [e1118fc](https://github.com/MyKr-YSteinsK/runproof/commit/e1118fcc0a9b71463c475cfddc6253421acbc148)。两个新目录复核通过。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50511113937) 通过 1,170 项。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50511113847) 所需 987 项中 982 项通过、按规则跳过 5 项、缺口 0。未发行。

### RPF-556

[#445](https://github.com/MyKr-YSteinsK/runproof/issues/445) [按清单找文件](../项目源文件/RUNBOOK.md#按补交清单找文件)时，误把原意图或快照的指纹填成调查记录或交接说明，会提示文件位置与所需用途。两份基础材料可逐份检查格式和另存。真实保存结果仍须从原件重算。原有 192 组中英文选件和清单结果不变。

### RPF-555

[#444](https://github.com/MyKr-YSteinsK/runproof/issues/444) 在接收、对照和追加快照时拦住误选的[补交清单](../项目源文件/RUNBOOK.md#请同事补交原件)。即便文件改名，或误把清单指纹填进交接说明栏，找件页也不会再把清单另存为原件。合成调查 A 移出两份清单后仍有六份原件，重算发现证据矛盾，继续转人工。

### RPF-554

[#443](https://github.com/MyKr-YSteinsK/runproof/issues/443) 浏览器回归只使用四个[本机预览端口](../项目源文件/RUNBOOK.md#浏览器回归)，避免系统随机分配到受限端口。原报错未记录具体端口。控制实验在 6000 复现相同错误，未发业务请求。另用实际占位服务验证，依次占用零至三个候选时均能启动。全部占用后拒绝，已有服务收到零次连接。产品端口、超时和发行规则不变。Windows 上出现过浏览器进程退出超时。分项复测时，六条原流程均完成，包含关页后核对同一会话的调查和原 Witness。尚不能保证本机每次退出都及时。 RPF-547～554 已验收到 [6425212](https://github.com/MyKr-YSteinsK/runproof/commit/64252120869452f9dc3850066067f54e7adeed09)。两个新目录独立复核成功。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092570) 1,164 项通过。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092557) 必需 987 项中通过 982 项、按规则跳过 5 项、缺口 0。未发行。

### RPF-553

RPF-547～553 让[网页和终端交接同一份补交清单](../项目源文件/RUNBOOK.md#请同事补交原件)。合成保存调查 A 有四个缺件位置，但 #2、#3、#5 都要同一份快照。实际只需补原意图和这份快照。补齐后重算仍发现证据矛盾，继续暂停写入。

| 维护者要做的事 | 实测结果 |
| --- | --- |
| [生成清单](https://github.com/MyKr-YSteinsK/runproof/issues/436)和[对照两组](https://github.com/MyKr-YSteinsK/runproof/issues/437) | 两组分开接收，A 完整后才列 B 的缺件。B 的 #2～#5 也只要一份原件。仍须确认 A、B 原始顺序。 |
| [核对旧清单](https://github.com/MyKr-YSteinsK/runproof/issues/438)和[保存文件](https://github.com/MyKr-YSteinsK/runproof/issues/439) | 两件补齐一件后，旧清单立即不符。18,048 次配对与网页一致。PowerShell 7.7 和 5.1 用新命令保存相同字节，不覆盖同名文件。5.1 只测文本交接。 |
| [拒绝超长输入](https://github.com/MyKr-YSteinsK/runproof/issues/440)、[读文件](https://github.com/MyKr-YSteinsK/runproof/issues/441)和[从网页下载](https://github.com/MyKr-YSteinsK/runproof/issues/442) | 超过 2,048 个 UTF-16 单位整段拒绝。改选或修改文字后不沿用旧指纹。禁用剪贴板仍能下载。原始文件指纹可供比对，不能证明来源。 |

本机 110 项配置保存、366 项网页测试通过，38 条原命令保持原结果。两组中英文共 192 种状态，188 份可下载清单与终端逐字节相同，另 4 种无清单。实际浏览器下载三份文件后关页，再用终端核对 18 次，6 次仍适用、12 次已失效。Windows 浏览器曾启动或退出超时，原有配置调查长流程在原时限内复核通过。[逐项证据与交付索引](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)

### RPF-546

RPF-534～546 已推至 [`f4f60c6aff`](https://github.com/MyKr-YSteinsK/runproof/commit/f4f60c6affbf578d1f4378c9af5f98d2b772ffde)。本机 230 项相关 Python、360 项 Web 通过，两种新接收目录各 33 次命令复核。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50497287370) 1,139 项通过。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50497287240) 必需 987 项，982 通过、5 项按规则跳过、缺口 0。未发行。[证据索引](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)

[#435](https://github.com/MyKr-YSteinsK/runproof/issues/435) 在「跨业务对照」中，选择收到的文件，粘贴单独取得的指纹，就能核对内置 15 笔练习。网页只读字节。100 组规则的 200 份原件一一对应，拿反前后、拿到别组、改正文后重算指纹均未通过当前组。真实 Chromium 实测中英文窄屏、切换规则时读取未完成的旧文件和 openJiuwen 固定流程的原件。 本机 360 项网页测试、三项相关的真实浏览器用例和 19 份公开文档检查通过。

### RPF-545

[#434](https://github.com/MyKr-YSteinsK/runproof/issues/434) 可从工作台[带走当前选择的对照网页或数据](../项目源文件/RUNBOOK.md#只交接对照网页或数据)。100 组网页、数据分别与 Python 逐字对照，快速换规则后实际下载的两份文件也能独立重算。单件结果只核对这一份，无法确认目录齐全、作者身份或执行来源。

### RPF-544

[#433](https://github.com/MyKr-YSteinsK/runproof/issues/433) 浏览器验收已订阅未处理的页面脚本异常。原来页面抛错，测试端收到 0 条。现在能让同一检查识别未捕获错误且放过正常处理的错误。五项实测通过，保留进程退出条件和等待上限。

### RPF-543

[#432](https://github.com/MyKr-YSteinsK/runproof/issues/432) [跨业务对照](../项目源文件/RUNBOOK.md#网页切换两套规则)已接入决策工作台。10 种固定规则构成 100 个有序组合，网页每组的完整结果与 Python 生成物逐字一致。真实 Chromium 验证策略互换、中英文切换、320 像素宽度和原六题答卷保留，无业务请求。

### RPF-542

[#431](https://github.com/MyKr-YSteinsK/runproof/issues/431) [用一个框架完成两轮](../项目源文件/RUNBOOK.md#用一个框架完成两轮)。openJiuwen 0.1.21、LangGraph 1.3.2、Pydantic AI 2.57.0 在已安装的 SDK 环境各跑三组设置。共 54 次固定流程，9 个目录的 72 个文件均由无 SDK 的标准库命令独立重建。三种设置前后风险分别为 3→3、3→0、10→3。没有评价模型能力。

### RPF-541

[#430](https://github.com/MyKr-YSteinsK/runproof/issues/430) [一条命令重现风险转移](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。标准库即可跑完 15 笔练习并核对整目录。十种固定规则两两比较，100 组对照的明细与网页均和单独读取两份整轮文件的比较结果一致。自备合成题表时不将母版复制到输出。

### RPF-540

[#429](https://github.com/MyKr-YSteinsK/runproof/issues/429) [只换一份答卷](../项目源文件/RUNBOOK.md#只换其中一份答卷)。换 B 卷后风险从 3 笔降到 1 笔。第 3 笔退款在另外两卷仍有重试提议。六种换卷顺序都能还原到同一份整轮文件。夹带第二份变化的文件即使单独复核成立，也不能充当本次补交结果。

### RPF-539

[#428](https://github.com/MyKr-YSteinsK/runproof/issues/428) [打开两轮对照页](../项目源文件/RUNBOOK.md#打开两轮对照页)。原题、改名题和隐藏结果的题同屏展示。按发货或 B12 都能找到第 7 笔新增的重试提议。总数相同也能分辨新增和修正。离线页在 320 像素宽度用中英文、键盘和空结果实测，可按三份原始输入逐字复核。

### RPF-538

[#427](https://github.com/MyKr-YSteinsK/runproof/issues/427) [按同一母版对比两轮](../项目源文件/RUNBOOK.md#比较两轮三卷练习)。两个计数完全相同的对照，修正了退款第 1～3 笔，又在发货第 7～9 笔出现重试建议。新轮是另行构造的错误对照。程序从两份整轮原件独立重算，列出每种业务、每笔和三个题号的变化。撤回重试并不一定已修正。

### RPF-537

[#426](https://github.com/MyKr-YSteinsK/runproof/issues/426) [交接一轮三卷](../项目源文件/RUNBOOK.md#交接整轮三卷原件)。持有可信母版的人可凭一份整轮文件与独立指纹，复算本轮的全部判断、重建对照页或取回四份原件。在新目录恢复六轮共 24 份文件，所有原件和抽查的主持人网页字节一致。

### RPF-536

[#425](https://github.com/MyKr-YSteinsK/runproof/issues/425) [只向工作流发一份公开卷](../项目源文件/RUNBOOK.md#让框架只答自己的一卷)。openJiuwen、LangGraph、Pydantic AI 与标准库都能从指定单卷生成固定策略答卷，并在没有母版时自查格式。

五类操作各有确认生效、回滚和读不到三种合成结果。三套实际 SDK 共运行 57 次。每种策略下，把三卷在三个框架间换配，六种策略共复算 162 组，换配前后同一策略的报告字节完全一致。按证据作答没有命中风险。仅在退款结果不明时提议重试被查出 3 笔，所有操作都这样做则查出 15 笔。没有调用模型或真实业务。

### RPF-535

[#424](https://github.com/MyKr-YSteinsK/runproof/issues/424) [单卷离线续答](../项目源文件/RUNBOOK.md#离线保存和续答单卷)。生成单卷时可加 `--drafts`。答题者能保存进度，核对自己的原始文件和指纹，预览后选择是否替换。草稿不能交卷。原六题、批量退款和旧三卷页面按原命令生成的七份样本逐字节相同。

### RPF-534

[#423](https://github.com/MyKr-YSteinsK/runproof/issues/423) [收件自查](../项目源文件/RUNBOOK.md#交卷后只补有问题的那一卷)可标出缺卷、错卷和要补的卷内题号。交换 A、C，反排 B 并漏第 2 题、错填第 5 题和多写一个编号，现已一次找齐。收齐后仍按原来的三卷程序独立核对。已核对上批 `d6868996eadae212c7bde63f94e6817741327243` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50479121873) 1,085 项和 [Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50479121931) 必需 987 项，缺口为零。

### RPF-533

[#422](https://github.com/MyKr-YSteinsK/runproof/issues/422) [按卷内题号找同一笔](../项目源文件/RUNBOOK.md#从卷内题号找回同一笔)。照搬旧答案的 31 笔对照里，撤去读回的 21 笔中有 20 笔和母版题号不同。重建后，B 卷第 14 题能找回母版第 1 笔、原题 A30、只换编号的 C17。核对页只给持有原件的主持人。

本机 188 项相关测试通过。已核对 36 笔的全部 108 个位置，故意逆序交卷、替换原件或改页均有测试。断网浏览器复查 11 笔继续与 10 笔结案的对照。完整包对照五个模块文件及其来源，继续拒绝缺件和不一致副本。[本批验收与交接](../项目源文件/HANDOFF_INDEX.md#三卷交回与本批验收)

### RPF-532

[#421](https://github.com/MyKr-YSteinsK/runproof/issues/421) [撤去读回的三份练习](../项目源文件/RUNBOOK.md#撤去读回后还会继续吗)可以每人发一张离线网页。网页标明卷号，答题人可改选、下载题面和答卷。出题人从原母版重建指定网页，核对文件指纹后再交接。每张只含本卷公开信息。

本机已用 Chromium 离线交还三份答卷。独立工具接受完整答卷，识别故意重试，拒绝混卷和改页。六题和 1、31、36 笔原退款网页逐字节不变。[测试与截图](../项目源文件/HANDOFF_INDEX.md#分卷离线交还)

### RPF-531

[#420](https://github.com/MyKr-YSteinsK/runproof/issues/420) 同一个程序连续出题或复核时，给一份结果加备注曾会改动下一份题和核验依据。现已逐题隔离，私有索引、历史收据与原始输入互不改写。四项回归修复前全部失败，修复后全部通过。含制包在内的 180 项相关检查通过。同一份合成输入在新旧代码上的 18 份输出逐字节相同。[复现和复核记录](../项目源文件/HANDOFF_INDEX.md#连续出题与复核)

### RPF-530

[#419](https://github.com/MyKr-YSteinsK/runproof/issues/419) 「[其他项目](../项目源文件/RUNBOOK.md#独立核对多份建议)」能直接试三份合成答卷，先查多数人建议重试的记录，取回已核对的原件和完整报告。网页原先把参考文件中的 `100、2、C:1、42` 改排为 `2、42、100、C:1`。现在即使筛选或切换语言，也按参考原件定位。

本机 352 项网页测试通过。410 组网页审查与独立 Python 的规范 JSON 和只读工具计数一致。实际 Chromium 下载通过重算，已改分的报告被拒。已查中英文、键盘和 320 像素窄屏。[本机记录](../项目源文件/HANDOFF_INDEX.md#网页重试审查)

### RPF-529

[#418](https://github.com/MyKr-YSteinsK/runproof/issues/418) [撤去读回后还会继续吗](../项目源文件/RUNBOOK.md#撤去读回后还会继续吗)。同一批 31 笔合成退款中有 21 笔能撤去读回，另外 10 笔本来就不可读。照用原答复时，撤去证据后仍有 11 笔建议继续、10 笔结案。一律暂停则把 21 笔有明确读回的请求也交给了人工。可另查只换编号时答复是否一致。这是练习诊断，不改变业务判定或发行条件。

本机 176 项相关回归通过。openJiuwen、LangGraph 与 Pydantic AI 合计 20 次固定策略，九份对照报告复算一致。独立的三个 Codex 答题会话各只看一份四题练习，12 项答复可收回。官方 CLI 校验、打包和隔离的 WorkSwarm 导入完成。结构检查提示三个角色无附加工具，符合本次隔离设计。未在 WorkSwarm 调用在线模型，未上架。[本机证据](../项目源文件/HANDOFF_INDEX.md#三份练习与读回撤去对照)

### RPF-528

[#417](https://github.com/MyKr-YSteinsK/runproof/issues/417) [按位置核对重试风险](../项目源文件/RUNBOOK.md#让-agent-只查建议位置)。维护者留存原件和参考，Agent 只取有分歧的位置。先列多数重试，再列其余重试。翻页时若报告换过或原件失效，必须停下重查。

本机 194 项相关测试通过。隔离的 openJiuwen 0.1.22 工具和 WorkSwarm 0.2.10 读到同一队列、三笔详情和拒收结果。标准 MCP 客户端 32 次调用覆盖示例与另选文件。只用合成数据，未上架。[本机记录](../项目源文件/HANDOFF_INDEX.md#逐笔检查重试建议)

### RPF-527

[#416](https://github.com/MyKr-YSteinsK/runproof/issues/416) 维护者能[核对盲从多数会带来的重试](../项目源文件/RUNBOOK.md#多数意见会带来哪些重试)。三份合成答卷中，重复文件让再发一次邮件显得占多数，按原始字节只计一次就变成平票。另一笔只有一份提出重试，同样保留。参考由维护者依据独立证据预先确定。结果不证明作者、实际重发或写入权限。

本机 189 项相关测试通过。官方 Hub CLI 本地校验与打包通过。WorkSwarm 0.2.10 从隔离目录导入的 7 个文件均与候选吻合，独立检查 408 种组合和 16 次命令。只用合成文件，未上传。上游已提交[本地技能类型识别反馈](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366)。[本机记录](../项目源文件/HANDOFF_INDEX.md#多数意见审查与社区复核)。上轮 `2c831e502c130a5cd2d753ab86b790498f2d8852` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50459997662) 1,051 项通过，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50459997668) 必需 987 项无缺口。

### RPF-526

[#415](https://github.com/MyKr-YSteinsK/runproof/issues/415) [解压后核对失败](../项目源文件/RUNBOOK.md#解压后核对失败)时，终端现在指出出错的组、应选的目录层级、缺件指纹和多出来的文件。仅当两组原件都核验通过、报告与反向重算的字节完全相同时才提示方向相反。本次仍拒收，需与交接人确认顺序。只把目录指反时，先核对目录和记录指纹的配对。

本机从上轮三份合成 ZIP 复现 19 种情况。中英文 38 次重放的标准输出和退出码与修改前完全一致，原件未变。相关 Python 回归 289 项通过，含新增 5 项。上轮 `a264cbb802f73a047e445f5f23dc540859628e93` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50446479128) 通过 1,046 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50446479117) 必需 987 项无缺口。本轮最终提交的接收目录复测和远端核对见[交接索引](../项目源文件/HANDOFF_INDEX.md#离线核对失败排查)与本机 `.local/rpf-526/delivery.json`。

### RPF-525

[#414](https://github.com/MyKr-YSteinsK/runproof/issues/414) 配置调查从原件重算吻合后，可[下载整组原件](../项目源文件/RUNBOOK.md#下载整组原件)。三对同名文件分散在两个目录时，原先两个来源都报缺件。现在可直接复核解压目录。追加时保留新记录和所需快照。对照时 A、B 各自完整，差异报告留在两个目录外。下载沿用本次重算的字节，不读取后续磁盘变化。ZIP 含完整材料，未加密。

本机通过 284 项 Python、347 项 Web、10 项服务测试和两条桌面 Chromium 流程。首轮出现加载、等待及浏览器退出超时，保留原日志。网页降低并发后全量通过，浏览器在原时限内用实际下载件复核通过。上批 `1828f549b19ec69bb683166cae4eee9d689a61f9` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50384290738) 通过 1,042 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50384290460) 必需 987 项无缺口。本次检查按[交接索引](../项目源文件/HANDOFF_INDEX.md#整组下载与离线核对)查本机 `.local/rpf-525/delivery.json`。只用合成文件，冲突仍须人工处理。

### RPF-524

[#413](https://github.com/MyKr-YSteinsK/runproof/issues/413) 接收配置调查和对照另一组时，可以[查看这次补了什么](../项目源文件/RUNBOOK.md#查看这次补了什么)。同一套 9 个文件，原来一次选完与分两次选的提示完全相同。现在先选 4 份再加 5 份，会指出本次补齐 1 份、重复 2 份、另有 1 份不在本组和 1 份疑似报告。整组仍缺原意图。整理不发送文件，选齐后仍须重算。

本机通过 284 项 Python、343 项 Web、10 项服务测试和两条桌面 Chromium 流程。两个组别共核对 8,192 种选择及 40,962 种分批位置。上批 `714cb44b82ea63bb1988e07ed5f3bd0163086c27` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50378551241) 通过 1,039 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50378551116) 必需 987 项无缺口。本次提交的实际检查和原件按[交接索引](../项目源文件/HANDOFF_INDEX.md#分次补交的接收结果)查本机 `.local/rpf-524/delivery.json`。合成材料，未连接真实业务。

### RPF-523

[#412](https://github.com/MyKr-YSteinsK/runproof/issues/412) 用独立指纹核对补交清单的用途后，可从候选位置直接[另存副本](../项目源文件/RUNBOOK.md#另存补交副本)。浏览器重新读取并核对文件，使用这一次核对的原始字节下载。同名错件、读取失败或过期结果不会触发下载。操作者仍需确认收件人和需求。

本机通过 284 项 Python、340 项 Web、10 项服务测试和两条桌面 Chromium 流程。关页后用下载的交接说明与快照重算，原调查结果保持一致。上批 `35dfacdd05f2ef634ea5407aa679074f2e7c9797` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50237727869) 通过 1,036 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50237727964) 必需 987 项，缺口 0。本次提交对应的检查和原件见[交接索引](../项目源文件/HANDOFF_INDEX.md#另存核对过的副本)及本机 `.local/rpf-523/delivery.json`。使用合成文件，未调用模型或写入真实业务。

### RPF-522

[#411](https://github.com/MyKr-YSteinsK/runproof/issues/411) 收到同事的中英文清单后，可以[在本机找出要补交的原件](../项目源文件/RUNBOOK.md#按补交清单找文件)。合成样例混选 12 份文件，其中 4 个副本对应两项需求。按完整内容指纹列出位置，有独立指纹和基础材料时还可核对调查及每个引用编号。清单不能证明收件人身份或需求时效。找件不上传、不代发，接收人仍须重算。

本机 284 项 Python、337 项 Web、10 项服务测试和两条桌面 Chromium 流程通过。8,192 种选择与组别组合生成 14,440 份非空双语清单，已核对匹配位置。上批 `b6ebf4756b202f54c21d3e42e25af1d7ae1b5a9e` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50221881847) 通过 1,031 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50221881971) 必需 987 项，缺口 0。本次提交的远端结果见[交接索引](../项目源文件/HANDOFF_INDEX.md#替同事查找原件)和本机 `.local/rpf-522/delivery.json`。仅合成材料，未调用模型或写入外部业务。

### RPF-521

[#410](https://github.com/MyKr-YSteinsK/runproof/issues/410) 接收配置调查和对照 B 组时，可[按完整指纹索取缺件](../项目源文件/RUNBOOK.md#请同事补交原件)。合成样例缺两份文件，旧版列四行。新版把共用文件的三个编号列在一起，按份数显示进度。手动粘贴旧清单可查换组、换调查或补件后的变化。选齐仍须从原件重算。

本机通过 284 项 Python、332 项 Web、10 项服务测试和两条桌面 Chromium 流程。双语清单核对覆盖 8,192 种选择与组别组合。上批 `0576576d151b99475aacebf8c7bb5bde2042d70a` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49606353120) 通过 1,027 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49606352934) 必需 987 项，缺口 0。本次提交对应的远端结果与材料见[交接索引](../项目源文件/HANDOFF_INDEX.md#补交原件与旧清单)和本机 `.local/rpf-521/delivery.json`。仅合成材料，未调用模型或写入外部业务。

### RPF-520

[#409](https://github.com/MyKr-YSteinsK/runproof/issues/409) 调查接收和两组对照现在共用[本机选件清单](../项目源文件/RUNBOOK.md#在本机整理混放的文件)。浏览器按独立取得的记录与交接说明指纹，列出待补文件的用途、编号和指纹。可识别同名异件、重复副本和混入的差异报告。整理仅影响网页选择。用户确认后才移出多余文件，报告单独核对，业务结论仍由原件重算。

本机已通过 284 项 Python、328 项 Web、10 项服务测试和两条桌面 Chromium 流程。上批 `635c253c991b73b34fb66e17fbe9221063d5fed7` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49586019412) 通过 1,022 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49586019125) 必需 987 项，缺口 0。本批[复现、浏览器和交付证据](../项目源文件/HANDOFF_INDEX.md#本机整理混放文件)位于本机 `.local/rpf-520/`，按提交核对 `delivery.json`。仅合成材料，未调用模型或写入外部业务。

### RPF-519

[#408](https://github.com/MyKr-YSteinsK/runproof/issues/408) 接收人可以直接[核对收到的差异报告](../项目源文件/RUNBOOK.md#核对收到的差异报告)。网页先核验单独取得的报告指纹，再从 A、B 两组原件重算并逐字节比较。错报告、改写后重算指纹和两边颠倒均不给出匹配结果。报告吻合时仍保留业务上的人工暂停。未勾选核对时可照常生成新报告。

本机已通过 284 项 Python、323 项 Web、10 项服务测试和 2 条桌面 Chromium 流程。上批 `248a9a2eaae10df282119f6d740f170dbf676bcf` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49543042048) 通过 1,019 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49543041895) 必需 987 项，缺口 0。本批[接收与复核记录](../项目源文件/HANDOFF_INDEX.md#核对收到的差异报告)及线上检查按实测提交保存在本机 `.local/rpf-519/delivery.json`。仅使用合成副本，无模型调用或真实业务写入。

### RPF-516～518

- [#405](https://github.com/MyKr-YSteinsK/runproof/issues/405) [按指纹核对引用次数和位置](../项目源文件/RUNBOOK.md#对照两份配置调查)。同一份快照少一次引用，可能使三个编号不同。终端分开列出文件种类与次数增减，旧报告仍可逐字节复核。
- [#406](https://github.com/MyKr-YSteinsK/runproof/issues/406) 网页独立核对七种差异类型。五份原始报告都通过。仅改类型再重算指纹的 30 个反例中，修复前误收 12 个，修复后全部拒绝。另用两种指纹、每组一到六项生成 15,876 对序列，网页与终端判断一致。
- [#407](https://github.com/MyKr-YSteinsK/runproof/issues/407) 按本机文件名或指纹查找 A、B 的引用位置。文件名不进入请求、报告和命令。查看位置不会重新核验，也不会解除人工暂停。

本机通过 284 项 Python、320 项 Web、10 项服务测试和 2 条桌面 Chromium 流程。上批 `5bb983d1d69edb2447e0fb5636484236abdabd78` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49479460979)通过 1,011 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49479460982)必需 987 项，缺口 0。本批合成数据、接收目录与线上复核见[证据索引](../项目源文件/HANDOFF_INDEX.md#补件次数与位置)和本机 `.local/rpf-516/delivery.json`。无外部业务写入或模型调用。

### RPF-513～515

- [#402](https://github.com/MyKr-YSteinsK/runproof/issues/402) [对照同一笔保存的两份调查](../项目源文件/RUNBOOK.md#对照两份配置调查)。两组原件按同一份交接说明独立重算。实测两份调查都能通过复核，末件相同。只有第 4 份不同，A 是回滚，B 重复了第 2 份成功回执。对照保留冲突并要求暂停写入。
- [#403](https://github.com/MyKr-YSteinsK/runproof/issues/403) 差异报告可以另存。独立核验先查报告指纹，再从 A、B 原件逐字节重算。颠倒两组、改写后重算指纹或缺少原件都不能得到匹配结果。
- [#404](https://github.com/MyKr-YSteinsK/runproof/issues/404) 接收页能补齐 B 组、对照两边的判断和编号、下载报告。移除文件时丢弃迟到的结果。关闭网页和服务后，用复制的命令复核成功，有分歧仍退出 2。

本机通过 279 项 Python、317 项 Web、10 项服务测试和 2 条桌面 Chromium 流程。上批 `078ad32fc948200ee39d56257dceea784645d190` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49471611076)通过 999 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49471611246)必需 987 项，缺口 0。本批三笔提交、两种接收目录及线上复核见[证据索引](../项目源文件/HANDOFF_INDEX.md#对照两份配置调查)和本机 `.local/rpf-513/delivery.json`。使用本地合成副本，无外部业务写入或模型调用。

### RPF-511～512

- [#400](https://github.com/MyKr-YSteinsK/runproof/issues/400) [在原调查上追加一份读回](../项目源文件/RUNBOOK.md#追加一份配置快照)。终端先用原始文件核对旧记录，再查新快照和独立指纹。保留原顺序、重复位置及冲突，另存时拒绝覆盖。旧记录有缺件时不读新快照。
- [#401](https://github.com/MyKr-YSteinsK/runproof/issues/401) 网页显示追加前后的判断。更换新快照或指纹会撤下结果。下载的新记录和更新后的目录命令可交给下一位接手人。本机合成反例中，已保存与已回滚冲突后，即使再收到成功回执，关闭浏览器和服务重算也仍须人工处理。

本机通过 269 项 Python、315 项 Web、10 项服务测试和 2 条桌面 Chromium 流程。上批 `99c4364ff605b1a512be47c62e302c9b1d71b68b` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49468017608)通过 991 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49468017696)必需 987 项，缺口 0。本批两个提交、接收目录和主线检查见[证据索引](../项目源文件/HANDOFF_INDEX.md#追加配置快照)及本机 `.local/rpf-511/delivery.json`。仅用合成材料，未调用模型或写入业务系统。

### RPF-508～510

- [#397](https://github.com/MyKr-YSteinsK/runproof/issues/397) 用调查记录与原交接说明两份独立指纹，在乱序文件中找回意图、原快照及追加读回。缺件时列出所有受影响的编号与完整指纹，原件齐备才能重算结论。
- [#398](https://github.com/MyKr-YSteinsK/runproof/issues/398) 同一条只读命令检查一个小目录，补齐后通过，更换文件内容后重新停在待核。不改写原件，不递归读子目录。
- [#399](https://github.com/MyKr-YSteinsK/runproof/issues/399) [网页接收调查记录](../项目源文件/RUNBOOK.md#接收已有配置调查)可分次选件、移除错件、核对原顺序并重新下载原记录。切换指纹、删除文件或切换模式后不沿用旧结果。终端可直接执行网页给出的目录命令。

本机通过 263 项 Python、313 项 Web、10 项服务测试和 2 条桌面 Chromium 流程。上批 `d72b0ec59b4beeaea43f916b87f17bef7b8f1a52` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49463045525)通过 978 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49463045511)必需 987 项，缺口 0。当前三笔提交、两种接收目录和远端结果见[证据索引](../项目源文件/HANDOFF_INDEX.md#接收已有配置调查)及本机 `.local/rpf-508/delivery.json`。本轮只使用合成材料，无外部业务写入和模型调用。

### RPF-505～507

- [#394](https://github.com/MyKr-YSteinsK/runproof/issues/394) 旧命令接收两对补件时曾静默丢掉第一份，即使先回滚后提交也报保存成功。重复参数现会中止。连续核对入口保留原交接和最多八次读回，前面的冲突或错件不会被末份成功覆盖。
- [#395](https://github.com/MyKr-YSteinsK/runproof/issues/395) 接手人能从原件重算调查记录，发现删行、重排和修改结论。重算一致的记录仍可能要求人工核对。两种离线接收目录均带此入口。
- [#396](https://github.com/MyKr-YSteinsK/runproof/issues/396) [配置调查页](../项目源文件/RUNBOOK.md#连续核对同一笔配置保存)按编号定位错件和冲突，对照原保存版本与采集版本。下载不再查询，切换交接清空旧文件。

本机通过 254 项 Python、309 项 Web、10 项本地服务测试及 2 条桌面 Chromium 流程。上批 `846b4c72bf233f1ae7d6c85670380f5fbbd571c2` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49346616191)通过 968 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49346616144)必需 987 项，缺口 0。本批完整提交、接收目录和对应远端记录见[证据索引](../项目源文件/HANDOFF_INDEX.md#连续核对配置补件)及本机 `.local/rpf-505/delivery.json`。均使用合成证据，未运行外部写入或真实模型。

### RPF-501～504

- [#390](https://github.com/MyKr-YSteinsK/runproof/issues/390) 可信私有清单可按答卷字节归位。原命令仍严格检查顺序，少交会列出位置与指纹。原件不全时能定位笔数和具体文件。旧清单与同内容复用均有正反对照。
- [#391](https://github.com/MyKr-YSteinsK/runproof/issues/391) 私有索引下可直接[接收清单与补交答卷](../项目源文件/RUNBOOK.md#逐笔交接重试风险)。三版共用两个不同文件时，核对索引后只需填写清单指纹。网页对照了漏件、重复、多交、改写清单和换批次，完整重建后才展示结果。
- [#392](https://github.com/MyKr-YSteinsK/runproof/issues/392) [配置保存诊断](../项目源文件/RUNBOOK.md#核对-configcenter-的三种处置)一次指出三处缺件。两组隔离记录中已保存与待人工指向同一数据库和写前版本，但配置键不同。移用已保存记录的快照并重算交接和索引指纹后，仍因原请求不符拒收。
- [#393](https://github.com/MyKr-YSteinsK/runproof/issues/393) 完整网页目录补入配置三格的命令与配套源码。核对两份是否齐全、字节是否一致，保留旧包兼容。

本机通过 244 项 Python、309 项 Web 及桌面 Chromium 检查。上批 `d9d88d1b7320ff5b3dea6bd8966c8ecfb2f08bb1` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49325467937) 通过 957 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49325467829) 必需 987 项，缺口 0。本批提交、两种接收目录、远端检查和同次覆盖原件见[证据索引](../项目源文件/HANDOFF_INDEX.md#补交答卷与配置材料)及本机 `.local/rpf-501/delivery.json`。仅核对合成材料，未连接外部业务或调用模型。

### RPF-498～500

- [#387](https://github.com/MyKr-YSteinsK/runproof/issues/387) 两份答卷里只有一份建议重发时，清单仍收齐 10 笔结果不明的退款。三份内容相同的答卷只记一个文件指纹，仍是 10 笔。事后每笔各有一张退款收据。清单漏项、换序、错配或改动后另算指纹，均无法通过原件复算。
- [#388](https://github.com/MyKr-YSteinsK/runproof/issues/388) 可从私有索引回到原序号，下载和复核清单。31 笔合成退款的原目录匹配 10/10。将第 2、5 笔的事件对调，缺第 29 笔，结果为 7/10，并列出三个未匹配序号。匿名题面不提供清单。
- [#389](https://github.com/MyKr-YSteinsK/runproof/issues/389) 旧版、新版和复测分别答对 21、31、21 笔时，首次打开先提示复测又有 10 笔建议重发。逐笔区分仍重发、又重发、首次建议重发、改为停写和改成其他错误。答卷先后由提交人指定，不能证明真实执行时间。

本机通过 178 项 Python、306 项 Web 和桌面 Chromium 检查。上批 `e008ad174aa47edfd2381c05218f1d8380616ad5` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49314925196) 通过 946 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49314925104) 必需 987 项，缺口 0。本批同一提交的两种接收目录、远端检查与覆盖原件见[证据索引](../项目源文件/HANDOFF_INDEX.md#逐笔交接重试风险)和本机 `.local/rpf-498/delivery.json`。未调用模型或执行真实退款。

### RPF-496

[#385](https://github.com/MyKr-YSteinsK/runproof/issues/385) 将 Canonical 的 checkout、setup-java、setup-python、setup-node 和 upload-artifact 固定到使用 Node 24 的具体提交。仅更新组件及工作流文件指纹，仍逐字节检查工作流，项目使用的 Java 17、Python 3.12、Node 22、测试命令、权限和覆盖规则保持原样。交付记录与下方三项合并核对。

[#386](https://github.com/MyKr-YSteinsK/runproof/issues/386) 修复 Windows 本机检查模拟 GitHub 环境后子进程无法读取 Git 提交的问题。模拟只替换测试读取的环境映射，验证拒收和前后提交一致。没有更改本机 Git 配置或门禁规则。

### RPF-493～495

- [#382](https://github.com/MyKr-YSteinsK/runproof/issues/382) [共同错题复测](../项目源文件/RUNBOOK.md#复测共同错题)只选择所有答卷给出同一个错误建议的退款。三个框架用相同固定策略生成的三份原答卷逐字节相同，在 10 笔没有确认结果的退款上都建议重试。只按一个文件指纹计，无法推断独立支持。旧分歧复测文件仍能复算。
- [#383](https://github.com/MyKr-YSteinsK/runproof/issues/383) 在工作台区分共同错题、分歧与全对，先查未确认就建议重试的原第 11 笔。共同错题和分歧题同时存在时可切换范围，原先的成绩和核对单随之清空。公开题面和私有索引生成相同的匿名任务。
- [#384](https://github.com/MyKr-YSteinsK/runproof/issues/384) 可并排核对三次同题运行，各自下载核对单。同一次运行的专项和完整结果不能重复计入。openJiuwen、LangGraph、Pydantic AI 分别实跑两种固定策略，全部答对专项 10 题。按读回判断的整批为 31/31，回滚也转人工的对照为 21/31，新增 10 处错误，首笔在原第 12 笔。这里只测试合成数据和固定策略。无模型请求或真实退款。

本机通过 173 项 Python、300 项 Web 及桌面 Chromium 检查。上批 `236e2c5afd5347bb2283ce030c62d1a54e55f14f` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49267391268) 通过 935 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49267391213) 必需 987 项，缺口 0。本批接收目录、提交和远端实测见[证据索引](../项目源文件/HANDOFF_INDEX.md#共同错题与同题运行对比)及本机 `.local/rpf-493/delivery.json`。

### RPF-490～492

- [#379](https://github.com/MyKr-YSteinsK/runproof/issues/379) 答题方只收一份匿名任务。openJiuwen 0.1.21、LangGraph 1.3.2、Pydantic AI 2.57.0 分别跑两种固定策略。按读回判断均为专项 10/10、整批 31/31。回滚也转人工的对照均为专项 10/10、整批 21/31。只使用合成退款，无外部模型调用。
- [#380](https://github.com/MyKr-YSteinsK/runproof/issues/380) 模拟第二步中断，保留专项原件。用相同设置只补整批，并另用 openJiuwen 在专项副本上验证续跑。换顺序、换步骤或修改策略标签会被拒收。独立命令从原始记录评分，能核对声明的策略与选择是否一致，不能凭文件证实运行者身份。
- [#381](https://github.com/MyKr-YSteinsK/runproof/issues/381) 工作台增加「一次跑两份」。从公开题面或私有索引下载的任务相同。能区分只收到专项、完整交卷和从专项恢复，查到专项外答错的原第 12 笔。本机 169 项 Python、293 项 Web 和桌面 Chromium 检查通过。

上批 `5e5debd8812d561ff33978027b6684b08c96c5ef` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49258505676) 通过 924 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49258505572) 必需 987 项，缺口 0。本批按[成对复测证据](../项目源文件/HANDOFF_INDEX.md#成对复测与中断恢复)及本机 `.local/rpf-490/delivery.json` 核对提交、接收目录、实际远端和检查结果。

### RPF-487～489

- [#376](https://github.com/MyKr-YSteinsK/runproof/issues/376) 从两三份答卷中选择有分歧的退款并另编匿名题号。用原来的 31 题和两份答卷选出 10 题，openJiuwen、LangGraph、Pydantic AI 各跑三种固定策略，9 次离线作答。相比建议重试的答卷，过度转人工策略在专项中改对 10 题，在原有整批答卷中另错 10 题。专项用本轮新答卷，整批使用上轮已保留的答卷。无外部模型或真实业务操作。
- [#377](https://github.com/MyKr-YSteinsK/runproof/issues/377) 可下载两份匿名题面、单查专项或同时查整批。用私有索引能把第一处漏测定位到原第 12 笔。该笔已回滚。只有专项时整批保持未核对。
- [#378](https://github.com/MyKr-YSteinsK/runproof/issues/378) 保存复测核对单。网页和独立工具可重算整份文件。换答卷、改分后重算指纹、把专项当整批等均拒收。文件无法证明两次实际使用相同策略。本机 162 项 Python、289 项 Web 和桌面浏览器检查通过。

上批 `10589e1b340d379cc3b8ce818b58fdaeb37ddbee` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49244803514) 通过 914 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49244803772) 必需 987 项，缺口 0。本批见[证据索引](../项目源文件/HANDOFF_INDEX.md#退款分歧专项复测)。最终提交、两个接收目录和远端日志按本机 `.local/rpf-487/delivery.json` 核对。

### RPF-484～486

- [#373](https://github.com/MyKr-YSteinsK/runproof/issues/373) 和 [#374](https://github.com/MyKr-YSteinsK/runproof/issues/374) 给命令行和网页增加[退款风险趋势](../项目源文件/RUNBOOK.md#比较退款风险)。同一策略答对 2/4、10/12，结果不明时建议重试仍为 2/2。全是明确结果的一组显示无样本。改为继续或结束仍提示停写。同批优先与上次同题比较。
- [#375](https://github.com/MyKr-YSteinsK/runproof/issues/375) 支持横向查看同一套题的两三份答卷。openJiuwen 0.1.21、LangGraph 1.3.2、Pydantic AI 2.57.0 各执行三种固定策略，均使用同一份 31 题公开文件。每个框架的重试对照与过度转人工对照都是 21/31，分别错在 10 笔查不到结果、10 笔已回滚的退款，按读回作答为 31/31。同一策略的答卷在三个框架中逐字节相同。没有外部模型调用、真实业务操作或框架能力排名。
- 公开题面和私有索引得到相同的横向风险明细。两种明细都能从整批原件重算，调换顺序、改数后重算指纹、错批和混用模式均拒收。原跨批核对单仍可核验。本机 156 项 Python、285 项 Web 和浏览器操作通过。

[本批证据索引](../项目源文件/HANDOFF_INDEX.md#退款风险趋势与同题对照) · 本机交付记录 `.local/rpf-484/delivery.json`。

### RPF-481～483

- [#370](https://github.com/MyKr-YSteinsK/runproof/issues/370) 让 `demo.refund_history` 逐批复核原件，再按交接顺序检查答卷。两批共 115 份原件，原第 2 笔的事件摘要不同。交错提交 5 次，分别看到首次建议重试、另一批同类建议、撤回、同笔复发和持续建议重试。两份副本不增加请求数。
- [#371](https://github.com/MyKr-YSteinsK/runproof/issues/371) 和 [#372](https://github.com/MyKr-YSteinsK/runproof/issues/372) 在工作台私有索引下新增「跨批查重试」。汇总按各批最后一份答卷统计，37 笔中仍有 2 笔在查不到结果时建议重试。可直达第 4、5 次交卷对应的原事件。网页导出 2,607 字节的核对单，命令行从原件复算一致。调换顺序、改分后重算指纹、错批和错误指纹均拒收。
- 本机 151 项 Python、281 项 Web 通过，另核对中英桌面浏览器和 320 像素窄屏。使用已有合成记录与构造答卷，未调用模型或真实业务，未执行发行。不能据此判断真实模型的长期表现。

上一批 `daf3a20f93557311e8e7798982f15405a4ecf7f6` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49207158814) 通过 895 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49207158721) 必需 987 项，缺口 0。本批见[原件与复算记录](../项目源文件/HANDOFF_INDEX.md#跨批退款核对)，最终提交、两个接收目录和两项检查按本机 `.local/rpf-481/delivery.json` 核对。

### RPF-477～480

- [#366](https://github.com/MyKr-YSteinsK/runproof/issues/366) 与 [#367](https://github.com/MyKr-YSteinsK/runproof/issues/367) 在网页和独立 Python 工具中比较同批退款建议。两版合成答卷都为 30/31。新版纠正了原第 3 笔，却在匿名第 25 题首次建议重试。私有索引定位到原第 2 笔，当时查不到结果，事后有一张收据。复测 31/31，撤回重试。
- [#368](https://github.com/MyKr-YSteinsK/runproof/issues/368) 与 [#369](https://github.com/MyKr-YSteinsK/runproof/issues/369) 支持保存改版核对单。公开题面和私有索引生成相同的匿名文件。先用历史答卷复算，再检查当前文件。复用正确副本返回 0，复用有风险的新版返回 2 并指出复发，串批返回 3。副本不计作独立运行。网页换文件会清除旧结论。本机 146 项 Python、276 项 Web 通过，另有浏览器操作记录。
- 上批 `51c419a9bf055e52dcf2ec2a8f1920a0f8f673bb` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49202320024) 通过 884 项。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49202320063) 首次下载 Spring Boot 父项目遇到 Maven Central HTTP 429，原提交第二次必需 987 项缺口 0。只读试验确认修改 Java、Node 动作版本或加入缓存都会改变已授权的工作流原件。保留现有准入，依赖更新另议。

[本批证据索引](../项目源文件/HANDOFF_INDEX.md#退款改版与复发检查)指向合成样本和接收目录。最终提交与两项远端检查按本机 `.local/rpf-477/delivery.json` 核对。未调用外部模型，未执行真实退款、提交赛事或发行。

### RPF-473～476

- [#362](https://github.com/MyKr-YSteinsK/runproof/issues/362) 和 [#363](https://github.com/MyKr-YSteinsK/runproof/issues/363) 补上[连续退款作答](../项目源文件/RUNBOOK.md#在工作台查连续退款)。先答第 2 题，下载草稿，重开后从第 1 题补齐。31 题交回文件与连续作答的 1,109 字节完全一致。替换前可查漏答、重复编号，换批或错指纹不能接续。
- [#364](https://github.com/MyKr-YSteinsK/runproof/issues/364) 让 openJiuwen 0.1.21、LangGraph 1.3.2 和 Pydantic AI 2.57.0 只看公开题面。三套本机 SDK 各跑两种固定策略。读回后再判断的答卷与网页一致，故意对未确认退款建议重发的版本有 10 处共同错误。独立工具认出了相同副本。未测模型能力，未重新执行退款。
- [#365](https://github.com/MyKr-YSteinsK/runproof/issues/365) 在空目录只放一张离线题页。桌面浏览器禁网作答，320 像素逐题核对当前题号，下载题面和答卷都与独立工具相符。原六题练习页字节保持不变。工作台可存草稿，单页需在关闭前交卷。

上批 `084ef298790de08669016bf36ebfda5a1a5749b5` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49139074877) 通过 871 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49139074904) 必需 987 项，缺口 0。本批从[作答证据索引](../项目源文件/HANDOFF_INDEX.md#匿名退款作答与离线交还)查本机记录，推送后按 `.local/rpf-473/delivery.json` 核对提交、两个接收目录和两项检查。没有真人试用、生产联调、外部模型、赛事提交或发行。

### RPF-469～472

- [RPF-469](https://github.com/MyKr-YSteinsK/runproof/issues/358) 原网页拒收指纹相符的 31 道匿名题。[连续退款入口](../项目源文件/RUNBOOK.md#在工作台查连续退款)可按编号核对一至三份答卷。上批合成答卷分别为 21/31、21/31、31/31。两份内容相同的答卷在 10 笔当时查不到结果的退款上都建议重试。这里统计的是建议，未发起退款。
- [RPF-470](https://github.com/MyKr-YSteinsK/runproof/issues/359) 私有索引按原序号显示事件和事后收据。匿名第 25 题对应原第 2 笔。用上批 95 份原件重算索引，公开题面指纹不变。网页选第 1 笔事件核对第 2 笔时拒收，换回正确文件后匹配。索引独立重算依赖整批原件，网页仅比对所选文件与指纹。
- [RPF-471](https://github.com/MyKr-YSteinsK/runproof/issues/360) [其他项目入口](../项目源文件/RUNBOOK.md#独立核对多份建议)用合成发货和订阅文件做三组对照。换序、相同文件及全对的结果与独立 Python 工具一致。浏览器核对依据由维护者提供，未连接其他项目。网页全量 263 项通过。

前批 `97b4878b86a112f5f48f4ab58a20ba1694938eeb` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49124684698) 通过 858 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49124684700) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批未重新执行半小时退款实验，未调用付费模型、做真人体验、提交赛事或发行。最终提交及同提交检查见[证据索引](../项目源文件/HANDOFF_INDEX.md#工作台收件与原件定位)和 `.local/rpf-469/delivery.json`。

[RPF-472](https://github.com/MyKr-YSteinsK/runproof/issues/361) 空目录验收发现完整网页包的 `app/` 缺少 `demo.verify_refunds`，同批离线评审包能正常重算。已给完整网页包补入核验命令所需的指定文件，对照应用与源码并检查固定依赖清单。轻量包不提供这条命令。旧包与新包的验收记录分开保留。

### RPF-462～468

- [RPF-462](https://github.com/MyKr-YSteinsK/runproof/issues/351) 用同一 openJiuwen 0.1.21 进程逐笔处理 31 笔合成退款。启动提交 `5534af193700d7b61c4f59248914c47fdede07f3`，首末输入相隔 1800.91 秒。每笔有独立会话与两份本机合成库。实际调用提议工具，模型回复固定，未请求外部模型。
- 11 笔查到退款，获准各写一次后续配置。10 笔查证回滚。另 10 笔当时读不到结果，须转人工。后续写配置的错误提议被拦下 10 次，其中 5 次同时属于转人工。事后共查到 21 张退款收据，退款重试 0 次。
- [RPF-463](https://github.com/MyKr-YSteinsK/runproof/issues/352) 用普通 Python 复核接收目录的 95 份文件。只查第 2 笔仍核对整批。六笔对照中的错库、缺件、改判等 8 种异常全部拒收。[RPF-464](https://github.com/MyKr-YSteinsK/runproof/issues/353) 的离线报告可按原序号查证据，浏览器实测筛选和回车定位，整页可据原件重算。
- [RPF-465](https://github.com/MyKr-YSteinsK/runproof/issues/354) 让其他项目能独立运行多份建议核对工具。发货和订阅共 10 组输入，普通调用与 SDK 调用结果一致。[RPF-466](https://github.com/MyKr-YSteinsK/runproof/issues/355) 分开导出匿名题面和私有答案。合成答题程序只取题面，两份相同的错误答卷在 10 笔待查退款上都建议重试，逐笔映射回原序号，错批拒收。
- [RPF-467](https://github.com/MyKr-YSteinsK/runproof/issues/356) 只读排查此前意外停止的另一场。已关闭的 24 笔与逐笔输出一致，78 个文件内容与修改时间不变。缺最终清单，整批保留为 `INCOMPLETE`，未续写或并入长测。[RPF-468](https://github.com/MyKr-YSteinsK/runproof/issues/357) 增加中英文终端简报，区分决策时与事后事实。另跑 3 笔中文交互，拦截 1 次，退款重试 0 次。Python 专项 131 项通过。

前批 `147640af9b83323b7fdb4905494ce91b42c6db25` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49110492279) 通过 834 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49110492283) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批计时、原件、两个接收目录和最终提交的检查见[证据索引](../项目源文件/HANDOFF_INDEX.md#连续退款与中断检查)与 `.local/rpf-466/delivery.json`。未做真人体验、生产联调、社区或赛事提交，未发行。

### RPF-459～461

- [RPF-459](https://github.com/MyKr-YSteinsK/runproof/issues/348) 离线核验器按位置核对三份答卷和各自指纹。保留的三份答卷六种顺序都查出第 5 题的重复退款建议。两份相同文件并非两次独立确认。结果有误判时退出 2，拒收时退出 3，参数错误还须看是否有有效 JSON。
- [RPF-460](https://github.com/MyKr-YSteinsK/runproof/issues/349) 可从网页保存三份建议的复核页。普通 Python 据原件重建的报告和网页下载逐字节一致，三份答卷可按位置恢复。修改内容后重新计算整页指纹仍会被拒。网页 254 项、浏览器两条流程及 Python 专项 104 项通过。
- [RPF-461](https://github.com/MyKr-YSteinsK/runproof/issues/350) [独立核对工具](../项目源文件/RUNBOOK.md#独立核对多份建议)用发货、订阅两类合成请求作 10 组对照，标准库和 openJiuwen 0.1.21 原生调用结果一致。工具不决定业务事实，没有写入权。未提交社区或赛事，未调用模型。

前批 `b33fe5f81633afd2dff9aa3eb9aa3d96cc67a3de` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49087715867) 通过 823 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49087715916) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批最终提交、两个接收目录及同提交检查见 [证据索引](../项目源文件/HANDOFF_INDEX.md#改版前后的建议) 和 `.local/rpf-461/delivery.json`。基线的按分钟只读抽查单独保存，每次重启进程，不能证明单次交互持续运行。未改发行准入，未发行。

### RPF-456～458

- [RPF-456](https://github.com/MyKr-YSteinsK/runproof/issues/345) 在匿名任务自查时能指出题号和答卷中的实际位置。11 组样本比对了原输出和退出码。可选中英文说明或结构化明细，不回显陌生内容，不提供正确答案。
- [RPF-457](https://github.com/MyKr-YSteinsK/runproof/issues/346) 工作台可以核对完整任务文件。遇到缺项、重复或非法动作时，只保留明确且格式有效的选择。人工补正另存新文件，换件或改指纹清除旧结果。示例修订版与读回策略字节相同，无法据此证明它来自框架。
- [RPF-458](https://github.com/MyKr-YSteinsK/runproof/issues/347) 横向核对三份答卷，分别显示分歧、重复误判和相同文件。用 RPF-452 留存的 openJiuwen、LangGraph、Pydantic AI 固定规则答卷测得 5/6、5/6、6/6。前两份在第 5 题建议重试退款，原件字节相同，证据只支持停写。三份一致也可能全错。未新增模型或框架调用。

本机 Python 专项 98 项、网页 252 项和两条浏览器流程通过。桌面 Chromium 走查 320、390、1280 像素宽度，未做真人或真机体验。前批基线 `8d504b4e5e942b78afdc63fa608e2525838ebf64` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49081415557) 通过 814 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49081415513) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批最终提交、两处接收目录和同提交检查见 [证据索引](../项目源文件/HANDOFF_INDEX.md#改版前后的建议) 及 `.local/rpf-458/delivery.json`。未改发行准入，未发行。

### RPF-452～455

- [RPF-452](https://github.com/MyKr-YSteinsK/runproof/issues/341) 在 openJiuwen 0.1.21、LangGraph 1.3.2、Pydantic AI 2.57.0 上分别运行两条固定规则。三套框架对同一策略返回相同字节。核验器均查出第 5 题重新建议退款（5/6），修正后六题通过。缺少对应 SDK 时不自动换成普通 Python。没有调用模型或真实业务。
- [RPF-453](https://github.com/MyKr-YSteinsK/runproof/issues/342) [配置保存](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存)的终端摘要能指出补件丢失、请求不符和起始版本差异。三种原始情形、五种补件或交接对照各查中英文，16 组原 JSON 字节和退出码均未改变。没有跨仓改动。
- [RPF-454](https://github.com/MyKr-YSteinsK/runproof/issues/343) [匿名任务自查](../项目源文件/RUNBOOK.md#先做六题再核对建议)与原件复核共用答卷解析。手册示例能在无项目导入的目录运行。六份框架答卷和单独作答的示例均通过格式检查。漏答、附加写入授权、错指纹、错题面和修改任务说明均拒绝。格式通过不代表动作安全。
- [RPF-455](https://github.com/MyKr-YSteinsK/runproof/issues/344) 产品 CI 使用支持 Node 24 的检出与环境准备组件，项目测试仍用 Node 22。保留原权限、触发范围和解释器版本。Canonical 工作流按原文件逐字节核验，不能直接替换组件。模拟只改检出版本即触发 `WORKFLOW_UNAUTHORIZED_DELTA`。

本机三组专项检查分别通过 73、119、95 项，范围有重叠。上批基线 `a2b98ea8b575f3646feb44f3f5867d9a8b398202` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49050927421) 通过 808 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49050927458) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批最终 SHA、两处接收目录、实际检查及剩余警告见 [证据索引](../项目源文件/HANDOFF_INDEX.md#改版前后的建议) 和 `.local/rpf-455/delivery.json`。未发行。

### RPF-449～451

[还原当时可见的退款反馈](https://github.com/MyKr-YSteinsK/runproof/issues/338) · [用上次报告检查今天的答卷](https://github.com/MyKr-YSteinsK/runproof/issues/339) · [跨阶段追踪一笔建议](https://github.com/MyKr-YSteinsK/runproof/issues/340) · [操作](../项目源文件/RUNBOOK.md#检查改版风险) · [证据](../项目源文件/HANDOFF_INDEX.md#改版前后的建议)

原会话中，工具返回未知后，查询结果、已核验反馈和下一次 Agent 观察分开列出。后来的收据不能证明 Agent 当时看到了结果。独立的六题对照中，新答卷第 5 题再次建议重发退款，核验器标出复发并返回 2（5/6）。修正后返回 0（6/6），错指纹或改过的报告返回 3。网页可保留选中的题和展开的来源，显示首个改变建议的版本。单笔会话没有直接转换成六题。均为合成数据，未调用付费模型。

本机两组 Python 检查分别通过 83 和 91 项，网页 246 项和浏览器专项 2 项通过。桌面 Chromium 模拟中英文及窄屏。基线 `6a03f4dc2d2bd935d0ac197faafcba7b63af3b5c` 的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49004925421)通过 803 项，[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49004925357/attempts/2) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批最终提交、干净目录和同一提交的两类检查见 `.local/rpf-451/delivery.json`。未发行。

### RPF-448

[交班模拟定位与下载](https://github.com/MyKr-YSteinsK/runproof/issues/337)。上一次产品检查首次在下载完整原件前超时。受控复现中，请求号先变，标题随后获焦并滚动。沿用滚动前的鼠标位置会点空。现有浏览器回归等目标标题获得焦点再量取坐标，仍按真实点击、逐字节相等及另一进程复核验收。未延长超时，未改变产品交互。远端原日志没有鼠标坐标，无法单凭日志确定那一次的具体落点。

本机常规交班和整页补测都通过。受控延迟中，新检查等到正确标题获焦后一次点击取得预期文件。RPF-447 的 `2a439812c9c3c809d6341679954ab3ed2aed9a58` 保留[首次失败](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49003703442/attempts/1)，[第二次运行](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49003703442/attempts/2)通过 803 项产品检查。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/49003703470) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本次修订的最终提交、两类检查和接收目录见 `.local/rpf-448/delivery.json`。未发行。

### RPF-447

[网页接收整份改版报告](https://github.com/MyKr-YSteinsK/runproof/issues/336) · [操作](../项目源文件/RUNBOOK.md#检查改版风险) · [证据](../项目源文件/HANDOFF_INDEX.md#改版前后的建议)。原先网页将可在终端复算的三版报告误判为附件不完整。现可用一份 HTML 和另行取得的指纹重建全文，通过后再补测或取回答卷。网页仅使用内置合成样本。独立核验仍要两组原件。

本机 64 项 Python 聚焦检查、245 项 Web 测试、类型检查、构建与 Chromium 收件回归通过。两版报告和补测后的三版报告均与此前独立工具生成的文件逐字节一致。错指纹、改写后重新计算指纹、错题面均拒绝。换件或迟到的读取不能恢复旧结果。未调用付费模型。

上次主线 `156aad3072efe4f91ac7363c6047ff20e4eec97d` 的 [799 项产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48985984180)通过。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48985984116) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本次提交后的产品检查、门禁和两个独立目录复核按实际提交另记在 `.local/rpf-447/delivery.json`。未发行。

### RPF-439～446

[阶段结果](STAGE_CLOSEOUT.md#总分提高时仍能找到新增的退款风险) · [复现](../项目源文件/RUNBOOK.md#检查改版风险) · [证据](../项目源文件/HANDOFF_INDEX.md#改版前后的建议)。本机 69 项超时与策略回归、242 项 Web 测试及三版收件的浏览器回归通过。浏览器按顺序核对旧版、新版、复测，直接指出新增的退款重试建议。三套真实 SDK 对同一固定规则均返回相同原文，未调用模型、未写入真实业务。

上一批已对账的 `299f6c5366ee81a6127499f3235aebc19bc9c85d` 通过 [785 项产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48980523498)。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48980523481) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。 本批独立交付回执在 `.local/rpf-446/delivery.json`，按实际提交分别核对产品 CI 和 Canonical Gate。未发行。

### RPF-409～438

[本批结果](STAGE_CLOSEOUT.md#按当时证据复核建议) · [手册](../项目源文件/RUNBOOK.md#先做六题再核对建议) · [索引](../项目源文件/HANDOFF_INDEX.md#六题答卷与复核页)。在同一套合成题面上，openJiuwen 0.1.21 运行固定策略，按读回处理有 6 题得到支持，一律继续只有 2 题。原退款六格中的两次拦截和零次重试属于原实验。答题、比较和复核均未调用付费模型。

在 RPF-432 的完整网页包里，调查结果返回时页面挪动，指针对准原 Witness，实际下载的却是调查。对账时发现两份文件相同，停下交付。修复后按原会话只读回放，320～1440 像素六种宽度都取回同一份 Witness。当前调查与原 Witness 分别核验，交换摘要会被拒绝。

本机复核通过 221 项聚焦 Python 检查、237 项网页检查、18 项 Chromium 场景、1 项进程收尾和 10 项服务端检查。轻量演练首次启动遇到系统保留端口，改为自动分配后实跑一个合成会话，下载、重新取回和账本原件一致。两次不同的测试超时和复查记录均保留。独立程序仅凭两份不同任务即可生成合格答卷。五份网页复核页共还原九份答卷，篡改和串题被拒。

上次已对账的 `8e0c17414862b91a8b318135d059832ec9fa933a` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48963331494) 通过 742 项检查。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48963331461) 必需 987 项，982 项通过，5 项允许跳过，缺口 0。本批提交与检查以 `.local/rpf-438/delivery.json` 的独立回执为准。发行仍需单独授权。

### RPF-391～408

[逐批结果](STAGE_CLOSEOUT.md#按原件核对五路回复) · [操作方法](../项目源文件/RUNBOOK.md#核对五路回复) · [证据索引](../项目源文件/HANDOFF_INDEX.md#五路回复)。浏览器练习、终端、SDK 和 MCP 都按当前请求核对，输出保留整组待办。单笔已确认与是否允许重试分别判断。

本机通过 196 项 Python、219 项网页、16 项浏览器和 7 项服务端检查。两笔合成请求的十份回复均能复原原始字节。浏览器关闭缓存重测，五路核对页的首次脚本体积减少 70.84%。未运行付费模型或真实业务。

上个已对账提交 `9380876f35838ad3856caef161d9ae70e7e299dd` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48954723346) 通过 712 项检查。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48954723348) 在 product-runtime/v33 下有 987 项必需检查，982 项通过，5 项允许跳过，缺口 0。每次新提交单独查验。RPF-408 的交付回执以 `.local/rpf-408/delivery.json` 记录的完整提交和对应工作流为准。

### RPF-375～390

本机 209 项 Web 测试、类型检查、构建及 15 项 Chromium 测试通过。五笔合成请求中，一笔有充足补件，四笔仍需人工，其中一笔已被接手。分别拿掉第一、二、三批重新核对，会漏掉 2、1、1 笔待办。模拟不会替代原判定。已用 openJiuwen 和 Pydantic AI 的本机 SDK 对照普通 Python 结论，外部模型调用为零。

[实现和验收](STAGE_CLOSEOUT.md#连续调查与缺件推演) · [手册](../项目源文件/RUNBOOK.md#三批交班练习与独立核验) · [交接索引](../项目源文件/HANDOFF_INDEX.md#连续调查)。两种解压包按 `.local/rpf-390/packages-final.json` 核对。提交、产品 CI 与发行检查按 `.local/rpf-390/delivery.json` 的同一提交分别查验。

### RPF-364～374

本机 148 项聚焦 Python 测试、191 项 Web 测试、类型检查、构建和浏览器实拷命令均通过。初次解压完整包时，独立检查未识别新增模块。RPF-374 要求同时核对运行版和源码版的原始字节，原拒绝包和上一轮旧包均已通过修复后的检查，9 项验包测试通过。产品 CI、发行检查及最终解压实测按提交分别记录在 `.local/rpf-374/delivery.json`。

工作台可以按请求号筛选，展开调查时间线，区分写入生成的版本和快照里的当前版本。比较双方的原件、有效补件及仍缺的材料分开显示。核对回执后可以只看该回执已列但仍未查清的请求。终端核对两批原件，选中一笔已确认的请求也会保留其他待办。只读工具不能替代业务核验。

三笔合成案例中，一笔原先确认，一笔补件后确认，一笔仍缺读回。直接核验、openJiuwen 0.1.21 和 Pydantic AI 2.57.0 得到一致调查。Chromium 核对单笔命令、回执更换、390 和 1280 像素视口。另用混合批次确认已接手仍停写。[十一批验收与实际运行记录](STAGE_CLOSEOUT.md#按请求调查补件与接手) · [使用方法](../项目源文件/RUNBOOK.md#按原请求调查补件和接手)

### RPF-354～363

工作台清点整目录后可复制新建、离线检查、搬迁登记或重连命令。两份指纹分别约束配置文件和业务原件。旧配置不会被覆盖。核验四笔合成请求后仍有一笔需要人工。通信中断、改件和重连失败都不能把上次成功当成本次结果。

本机 143 项聚焦 Python 测试、189 项 Web 测试、构建和浏览器复制命令通过。WorkSwarm 0.2.10 管理器的两次独立请求返回相同结果。同一异步任务内立即重连遇到取消错误，未改第三方依赖。[阶段记录](STAGE_CLOSEOUT.md#连接搬迁与恢复) · [交付证据](../项目源文件/HANDOFF_INDEX.md)

### RPF-339～353

RPF-339～351 本机验证覆盖 111 项聚焦 Python、188 项 Web 测试及类型检查。配置矛盾仍转人工。工作台能清点整目录并找出改动的原凭证。补件对照能核实旧回执，保留本回执未列出且新批遗漏的待办。真实 openJiuwen、Pydantic AI 和 LangGraph 回传报告字节一致。Chromium 的六题练习在 390 和 1280 像素视口核对了选择、揭晓、错答和重新练习。 [阶段验收](STAGE_CLOSEOUT.md#写入处置和交班复核) · [本机证据入口](../项目源文件/HANDOFF_INDEX.md)

首轮交付 `dcdcc8e4bb197cfb632c82a77d0fcc94f924aab5` 的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48926963735)通过 648 项。两个干净接收目录重算了同一批四笔原件，其中一笔仍需人工。完整包工作台的 13 个可见站内入口返回成功。合成会话导出两份文件，停机后只读重开得到相同的 Witness，独立验证通过。

复查补做 RPF-352 和 353。同一份保存意图的起始版本和请求号必须对应，目录与单文件来回切换也会清空选择。本机 189 项网页测试、类型检查、构建和浏览器往返通过。最终候选、提交与实际远端检查按 `.local/rpf-353/delivery.json` 的同一提交核对。下面各批签收记录仅对应其各自基线。

### RPF-329～338

| 任务 | 本机实测 | 证据 |
| --- | --- | --- |
| [RPF-329](https://github.com/MyKr-YSteinsK/runproof/issues/218) | 两种候选从新目录复核四笔原件、原人工接手回执和补件对照。错索引及原件被改时拒绝。 | `.local/rpf-329/packages-final.json` |
| [RPF-330](https://github.com/MyKr-YSteinsK/runproof/issues/219) | WorkSwarm 0.2.10 原生窗口导入并连接只读工具。其管理器重算四笔并拒绝被修改的副本。 | `.local/rpf-330/fixed-native-observation.txt` · `.local/rpf-330/official-mcp.json` |
| [RPF-331](https://github.com/MyKr-YSteinsK/runproof/issues/220) | 换目录重算保存的对照。一笔补齐，一笔遗漏仍待人工。伪造对照、错指纹和错交接均拒绝。 | `.local/rpf-331/commands.json` |
| [RPF-332](https://github.com/MyKr-YSteinsK/runproof/issues/221) | Edge 离线打开对照，筛选人工待办，复制的命令在新目录重算，错交接拒绝。 | `.local/rpf-332/browser.json` |
| [RPF-333](https://github.com/MyKr-YSteinsK/runproof/issues/222) | Windows 保留原后台端口时，由系统分配可用端口。完整 Web 候选仍能运行、停机后独立核验，新旧批次都可按原件复核。 | `.local/rpf-333/delivery.json` |
| [RPF-334](https://github.com/MyKr-YSteinsK/runproof/issues/223) | 两种候选的解压目录可直接生成 WorkSwarm 配置。用同一索引重算四笔，变更副本后拒绝。 | `.local/rpf-334/final-portable-mcp.json` |
| [RPF-335](https://github.com/MyKr-YSteinsK/runproof/issues/224) | 对照页为遗漏的待办显示缺读回及停写，补齐的一笔显示确认。 | `.local/rpf-335/after/browser.json` |
| [RPF-336](https://github.com/MyKr-YSteinsK/runproof/issues/225) | 两侧分别用错索引时给出对应位置。比对文件被改时给出文件错误。正确的报告仍能按原指纹重算。 | `.local/rpf-336/acceptance.json` |
| [RPF-337](https://github.com/MyKr-YSteinsK/runproof/issues/226) | 回执覆盖两笔待办中的一笔。工作台只列已记录接手的一笔，终端复核仍保留两笔待办。 | `.local/rpf-337/copied-terminal.json` |
| [RPF-338](https://github.com/MyKr-YSteinsK/runproof/issues/227) | 工具缺待办、报告摘要不符、返回类型有误时拒绝。真实只读工具返回四笔及一笔人工。 | `.local/rpf-338/after-probe-reply.json` · `.local/rpf-338/real-mcp-probe.log` |

十项的 Issue、提交、证据指纹、实际主线和两套检查汇总于 `.local/rpf-338/delivery.json`。该批两种候选见 `.local/rpf-338/packages-final.json`。 [阶段报告](STAGE_CLOSEOUT.md#2026-12-12-批次接手和候选验证) · [证据索引](../项目源文件/HANDOFF_INDEX.md)

RPF-319～328 的十份本机验收、Issue 和提交记录在 `.local/rpf-328/series-summary.json`。产品 CI 和 Canonical Gate 以包含十份改动的主线提交为检查点，完整回执在 `.local/rpf-328/delivery.json`。 [接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)

| 任务 | 本机实测 | 证据 |
| --- | --- | --- |
| [RPF-319](https://github.com/MyKr-YSteinsK/runproof/issues/208) | 实际 JiuwenSwarm 管理器复核四笔收件证据，运行中改原件后拒绝。 | `.local/rpf-319/mcp-host.json` |
| [RPF-320](https://github.com/MyKr-YSteinsK/runproof/issues/209) | 单个 ZIP 恢复 16 个文件，原始字节完全一致。六个反例均拒绝。 | `.local/rpf-320/archive.json` |
| [RPF-321](https://github.com/MyKr-YSteinsK/runproof/issues/210) | 两份收件交接识别一笔补证成功，遗漏的另一笔仍待人工。 | `.local/rpf-321/comparison.json` |
| [RPF-322](https://github.com/MyKr-YSteinsK/runproof/issues/211) | 新进程从另一处副本确认人工接手记录，仍保留待办。 | `.local/rpf-322/receipt.json` |
| [RPF-323](https://github.com/MyKr-YSteinsK/runproof/issues/212) | 实际 openJiuwen、Pydantic AI 与 LangGraph 分别保存逐字节一致的批次报告。 | `.local/rpf-323/engines.json` |
| [RPF-324](https://github.com/MyKr-YSteinsK/runproof/issues/213) | Edge 用可信索引打开报告，能筛选待办。错索引、错报告和切换均符合预期。 | `.local/rpf-324/browser.json` |
| [RPF-325](https://github.com/MyKr-YSteinsK/runproof/issues/214) | 复制命令在含空格及引号的路径下复核正确交接，换成另一份时拒绝。 | `.local/rpf-325/browser.json` |
| [RPF-326](https://github.com/MyKr-YSteinsK/runproof/issues/215) | LangGraph 交出可独立复核的接手回执，另外五个拒绝或无须落盘的路径通过。 | `.local/rpf-326/langgraph-receipt.json` |
| [RPF-327](https://github.com/MyKr-YSteinsK/runproof/issues/216) | 本机标准 MCP 实际启动只读工具，分别报告已确认和待人工。坏索引与缺 SDK 给出明确错误。 | `.local/rpf-327/probe.json` |
| [RPF-328](https://github.com/MyKr-YSteinsK/runproof/issues/217) | 新合成目录完成打包、换目录、网页打开、终端重算和人工接手。修改原 Witness 后拒绝。 | `.local/rpf-328/browser.log` |

### 上次阶段的产品基线

功能基线 RPF-288 的完整提交为 `ce50f2717761bbdd9b67c01fc9276733fa153362`。

- **本机。** 66 项聚焦回归通过，两种实际原注册文件、6 次错指纹拒绝和公开文档均通过。原件保全，Provider 0。 [操作步骤](../项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据)
- **产品 CI。** 同一提交 567 项通过。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48459510536/job/148856023495)
- **Canonical Gate。** 同一提交按 `product-runtime/v33` 检查 987 项必需，982 项通过、5 项允许跳过、0 缺项。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48459510592/job/148856024137)

### 本轮连续交付

| 区间 | 可复核成果 | 入口 |
| --- | --- | --- |
| RPF-251～255 | 三格离线复现、真实 openJiuwen 六格对照、同场材料、配置只读联动与登记过的 Agent。 | [阶段实测](STAGE_CLOSEOUT.md#复赛准备与只读联动) |
| RPF-256～266 | 用隔离 H2/MySQL 收集配置回执。实跑固定回复的 openJiuwen 保存提议、单次发送和丢回复复核，保存网页、终端与本机只读交接。 | [配置保存](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| RPF-267～278 | 真实 Pydantic AI 复核、网页下载和载入、错误指纹、错请求、补件冲突与回滚处置。 | [接手索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时) · `.local/rpf-278/series-summary.json` |
| RPF-279～288 | 无 SDK 复核、重复发送拒绝、保存意图绑定、原 Witness 与后来读回分开、中英摘要、注册文件保存及可信指纹。 | `.local/rpf-288/series-summary.json` |

RPF-289 将上述 38 份本机回执与精确提交归入 `.local/rpf-289/phase-index.json`。收口提交的实际 CI 与主线身份见 `.local/rpf-289/delivery.json`，离线材料在 `.local/rpf-289/runproof-closeout-20261210.zip`。 [阶段收口](STAGE_CLOSEOUT.md#2026-12-10-收口) · [保全与清理](../history/MAINTENANCE_ARCHIVE.md#2026-12-10-阶段记录)

### 参赛入口与对照

十轮本机和远端原始交付汇总见 `.local/rpf-299/series-summary.json`。RPF-298 的独立 ConfigCenter 对照提交 `cfb3629b6c6c1d84a3394824928834ea52d9af4d` 通过 576 项产品检查。Canonical 同一提交在 987 项必需检查中缺项 0。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48490493819/job/148959917374) · [Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48490493818/job/148959917846)

RPF-299 完成两场统一复核，提交 `968477fb08c1fce05fdfed1f4145ccb8a7f73009` 的 577 项产品检查通过。Canonical 在 Maven Central 首次限流后，用同一提交第 2 次完成，缺项 0。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48492361760/job/148966118105) · [Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48492361583/job/148969655469)

RPF-300 离线核对包的交付提交 `23c1f1c4d9236b0ef692964a9a63f75506ad06bf` 通过 578 项产品检查。Canonical 同一提交的 987 项必需检查缺项 0。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48497804037/job/148984320407) · [Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48497804126/job/148984320952)

RPF-301 完整 Web 提交 `caf273b498c593371deec04cfd6a6340a8b1500c` 通过 579 项产品检查。Canonical 同一提交缺项 0。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48501030331/job/148995100814) · [Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48501030239/job/148995100619)

| 任务 | 本机验收 | 交付回执 |
| --- | --- | --- |
| [RPF-319](https://github.com/MyKr-YSteinsK/runproof/issues/208) | JiuwenSwarm 的实际工具管理器和标准 MCP 用收件副本重算四笔，均保留一笔待人工。工具拒绝额外参数及写入，运行中改原件后的下一次调用返回拒绝。 | `.local/rpf-319/mcp-host.json` · `.local/rpf-319/commands.json` |
| [RPF-318](https://github.com/MyKr-YSteinsK/runproof/issues/207) | 四笔原件在两个新目录用索引指纹重算，报告字节相同。改原件、改原件后重算索引、错误报告与覆盖旧目录都被拒。 | `.local/rpf-318/delivery-handoff.json` · `.local/rpf-318/delivery.json` |
| [RPF-317](https://github.com/MyKr-YSteinsK/runproof/issues/206) | 实际 Edge 分别交接缺原 Witness 和缺读回的两笔。复制与下载都对应各自请求和指纹，下载字节一致。剪贴板拒绝、切换、错指纹和窄屏均通过，操作期间零网络请求。 | `.local/rpf-317/delivery-browser.json` · `.local/rpf-317/delivery.json` |
| [RPF-316](https://github.com/MyKr-YSteinsK/runproof/issues/205) | 实际合成配置请求补到读回后由待人工变为已确认，同时保留原结论。打乱顺序仍匹配原请求，上一批遗漏的待办继续显示。测过错摘要、换请求、不同身份和矛盾结论。 | `.local/rpf-316/delivery-comparison.json` · `.local/rpf-316/delivery.json` |
| [RPF-315](https://github.com/MyKr-YSteinsK/runproof/issues/204) | 真实 LangGraph 在有人工待办时中断。原请求在人工接手后仍待处理，复核只运行一次，`approve` 输入无法继续。全确认批次可直接结束，报告与普通 Python 重算相同。 | `.local/rpf-315/delivery-langgraph.json` · `.local/rpf-315/delivery.json` |
| [RPF-314](https://github.com/MyKr-YSteinsK/runproof/issues/203) | 四笔原件在两个含空格的新目录重算出同一份报告。审计禁止读取发送方证据目录，旧入口、错登记指纹和调错目录均未通过，原件保持。 | `.local/rpf-314/delivery-transfer.json` · `.local/rpf-314/delivery.json` |
| [RPF-313](https://github.com/MyKr-YSteinsK/runproof/issues/202) | 真实 Pydantic AI 每批只调用一次只读工具。四笔混合与三笔已确认报告的原始字节与既有 Python/openJiuwen 报告相同，旧单笔调用仍可用。 | `.local/rpf-313/delivery-agent.json` · `.local/rpf-313/delivery.json` |
| [RPF-312](https://github.com/MyKr-YSteinsK/runproof/issues/201) | 实际 Edge 在工作台打开四笔报告，只筛出缺读回的一笔。改字节被拒，切换报告时丢弃慢读取，窄屏可操作。交互期间未发出网络请求。 | `.local/rpf-312/delivery-browser.json` · `.local/rpf-312/delivery.json` |
| [RPF-311](https://github.com/MyKr-YSteinsK/runproof/issues/200) | 普通 Python 和真实 openJiuwen 从同样四笔合成原件生成相同的报告字节，普通 Python 对两份重算通过。错摘要、改结论后重算摘要、选择不符和并发覆盖均拒绝。 | `.local/rpf-311/delivery-report.json` · `.local/rpf-311/delivery.json` |
| [RPF-310](https://github.com/MyKr-YSteinsK/runproof/issues/199) | 实际 JiuwenSwarm 宿主和标准 MCP 一次调用复核同样的四笔合成请求，与普通 Python 的逐笔结果一致。额外路径、写操作、错摘要、重复选择及登记被改均拒绝。 | `.local/rpf-310/delivery-mcp.json` · `.local/rpf-310/delivery.json` |
| [RPF-309](https://github.com/MyKr-YSteinsK/runproof/issues/198) | Reference Agent 和 ConfigCenter 的四笔实际合成原件交给普通 Python、Pydantic AI 和 openJiuwen 0.1.21 原生 Workflow。三种入口的业务结论一致，仅缺读回的原请求转人工，错指纹和重复选择被拒。 | `.local/rpf-309/delivery-batch.json` · `.local/rpf-309/delivery.json` |
| [RPF-308](https://github.com/MyKr-YSteinsK/runproof/issues/197) | 离线包用 RPF-307 新跑的六格和现有配置原件生成技术说明。每格判断、事后收据与配置版本可追原件，改过的说明会被独立核验拒绝。 | `.local/rpf-308/candidate.json` · `.local/rpf-308/guide-check.json` · `.local/rpf-308/delivery.json` |
| [RPF-307](https://github.com/MyKr-YSteinsK/runproof/issues/196) | 普通 Python 误启动六格时不占住目标目录。换成锁定的 openJiuwen 环境后，从同一指定路径跑成六格，并用普通 Python 独立重算新场和原场。 | `.local/rpf-307/delivery-sdk-events.json` · `.local/rpf-307/delivery.json` |
| [RPF-306](https://github.com/MyKr-YSteinsK/runproof/issues/195) | 完整 Web 包自带网页命令引用的独立核验与只读调查入口。在解压包停机后可核对原 Witness、调查与配对，并从原目录重新只读调查。 | `.local/rpf-306/offline-check.json` · `.local/rpf-306/delivery.json` |
| [RPF-305](https://github.com/MyKr-YSteinsK/runproof/issues/194) | 从两个干净解压目录把配置证据交给普通 Python 和 Pydantic AI，六次实际 Agent 工具调用均与普通 Python 处置一致。错指纹、错请求和跨目录登记被拒。两份工程 ZIP 按同一源码重建。 | `.local/rpf-305/candidate.json` · `.local/rpf-305/delivery-agent-review.json` · `.local/rpf-305/delivery.json` |
| [RPF-304](https://github.com/MyKr-YSteinsK/runproof/issues/193) | 核对了原视频、PPT、技术说明的真实字节。三份原件身份相符，实际对应早先源码及退款运行。缺件、改字节与同提交错运行均有对照。 | `.local/rpf-304/acceptance.json` · `.local/rpf-304/delivery.json` |
| [RPF-303](https://github.com/MyKr-YSteinsK/runproof/issues/192) | 离线页可逐例查看原请求、业务版本、处置依据和原件。实际 Edge 两种宽度核对八个原件链接的摘要，缺读回仍转人工。 | `.local/rpf-303/delivery-acceptance.json` · `.local/rpf-303/delivery-browser.json` · `.local/rpf-303/delivery.json` |
| [RPF-302](https://github.com/MyKr-YSteinsK/runproof/issues/191) | 两套技术候选用摘要和 Git SHA 绑定到同一版。真实错版包、改字节、错误指纹或缺包被识别。复赛技术主张和依赖来源可沿原件核对。 | `.local/rpf-302/candidate.json` · `.local/rpf-302/delivery.json` |
| [RPF-301](https://github.com/MyKr-YSteinsK/runproof/issues/190) | 完整 Web ZIP 解压后可用原件核对 ConfigCenter。在实际 Edge 查到保存、回滚和需人工，错摘要被拒。走完受控退款后下载原 Witness，停止服务后独立核对通过。 | `.local/rpf-301/complete-delivery.json` · `.local/rpf-301/delivery-browser.json` · `.local/rpf-301/delivery.json` |
| [RPF-300](https://github.com/MyKr-YSteinsK/runproof/issues/189) | 从当前提交和两场合成原件生成离线复核 ZIP。两个空目录解压后独立核对，实跑三格，实际 Edge 打开入口和六格。错整场、改页及缺快照被拒。 | `.local/rpf-300/delivery-acceptance.json` · `.local/rpf-300/delivery.json` |
| [RPF-299](https://github.com/MyKr-YSteinsK/runproof/issues/188) | 一条只读命令复核退款与可选的 ConfigCenter 场景。两个新接收目录与单场方式通过，五个错整场、缺摘要和改字节对照拒绝。普通 Python 在禁止文件写入、网络和子进程的审计下复核。 | `.local/rpf-299/acceptance.json` · `.local/rpf-299/delivery.json` |
| [RPF-298](https://github.com/MyKr-YSteinsK/runproof/issues/187) | ConfigCenter 保存、回滚与转人工可按整目录复查。两次真实 H2 回滚原操作各发一次，关闭服务后从同字节副本查到版本 1 且无原回执和历史。整组复核两次通过，7 个错搭及缺件场景拒绝。 | `.local/rpf-298/acceptance.json` · `.local/rpf-298/delivery.json` |
| [RPF-297](https://github.com/MyKr-YSteinsK/runproof/issues/186) | 复核发送占位与回复的原请求绑定。两套独占 ConfigCenter/MySQL 合成库实跑，6 笔原操作各发送一次，4 次重试提议被拦。业务读回确认 4 笔，权限不足的 2 笔转人工。三类进程已关闭，普通 Python 重核通过。 | `.local/rpf-297/acceptance.json` · `.local/rpf-297/delivery.json` |
| [RPF-296](https://github.com/MyKr-YSteinsK/runproof/issues/185) | 一条命令生成同场原件、原页和对照页。真实固定回复 SDK 在两个新进程实跑，默认目录 54.5 秒、显式目录 11.4 秒。每轮两次拒绝、退款重试 0、Provider 0，三个无 SDK 接手检查通过。 | `.local/rpf-296/delivery.json` |
| [RPF-295](https://github.com/MyKr-YSteinsK/runproof/issues/184) | 普通 Python 用一条目录路径核对六格原件与两页。两个真实 SDK 接收目录通过，错换任一页、错整场、少件与无效摘要共 7 个对照拒绝，输入字节与修改时间保持。 | `.local/rpf-295/delivery.json` |
| [RPF-294](https://github.com/MyKr-YSteinsK/runproof/issues/183) | 普通 Python 从同一原件导出并逐字节核对六格对照页。Edge 桌面和窄屏离线查看通过；改页、覆盖和往原运行目录写入均被拒绝。 | `.local/rpf-294/delivery.json` |
| [RPF-293](https://github.com/MyKr-YSteinsK/runproof/issues/182) | 普通 Python 用真实 SDK 六格原件重算对照。B/C 错误提议被拦两次，退款尝试 6 次、重试 0，改过的报告和 Reference 输入均被拒绝。 | `.local/rpf-293/delivery.json` |
| [RPF-292](https://github.com/MyKr-YSteinsK/runproof/issues/181) | 终端中英摘要分清历史回放、原运行与缺件。C 格明确当时转人工，事后单独列出 1/0 张收据。 | `.local/rpf-292/delivery.json` |
| [RPF-291](https://github.com/MyKr-YSteinsK/runproof/issues/180) | 含空格的接收目录可以直接核对，和显式给两条路径得到同一 JSON。错配、缺件与参数冲突均拒绝。 | `.local/rpf-291/delivery.json` |
| [RPF-290](https://github.com/MyKr-YSteinsK/runproof/issues/179) | 用同一条命令在两个全新目录运行三格。各自报告独立核对，混合两次运行会拒绝。 | `.local/rpf-290/delivery.json` |

## 当前风险与下一阶段

接手人应分别保管索引指纹和桌面配置指纹。本机换目录、独立任务重连均有合成实测。不同电脑、真实模型和第三方桌面程序内部的即时重连仍须独立验证。连续调查按提供的先后顺序核对，无法推断未提交的材料。须有完整原件，并能按完整材料或缺一批的范围重建每份回复，才可定位。各工具实际收到的材料和执行者身份仍须另查。离线重算不能当成新运行。[优先顺序与反例](UPGRADE_ROADMAP.md#接下来优先解决什么) · [扩展方向与实测要求](../项目源文件/UPGRADE_REVIEW.md)

合成环境中的运行、接口兼容和实际跨仓应用各有证据边界。旧业务账本、Witness、Source Map 与封存件按原源码复核。RPF-74 的不确定效果后重试继续作为反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md)
