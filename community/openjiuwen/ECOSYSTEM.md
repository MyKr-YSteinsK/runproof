# RunProof 的 openJiuwen 使用与社区贡献

2026-12-28 按 Agentic Hub 公开目录和 GitHub 记录核对。五项资产已公开，另两件插件可从仓库取得。两份修复已送审，均未合并。所有业务示例均为合成数据。

## openJiuwen 在哪里参与

[收到新交件后再调查](../../docs/project/REFUND_DESK.md#用-openjiuwen-现场调查)。openJiuwen 0.1.21 的 ReActAgent 在 61 轮调查中调用 223 次工具，向保管人请求 96 次、查交易 39 次、查回执 27 次、提出处置 61 次。自动脚本扮演保管人，每次在收到请求后才交件。独立的 Python 进程逐步复算了 61 次下载。另一次调查在第二次询问时从 SDK 转给普通 Python，[业务结论、过程和待办一致](../../docs/project/STAGE_CLOSEOUT.md#同一笔换交件)。框架实际运行，策略固定，云模型请求为零。

[同名文件里找原件](../../docs/project/REFUND_DESK.md#不知道文件位置时先问什么)。没有位置登记时，ReActAgent 用 `rp_evi_compare` 比较候选，用 `rp_evi_ask` 提出一问，等申请人回答。文件保管工具 [ask_evidence](ask_evidence.py) 独立核对。换保管人后，选择沿用已经核实的答复时只需再比较一次。查交易和确认结果仍需另行满足条件。[六份同名文件的实测](../../docs/project/STAGE_CLOSEOUT.md#两问能找对哪份原件)

[两份答卷冲突时](../../docs/project/STAGE_CLOSEOUT.md#两份答卷有分歧时能向谁核对)，ReActAgent 在 16 道旧题上比较 18 次，向另一本合成登记核实 2 次。两次问题分别对应另一笔申请和较早的保存时点。现场调度、离线页面和[独立保管程序](EVIDENCE_REPLY.md#两份判断不一致时)可分开检查。两份答卷来自已有采集。工具随仓库提供，不增加上架数。

[现场按登记补件](../../docs/project/REFUND_DESK.md#按登记补齐原件)复用社区工具 [lookup_evidence](lookup_evidence.py)。持有人独立指定目录与指纹。`locate` 只查登记，`collect` 只取一份获准的原件。ReActAgent 提出缺件请求，不接收目录或其他候选。[45 组对照](../../docs/project/STAGE_CLOSEOUT.md#原件位置变了还能找对吗)分别记录人工选择、实际读取和后续判断。这里复用了现有工具，没有新增上架条目。

[复用已核对的六格](../../docs/project/REFUND_DESK.md#启动中断后从哪里继续)。准备框架时已运行过六格，可用 `desk --source` 接手。保管人交错一次文件后，换进程接回同一问题。原有两次调用只复算。交对文件后才新增三次工具调用。[核对时间和故障结果](../../docs/project/STAGE_CLOSEOUT.md#调查中断后能否原地接班)。

[换人接着查](../../docs/project/REFUND_DESK.md#把现场交给另一个人)。本机规则和 openJiuwen 可以分担同一笔调查。用完整交接文件带走原件和进度。在另一台机器上核对历史步骤只需普通 Python，接手后才为新步骤选择执行方式。文件中没有 SDK 环境、模型或密钥。

[有归档登记时直接定位](../../docs/project/CLARIFY.md#已有归档登记)。openJiuwen 0.1.21 复核 12 条配置和退款路径，实际调度 66 次工具。其中 23 次检查补件单，16 次核对变化，7 次核对材料，20 次检查业务。保管人在本地按指纹查位置，未调用提问工具或模型。普通 Python 复算一致。[独立保管人接口](EVIDENCE_REPLY.md#按登记取一份)沿用原补件协议，随仓库提供，未变更插件包。

[同名文件先问再取](../../docs/project/CLARIFY.md#用-openjiuwen-再核一次)。openJiuwen 0.1.21 的 ReActAgent 先比较候选，再按需要发起提问。配置、退款、第一题不清楚、拒答、禁止提问和换件六条合成路径共调度 52 次工具，其中比较 14 次、提问 8 次，其余为登记和业务核验。六份记录均用普通 Python 复算一致。这里用离线策略，模型请求 0 次。[提问程序与接入例子](EVIDENCE_REPLY.md#先问再取)独立于既有插件包，不增加上架数。

[两人都说有原件](../../docs/project/EVIDENCE_CHOICE.md#两人都说有原件)。24 次 DeepSeek Flash 建议中，6 次选中了无法区分的说明。[保管人的读取保护](EVIDENCE_REPLY.md#两份说明相同先不打开)在打开前拦下。openJiuwen 0.1.21 离线调用 20 次 `rp_evi_request` 和 16 次 `rp_evi_reconcile`，三份产物与独立 Python 逐字节相同。保管人和接收人隔离复核，各用七个程序或插件文件。新开关在包外，原插件 ZIP、上架版本和资产数量均未改变。

[一次取件](../../docs/project/EVIDENCE_CHOICE.md)。40 次换序选择和 8 次固定文件的请求分别触发 66 次、16 次 openJiuwen 工具调用。框架调度缺件查询和匹配后的复核。模型只建议位置，曾把提交回执当成配置快照，核对工具拒收。独立 Python 重算得到相同的两份答卷、报告和网页。其他团队可从[两个隔离目录各自核对](EVIDENCE_REPLY.md#只读一个候选文件)。这些是包外使用实例。

[同一台电脑复查两版](../../docs/project/REFUND_RETURNS.md#一条命令复核两版)。用 `compare --new --via openjiuwen` 时，框架先调度六格合成原案中的固定提议和调查工具，再由独立进程调用只读连接器的原生工具。给已有的 144 组对照改用本机 MCP 标准输入输出，每种方式各查 27 次，24 组重发建议的位置一致。原案的控制器掌握写入权限，复核程序从原件重算。已有连接器版本和许可保持不变。

[把清单交还原案持有人](../../docs/project/REFUND_RETURNS.md)。从单独目录直接使用已公开的重试风险只读连接器 1.0.1。普通离线查询、原包内的 openJiuwen 0.1.21 工具和本地 MCP 服务各核对 11 份清单，每条路径 16 页和 105 个详情，内容一致。接收方识别出两个位置完全相同、第一次分歧却不同的批次。Windows 上曾出现工具已答完而日志仍被占用的问题，现由独立调用在退出前关闭自己的日志。脚本和[复核用例](../../ci/refund_returns_checks.py)可以在仓库取得。该实例复用已有资产，不另计平台贡献。

[只用当前一问给接班人建议](../../docs/project/REFUND_TRANSFER.md#只请外部程序看当前一步)。接班人已读到回执为 0 条。把这道 662 字节的问题给三个独立目录中的答题程序。Node.js 示例和本地 openJiuwen 工作流都建议先查交易状态，故意改坏的工作流建议重发。收件后 3 次原进度指纹都没变。旧答复放到下一步会被拒收。[交接对照](../../docs/project/STAGE_CLOSEOUT.md#一个文件接着查同一笔)复用以下入口，不另计社区资产。

[让接班人自己选一步](../../docs/project/REFUND_WALK.md#用-openjiuwen-或另一套程序)。用本机 openJiuwen 工作流答一套 190 题的可见问题，原件留在宿主。将相同的题目交给独立目录中的三个 Node.js 文件。按证据作答时，两个程序生成的答复逐字节一致。换成遇到空回执就重发的程序，在六格共 96 组中有 16 组提议重发，均被拦下。练习没有真实订单和写权限，也没有调用模型。

[查两版都建议重发的位置](../../docs/project/REFUND_VERSIONS.md#只给助手查询位置)。复核端把两边实际的最终建议和受交件条件限制的对照，按来源交给重试风险只读连接器。用[独立示例](examples/review_positions.py)和 1.0.1 原包，在单独目录逐页查询。两版调换、只换顺序、共同出错等四组对照中，原包本机 MCP 与 [openJiuwen 原生工具](../../integrations/openjiuwen/retry_review.py)共核对 83 次同样的查询，结果逐项一致。另有 17 次错误输入被拒。助手只查位置和建议摘要。复核人回到原案，仍能区分拦截和主动停手。此例复用已有资产，未新增上架版本。

[用工作流接着回答](../../docs/project/REFUND_TRIAL.md#调查顺序变了怎样接着问)。在原件不足时先问维护者，收齐后先读回执。把匿名题目交给 openJiuwen 0.1.21 的离线工作流，下一轮问题由复核方根据收到的动作重新确定。合并同类问题时，原卷 81 题，六轮另答 42 题，工作流执行 7 批。逐次发题时，原卷 1,407 题，六轮另答 207 题，执行 17 批。两种方式共 14 份回件，各与同题的独立 Node 程序逐字节相同。[逐步核对](../../docs/project/STAGE_CLOSEOUT.md#只补问当前一步)。这些批次使用明确指定的固定规则，不依赖付费模型。复用了同一组工具和源码，没有增加上架项。

[用工作流复测退款程序](../../docs/project/REFUND_TRIAL.md#在同一台电脑走完收发和复核)。openJiuwen 0.1.21 在本机接收匿名题目，逐批核对输入、运行固定提议规则并交回整卷。两次分别执行 1 批和 11 批。81 题、1,407 题的答卷分别和[独立 Node 示例](examples/refund_trial.mjs)逐字节一致。复核方单独持有原案，核对每种条件下的后果。[实测范围](../../docs/project/STAGE_CLOSEOUT.md#旧规则都同意的步骤也会出错)。这是源码示例，沿用已登记工具，模型调用 0 次。

[只重答分歧那一步](../../docs/project/REFUND_CONTRAST.md#只交出分歧那一问)。复核方把一份已经过 openJiuwen 工具核对的调查，分别与连续问答和逐文件作答比对。相同过程不因换了编号而产生分歧。另在固定材料、改变策略时，从 225 次不同选择中取出 11 种可见输入。独立程序只读题目，不接收旧建议。交换两边重新问，动作一致。[实测与边界](../../docs/project/STAGE_CLOSEOUT.md#只重答当时可见的那一问)。沿用原有工具和答题端，未新增平台资产。

[独立程序补问](../../docs/project/REFUND_CONSULT.md)可在两次错误或延迟交件间自己选择动作。[两个程序连用的入口](examples/refund_consult_pair.mjs)只把当步问题发给答题端。答题端的[问答模块](examples/refund_consult.mjs)与[读回规则](examples/inquiry_turn.mjs)不依赖 RunProof 服务。六笔样例由 openJiuwen 实调收件和原调查工具，普通 Python 能逐步复算。[输入边界与实际结果](../../docs/project/STAGE_CLOSEOUT.md#框架工具与交接复算)。这些示例随源码提供，沿用已有插件，未新增上架项。

[接手一笔退款](../../docs/project/REFUND_RELAY.md)可直接使用证据交接插件与[保管人命令](EVIDENCE_REPLY.md)。同一工单先收到其他请求的事件文件，再按登记取件。六种同名顺序下都能补齐，另两组缺件或拒交时均保留缺口。[对照与实际调用](../../docs/project/STAGE_CLOSEOUT.md#收错原件后接着查)区分了本机保管、SDK 收件和完整调查。这里复用既有插件，不增加上架件数。

[逐步调查](../../docs/project/INQUIRY_PRACTICE.md)让外部程序只拿到自己选过的工具结果。[单文件 Node.js 示例](examples/inquiry_turn.mjs)不用导入 RunProof，替换 `choose(view)` 即可换策略。宿主用公开的同题条件重算每一步。openJiuwen 0.1.21 的 ReActAgent 另跑固定回复组，22 个条件下执行 45 次查询、22 次提议。两者和历史模型各自[单独比较](../../docs/project/STAGE_CLOSEOUT.md#下一次只读查询有什么价值)。这个示例随源码提供，不另计为平台上架资产。

[保管人按单补件](EVIDENCE_REPLY.md)复用原版本的证据交接插件。保管人可离线核对自己的单子，接收方先重建历史请求并检查每一份回件，再让 openJiuwen 核对当前来件。两种来源共六条路径，框架运行 17 次工具，独立命令用同一批原件生成相同的交接文件。保管人选件和读取原文件的权限都留在宿主一侧。[对照条件](../../docs/project/STAGE_CLOSEOUT.md#保管人按单补件)

[四笔配置分两批收件](../../docs/project/CONFIG_INBOX.md)。保管人和接收人无需交换全部工单。已有的证据插件能读新的登记，收齐后仍有两笔需要停手。另在四组对照中，openJiuwen 实调证据插件 18 次，只对 9 个当时可补查的请求分别查状态、查回执并提议。后续材料有争议时仍会撤下旧工单的下载入口。普通 Python 可复算框架记录。[对照条件与复用边界](../../docs/project/STAGE_CLOSEOUT.md#四笔请求和五份来件)

[其他项目也能用的原件交接](EVIDENCE_HANDOVER.md)只需要生产方登记和实际文件。openJiuwen 0.1.21 的 ReActAgent 每轮调用 `rp_evi_request`，两版引用集合有变化时调用 `rp_evi_changes`，收到所需补件时再用 `rp_evi_reconcile`。这三个工具均来自同一版证据交接插件。调用记录与原 ZIP 的独立命令逐项相符。无需复制业务模型，接入程序可直接[登记字节](examples/register_evidence.mjs)并[接收和复算](examples/receive_evidence.mjs)。

[144 组合成对照](../../docs/project/STAGE_CLOSEOUT.md#从其他项目收原件)中，按需策略执行 276 次工具调用，固定全查 432 次，结论相同。选择工具用离线规则，未比较在线模型。这里核对独立程序的接入成本和原插件的实际用途，不增加上架数量，也没有第三方采用凭证。

[从一次超时走到财务原行](../../docs/project/REFUND_CASE.md#用-openjiuwen-跑六格)。框架先在六个独立请求中提出操作建议，控制器拦截两次配置写入。只复查其中的 C 格时，证据插件处理缺件、错件和补件，只有补齐的那组进入只读调查。财务工具分别核对三套练习材料。终端加 `--json` 可查这次调度的 24 步。复查只用文件，不重复退款。主程序另查原场中回执属于谁。换普通 Python 可复算相同结果。这是原有两个插件在一条路径里的用法，固定回复，无模型调用。

[先找齐原工单和事件文件](../../docs/project/REFUND_COLLECTION.md)。主程序按发起登记选定目标后，让 openJiuwen 调用原有证据插件的 `rp_evi_request` 和 `rp_evi_reconcile` 检查缺件和补件。插件拿到的是代号与文件指纹，不接触原文和数据库。96 组合成收件实调 162 次插件工具。收齐的 48 组另外调用 80 次只读查询，给出 48 次处置建议。按同样规则直接计算也能收齐 48 组。[逐项对照](../../docs/project/STAGE_CLOSEOUT.md#一次补问能收齐多少份原件)单独记录重复索取、错交和未能收齐的情况。这项工作复用了仓库内已有的工具，不增加资产数。

[核对原退款和三份财务记录](../../docs/project/REFUND_TRACE.md)把插件能回答的问题和主程序的核验分开。每组由 ReActAgent 从两张导出表接收流水，实际派发 6 次工具。工具能检查交接、回执与限额。即便三份材料都沿用同一个错误，主程序仍能从原会话指出回执属于另一笔。两场既有合成会话各做三组对照，合计实调 36 次，另一个目录用普通 Python 复算 310 个文件。没有新增上架或真实模型调用。

[核对两人分别收下的原件](REFUND_COMBINED.md)时，只有对方带来原来还缺的材料，ReActAgent 才需追加查询。[49 种配对](../../docs/project/STAGE_CLOSEOUT.md#两人分开收件后才发现的错配)中 30 组新增材料，实调 188 次工具。两人原先不知道的差异在 14 组中出现。接收方仅靠同版源码中的 14 个文件就能重走两份历史。这个操作复用现有两件插件，没有增加公开资产数。

[从上一班的记录继续收件](REFUND_PROGRESS.md)复用相同的两件插件。ReActAgent 先调 `rp_evi_request` 查原清单，再将实际补件交给 `rp_evi_reconcile`。主程序逐件核对原始份数和指纹，拒绝夹带和重复，随后只派发与新增材料有关的账目检查。接收人在无 SDK 的目录能重算全部步骤。[21 条交接路径](../../docs/project/STAGE_CLOSEOUT.md#原件收齐后还差一分)

[核对导出截止位置](REFUND_CUTOFF.md)把原调查与财务方单独保留的通知序列分开。开发者可复用[只依赖 Node.js 内置模块的采集函数](examples/finance_journal.mjs)。ReActAgent 调度已有的证据交接与退款对账工具，主程序再核对原行和相同副本数。接收人只需十个文件就能在普通 Python 中复核。它是两个现有插件的联合用法。尚无第三方部署、独立签发或新增上架的凭据。[逐项对照](../../docs/project/STAGE_CLOSEOUT.md#旧表少一笔该查谁)

[六格实验](../../docs/项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)运行 openJiuwen 0.1.21 的 ReActAgent。固定回复使同一笔超时可以比较两种行动策略。框架组织工具调用，RunProof 单独读取业务库并核对收据。固定顺序策略在回滚和读回不可用时各多提议了一次配置写入，控制器均拦截。六格没有重试退款。[实现](../../runtime/runproof_runtime/effectwitness/timeout_jiuwen.py) · [独立复核](../../demo/verify_refunds.py)

[两版退款账本](REFUND_REVIEW.md)使用同版 ReActAgent 加载证据交接和退款对账两个插件的工具类。先用 `rp_evi_request` 核对原件。缺本期表就停。收到本期表后，以原始行调用 `rp_settle_match` 和 `rp_settle_limits`。两版可比时，才按回执号折叠完全相同的副本，调用 `rp_settle_revisions` 并还原原行号。每次先核对 SDK 实际调用的参数和返回，再用插件自带的命令行逐步复算。查询由本地策略选择，不调用在线模型。[调度实现](../../integrations/openjiuwen/refund_ledger.py) · [工具选择](refund_ledger.py) · [运行记录](https://github.com/MyKr-YSteinsK/runproof/issues/501)

开发者可把[登记函数](REFUND_REVIEW.md#由已有的导出程序登记原件)接到现有 Node.js 导出程序，保留两个原始文件、版次和登记指纹。导入模块不会运行示例。可用[两个同额请求](REFUND_REVIEW.md#换成外部项目的导出)检查交换请求号后能否找到两处变更。[原工单接手](https://github.com/MyKr-YSteinsK/runproof/issues/503)还核对了缺本期表、缺旧表、两次导出共同错用回执和超限 1 分。以上均为已有插件的联合用例，不重复计作新上架资产。

在[原会话对照](../../docs/project/REFUND_ORIGIN.md)里，让两个插件分别查两组表，共 8 次调用。两组都通过。再由[业务核验器](../../integrations/openjiuwen/inquiry/refund_origin.py)检查事后回执，发现第二组的三行指向另一笔退款。Plugin 处理原件与对账，业务核验器持有额外的会话依据。普通 Python 可以重跑同一批工具，验证调用结果与离线页面。这里验证工具编排和结果传递，不据此推断模型判断能力。[实测记录](https://github.com/MyKr-YSteinsK/runproof/issues/502)

[整批接手](../../docs/project/REFUND_BATCH.md)在一个进程中复用环境。每组财务输入新建 Agent 和独立会话，插件只取得本笔参数。交班人即使倒序交件，接收人也能按原工单逐一核对。五批实际运行的 12 组材料共调用工具 44 次。另一组[全量对照](../../docs/project/STAGE_CLOSEOUT.md#收齐材料后还有哪些退款需要查)由 Node.js 登记 31 份合成输入，普通 Python 直接调用同一套插件，按原行复算。两种宿主使用相同的插件包。

单独的宿主兼容实验使用 WorkSwarm 0.2.10 的插件校验脚本和 openJiuwen 0.1.22。加载到 DeepAgent 后，按同一输入比较命令行、普通调用与流式返回，检查坏输入，再卸载。这里测的是工具执行与接入，不评价模型选工具的准确率。

## 已公开的五项资产

按 Agentic Hub 公开目录中的资产编号和公开版本核对。以下五项均显示审核通过、发布成功、公开可见。[下载和例子](README.md)中的重复回调核对已到 1.3.0，平台仍为 1.0.0。旧包、不同版本及镜像不重复计数。

从 [Hub 公开文件预览](https://github.com/openJiuwen-ai/skillhub/blob/4f51abd81dc689658cf35a89df735ac96659ea95/docs/zh/7.%20API%E5%8F%82%E8%80%83/openJiuwen-Agentic-Hub-%E6%8E%A5%E5%8F%A3%E5%8F%82%E8%80%83.md#L403-L411)逐份比对同版安装包。重复回调核对使用[仓库中的 1.0.0 版](https://github.com/MyKr-YSteinsK/runproof/blob/2f3928533780c0676eb27b941d8cc759e0552bda/community/openjiuwen/packages/runproof-callback-audit.zip)。45 份可见文本中，43 份按 UTF-8 编码后逐字节一致，两份 `manifest.json` 的预览仅少了末尾换行，解析后的字段和值相同。预览不含两份外层 `plugin.yaml` 和连接器图标。此次核对范围限于预览文本，无法据此确认平台整个安装包一致或第三方已采用。

| Agentic Hub | 类型 | 可复用场景 |
| --- | --- | --- |
| [撤去证据再问一次 1.0.0](https://agentichub.openjiuwen.com/assets/28e722d4241145fabd690e3f5686ba1e?version=1.0.0) | Swarm Skill | 让不同角色独立复核，撤去读回后检查是否还照抄旧答案。 |
| [重复回调核对 1.0.0](https://agentichub.openjiuwen.com/assets/00568cf7d5ef49968151c3b364a209d1?version=1.0.0) | Skill | 用脱敏通知对照回执，区分重复投递和多次执行的疑点。 |
| [重试意见核对 1.0.0](https://agentichub.openjiuwen.com/assets/c9813657583341d69f7f442a8178fb44?version=1.0.0) | Skill | 检查多个重试建议是否依赖同一份证据。 |
| [重试风险只读查询 1.0.1](https://agentichub.openjiuwen.com/assets/6095a317551344d980b7fd33ec44326c?version=1.0.1) | MCP | 只向助手提供待复核的位置，收到被替换的报告时拒绝沿用旧结果。 |
| [技能投稿预检 1.0.0](https://agentichub.openjiuwen.com/assets/9515288542814db09df2f359f5499392?version=1.0.0) | Plugin | 检查名称、目录和蜂群角色，帮助贡献者提前发现格式错误。 |

## 两个可独立运行的新插件

这两项提供源码、配置、使用说明和经 CLI 校验打包的 ZIP。各自包含三个可直接调用的工具。本次公开目录未查到它们的已发布版本，不能据此判断后台审核进度。包内自有代码采用 Apache-2.0，许可不延伸到整个 RunProof 仓库或包外调用示例。

- [退款回执对账](runproof-settlement/README.md) · [ZIP](packages/runproof-settlement-1.0.0.zip)。三条通知中一条重复，实际有两个回执号。按订单合计 5000 分，高于 4000 分的限额。第三个工具比较两份账本，区分变更、增加和删除。只要同一回执指向不同订单，就停止对有关订单给出合计。
- [证据交接核对](runproof-evidence-desk/README.md) · [ZIP](packages/runproof-evidence-desk-1.0.0.zip)。先查复查时少列的原件，再按文件摘要合并补件请求，最后核对补件。用[四道题](../../docs/项目源文件/RUNBOOK.md#核对漏列与缺件)移走一个四处引用的原件，只需补一份。收到原件仍要说明漏列原因。

## 两份已送交维护者评审的修复

两份 PR 分别基于同一版 skillhub 的 develop 分支验证。测试有重叠，不相加。下列结果为本机测试，两份 PR 均已正式送审，尚未合并。上游机器人提示，贡献协议检查通过后才会继续上游 CI。

- [skillhub #391 · 检查插件打包后会漏掉的工具入口](https://github.com/openJiuwen-ai/skillhub/pull/391)。声明一个包内找不到的文件或类，校验与打包都应提示。兼容旧包，提示不阻断打包。2 个失败用例转绿，整套 CLI 测试 112 项通过。 [受检提交](https://github.com/openJiuwen-ai/skillhub/pull/391/commits/5369b39b9db30764da3c45c13cc4bfe53c10198a)
- [skillhub #392 · 恢复外层声明为普通技能时的蜂群角色校验](https://github.com/openJiuwen-ai/skillhub/pull/392)。内层标明蜂群时仍检查缺少角色、角色不足或编号重复，保留普通技能路径。6 个失败对照转绿，整套 CLI 测试 111 项通过。 [受检提交](https://github.com/openJiuwen-ai/skillhub/pull/392/commits/06bf7e3c2e5189d6def8e0d823859b18bc015410)

## 五份问题报告

**找到插件和连接器。** 在本次受检 CLI 上，`agentichub search runproof` 只返回 3 个技能类资产。明确类型后还可查到上表的插件和连接器。请核对资产编号与版本，不能从默认结果推断是否已经发布。以下是[已提交的复现与范围说明](https://github.com/openJiuwen-ai/skillhub/issues/421)中的两条查询。

```sh
agentichub search runproof-skill-preflight --type agent-plugin --market-url https://agentichub.openjiuwen.com --page-size 50
agentichub search runproof-retry-review --type agent-mcp --market-url https://agentichub.openjiuwen.com --page-size 50
```

| 我方报告 | 同一问题的 GitCode 链接 | 问题 | 其他贡献者的相关工作 |
| --- | --- | --- | --- |
| [jiuwenswarm #16366](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366) | [#8657](https://gitcode.com/openJiuwen/jiuwenswarm/issues/8657) | 本地校验把蜂群技能当作普通技能 | [PR #16379](https://github.com/openJiuwen-ai/jiuwenswarm/pull/16379) |
| [jiuwenswarm #16392](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16392) | [#8669](https://gitcode.com/openJiuwen/jiuwenswarm/issues/8669) | 名称中的大写或下划线影响跨端使用 | [PR #16394](https://github.com/openJiuwen-ai/jiuwenswarm/pull/16394) |
| [skillhub #357](https://github.com/openJiuwen-ai/skillhub/issues/357) | [#328](https://gitcode.com/openJiuwen/skillhub/issues/328) | 重复角色编号未在两端一致拦截 | [PR #365](https://github.com/openJiuwen-ai/skillhub/pull/365) |
| [skillhub #358](https://github.com/openJiuwen-ai/skillhub/issues/358) | [#329](https://gitcode.com/openJiuwen/skillhub/issues/329) | 标准输入输出连接器的启动占位符未被识别 | [PR #378](https://github.com/openJiuwen-ai/skillhub/pull/378) |
| [skillhub #421](https://github.com/openJiuwen-ai/skillhub/issues/421) | — | 关键词默认检索漏掉已公开的插件和连接器，帮助中未标明范围 | [受检 CLI](https://github.com/openJiuwen-ai/skillhub/tree/4f51abd81dc689658cf35a89df735ac96659ea95/cli) 原有 110 项通过。新增 6 项重现 3 个失败，本机试改后 116 项通过。仅报告，未提 PR。 |

[先前工程回执](https://github.com/MyKr-YSteinsK/runproof/issues/492)和[本轮核对](https://github.com/MyKr-YSteinsK/runproof/issues/528)分别记录受检版本。报告、修复提案、合并和上架分别核对。未将他人修复计作本项目的代码贡献。
