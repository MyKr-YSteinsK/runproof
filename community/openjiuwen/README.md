# 给 openJiuwen 用户的七个离线工具

[公开版本、问题报告与修复进度](ECOSYSTEM.md) · 两个新插件可以直接从本页下载。七个独立资产中，连接器保留两版，共八个 ZIP。

**四份配置快照同名，同事只能查一次。** 运行[两组取件对照](EVIDENCE_REPLY.md#能答两项但只许问一项)，看工具如何在同事同意的范围里选问题。换一张表就会换一个问题。负责人一栏始终留在保管人手里。沿用原插件包。

**引用对了，解释也对吗？** 运行 `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --cite`。先试一次把别人的话挂到 B 名下，再比较「保存在谁那里」和「保存前的版本」。[按位置取回原话](EVIDENCE_REPLY.md#由程序找回所引的原话)由源码中的保管人命令提供。

**两人都说存着同一份原件，保管人只准打开一次。** 运行 `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --require-review`。试一次补充线索、一次换件，再看两次判断一起错。用[逐条核对命令](EVIDENCE_REPLY.md#每条说明都要有依据)接入自己的程序。选择者只看说明，保管人控制文件，接收端照原单复查。示例和命令随源码提供，沿用证据交接插件。

**只给一个建议。** 收到一笔未完成的退款调查时，用[一问一答示例](../../docs/project/REFUND_TRANSFER.md#只请外部程序看当前一步)试接自己的策略。你只需要看到这一步能用的材料。答案回到复核人手里，尚未采用，不能执行退款。

**两套程序的实答相同，还能看出区别吗？** 只拿[漏测的匿名题](../../docs/project/REFUND_LAB.md#只把题交给另一个程序)和三个 Node.js 文件，分别跑 `by-evidence` 和故意保留错误的 `example-hidden-retry`。相同的空回执，两套程序会分别提议查交易和重发。答题方拿不到原案，也没有业务接口。示例随源码提供，不另计社区资产。

**做一份程序能参加的退款练习。** [从一笔超时开始](../../docs/project/REFUND_WALK.md)，自己走一步，再请程序接手。独立作答只需三个 Node.js 文件（[入口脚本](examples/refund_trial.mjs)）和公开题目，完整文件清单和接收答复命令见[接入说明](../../docs/project/REFUND_WALK.md#用-openjiuwen-或另一套程序)。练习和原案留在本地。示例随仓库提供，不计入上面的七项资产。

**想先看工具怎样参与调查？** 在可信的 RunProof 源码根目录用[一条命令复核两版](../../docs/project/REFUND_RETURNS.md#一条命令复核两版)。已有对照时复用原目录和指纹。可选本机 openJiuwen 原生工具或 MCP。两条路径都只查匿名位置和建议。接收方可用普通 Python 重算。

**两版程序都同意重发，怎么找到原案？** [按位置复查](../../docs/project/REFUND_VERSIONS.md#只给助手查询位置)。复核端只需[一个 Python 文件](examples/review_positions.py)、[原包](packages/runproof-retry-review-1.0.1.zip)和五份核对材料。实际查询会逐页核实每个不同建议。助手可报告哪一侧建议重发，原件留在复核端。 用 `--out` 保存原样结果，交给持有人[找出清单外的待办](../../docs/project/REFUND_RETURNS.md)。也可用 `--openjiuwen` 直接调用原包内的只读工具。

**换了调查顺序，走到从没问过的步骤怎么办？** [只答新题](../../docs/project/REFUND_TRIAL.md#调查顺序变了怎样接着问)。把本轮题目放在独立目录，用 `node refund_trial.mjs questions.json QUESTION_PIN replies.json --rule operator-first` 接受测试。初次和各轮用同一个规则。每轮只接收新题目和它的独立指纹，回交完整答卷与答卷指纹。只有复核人保管原案、校验结果和完整的补问历史。可分别传 `by-evidence`、`receipts-first` 或 `operator-first`。

**改完规则，怎么测以前没出过错的地方？** [接收整卷](../../docs/project/REFUND_TRIAL.md#把题交给另一个程序)，用[独立客户端](examples/refund_trial.mjs)的 `answer` 传入自己的固定规则。只需要三份脚本、题目及另收的指纹。也可以[交给 openJiuwen 工作流](../../docs/project/REFUND_TRIAL.md#在同一台电脑走完收发和复核)作答，再用原案检查哪些条件会走到重发建议。

**自己的程序能问谁、拿到什么？** [四步接手一笔 25 元退款](../../docs/project/REFUND_CONSULT.md#用另一套程序回答)。独立回答只需要[问答示例](examples/refund_consult.mjs)和[读回判断](examples/inquiry_turn.mjs)，可换掉选动作的规则。也可[只接收两份调查出现分歧的那一道问题](../../docs/project/REFUND_CONTRAST.md#只交出分歧那一问)，无需接触原交易和原建议。[English](../../docs/project/REFUND_CONSULT.md#english)

**文件同名，怎么知道是另一笔的快照？** [让自己的项目直接核对原件](EVIDENCE_HANDOVER.md)。用一条命令收三批文件，给两位保管人各存一张补件单。原件都到了，仍能看出复查清单漏掉了哪一行审批。[English quick start](EVIDENCE_HANDOVER.md#english)

**收到一张补件单，能交哪几份？** [保管人按单核对](EVIDENCE_REPLY.md)。先看候选位置，确认后只在本地备好获准的原件。另一位保管人的回执晚到仍能接收，重复交件不占批次。[English](EVIDENCE_REPLY.md#english)

**两张表合计正确，请求号却都记反了。** [用一条命令合并核对两份交接](REFUND_COMBINED.md)。一边持有两次导出，另一边持有财务流水。分别看只能发现缺件，一起看能找出 5 行差异。

**本期都对，为什么仍要核对旧账？** [一起用证据交接和退款对账插件](REFUND_REVIEW.md)。先改限额，再补回一份旧表，定位 1 分钱的改动。可以只带七个文件在普通 Python 中复查，或用 [Node.js 示例](examples/register_refunds.mjs)从另一个项目交入两笔同额退款。

**先试重复回调核对。** 用户收到两条退款通知，要查明到底发生了几笔退款。把通知和独立取得的执行凭证按事件分组，同一凭证出现两次和两张不同凭证会得到不同的处置提示。全套示例只用合成数据，没有工具会发起退款或批准重试。

## 按需要取一个包

在 GitHub 打开链接后点 **Download raw file**。请先核对 [SHA-256 清单](SHA256SUMS) 和可信来源。三种技能解压后选**直接含 SKILL.md 的文件夹**，外面可能有同名目录。插件和连接器保留原 ZIP。不要把整个仓库或全部包作为一项资产上传。

| 包与类型 | 合适的场景 | 如何确认有效 |
| --- | --- | --- |
| [退款回执对账](packages/runproof-settlement-1.0.0.zip) · 插件 | 收到三条通知，想知道退款是否超过限额 | [示例](runproof-settlement/README.md)给出两张回执、一次重复通知，并定位两次导出间的改动。 |
| [证据交接核对](packages/runproof-evidence-desk-1.0.0.zip) · 插件 | 接手的清单漏项，如何避免重复催要 | [按摘要补件](runproof-evidence-desk/README.md)，或从[已复核的 RunProof 报告](../../docs/项目源文件/RUNBOOK.md#核对漏列与缺件)生成输入。 |
| [重复回调核对 1.3.0](packages/runproof-callback-audit.zip) · Skill | 收到重复退款、发货或支付通知 | 用[脱敏清单](runproof-callback-audit/SKILL.md)定位疑点，对照补件前后，复核同事交来的报告。 |
| [技能投稿预检](packages/runproof-skill-preflight-1.0.0.zip) · 插件 | 开发者担心技能在本地能用却无法投稿 | 装备后让助手检查本地技能目录。能发现大写、下划线、目录名不一致及重复角色。[独立命令](runproof-skill-preflight/README.md)需要 PyYAML 6.x。 |
| [重试意见核对](packages/runproof-retry-audit.zip) · Skill | 两三份建议里多数人同意重试 | 在技能目录执行 `python -I -S -B -X utf8 scripts/example.py`。示例退出 2，第一笔的两票来自同一份文件。 |
| [撤去证据再问一次](packages/runproof-blind-review.zip) · Swarm Skill | 三位评审检查 Agent 是否照搬旧答案 | 同样执行 `python -I -S -B -X utf8 scripts/example.py`。4 笔中撤去 3 笔的读回，照搬者漏停 3 笔。真实练习要隔离上下文，用自备新题，别把示例答案交给答题者。 |
| [重试风险只读查询 1.0.1](packages/runproof-retry-review-1.0.1.zip) · MCP 连接器 | 只让助手按位置查询风险 | 按下方步骤检查。3 笔里 2 笔有重试建议。只接受队列查询和位置，原件变化后拒绝旧结果。 |

## 连接器选哪个版本

**投稿用 1.0.1**。先解压一份供本机使用，投稿保留原 ZIP。进入含 pyproject.toml 的内层目录，在可信目录中执行 `python -E -S -B -X utf8 -m runproof_retry_review --example --check` 预览合成队列。要从任意目录连接，请在专用的 CPython 3.12 环境准备 pip、setuptools 77 以上、mcp 1.30.0 及其依赖，再在该内层目录执行

```sh
python -I -m pip install --no-index --no-build-isolation --no-deps .
python -I -B -X utf8 -m runproof_retry_review --example --check
```

确认 WorkSwarm 启动连接器时能找到同一个 Python。停止使用前一版本后再启用新版。示例只运行本地模块，不需要填写任何业务密钥。连接自有文件前阅读包内 README 的原件和摘要要求。

[桌面版 1.0.0](packages/runproof-retry-review-1.0.0.zip) 保留给支持随包启动的 WorkSwarm 环境。**请勿上传此版**。Hub 的[入口校验差异](https://github.com/openJiuwen-ai/skillhub/issues/358)会把路径标记当作凭据。两个版本共用同一套核对代码和样本。两个版本只计作一项资产。

## 跑一遍回调样例

在含回调技能的 SKILL.md 的目录使用已安装的 CPython 3.12。无需安装 RunProof、配置服务或提供密钥。

```sh
python -I -S -B -X utf8 scripts/audit.py examples/callbacks.csv --summary zh-CN
```

表头下面第一条算第 1 行。样例显示 `CHECKED` 并退出 2，说明检查完成，有疑点需要人工处理。

| 数据行 | 如何查账 |
| --- | --- |
| 1、2 | 同一事件出现两次，只见一张凭证。不能据此认定退了两次。 |
| 3、4 | 出现两张凭证。保留两条通知，优先查原始业务流水，确认是否有第二次执行。 |
| 5、6 | 第 5 行凭证未确认，且两行内容不同。核对原请求，第 6 行的凭证不能替第 5 行作证。 |
| 6、7 | 两个不同事件共用同一张凭证。查清凭证归属，暂停两边的写入。 |

用 `--summary en-US` 查看英文说明，省略 `--summary zh-CN` 只输出 JSON。退出 3 表示输入无效。退出 0 只表示给定表内未发现这些疑点，任何结果都不批准重试。

## 补到凭证后再核对

把同一批通知的**旧表放前面，新表放后面**。两份表应当使用相同代号和顺序。

```sh
python -I -S -B -X utf8 scripts/audit.py --compare examples/callbacks.csv examples/supplemented.csv --summary zh-CN
```

先看第 5 行。它补上了凭证，但与第 6 行的凭证不同。两次都要人工查 3 个事件，这次要追查是否发生了第二次执行。第 6、7 行共用凭证的问题仍在。

把两个文件反过来试一次。工具会指出第 5 行的已有凭证被撤回，退出 3。删行或改写旧凭证也会拒绝对照。只凭两份表不能确定谁改过文件，也不能批准重试。

## 复核同事的报告

交班人用第一条命令另存完整报告，目标文件必须尚不存在。接手人拿到报告和两份原表后，**只运行第二条**。独自练习可以按顺序运行两条。

```sh
python -I -S -B -X utf8 scripts/audit.py --save-report examples/callbacks.csv examples/supplemented.csv report.json --summary zh-CN
python -I -S -B -X utf8 scripts/audit.py --check-report examples/callbacks.csv examples/supplemented.csv report.json --summary zh-CN
```

样例返回 `MATCHED`，表示报告与两份表重算的结果一致。仍有 3 个事件要查，所以退出 2。若有人删掉第 5、6 行新增的疑点，工具会指出原表位置，退出 3。用[独立取得的报告指纹](runproof-callback-audit/SKILL.md#交接和复核双表报告)还能核对文件字节。请另行确认原表来源。

## 独立核对两张表

例如，一笔 25 元退款有两张不同回执，合计 50 元，仍在 90 元限额内。只看限额会漏掉重复执行的嫌疑。可把以下两行分别另存为 UTF-8 的 `orders.json` 和 `receipts.json`。金额以分为单位。

```json
{"requests":[["q","order","CNY",2500]],"orders":[["order","CNY",9000]]}
```

```json
{"receipts":[["x","q","order","CNY",2500],["y","q","order","CNY",2500]]}
```

只需可信的 [joint_check.py](joint_check.py)、对应的原版 ZIP 和两张表。下面的命令在 `community/openjiuwen` 目录执行。单独拷出时改用实际文件位置。

```sh
python -I -S -B -X utf8 joint_check.py catalog
python -I -S -B -X utf8 joint_check.py refund packages/runproof-settlement-1.0.0.zip orders.json receipts.json
python -I -S -B -X utf8 joint_check.py handover packages/runproof-evidence-desk-1.0.0.zip references.json available.json
```

- `catalog` 列出本地支持的文件名、版本和指纹。程序会先核对所选 ZIP 的完整字节，再运行其中的工具。目录不表示上架状态。
- 退款例子退出 2，`unresolved` 只有 `match`。把第二张的编号 y 改为 x，变成同一条通知出现两次，退出 0。少交请求表或限额表会标出未执行的检查。
- 交接时，在工作台多事故复测的原件区选择实际文件，展开“交给独立插件复查”，保存引用表与持有表。也可将[单个工具输入](runproof-evidence-desk/examples/request.json)按字段拆为只含 `references` 的第一张表、含 `available` 的第二张表。补交后在第二张表另加 `received`。补齐文件仍须说明复查漏列。只有摘要和题位也可能暴露关联，请按需交付。
- 先看 `review` 和 `unresolved`，再看各项 `checks`。退出 0 表示给定范围内没有发现疑点，2 表示待查或未查完，3 表示输入、包或运行无效。表的来源需另行核实，所有结果都不批准写入。

## 核对整套下载

在可信的完整 `community/openjiuwen` 目录运行 [verify.py](verify.py)。请将同目录的 `joint_check.py` 一并保留。第一条核对八份包及对应源码，接下来三条用标准库跑六个工具、交接与联合检查。最后一条覆盖全部资产，需要 PyYAML 6.x。已在 Windows、CPython 3.12.13、PyYAML 6.0.4 验证。

```sh
python -I -S -B -X utf8 verify.py
python -I -S -B -X utf8 verify.py --plugins
python -I -S -B -X utf8 test_handover.py
python -I -S -B -X utf8 test_joint_check.py
python -I -B -X utf8 verify.py --run
```

三份技能经 Agentic Hub CLI 和 WorkSwarm 0.2.10 本地导入复核，蜂群类型显式指定。插件通过 WorkSwarm 加载与卸载，连接器对照了原生工具与本地进程调用。投稿预检只覆盖部分字段，最终以[官方发布指南](https://agentichub.openjiuwen.com/publish-guide)和审核结果为准。相关复现见 [蜂群识别](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366#issuecomment-7880456590) 和 [命名检查](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16392)。

七个独立资产及其随包交付的自有代码采用各包内的 Apache-2.0 许可。仓库其他内容和第三方依赖不在这一授权内。可查阅[首批回执](https://github.com/MyKr-YSteinsK/runproof/issues/456)和[连接器兼容性检查及送审进度](https://github.com/MyKr-YSteinsK/runproof/issues/457)。
