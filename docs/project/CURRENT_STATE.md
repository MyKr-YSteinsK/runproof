# RunProof 当前状态

2026-12-23 · [RPF-603 的验收与交付回执](https://github.com/MyKr-YSteinsK/runproof/issues/492) · [评审入口](COMPETITION_REHEARSAL.md#从源码复现) · [社区公开版本及两份修复](../../community/openjiuwen/ECOSYSTEM.md)

**漏列的原件可能还在手上。** [核对漏列与缺件](../项目源文件/RUNBOOK.md#核对漏列与缺件)复用了四题答卷。同一份原件被四处引用，缺失时只请求一次，补齐后仍保留漏列记录。[两个插件](../../community/openjiuwen/README.md)的六个工具均已独立调用并核对坏输入。五项旧资产已公开，两项新插件待送审。两份上游 PR 等待贡献协议检查。

单进程 31 笔合成退款首末相隔 1800.906 秒，拦截 10 次错误提议，退款重试 0。[原件与复验](../项目源文件/HANDOFF_INDEX.md#连续运行与社区工具) · [下一步检查网页找件](UPGRADE_ROADMAP.md#接下来优先解决什么)。上一版 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51226584009) 通过 1366 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51226584053) 必需覆盖缺 0。

**五个工具都同意，仍可能一起漏掉两笔。** 选 [CHECKOUT-71 的「少一批」](../项目源文件/RUNBOOK.md#核对五路回复)，五份回复只报 2 笔需要人工。补回第 1 批后，一笔保存同时有成功和回滚证据，另一笔复用了旧证据。实际有 4 笔需要人工。先保留原件，暂停有关写入。

2026-12-23 · [RPF-602](https://github.com/MyKr-YSteinsK/runproof/issues/491) 支持[全卷答对后交接业务待办](../项目源文件/RUNBOOK.md#答对后交接业务待办)。四道合成题都答对后，仍有一处配置变化、一处退款错单需要人工核对，另有一组只需补齐原件。网页可筛选单笔待办，终端可用原件和答卷只读重算报告。答卷订正不解除争议。

本机通过 70 项 Python、461 项 Web、构建和两条浏览器流程。[隔离验收](../项目源文件/HANDOFF_INDEX.md#整卷业务待办)执行 16 条命令，四种旧报告逐字节一致。[本轮主线回执](https://github.com/MyKr-YSteinsK/runproof/issues/491) · [整组漏件的核对办法](../项目源文件/RUNBOOK.md#核对漏列与缺件)。

[RPF-601 已核对 1,361 项，必需覆盖缺 0](https://github.com/MyKr-YSteinsK/runproof/issues/490#issuecomment-7962243862)。[配置版本与收据](../项目源文件/RUNBOOK.md#核对配置保存的版本和收据)可按题下载原件，离线核验指定操作。保存的调查不能代替当前只读查询。

[RPF-589](https://github.com/MyKr-YSteinsK/runproof/issues/478#issuecomment-7946067669) 已支持[从源码生成四组调查练习](../项目源文件/RUNBOOK.md#从源码生成四组调查练习)。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51024218018) 通过 1,286 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51024217897) 缺 0 项。

上一轮 [RPF-588](https://github.com/MyKr-YSteinsK/runproof/issues/477#issuecomment-7943553572) 已支持[从待办追到原件](../项目源文件/RUNBOOK.md#从待办追到原件)。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50998384867/job/157445279491) 通过 1,280 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50998384858/job/157445280071) 缺 0 项。

## 社区工具

[RPF-575](https://github.com/MyKr-YSteinsK/runproof/issues/464) 的[重复回调核对 1.3.0](../项目源文件/RUNBOOK.md#复核收到的退款通知报告)能用两份原表识别旧报告和漏报。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50807437431/job/156796666545) 通过 1,217 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50807437486/job/156796666416) 缺 0 项。社区包独立验收，平台版本与审核状态另查。

[RPF-574](https://github.com/MyKr-YSteinsK/runproof/issues/463) 能区分补齐凭证和改写记录。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50733666049/job/156553076788) 通过 1,217 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50733666150/job/156553077163) 缺 0 项。

[RPF-573](https://github.com/MyKr-YSteinsK/runproof/issues/462) 支持按通知行查找未确认、不同或共用的凭证。合成读回冲突或不可用时，主项目拒绝再次退款。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50658202858/job/156314860881) 通过 1,217 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50658202879/job/156317229863) 第二次运行缺 0 项。

[RPF-567 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/456) 的[五个工具](../../community/openjiuwen/README.md)已从 GitHub 下载复核。新技能用 7 条合成通知区分重复投递和疑似重复执行，4 个事件中 3 个要核对。投稿插件可检查名称和蜂群角色。首批 [2f39285337](https://github.com/MyKr-YSteinsK/runproof/commit/2f3928533780c0676eb27b941d8cc759e0552bda) 的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50581514302/job/156075498416)通过 1,204 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50581514308/job/156075540596) 缺 0 项。

[RPF-568 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/457) 解决[启动路径被当成凭据](https://github.com/openJiuwen-ai/skillhub/issues/358)的问题。Hub 使用 1.0.1，先在连接器环境安装随包模块。1.0.0 留给桌面端。两版各 5 个返回与原生工具一致，修改报告后都拒收。已在本机运行 Hub 公开源码中的格式检查。「撤去证据再问一次」和「技能投稿预检」送审时均显示审核中。其余三项由所有者手动操作，未复核平台状态。

## 当前能做什么

| 要判断的事 | 最短路径 |
| --- | --- |
| 退款超时后还能做下一步吗 | [三分钟看懂三种处置](../项目源文件/RUNBOOK.md#三分钟离线演练) → [用 openJiuwen 复核六格对照](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)。对照组两次错误的配置提议被拦，退款重试为零。 |
| 最后一张快照一样，两份调查能否互换 | [新终端选 Python](../项目源文件/RUNBOOK.md#环境) → [配置保存练习](../项目源文件/RUNBOOK.md#第一次复核配置保存)。不用开服务。A 前后矛盾，B 重复同一份成功快照。 |
| 收到多次交班和不同工具的回复，先查哪一批 | [按请求追查 2～8 批](../项目源文件/RUNBOOK.md#三批交班练习与独立核验) → [逐份核对](../项目源文件/RUNBOOK.md#核对五路回复)。能重建每份回复时，按原位置分组。混用仍拒收。 |
| 想把故障交给下一个人 | [按会话取证](../项目源文件/RUNBOOK.md#本地-reference-agent) → [从保存文件复核](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。区分执行时的凭证、后来取得的读回和接手记录。 |
| Agent 改版后还有哪些错误 | [原题复测](../项目源文件/RUNBOOK.md#检查改版风险) → [跨业务对照](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。比较每笔建议，定位新增重试和被修正的请求。 |

## 验收与交付

下表记录截至 RPF-565 的阶段验收。后续按实际提交查验收记录，有正式 Plan 时另见对应 Issue。一行内可能包括多份任务，不能把批末的检查算到每一次中间提交。[本机证据与旧版本](../项目源文件/HANDOFF_INDEX.md#阶段资料与压缩包)

| RPF | 实际变化 | 受检版本 | 产品检查通过数 | Canonical |
| --- | --- | --- | ---: | --- |
| 527～533 | 三卷独立作答、复核与社区反馈 | [d6868996ea](https://github.com/MyKr-YSteinsK/runproof/commit/d6868996eadae212c7bde63f94e6817741327243) | [1,085](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50479121873/job/155757155479) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50479121931/job/155757155726) |
| 534～546 | 在五类业务间查错题转移 | [f4f60c6aff](https://github.com/MyKr-YSteinsK/runproof/commit/f4f60c6affbf578d1f4378c9af5f98d2b772ffde) | [1,139](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50497287370/job/155812648861) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50497287240/job/155812648942) |
| 547～554 | 从缺件清单找回原件，复制失败可恢复 | [6425212086](https://github.com/MyKr-YSteinsK/runproof/commit/64252120869452f9dc3850066067f54e7adeed09) | [1,164](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092570/job/155839870304) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092557/job/155839870170) |
| 555～557 | 无需会话接收配置材料，核对清单标签 | [e1118fcc0a](https://github.com/MyKr-YSteinsK/runproof/commit/e1118fcc0a9b71463c475cfddc6253421acbc148) | [1,170](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50511113937/job/155855415814) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50511113847/job/155855415713) |
| 558～559 | 网页和命令行重算配置保存练习 | [042f3ad7a4](https://github.com/MyKr-YSteinsK/runproof/commit/042f3ad7a4883a6c06c5cb32fe5b99b1880a848d) | [1,181](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50515213939/job/155868062128) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50515214126/job/155868062609) |
| 560～564 | 从五份一致的回复中定位漏批 | [715161bb9a](https://github.com/MyKr-YSteinsK/runproof/commit/715161bb9a9cacee72af6baba84bff6c7062c969) | [1,201](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50523089329/job/155892578892) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50523089419/job/155892578503) |
| 565 | 按各份回复重建不同的输入范围 | [7592afef17](https://github.com/MyKr-YSteinsK/runproof/commit/7592afef176d68dcf4c86706971bdb64f3acdd10) | [1,204](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50527364054/job/155905902877) | [通过](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50527363959/job/155905903379) |

- **本机**　RPF-565 对照 20 份合成回复的全部 1,024 种组合，Python 和桌面 Chromium 一致。1,020 种混用均拒收。两份交付包在不同目录各复核 6 条页面命令。聚焦 Python 92 项，Web 389 项，类型和构建通过。[原件与回归](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)
- **产品 CI**　[RPF-565 日志](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50527364054/job/155905902877)中 Python 777 项、Web 389 项、浏览器 27 项、Node 10 项和归档 1 项通过。固定策略、合成原件，未请求模型。
- **Canonical Gate**　[同版日志](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50527363959/job/155905903379)及三份制品符合[现行范围](DECISIONS.md#d-031按当前支持的产品能力确定发行检查)。1,319 项中有 332 项在范围外。其余 987 项里 982 项通过，5 项按规则跳过，缺 0 项。未发行或部署。

## 当前风险与下一阶段

[RPF-572](https://github.com/MyKr-YSteinsK/runproof/issues/461) 修复[配置调查补齐后无法下载](../项目源文件/RUNBOOK.md#核对之前发过的清单)。分批补齐与一次交齐得到相同报告。重复引用时单组和双组压缩包分别逐字节一致。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50651800714/job/156294813524) 通过 1,217 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50651800679/job/156294813663) 缺 0 项。

[RPF-571](https://github.com/MyKr-YSteinsK/runproof/issues/460) 仅在反向重算与收到的报告逐字节一致时提示确认 A、B 顺序。只交换指纹或多一个空格均要求核对版本和原件。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50648445877/job/156284279846) 通过 1,214 项，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50648445942/job/156284280209) 缺 0 项。

[RPF-570 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/459) 把章节跳转纳入[文档检查](../项目源文件/RUNBOOK.md#快速校验)。修改标题后，断开的首页、手册和交接链接会按文件及行号报错。23 份入口文档通过本机检查，改错文件、章节、同页跳转和目标标题的副本均被拦下。线上结果见同一 Issue。

[RPF-569 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/458) 修复了浏览器卡死后被强制结束仍算通过的问题。Windows 两次原场景均正常退出，结果与原文件逐字节相同。历史超时原因仍未知。以后可从[退出记录](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)区分进程与管道等待。本机、CI 与 Canonical 交付结果见同一 Issue。[下一步验证](UPGRADE_ROADMAP.md#接下来优先解决什么)

同一份文件只能证明内容相符。独立签发者、实际执行者、未交来的材料和跨机器使用仍需另证。RPF-74 保留为不确定结果后再次提议写入的反例。硬件手机、真人首次使用和生产效果没有本轮结论。社区独立资产的复用许可和投稿边界见 [D-032](DECISIONS.md#d-032竞赛优先与阶段收口)。[阶段报告](STAGE_CLOSEOUT.md) · [竞赛与联动评审](../项目源文件/UPGRADE_REVIEW.md)
