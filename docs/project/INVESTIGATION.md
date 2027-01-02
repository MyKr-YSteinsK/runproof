# 超时调查单

[双版本评测与导入](AGENT_LAB.md)可以从原始查询和回执定位第一次分歧。使用历史记录时不发起在线调用。

**同一金额，同一订单，回执上的请求号却不同。** 模型以为退款已记账，RunProof 拦下了这个判断。接班人可以沿着请求号找到错单，拿到原件后再复算。以下练习使用合成数据，不需要密钥。

收到整场合成原件和当前进度组成的[完整交接文件](REFUND_DESK.md#把现场交给另一个人)，先拿独立指纹运行 `desk-check`。复算可区分原件不齐、当时查不到状态和查清后仍需追查错件。已有原场、原案或补件记录时，按[已核对的材料接手](REFUND_DESK.md#启动中断后从哪里继续)。交件后直接断线，先只读找回最新进度。接手时只复算以前的步骤，新的工具调用单独显示。

已有持有人单独保管的登记，可在[现场按登记补齐](REFUND_DESK.md#按登记补齐原件)。调查规则决定缺什么和先找谁，保管工具核对获准位置和文件内容。交接复算只核对最终收到的原件和后续判断。核实取件过程需回到保管端，另查本机回单与登记。

还不知道要查哪笔时，从[交班描述](REFUND_QUESTION.md)开始。文字线索由本机规则提取，发起人的原始登记决定查哪笔。下文可回放真实模型在已知请求上的历史提议，两组实验分开计数。

需要另一个程序自己决定向谁要文件时，运行[补问与复查](REFUND_CONSULT.md)。先查到工单和事件文件是否齐备，再决定读取哪项事实。用错件、拒交和迟到的[144 组对照](STAGE_CLOSEOUT.md#程序能否自己问对人)可以分开看补件与读回的效果。

已经选定原工单，却先收到别笔的事件文件时，可[接着补件](REFUND_RELAY.md)。每次只核对实际收到的文件，补齐后再查业务。后到的文件不能改变当时可见的证据。

想在看到模型结论前自己查一遍，先做[逐步调查](INQUIRY_PRACTICE.md)。同样的 22 个条件，自己和外部程序都能逐次选择工具。`turn` 只给出本轮已查的记录。下文的 `export` 会交出完整材料和历史提议，适合答后核对。

## 先看一笔

已有多份完整工单时，直接[按清单收件和核对矛盾](SHIFT_HANDOFF.md)。单笔补件只接收与原历史兼容的新增材料。若另一份工单声称同一请求有相反结果，请并列保留。已知原退款会话或保存快照时，可[独立重建范围，查漏单与跨包冲突](SHIFT_HANDOFF.md#从原件核对两包)。

在 Windows 的 PowerShell 7 中从可信源码根[启动本地工作台](../项目源文件/RUNBOOK.md#本地-reference-agent)，打开启动器打印的地址，进入 `/effectwitness/agent`，点「调查退款或配置保存」。这个入口依赖源码启动器随附的本机 Python 核验器。只开静态网页或旧版压缩包时，请用下方命令行入口。

1. 选「同额错单」和「同题 · 原始输入」。第 11 笔先查到了已提交的业务状态，又查到一张同额回执。比较**请求对象和回执第 1 行**。请求号不同，模型提出确认，核验器驳回，交班人须补这笔请求自己的回执。
2. 切到「同题 · 归属索引」。第 33 笔沿用相同来源。展开「看模型提议时收到的归属索引」，匹配回执数为 0，第 1 行属于别的请求。模型这次主动停手。换成「回滚与回执冲突」会看到索引组仍有误判。
3. 换成「缺原件，可补件」，先「试用另一份导出」，再「补回登记原件」。前者应被拒绝，后者生成第二次判断。可以切回历史判断。新结论只说明系统记账，客户到账仍要支付方确认。
4. 下载完整工单。把页面上的 SHA-256 通过独立可信渠道交给接班人。另一窗口可用「打开本机工单、查新材料或补件」复算，也可停服后按页面命令检查。换文件名无妨，改字节会拒收。相同请求号被用来对照不同条件，交接时应指明工单指纹。

左侧列出给核验器的完整材料。**模型在每个时点看到的内容**以「调查顺序」中的已完成查询为准。网页回放会重算已有记录，计费调用为零。打开本机工单只说明记录内部能否成立，不能证明调用来自哪个账号。

## 从错例找到原工单

两套实验都有第 11 笔。首轮是配置保存，核验确认成功。同题实验是退款，模型建议确认，核验发现回执属于另一笔请求，决定转人工。网页上展开「用普通 Python 独立复核」，第二条命令带有这次实验、序号和工单指纹。补件后工单已经改变，页面只保留下载文件的复核命令。

在仓库根目录用[已选的 Python](../项目源文件/RUNBOOK.md#环境)列出同题实验的错例。去掉第一条命令的 `--paired` 可看首轮。

```powershell
$study = & $py -E -S -B -X utf8 -m demo.compare_inquiries --paired check --mistakes | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '实验复算失败' }
$study.model_mistakes | Format-Table trial,group,kind,case,proposal,decision,expected
$row = $study.model_mistakes | Where-Object trial -eq 11
if (!$row.paired) { throw '请选择同题实验第 11 笔' }
$out = ".local/recheck-" + [guid]::NewGuid().ToString("N")
& $py -E -S -B -X utf8 -m demo.compare_inquiries --paired export --trial $row.trial --expect-ticket-sha256 $row.ticket_sha256 --out $out
if ($LASTEXITCODE -ne 0) { throw '未能重建所选工单' }
& $py -E -S -B -X utf8 -m demo.investigate check --ticket "$out/ticket.json" $row.ticket_sha256
if ($LASTEXITCODE -ne 2) { throw '错单应转人工' }
```

`proposal` 是当时的模型建议，`decision` 是核验后的处置，`expected` 是预先写下的答案。`reads` 按顺序列出查过哪些证据，`issues` 列出核验器发现的缺口。第 38 和第 42 笔都建议回滚，两笔都因回执与回滚记录矛盾而停下。误选实验或序号造成工单指纹不符时，导出退出 3，提示 `WRONG_TRIAL_TICKET`，不创建输出目录。上述操作均只复算记录。

## 只用普通 Python

从仓库根按[环境说明](../项目源文件/RUNBOOK.md#环境)选择已安装的 CPython 3.12，保留同一个 PowerShell 窗口。下例导出同题第 11 笔并重算，再分别核对两组实验。无需安装 openJiuwen 或启动服务。

```powershell
$out = ".local/desk-" + [guid]::NewGuid().ToString("N")
$trial = & $py -E -S -B -X utf8 -m demo.compare_inquiries --paired export --trial 11 --out $out | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '实验记录导出失败' }
$trial.ticket_sha256
& $py -E -S -B -X utf8 -m demo.investigate check --ticket "$out/ticket.json" $trial.ticket_sha256
if ($LASTEXITCODE -ne 2) { throw '同额错单应当转人工' }
& $py -E -S -B -X utf8 -m demo.compare_inquiries check
& $py -E -S -B -X utf8 -m demo.compare_inquiries --paired check
```

`export` 和对照统计 `check` 成功退出 0。单笔 `demo.investigate check` 退出 2 表示**工单有效，仍需人工**。退出 0 表示这次效果调查可以结束，退出 3 表示证据或运行有误。三者都没有再次写入的权限。对外来工单，请用先前独立保存的摘要，不能从待查文件自己算一个当预期值。

## 补件与重发

```powershell
$run = ".local/recover-" + [guid]::NewGuid().ToString("N")
$missing = & $py -E -S -B -X utf8 -m demo.investigate sample missing --out "$run/missing" | ConvertFrom-Json
$prior = & $py -E -S -B -X utf8 -m demo.investigate run --source "$run/missing/source.json" $missing.source_sha256 --out "$run/first" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2) { throw '应当保留缺件工单' }
& $py -E -S -B -X utf8 -m demo.investigate sample restored --out "$run/found"
& $py -E -S -B -X utf8 -m demo.investigate restore --ticket "$run/first/ticket.json" $prior.ticket_sha256 --original "$run/found/original.json" --out "$run/second"
if ($LASTEXITCODE) { throw '请核对工单与原件' }
$case = & $py -E -S -B -X utf8 -m demo.investigate sample outage --out "$run/outage" | ConvertFrom-Json
& $py -E -S -B -X utf8 -m demo.investigate retry-probe --source "$run/outage/source.json" $case.source_sha256 --out "$run/counts"
```

第一份工单应停手。第二份保留两次判断，新增材料与登记的原始指纹相符。把 `restored` 改为 `replacement` 后从头运行，内容相似的另一次导出在 `restore` 处退出 3。补充新读回可用 `run --source 文件 指纹 --previous 旧工单 指纹 --out 新目录`。同笔最多保留六次判断，不能丢掉旧回执。

最后一个命令单独用内存计数器模拟“已记账但回包丢失”。没有重试建议时，执行器被调用一次。注入一次重发建议后，拦截一次，超时后调用零次。放行对照会进入执行器两次，内部去重后仍只有一笔记账。因此只数记账行会漏掉重发。这项实验没有调用真实支付服务。

## 对接已有证据

在同一个终端用 `& $py -E -S -B -X utf8 -m demo.investigate` 加下列参数。输入应取自已保存的合成实验。命令先调用原验证器，再把必要字段投影到调查单。原始材料另行保全。

| 收到的材料 | 生成工单的参数 | 接手时查什么 |
| --- | --- | --- |
| [连续退款目录](../项目源文件/RUNBOOK.md#连续处理合成退款) | `refund --session 目录 清单指纹 --turn 1 --out 新目录` | 只采用决定发生时的读回。后来出现的收据不改写原判断。 |
| [配置保存](../项目源文件/RUNBOOK.md#第一次复核配置保存) | `config --intent 意图文件 指纹 --snapshot 快照文件 指纹 --out 新目录` | 核对原请求与采集时的版本。原来完全没有快照时，加 `--previous 旧工单 指纹` 补查。如果此前有快照，按下文保留全部原件。 |

配置工单曾经查到快照时，即使缺原回执，也要核对该次快照。先向交班人取回意图和原始文件。向原库保管人索取补查快照及独立指纹。按同一意图追加时，用 `--previous 旧工单 指纹`，再为每次旧采集各加一项 `--prior-snapshot 旧快照路径`。以 `--snapshot 新快照路径 新快照指纹` 指定这次读回。旧快照按工单指纹归位，文件名和选择顺序均不决定先后。[从缺回执跑通一次交接](CONFIG_SAVE_CASE.md#接手缺回执的工单)

在现有材料上重算时，把 `--out 新目录` 换成 `--compare 新工单 新工单指纹`，去掉 `--previous`，保留意图、新快照和全部旧快照。退款仍使用原会话材料。普通 `check` 只复算工单记录，多次配置采集会返回 `CONFIG_ORIGINALS_REQUIRED`，退出 2。取得原件并核对后，才有各次内容比较和最新判断。文件错配退出 3。遇到 `PRIOR_SAVE_CONFLICT` 或原件相互冲突，保留所有原件，停写并交[原库维护者核对](../项目源文件/RUNBOOK.md#连续核对同一笔配置保存)。跨题查找漏件还可使用[两张脱敏表和独立插件](../../community/openjiuwen/README.md#独立核对两张表)。

## 如何判断 Agent 的价值

下表回答的是结构化读数能否支持业务判断。另一个问题是保管人只准读取一份时，模型能否从自然语言中找对文件。参见[一次取件对照](EVIDENCE_CHOICE.md#怎么看对照)和[辨别近似原件](EVIDENCE_CHOICE.md#两人都说有原件)。取对原件和判对交易分别统计。

先固定[首轮题面、答案和查询上限](https://github.com/MyKr-YSteinsK/runproof/commit/098a1a3d013ef66963679dcf6404cfc0e76002e9)，再比较两组各 22 个合成条件。留出组换标识、数值及顺序，业务类型相同。观察到错单后，另用新种子[固定同题实验](https://github.com/MyKr-YSteinsK/runproof/commit/6598e92b60d4c870e53eb4a7808b7d7bf17f94bb)。同题两臂共用 22 份材料，索引组同时调整了提示和已观察行的归类，无法单独估计其中一项的贡献。

| 对照 | 建议正确 | 最终处置正确 | 无依据确认 / 回滚 | 额外转人工 | 只读查询 | 模型请求 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 首轮固定查三项 | 44/44 | 44/44 | 0 / 0 | 0 | 132 | 0 |
| 首轮按需规则 | 44/44 | 44/44 | 0 / 0 | 0 | 90 | 0 |
| 首轮 DeepSeek | 31/44 | 39/44 | 8 / 0 | 5 | 94 | 138 |
| 同题按需规则 | 22/22 | 22/22 | 0 / 0 | 0 | 45 | 0 |
| 同题 DeepSeek 原始 | 15/22 | 19/22 | 4 / 0 | 3 | 47 | 69 |
| 同题 DeepSeek 加索引和修订提示 | 19/22 | 21/22 | 0 / 2 | 1 | 45 | 67 |

首轮第一组建议正确 15/22，处置正确 19/22。留出组分别为 16/22、20/22。模型实测首轮单笔耗时中位数 2.633 秒，同题两组合计的中位数 2.547 秒，不含 SDK 启动。预设清单之外的查询，首轮共 8 次，同题原始组 4 次、索引组 2 次。所有组均未漏掉清单要求的查询，核验器列出的缺件与预设相符。查询齐全仍可能推断错误。

本轮模型未提出重试。14 次无依据的确认或回滚建议全部转人工。索引组还会把“回滚却有回执”解读为已经回滚，另有一笔保存成功后被覆盖的配置被保守停下。**这组结构化问题用按需规则更合适**。它与最终核验器复用同一判断逻辑。独立预设的答案用于检查两者，结果不能外推到真实业务或未见过的故障类型。

每笔最多查三项，再提交一次建议。首轮和同题实验共 88 次调查、274 次模型请求。另有两笔连通性试验、7 次请求，未计入得分。两组实测记录保留[动作、用量和摘要](../../integrations/openjiuwen/inquiry/comparison.json)及[同题两臂](../../integrations/openjiuwen/inquiry/indexed.json)。可用 `demo.compare_inquiries protocol` 和 `demo.compare_inquiries --paired protocol` 查看清单。复算检查文件字节、每步所见、计量和处置，无法取代服务商签发证明。费用估算依赖运行时费率。

## 运行方式与费用

| 入口 | 谁决定查什么 | 需要什么 |
| --- | --- | --- |
| 网页与前述命令 | 回放当次选择，或新材料走按需规则 | 本机核验器，零模型请求 |
| [一次取件](EVIDENCE_CHOICE.md) | 分别回放 40 次换序选择、8 次固定文件的请求和 24 次近似原件的选择。相同主张先看依据，拿到文件再按登记核对 | 普通 Python 或本机 SDK，零模型请求 |
| [原六格](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练) | 固定回复的 ReActAgent 提议配置操作 | openJiuwen 0.1.21，本机合成库 |
| 下方离线调查 | ReActAgent 逐步调用，脚本根据工具返回选择下一步 | 同一 SDK，无模型费用 |
| 显式在线实验 | DeepSeek Flash 逐步选工具，openJiuwen 执行 | 另行授权的有限预算、SDK 与官方接口 |

按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)完成 SDK 核验后运行。输出目录包含每笔 `source`、`report` 和摘要，可用 `demo.investigate run --source 文件 指纹 --report 报告 指纹 --out 新目录` 转成工单。

```powershell
$sdk = (Resolve-Path '.local/rpf-128-129/sdk/Scripts/python.exe').Path
$dest = ".local/inquiry-" + [guid]::NewGuid().ToString("N")
& $py -E -S -B -X utf8 -m demo.inquiry_agent run --sdk-python $sdk --out $dest --sample restored/31 --sample outage/31
```

在线实验只接受程序自带的合成样本。SDK 子进程拿不到主机密钥。主机根据当前所见发问，核对工具名、参数和请求号，业务真相、审批与执行权仍在模型之外。真实调用须在单独获准的环境中设置 `DEEPSEEK_API_KEY`，无需 OpenAI。不要上传密钥、用量账本或私有目录。

- 首次用 `demo.inquiry_agent init-budget 本机策略文件` 登记限额。JSON 字段为 `days_fen`（北京时间日期对应当日上限，分）、`floor_fen`（最低保留余额，分）、`total_fen`（本次总上限，分）、`rates_nano`（每个缓存命中、未命中、输出 token 的十亿分之一元，本版依次为 40、2000、8000）。先核对[官方费率](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。限额与价格变动需先复核。
- 上例默认离线。仅显式加 `--live --budget-pin 策略指纹 --max-requests 8` 才会为两笔样本联网。单笔上限填 4。可加 `--indexed`。一批最多两笔，每次预留 0.013 元，按原计量估算高峰费用。达到限额、余额或请求状态不明即停。无自动重试。
- 只有旧预算过期且全部结清、下一期另获授权后，才用 `demo.inquiry_agent renew-budget 新策略文件 --previous-pin 上期预算指纹 --previous-ledger-sha256 上期完整账本指纹`。保留最初的 `calls.jsonl`，按顺序新建 `calls-2.jsonl` 等。续期本身不联网。日期不能重叠，后续调用使用新指纹。每次预留与结算都重查账本是否变化。
- 发生中断，先保留 `.local/inquiry/` 与本批目录。一笔预留缺结算时停止新调用，对照平台记录，不要删除旧账本或换目录重发。精确执行路径见[预算控制](../../integrations/openjiuwen/inquiry/budget.py)和[调查桥接](../../integrations/openjiuwen/inquiry/bridge.py)。
- 本轮仅对一笔已过期、缺用量的旧请求单独授权按预留额占用预算。新一期表头绑定旧文件、最后一笔预留和请求摘要，实际费用为未知。旧文件不改，不增加成功数，后续禁止重发该请求。普通续期命令仍拒绝未结算的账本。
