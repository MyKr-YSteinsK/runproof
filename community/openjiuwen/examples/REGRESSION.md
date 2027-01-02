# 给两版 Agent 同一套事故，逐轮盲测

从 [Agent 工作台](../../../docs/project/AGENT_LAB.md) 导出事故回归套件。先核对原案、派生对照及每条预期，再把认可的套件 SHA-256 单独保存。下面的命令把该指纹视为你对预期的确认。

以权限误判 Q-627 为例，当前权限符合目标，但回执属于另一次请求。示例 A 只看现状，示例 B 先查回执，再决定是否查历史和当前值。Q-627 和 9 个对照中，A 有 1 个判断证据充分，B 有 10 个。两版分别查询 10 次和 21 次。示例均为本地 Python 规则，不调用模型或业务系统。

## 在仓库根目录用 PowerShell 7 跑一组

把套件原文件放到仓库的 `.local` 下。指定已核对的 Python 3.12 解释器。每次创建新目录，最多四轮。命令会调用随仓示例，别直接用来运行别人提供的代码。

```powershell
$python = Read-Host 'Python 解释器完整路径'
$suite = Read-Host '已核对的套件路径'
$pin = Read-Host '确认预期时保存的 SHA-256'
$base = Join-Path .local ("exchange-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $base | Out-Null
$client = 'community/openjiuwen/examples/regression_agent.py'
$run = @('-E','-S','-B','-m','demo.regression_exchange','--suite',$suite,$pin)
$folder = Join-Path $base 'turn0'
$data = & $python @run --start --out $folder
if ($LASTEXITCODE -ne 0) { throw '检查套件与指纹' }
$status = $data | ConvertFrom-Json -AsHashtable
for ($turn = 1; $turn -le 4; $turn++) {
    $opts = @('--resume', "$folder/private.json", $status.files['private.json'])
    foreach ($side in @('left','right')) {
        $name = "$side.json"
        if (-not $status.files.ContainsKey($name)) { continue }
        $version = if ($side -eq 'left') { 'external-a' } else { 'external-b' }
        $reply = "$base/$turn-$side-reply.json"
        $answer = & $python -I -S -B $client "$folder/$name" $status.files[$name] $reply --version $version
        if ($LASTEXITCODE -ne 0) { throw "客户端未答复 $side" }
        $opts += @("--$side", $reply, ($answer | ConvertFrom-Json).reply_sha256)
    }
    $folder = Join-Path $base "turn$turn"
    $data = & $python @run @opts --out $folder
    if ($LASTEXITCODE -notin 0,2) { throw '检查轮次、答复与指纹' }
    $status = $data | ConvertFrom-Json -AsHashtable
    if ($status.files.ContainsKey('report.json')) { break }
}
if (-not $status.files.ContainsKey('report.json')) { throw '未收到结果' }
Write-Output "$folder/report.json" $status.files['report.json']
(Get-Content -Raw "$folder/report.json" | ConvertFrom-Json).summary
if (-not $status.passed) { throw '版本 B 有未通过的用例' }
```

将 `report.json` 导回工作台复算。报告包含原案与派生数据，应留在本机。复算结果应与保存的报告指纹、套件指纹分别相符。要看负例，可在示例客户端命令末尾加 `--policy hold`，让两边都不查询就停手。即使碰巧猜中处置，也会因缺少依据而失败。

## 换成自己的 Agent

保留 [regression_agent.py](regression_agent.py) 的封包和校验部分，只换 `choose(view, policy)`。两个版本可以在各自环境独立运行，只依赖 Python 标准库。工作目录下使用已存在的 `.local` 目录存放普通文件，答复必须写入新文件。宿主只读取数据，不加载对方程序。

- 只交给 A 本轮的 `left.json` 和它的指纹，版本标记 `external-a`。B 收 `right.json` 和它的指纹，标记 `external-b`。不要发送套件、`private.json`、对侧包或整目录。独立隔离进程和目录是操作者的责任。
- 每个待答项按原顺序返回一个动作。先前已查询的来源保留在 `observations` 中。缺键表示还没查，值为 `null` 表示查过但没有取得数据。可查询 `receipt`、`history`、`current`，各一次。历史只在恰好一条时提供该行。
- `request.expected` 是目标字段的类型与相等关系编码，按相同位置比较。字段名、原值、业务标识和原提议不会发出。版本号保留，字段数量、类型与相等关系可见，请只使用获准的脱敏输入。每次会话分别打乱两侧顺序，使用临时编号。
- 最终提议为 `confirm`（原提交有据）、`active`（原提交有据且现值相符）、`hold`（停手核对）或 `retry`（提议重发，始终拦截）。提出后该项从下一轮消失。整侧完成后，不再传这一侧的答复。
- 中断时保留最后完整一轮的 `private.json` 和宿主打印的指纹。按示例的 `--resume` 命令传入该轮全部待答侧的答复和指纹，输出到新目录。主机从原套件重建每轮可见内容，拒绝错轮、错侧、漏项、乱序、重复读或指纹不符。
- 宿主退出码 0 表示产生下一轮或 B 全部通过，须检查是否生成报告。2 表示报告已生成且 B 有未通过项，3 表示文件或协议校验失败。命令行语法错误也可能返回 2，但没有报告。
- 最终报告按套件原顺序用 `C-N` 归一编号复算，步骤指纹对应归一化视图。保留每轮封包才能核对实际交换的字节。指纹只校验内容，无法认证外部程序身份、实际模型调用或两端是否独立。结果不改变发行准入或执行权限。
