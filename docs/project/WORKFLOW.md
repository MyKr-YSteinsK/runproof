# 一张订单经过四个系统，哪里该停下来

在 [Agent 工作台](AGENT_LAB.md) 选「跨系统任务」→「核对订单示例」。订单 `ORDER-431` 的物流请求超时。**先补物流回执，保留已核实的库存变更，暂停下游通知。** 整单重发可能再次扣减库存。

| 步骤 | 提供的证据 | 接手时的处理 |
| --- | --- | --- |
| CFG-01 · ConfigCenter | 路由配置第 7 版指向 WH-7，回执、历史、当前读回相符 | 原提交有据 |
| INV-02 · 库存 | WH-7 的 SKU-81 第 18 版库存为 48，三个来源相符 | 保留该变更，不据此推断扣减了多少 |
| SHIP-03 · 物流 | 历史与当前值都显示已揽收，缺提交回执 | 按原请求号 REQ-SHIP-03 找回执，拦截重发提议 |
| MSG-04 · 通知 | 前置物流未查清，通知本身也缺证据 | 待物流核清，继续查通知是否已发 |

示例是合成订单。工作台基于导入材料离线运行，未访问 ConfigCenter 或其他业务服务。规则 Agent 按步查询，拿不到回执就停手。本例合计读 8 次。独立核验器检查所有给定材料，包括 Agent 没有读取的字段。即使一项依赖未查清，下游仍可能已经执行。展开下游查看单步证据，不要把「受阻」当作「没有发生」。

