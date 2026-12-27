# 收到补件单后，哪些原件可以交

**配置方收到一张单，要快照和审批。** 文件夹里有两份同名快照，其中一份属于另一笔操作。执行方的回执也在里面。保管人先核实自己负责的范围，选出能交的那一份。晚到的补件仍可接收，重复交件不会占用下一批。

[跑一遍](#跑一遍) · [按单核对](#按单核对) · [换人接收](#换人接收) · [接到自己的程序](#接到自己的程序) · [English](#english)

## 跑一遍

在可信源码根目录准备 CPython 3.11 或 3.12 和 Node.js，本机用 Node.js 24 验证。Windows 用户在 PowerShell 7 里按[环境说明](../../docs/项目源文件/RUNBOOK.md#环境)选定 `$py`。全程用本地合成文件。脚本模拟双方核对，既不联络保管人，也不发送文件。

```powershell
$work = Join-Path $PWD ('.local/reply-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory((Split-Path $work)) | Out-Null
$run = & node community/openjiuwen/examples/answer_request.mjs $py $work | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $run.verified) { throw '核对 Python 解释器、源码和输出目录' }
$run.rounds | Select-Object missing, omitted, html
$run.duplicate
```

将任意一行的 `html` 地址复制到浏览器，先看第 1 行，再看第 4 行。申请及其副本只算一份。另一笔的同名快照始终保留为范围外来件。

| 接收顺序 | 已经补了什么 | 还缺几件 |
| --- | --- | ---: |
| 首批 | 按保管人拆成两张单，配置方要快照、审批，执行方要回执 | 3 |
| 第二批 | 正确快照，登记第 2、4 行共享同一份 | 2 |
| 重复交快照 | 返回 `NO_LONGER_REQUESTED`，没有新批次 | 2 |
| 第三批 | 审批，仍须调查复查清单为何漏了这一行 | 1 |
| 第四批 | 执行方按首批单子准备的回执。补件单从 02 改叫 01 也能核对 | 0 |

四批都要复核。练习程序退出 0 表示程序核对过上述结果。`REVIEW_REQUIRED` 说明漏列与错件尚待处理。

## 按单核对

接收方先用[原登记、目标行及实际来件](EVIDENCE_HANDOVER.md#接自己的项目)运行 `inspect`、`add` 或 `verify`。从返回的 `issued` 中选定保管人的单子。给他相应的 `request-*.json` 文件，另经可信渠道确认该项的 `reference`。不要把整份调查目录交给保管人。

保管人用自己持有的可信登记及独立指纹，先确认自己的代号和允许交付的行。只能选择本人获准读取的候选文件。下面沿用刚才的合成目录。练习中从同一次运行里取两边的值，实际交接需要独立核实。

```powershell
$desk = 'community/openjiuwen/review_evidence.py'
$reply = 'community/openjiuwen/reply_evidence.py'
$src = Join-Path $work 'source'
$reg = @('--register', "$src/register.json", '--expect-register-sha256', $run.register_sha256)
$targets = @('--slot', 'change', '--slot', 'snapshot', '--slot', 'approval', '--slot', 'review', '--slot', 'receipt')
$held = @('--file', "$src/inbox/request.json", '--file', "$src/inbox/copy.dat", '--file', "$src/inbox/state.json")
$prior = @('--folder', "$work/first/handover", '--expect-report-sha256', $run.rounds[0].report_sha256)
$first = & $py -I -S -B -X utf8 $desk verify @reg @targets @held @prior | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $first.missing -ne 3) { throw '先核对首批来件' }
$notice = $first.issued | Where-Object to -eq 'config'
$grant = @('--owner', 'config', '--allow-slot', 'snapshot', '--allow-slot', 'review', '--allow-slot', 'approval')
$order = @('--request', "$work/config.json", '--reference', $notice.reference)
$choices = @('--file', "$src/inbox/state.json", '--file', "$src/config/approval.bin",
  '--file', "$src/config/state.json", '--file', "$src/config/state.json", '--file', "$src/operator/receipt.bin")
$plan = & $py -I -S -B -X utf8 $reply check @reg @grant @order @choices | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $plan.status -ne 'READY') { throw '先核对允许的行和可交的文件' }
$plan.selected
$plan.excluded
$plan.copies
```

**停在这里看一遍。** 单上第 1 件取候选 3，单上第 2 件取候选 2。候选 4 是 3 的副本。候选 1 和 5 属于别的行。所有序号从 1 开始。`check` 不生成回件。

确认材料和披露范围后才运行下一步。换任何候选文件的字节、次序或允许范围，都应先重新检查。`--out` 必须指向不存在的新目录，父目录要已存在。

```powershell
$prepared = & $py -I -S -B -X utf8 $reply prepare @reg @grant @order @choices --expect-selection-sha256 $plan.selection_sha256 --out "$work/checked-config" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $prepared.sent -ne $false) { throw '保留原件，核对前后输入' }
Get-ChildItem -LiteralPath "$work/checked-config" -Name
$prepared.reply_sha256
```

若获准转交，只需新的回件目录及另行核对的 `reply_sha256`。目录内是 `reply.json` 和按单上位置编号的原件，字节不做脱敏或改写。预览中的候选位置、原路径、未选指纹和筛选结果都留在本机。文件内容本身可能包含敏感信息，使用前仍须检查。

## 换人接收

两位保管人的回件可以一起核对。下面从原始第一批开始，把刚备好的两份配置原件与示例中执行方的回执一起交回。这次只经过两批。即使收到的原件都一样，分批记录不同，报告指纹也不同。

```powershell
$operator = $run.replies | Where-Object name -eq 'operator-reply'
$incoming = @('--parcel', "$work/checked-config", $prepared.reply_sha256,
  '--parcel', $operator.folder, $operator.pin)
$result = & $py -I -S -B -X utf8 $desk add @reg @targets @held @prior @incoming --out "$work/together" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or -not $result.complete -or $result.omitted -ne 1) { throw '复查两方来件' }
$result.parcels
$result.html
$all = $held + @('--file', "$work/checked-config/original-01.bin", '--file', "$work/checked-config/original-02.bin",
  '--file', "$work/operator-reply/original-01.bin")
$checked = & $py -I -S -B -X utf8 $desk verify @reg @targets @all --folder $result.folder --expect-report-sha256 $result.report_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $checked.report_sha256 -ne $result.report_sha256) { throw '核对所有原件、次序和报告指纹' }
$checked.status
```

- `--file` 先按原顺序列出**上批为止的所有来件**。新增的 `--parcel` 按给出顺序处理，每份目录内部按单上的位置排列。将 `parcels[].files` 依次接在已有文件后，作为下一次的 `--file`。`requested_in` 指最初开单的批次。
- 换人复核报告可用 `verify`。若还要核实来件来自哪一张单，保留上批交接、原来件、各回件目录、顺序和独立指纹，用 `add --parcel` 在新目录重算并比较新报告指纹。只看最终报告无法确定交件来源。
- 来件是未按单准备的散件时，仍可用 `add --reply` 原样记入，包括重复或错件。一次接收只能选一种方式。不要用散件入口绕过按单核对失败的原因。
- 要用 openJiuwen，按[SDK 环境](EVIDENCE_HANDOVER.md#用-openjiuwen-调度同一批工具)运行 `python -E -S -B -X utf8 -m demo.evidence_desk add`，提供相同的登记、来件、回件和上批参数，另给 `--sdk-python` 与新输出目录。插件接收已选行的代号和指纹，不接收候选、路径或回件核对码。

## 结果与处理

| 结果 | 下一步 |
| --- | --- |
| `READY`、`PARTIAL`、`NONE_AVAILABLE` | 全部找到、只找到部分、一件也没找到。前者退出 0，后两者退出 2。部分找到时可确认后只备齐手头的那几件。空回件不能生成。 |
| `NOT_REQUESTED`、`OTHER_SLOT`、`UNLISTED` | 本次没要、属于允许范围外的行、登记中找不到。检查本地位置，不转交这些文件。 |
| `WRONG_REFERENCE`、`WRONG_CUSTODIAN`、`OUT_OF_SCOPE` | 核实请求、批次、保管人和允许的行。不要用来件自行生成核对码。 |
| `SHARED_SCOPE`、`CHECK_CUSTODY` | 同一文件涉及未准许的行或归属不明。先向登记方确认。 |
| `SELECTION_CHANGED`、`INPUT_CHANGED` | 保留旧记录。核实发生变化的文件，重新检查后再决定。 |
| `NO_LONGER_REQUESTED`、`REPEATED_ORIGINAL` | 上一批已经收到，或本次两份回件有重叠。整次拒收，按最新缺件重新备件。 |
| `UNKNOWN_REQUEST`、`WRONG_REPLY`、`WRONG_ORIGINAL` | 查最初开单的交接记录、独立指纹及原件。不能只改摘要。 |

无效命令或来件退出 3。收到的回件中夹带文件、缺件或混入已经补过的文件，整次均不计入。按单核对限定 16 行、16 种原件指纹、最多 16 份回件目录，整场不超过 5 批、32 件，单件 16 MiB、合计 64 MiB。保管人检查的候选文件也受 32 件及同样字节限制。

## 接到自己的程序

[Node.js 调用](examples/answer_request.mjs)演示两方独立取件。`answerRequest(python, options)` 接收 `mode`、`register`、`registerPin`、`owner`、`allowed` 行名数组、`request` 文件、`reference` 和 `files` 候选数组。`prepare` 还需复核后的 `selectionPin` 和新目录 `out`。接收端沿用 [reviewOriginals](examples/receive_evidence.mjs)，`add` 可提供 `parcels: [[folder, replyPin]]`。只接受可信应用创建的参数。

保管人仅需可信源码中的 `reply_evidence.py`、`review_evidence.py`、`evidence.py`、`evidence_view.py`、`refund_ledger.py` 和 `joint_check.py`，按原相对路径放置。接收方沿用[七文件核验器](EVIDENCE_HANDOVER.md#独立复算)。新参数需要带有按单功能的源码。旧报告、网页、补件单与独立插件 ZIP 的内容格式均沿用。

`reference` 把开单时的报告指纹、登记指纹和原补件单字节对应起来。接收方从原来件重新生成各批请求，并核对当前仍缺哪些。相同来源、相同内容无法区分重印次数。核对码不是签名，不能证明身份、时效、外部授权或所有材料都曾交到手中。保管人没有完整调查时无法判断另一方刚刚补了什么。发送前应另行确认当前需要。

## English

From a trusted checkout, run `node community/openjiuwen/examples/answer_request.mjs ABSOLUTE_PYTHON_PATH NEW_DIRECTORY` with CPython 3.11 or 3.12. Open the four local `html` links. Missing originals go from three to zero. A duplicate is rejected without consuming a batch. One omitted approval still needs review.

Confirm the register digest, custodian, allowed rows and the receiver's `issued[].reference` separately. Use `reply_evidence.py check` with one request and explicit local candidates. Review the numbered matches. Only then use `prepare` with the same inputs, `--expect-selection-sha256` and a new `--out` directory. Exit 2 can mean a partial selection. No transfer occurs. Share only authorized contents and confirm the manifest digest separately.

Use `review_evidence.py add --parcel DIRECTORY REPLY_SHA256` with all prior originals in order, the previous handover and its independently confirmed digest. The receiver checks historical requests and current needs. Use a fresh output, retain the parcels, and verify the delivered bytes in order. A checksum cannot prove identity or grant permission. [Study and limits](../../docs/project/STAGE_CLOSEOUT.md#保管人按单补件)
