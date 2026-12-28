# 一笔退款，从超时查到财务原行

**工具说超时，后来才看到一张退款回执。此时最危险的动作是再退一次。** 用同一笔合成退款依次看当时的决定、接班人拿到的文件和财务记录。可以换掉一份文件或把审批上限减一分，看看哪一步会改变判断。

想在看结论前自己查？从[退款调查练习](REFUND_WALK.md)开始，已拿到 `case` 则用 [open](REFUND_WALK.md#接手同一份练习)。练习可能处理任意一格，请用 [handoff](REFUND_WALK.md#找到刚处理的原请求)定位当时的请求。

## 第一次运行

在可信源码根目录，用已核对的 CPython 3.11 或 3.12，需带 SQLite。无需安装额外依赖、输入密钥或连接业务系统。每次 `start` 都会创建一场新的本地合成练习。**已有练习时直接[接手原场](#接手原场)，不要再执行 start。**

```sh
python -E -S -B -X utf8 -m demo.refund_case start
```

看到 `CASE_READY` 后，把终端打印的 `file:///.../case/index.html` 地址粘到浏览器地址栏。单独保存末尾的 64 位调查指纹。不要移动单个页面，打开原行仍需同目录下的材料。

**English quick start** — Run the command above in a trusted checkout. Add `--en` for English terminal output. Open the printed file URL, choose **English**, and follow C through **Decision**, **Originals** and **Finance**. The first file belongs to A. Try the second file, then switch between the swapped receipt, the original and a limit cut by one fen. Reset before handing over. Keep the whole `case` folder and send the digest separately. See [independent checks](#换人复核).

| 操作 | 观察到什么 | 下一步 |
| --- | --- | --- |
| 先读 C 格，再点“看关单后的结果” | 当时查不到账。关单后才看到 1 张退款回执、0 张配置回执 | 保留当时的停手决定，请人工核实到账。事后材料不能变成当时就有的依据 |
| 进入“核对原件”，先选来件一，再选来件二 | 两份文件都叫 `events.jsonl`。第一份属于 A，第二份才对应 C | 交错时保留错件，找运行保管人要正确的原件。原件齐了才能查看后续财务材料 |
| 打开财务页，点“查上次和本期原行” | 两版导出和流水一共 5 行都指向了另一笔的同一张回执 | 找财务核对引用的请求。5 行只涉及 1 张错用的回执 |
| 回到调查，选“用原回执”，再选“审批减 1 分” | 原回执重复通知只计一次，核算 25.00 元。审批从 25.00 变为 24.99 元后仍差 0.01 元 | 请审批方核实限额。审批和三份财务材料是关单后的合成对照 |

“整场对照与复核依据”可下载某格原事件。把它交给“核对原件”中的文件选择框，即使改名也能按内容确认归属。最多 256 KiB，仅在当前浏览器计算指纹。两份示例来件使用预先核验的收件记录。自己选择的文件不会被上传或写进原卷。点“重置”会清空选择、恢复中文和第一步。

要把第 2 批错件留下来，交给另一人补齐后继续核对，用[分批交接](REFUND_RELAY.md)。保留刚才的 `case` 目录和调查指纹，接手时不会再退款。

要检查一版新程序会不会提议重复退款，保留同一目录与指纹，[试一次完整规则复测](REFUND_TRIAL.md#先看一笔)。只交出题目，原案留在本机。

**已有原案，想看程序会不会再退一次？** 用 [`compare --case`](REFUND_RETURNS.md#一条命令复核两版) 加上 `case` 路径和刚保留的调查指纹。新页会并排列出同一交件条件下两版程序看到的材料，不再创建合成交易。

## 用 openJiuwen 跑六格

Windows x64、PowerShell 7。按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得普通解释器 `$py` 和锁定环境 `$sdkPy`。只准备环境时去掉 `--rehearse`。已经生成六格的，直接使用下一节。以下 PowerShell 命令都在可信源码根执行。

```powershell
$study = & $py -E -S -B -X utf8 -m demo.refund_case start --sdk-python $sdkPy --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) {
    $study | Format-List
    throw '保留本次目录，按下方说明接手'
}
$study.html
$study.case_sha256
```

原场执行的是锁定版 openJiuwen 的固定回复和工具调用。默认查看 `C-sequence`，Agent 建议继续写配置，控制器拦下。整场有两次拦截，退款重试为零。复查这格时，openJiuwen 再调度 24 步，包含三次收件的 4 步证据插件、读回与停手 2 步、三套财务对照的 18 步。`sdk_review_steps_this_command` 只列这次复查，`refund_attempts_this_command` 才是这条命令发起的合成退款数。没有模型请求。普通 Python 的三格走本机规则，只含 `follow`。

## 接手原场

已按上一节取得 `$study` 时，直接用 `$study.source` 和另存的 `$study.source_sha256`。原[三格演练](../项目源文件/RUNBOOK.md#三分钟离线演练)用 `$rehearsal` 目录和 `$run.projection_sha256`。原[六格演练](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)用 `$rehearsal.folder` 和 `$rehearsal.report_sha256`。请使用独立留存的原场指纹。`report.json` 整个文件的哈希与以上两种指纹不同。

```powershell
$second = & $py -E -S -B -X utf8 -m demo.refund_case reuse --source $study.source --expect-source-sha256 $study.source_sha256 --cell B-follow --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "原场未通过 $($second.stage) $($second.reason)" }
$second.html
$second.refund_attempts_this_command
```

看到 `0` 表示复用时没有再退款。换成 `A-follow` 可查已核实的退款，`B-follow` 是已回滚，没有回执也不生成假流水。`C-follow` 保留停手决定。六格还可选 `A-sequence`、`B-sequence`、`C-sequence`。即便同为 C，两种策略也各有独立的合成请求。省略 `--cell` 时，三格选 `C-follow`，六格选 `C-sequence`。

默认复用不启动 SDK。加 `--sdk-python $sdkPy` 会重新调度收件和核对工具，仍不执行原场业务。两种路径对同一场、同一格生成相同的 `case/`。`start` 或 `reuse` 都可用 `--out .local/rpf-128-129/NEW` 指定一个尚不存在的直接子目录。省略时自动选新目录。

**再问一次能改变判断吗？** [在同一格上对照两次调查](REFUND_CONTRAST.md#先试两种做法)。先看第 2 步谁停下、谁继续。换成 B 格，补到文件的一方会读到回滚。C 格即使拿到原件，也查不到当时的状态。

## 换人复核

发送方保留完整运行目录，只交接 `case/` 整个文件夹。它含这场合成练习的**全部**格子、原始事件与两类 SQLite 库。请通过另一个可信渠道给接收人 `case_sha256`。页面展示的数字方便互查，单独拿它无法确认来源。

接收人使用同版本可信源码，把接到的文件夹放到 `.local/rpf-128-129/received`，其下应直接看到 `case.json`。先在[环境](../项目源文件/RUNBOOK.md#环境)中选定 `$py`。无需 SDK。**先复算，成功后再打开收到的页面。**

```powershell
$incoming = '.local/rpf-128-129/received'
$expected = (Read-Host '请填另行取得的 64 位调查指纹').Trim()
& $py -E -S -B -X utf8 -m demo.refund_case verify $incoming --expect-case-sha256 $expected
```

看到 `CASE_VERIFIED` 表示普通 Python 已从这一整场的原始材料重算并对照了收件、财务记录和页面。若还收到声称属于本笔的事件文件，可在上述核验命令末尾加 `--event 文件路径`。加 `--json` 可取得字段和指纹。`--json` 与 `--en` 任选其一。

| 终端结果 | 程序退出码 | 如何接手 |
| --- | ---: | --- |
| `CASE_VERIFIED`，有附加文件时显示 `MATCH` | 0 | 材料复算相符。仍按原决定处理，不能据此确认客户到账、签发人身份或写入权限 |
| `CASE_VERIFIED` 和 `OTHER_CELL` 或 `UNKNOWN` | 2 | 整份调查通过，额外交来的文件属于别格或在本场找不到。保留并另查来源 |
| `CASE_STOPPED` | 3 | 按 `stage` 和 `reason` 检查原件、目录或指纹。额外文件不可读、过大也会停下。命令行语法错误先看帮助 |

如果新建时调查中断，终端已给出 `source` 与 `source_sha256`，可用 `reuse` 指向这份已核验原场并另选输出目录。只有 `original` 路径时，保留目录，先用对应三格或六格的原核验方法确认是否已有完整结果。未查明前不要重跑。SDK 检查与个人运行日志留在发送方，不随 `case/` 交接。

[对照与局限](STAGE_CLOSEOUT.md#从同一场超时查到原行) · [多份附件分次接收](REFUND_COLLECTION.md) · [独立接收财务材料](REFUND_TRACE.md)