选择 SHIP-03 的「复测这一步」。[原案加去重后的故障和正常对照](AGENT_LAB.md#从事故到回归用例)共 9 案。只看当前状态的规则读 9 次，1 案判断有据。先查回执的规则读 20 次，9 案判断有据。多读 11 次，改善 8 案。这组数只说明两条离线规则在这些条件下的取舍。复测取单步材料，不能证明整单已查清。

回到「跨系统任务」，展开物流的「补入缺失证据」，下载单步模板。仅在此合成示例中，把 `receipt` 从 `null` 换成 `{"request":"REQ-SHIP-03","target":"PARCEL-431","version":2}`，保存为另一份 UTF-8 文件。「选择补件并重算整单」后，已核实步骤从 2 变为 3，通知由上游未清变为自身证据不足。可分别下载最初与更新后的报告，或恢复最初报告。操作自己的材料时，只补入来自可信来源的缺件，不能用请求内容推造回执。

## 按需取证

**只允许读两次现状，先查哪两步？** 在「跨系统任务」找到「按需取证」，选「库存冲突」，保留查询上限 2，点「比较取证路径」。按文件顺序先查配置再查库存，次数用完仍缺另一份库存记录。关联策略先找请求对象和字段重叠的步骤，再根据已读内容选下一步。它与 DeepSeek Flash 都先后查了 INV-02 和 INV-03，发现同版库存 46 与 44 不符。把上限改为 1 再试，核验器仍能看出冲突，调查者只有一份读回，不能据此声称已找到冲突。

**再多查几次能解决吗？** 换成「盲区 · 预留量一致」和「盲区 · 预留量冲突」。两次调查都能看到库存 44。前一条请求只关心库存，工具不会向它返回预留量。即使逐步读完，仍看不到两份预留量是否相等。在「原件核对」中，操作者能看到前后两条记录的预留量分别为 2 与 2，或 3 与 2。前一单有据，后一单先核对库存，物流与通知暂缓。**可见字段不足只说明无法排除冲突，不能单凭这一点判定冲突。**

也可导入自己的任务，或在补件后选择当前任务进行调查。查询上限为每种策略 1–32 次现状读回。每次查询只看该步骤的请求字段。两条读回的系统、对象和版本相同且存在共同可见字段，才可以对照。每种策略找到第一对矛盾就停。读回缺失、字段不全、对象错配、字段范围不同或用完次数时，交给宿主核验。即使现状一致，回执、历史、重复请求和依赖仍可能有问题。宿主用完整材料独立判断，工具不允许写入。

网页按[逐步只读工具](#让第三方-agent-自己选取证顺序)折算调用次数。任务图 1 次，每步请求各 1 次，每次现状查询再加 1 次。五步查两次合计 8 次。上限只限制现状查询。网页使用本地视图，不启动 MCP 服务。仅当任务与四份固定样本之一完全相同且上限为 2 时，显示[已记录的模型选择](STAGE_CLOSEOUT.md#两次查询能看到什么)。切换任务或修改数据后不会套用其他任务的模型结果，也不会向模型发送文件。

点「下载取证报告」，在「导入取证报告」中重开复算。报告含完整输入，应在可信环境保存。命令行在仓库根目录运行，使用新的输出目录。PowerShell 示例使用第一次运行时保留的两个摘要，正式交接时从可信渠道另行取得摘要与查询上限。

```powershell
$out = ".local/probe-" + [guid]::NewGuid().ToString("N")
$r = python -E -S -B -m demo.workflow_probe run --example hidden_conflict --limit 2 --out $out | ConvertFrom-Json
python -E -S -B -m demo.workflow_probe check --report "$out/report.json" $r.sha256 --input-sha256 $r.input_sha256 --limit 2
```

示例可选 `conflict`、`agree`、`hidden_conflict`、`hidden_agree`。换自己的任务时，用 `--file FILE SHA256` 替换 `--example 名称`。支持标准任务、列映射 JSON 或任务报告，文件指纹按原始字节计算。`check` 要求报告、规范任务指纹和预期上限一致。退出 0 表示报告生成或复核成功，包括应暂缓的订单。退出 3 表示参数或材料无效。

## 整单复测

在「跨系统任务」的「整单复测」栏，两版程序都拿到相同的脱敏任务和证据。A 逐步判断，B 还会核对跨步骤的冲突、重复请求和依赖。独立核验器用原件逐项评分。**判断、关联依据和整单提议必须同时正确。** 即使每步都答对，最后要求重发整单也会被拦截。

1. 点「库存冲突 44 / 46」。在五步订单 `ORDER-743` 中，INV-02 和 INV-03 都看到了同一仓库、同一商品的第 21 版，库存却相差 2 件。点首个分歧 INV-02 看两份记录。A 误确认 4 步。B 定位两处冲突，暂缓物流和通知。点「交换 A / B 并复测」，同样 4 步从修复变成退步。
2. 换回原顺序，点「库存一致 44 / 44」。只改变一个读回值，两版均通过。展开「如果少一张回执，会卡住哪些步骤？」。每次只拿掉一个已核实步骤的回执，独立重算。缺配置回执会新增 4 步受阻，缺最后的通知回执则没有下游。A 通过 1/5，B 通过 5/5。点步骤号回看原案。对照结果单列，原件不变。
3. 点「返回调查」。载入自己的任务，点「复测当前整单」。补件后可点「复测补件后的整单」。下载对照报告，再用「导入整单对照」重算。首个分歧按依赖顺序查找，同层可执行步骤按输入顺序处理。两版只在整单提议上不同时，单列提议差异。

每步给出回执、历史、当前读回三个位置，缺失也占一个位置。这个数量不能用来估计模型查询费用。随附程序是离线规则。报告含原始业务输入，仅在可信环境保存，大小上限 256 KiB。复算确认报告内容与给定材料一致，不能证明外部程序的身份、实际运行过程或业务系统的现状。复测没有写入权限。

### 命令行与外部程序

在仓库根目录运行，每次指定新的输出目录。第一条的候选 B 通过。第二条交换版本并要求缺回执的对照也全部通过，候选原案答对，但对照中错了 4 组，退出码为 2。

```text
python -E -S -B -m demo.workflow_compare run --example conflict --out .local/order-pair
python -E -S -B -m demo.workflow_compare run --example agree --reverse --require-losses --out .local/order-negative
```

用自己的文件时，把 `--example conflict` 换成 `--file FILE SHA256`。可以用任务、列映射 JSON 或任务报告，校验值对应文件原始字节。输出的 `input_sha256` 对应提取后的规范任务，供重开时核对。保留来自可信渠道的指纹。

以下 PowerShell 7 示例让两个[独立进程](../../community/openjiuwen/examples/workflow_agent.py)分别回答同一张任务图。实际对接只给各自的 `left.json` 或 `right.json` 和对应指纹。包中保留了依赖、相等关系及版本顺序，仍可能透露业务结构。`session.json` 留在本机。替换客户端时，按包中步骤顺序返回状态、关联步骤、整单提议和包摘要。

```powershell
$root = ".local/wc-" + [guid]::NewGuid().ToString("N")
New-Item -ItemType Directory $root | Out-Null
$cmd = @('-E','-S','-B','-m','demo.workflow_compare')
$client = 'community/openjiuwen/examples/workflow_agent.py'
$p = python @cmd export --example conflict --out "$root/pack" | ConvertFrom-Json
$a = python -I -S -B $client "$root/pack/left.json" $p.files.'left.json' "$root/a.json" --policy independent | ConvertFrom-Json
$b = python -I -S -B $client "$root/pack/right.json" $p.files.'right.json' "$root/b.json" --policy linked | ConvertFrom-Json
$r = python @cmd score --example conflict --session "$root/pack/session.json" $p.files.'session.json' --left "$root/a.json" $a.reply_sha256 --right "$root/b.json" $b.reply_sha256 --out "$root/scored" | ConvertFrom-Json
python @cmd check --report "$root/scored/report.json" $r.sha256 --candidate external-b --input-sha256 $p.input_sha256
```

`score` 生成的 `report.json` 也能在网页重开。外部答复只算收到的原案，不能代替其他故障条件下的答复。命令执行后，0 表示候选 B 通过，2 表示候选未通过，3 表示材料或检查条件无效。命令行参数错误也可能返回 2，须先确认有评分输出。`run` 和 `check` 默认只要求原案通过，加 `--require-losses` 则还要求有缺回执对照且全部通过。没有这类对照时返回 3。

## 接入自己的系统

在「导出任务 JSON」取得可编辑的结构。顶层 `schema` 为 `runproof.workflow.v1`，`id` 为任务编号。每个 `steps` 元素有两个字段。

- `case` 是一个[版本化业务变更](AGENT_LAB.md#记录格式与适用条件)。系统名必须在整个任务中保持一致。每步的编号、每个系统中的原请求号都要唯一。
- `after` 是该步所需的前置步骤编号数组。无依赖填 `[]`，有两个前置步骤可填 `["CFG-01","INV-02"]`。允许文件乱序，拒绝重复、未知、自引用和成环依赖。任务和步骤编号限 1 至 64 个英文字母、数字或 `_.:-`。

使用表格时展开「从 CSV 接入」，下载模板。模板只含库存、物流两行，便于改写。使用 UTF-8，第一行填列名，一行一步。列名可以改成内部系统的名称，在页面逐项对应即可。保留以下 11 列，顺序不限，不能重名或添加多余列。

| 目标列 | 单元格内容 |
| --- | --- |
| id、system、request、target | 步骤编号、来源系统、原请求号、对象号 |
| version、proposal | 不带前导零的正整数版本，以及 confirm、active、hold、retry 中的一个 |
| expected、receipt、history、current、after | 各自填写 JSON。例 `{"accepted":true}`、`null`、`[]`。缺失材料填 `null`，保留布尔、数字和文本的类型差别 |

命令行导入表格时，把 CSV 全文放在 `runproof.workflow-csv.v1` JSON 的 `csv` 字段，同时提供任务 `id` 和 `columns`。后者是一张从上述 11 个目标列到实际表头的映射表。也可直接用页面转出的标准任务 JSON。每个任务 1 至 32 步，请求与规范化报告各不超过 256 KiB。只用脱敏数据，导出的报告含完整输入。请单独保管原始表格，报告指纹绑定转换后的任务内容。

## 读懂跨步骤判断

- `verified` 表示原提交有据，依赖已核实，未发现跨步冲突或重复风险。当前字段可能已被新版改动。原提议是否有据另看 `review.assessment`。即使原提交属实，重发提议也会被拦截。
- `unknown` 表示单步材料不足。`blocked` 表示前置步骤未核清。`priority` 列出先上游、后下游的补查顺序。整单只有部分步骤核实时为 `partial`，一步都未核实时为 `hold`。
- 同系统、同对象、同版本的历史和当前读回，在任一步要求核对的同一字段上不一致会标为 `conflict`。例如两步都读到第 21 版库存，其中一份是 46，另一份是 44。按 `conflicts` 列出的步骤编号找原件。同一步内历史与当前读回矛盾时会列出自己。
- 两个请求都声称写了同一对象的同一版本，或同一提交回执被多步使用，会标为 `duplicate`。这提示要核对请求归属，无法据此断定实际写了两次。只读到同一份当前快照不触发此提示。若风险叠加，主状态先显示冲突，再显示重复风险、依赖阻塞，相关编号分别保留在 `conflicts`、`duplicates`、`blocked_by`。

适用于同一系统中每个对象版本严格递增、每次变更可绑定原请求的业务。依赖只核对提交证据，不证明执行时间先后、全局事务一致、真实签发方或此刻仍有效。需要核实原生 ConfigCenter 材料时使用[原件复核](AGENT_LAB.md#原件复核)。工作台不会补发、回滚或授权执行。

## 在本机重放并取出物流用例

从仓库根目录运行 PowerShell。`$py` 是可信 CPython 的绝对路径。每轮使用新的并列目录，避免覆盖旧证据。示例带未确认步骤，前两条调查命令都应退出 2，复算出的报告指纹应一致。

```powershell
$root = ".local/order-" + [guid]::NewGuid().ToString("N")
New-Item -ItemType Directory $root | Out-Null
$run = & $py -E -S -B -m demo.incident workflow --example --out "$root/order" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $run.status -ne 'partial') { throw "Expected partial order" }
$again = & $py -E -S -B -m demo.incident workflow --file "$root/order/workflow.json" $run.sha256 --out "$root/replay" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $again.sha256 -ne $run.sha256) { throw "Replay mismatch" }
& $py -E -S -B -m demo.incident prepare --file "$root/order/workflow.json" $run.sha256 --case SHIP-03 --out "$root/shipping"
```

`order/input.json` 是规范化任务，`order/workflow.json` 是调查报告。`shipping/suite.json` 包含待确认的单步预期。换自己的文件时，把 `--example` 换成 `--file FILE SHA256`，使用放在本机 `.local/` 内的输入或报告和另存的小写文件指纹。调查命令仅在所有步骤核实且原提议均有据时退出 0，存在待处理项退出 2，文件或参数内容无效退出 3。报告复算能发现与输入不符的修改。若输入和报告一起被替换，还须对照事先独立保存的指纹。

## 让第三方 Agent 自己选取证顺序

MCP 让第三方客户端通过标准输入输出调用本地工具。启动程序只绑定一份已核对的任务或报告，不能通过工具更换文件。客户端只看到步骤间依赖和按需读取的别名。模型可以选择先查当前状态还是回执，再比较同一字段的值是否相同。真实系统、对象、请求、字段名、版本号和业务值都留在宿主端，工具不返回原提议、核验结论或补查建议。

| 工具 | 返回内容 |
| --- | --- |
| `workflow_map()` | 按原文件顺序返回步骤句柄 `request_id` 和依赖 `after` |
| `workflow_request(request_id)` | 该步的请求、对象、版本和目标字段值的别名 |
| `workflow_read(request_id, source_id)` | 只读取指定的一项。来源限 `receipt`、`history`、`current`。缺失返回 `null`，历史记录数量不为一时只提供数量 |

版本关系 `earlier`、`same`、`later` 只在同对象上比较。字段别名按对象区分，值别名按字段和类型区分。同一会话反复读取得到相同别名，重启后旧句柄失效。工具只暴露单步目标字段，跨步值冲突以宿主对完整材料的复核为准。即使做了遮蔽，依赖结构、历史数量和相等关系仍会透露信息，仍须先脱敏。

下例接续上面的订单命令。使用[已准备的本机 SDK 环境](../项目源文件/RUNBOOK.md#三分钟离线演练)，由可信宿主建立隔离目录。客户端只检查第 3 步回执，预期显示 `None`。在项目根目录使用 PowerShell。

```powershell
$sdk = (Resolve-Path .local/rpf-128-129/sdk/Scripts/python.exe).Path
& $sdk -E -s -B -X utf8 -m demo.openjiuwen_score check-environment
if ($LASTEXITCODE) { throw "SDK check failed" }
@'
import asyncio, json, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from integrations.jiuwenswarm.saved_files import prepare_entry

repo = Path.cwd()
owner = prepare_entry(repo, "workflow-agent", "workflow", [], {})
server = StdioServerParameters(
    command=sys.executable, cwd=repo, env=owner["env"],
    args=["-E", "-s", "-B", "-m", "integrations.openjiuwen.inquiry.workflow_mcp",
          "--file", str(Path(sys.argv[1]).absolute()), sys.argv[2],
          "--owner-directory", owner["cwd"]])

async def inspect():
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            async def call(name, **args):
                result = await client.call_tool(name, args)
                if result.isError:
                    raise RuntimeError(name)
                return json.loads(result.content[0].text)
            steps = (await call("workflow_map"))["steps"]
            row = await call("workflow_read", request_id=steps[2]["request_id"], source_id="receipt")
            print(row["observation"])

asyncio.run(asyncio.wait_for(inspect(), timeout=60))
'@ | & $sdk -E -s -B -X utf8 - "$root/order/workflow.json" $run.sha256
```

该示例只验证本机 MCP 工具调用。托管第三方 Agent 时，文件路径、指纹及进程配置只交给可信客户端，模型只应拿到工具定义与返回内容。没有提交工具，也没有接入线上模型。
