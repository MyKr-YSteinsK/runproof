# 用自己的登记和附件核对原件

**收到三个文件，为什么还缺三份？** 同事要复核配置变更 A21。收件箱里有申请、一份申请副本和一个名叫 `state.json` 的快照。快照里保存的值也是绿色，但它属于 A22。要查 A21，还缺正确的快照、审批和回执。复查清单又把审批漏掉了。即使后来找到审批原件，也得查清为什么漏列。

[一次跑完](#一次跑完) · [接自己的项目](#接自己的项目) · [分批交接](#分批交接) · [收到补件单](EVIDENCE_REPLY.md) · [独立复算](#独立复算) · [English](#english)

## 一次跑完

在可信源码根目录准备 CPython 3.11 或 3.12，示例另用 Node.js，本机核过 24。无需模型、安装依赖或连接业务系统。Windows 用户先按[环境](../../docs/项目源文件/RUNBOOK.md#环境)在 PowerShell 7 里选定 `$py`。下面的命令只创建本机合成文件，保留这个窗口继续后面的练习。

```powershell
$project = Join-Path $PWD ('.local/evidence-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory((Split-Path $project)) | Out-Null
$receipt = & node community/openjiuwen/examples/receive_evidence.mjs $py $project | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $receipt.verified) { throw '检查解释器与新目录' }
$receipt.rounds | Select-Object missing, omitted, html
```

复制第一行的 `html` 地址到浏览器。浏览器只核对你选中的本地文件，试查不会改变收件记录。按页面上方的“试查文件”，依次选择 `$project/source` 下的文件。

| 你选的文件 | 为什么这样显示 |
| --- | --- |
| `inbox/copy.dat` | 与第 1、2 件的字节相同，申请只算一份 |
| `inbox/state.json` | 不在所选原件中。来件 3 属于登记第 6 行，另行保管 |
| `config/state.json` | 同名，这次是要找的快照。第 2、4 行共用一份，只索取一次 |

第一页可分别保存给 `config` 和 `operator` 的两张补件单。打开第二行页面，配置方交来快照与审批，只剩一份回执。第三行页面收到回执后，**缺件从 3 到 1 再到 0，审批仍漏列，原来的错件仍在记录中**。示例程序退出 0 表示练习按预期完成。核对结果仍为 `REVIEW_REQUIRED`，必须查看异常原因。

## 接自己的项目

生产方在转交前，用[登记函数](examples/register_evidence.mjs)接收原件字节。`registerEvidence` 返回 `bytes` 和 `sha256`。登记文件只有一个 `references` 字段，每行按顺序给出操作代号、保管人代号、初查指纹列表、复查指纹列表。使用原文件字节，重新排版 JSON 会改变指纹。这里的操作代号指登记中的一行。同一原件可以出现在多行。

```js
import { registerEvidence } from "./examples/register_evidence.mjs";

export function recordSnapshot(snapshot, approval) {
  return registerEvidence([
    ["snapshot", "config", [snapshot], [snapshot]],
    ["approval", "config", [approval], []],
  ]);
}
```

`snapshot` 与 `approval` 是生产方原先持有的 Node.js Buffer。接收方也可以自行提供同格式登记，无需 Node.js。将**登记的指纹和要查的行名**通过可信途径单独交给接收人。收到附件后才从附件生成登记，会让同名错件也能通过。文件指纹只能检验字节是否一致，无法证明签发人。

[接收函数](examples/receive_evidence.mjs) `reviewOriginals(python, options)` 运行本地命令。`python` 是可信 CPython 的完整路径。`options` 由接入程序构造，不执行附件给出的命令。

| `mode` | 每次都要给 | 还要给 |
| --- | --- | --- |
| `inspect` | `register` 文件、`registerPin`、`slots` 行名数组、`files` 文件路径数组 | `out` 新目录。没有原件时 `files` 可为空 |
| `add` | 同上。`files` 仍按原顺序列出**所有以前的来件** | `folder` 上一批交接目录、`reportPin` 独立指纹、`reply` 本批新增文件路径数组、`out` 新目录 |
| `verify` | 同上。`files` 列出截至本批的全部来件 | `folder` 待核交接目录、`reportPin` 独立指纹。不会生成新交接 |

调用方先看 `status`。`INVALID` 时保留已有文件，按 `reason` 排查。`REVIEW_REQUIRED` 时先看 `missing`、`omitted` 和 `outside`。即使 `complete` 为真，也可能有漏列或范围外来件。`CHECKED` 仅表示本次所选登记和来件未见上述问题。所有结果均无业务写入权限。

## 分批交接

本节按散件原样收录，收到重复文件也会占用批次。若有明确的补件单，优先[按单挑件和收件](EVIDENCE_REPLY.md)。`issued` 中列有各保管人的核对码。保留这一码，交给对应保管人单独核对。`add --parcel` 能接收最初开单后迟到但仍待补的原件，拒绝重复回件。

也可直接使用 Python 命令。接着前面的例子，在同一终端运行。这里从示例生产方返回值取得登记指纹。实际交接须另行核对指纹。

```powershell
$desk = 'community/openjiuwen/review_evidence.py'
$src = Join-Path $project 'source'
$selection = @('--register', "$src/register.json", '--expect-register-sha256', $receipt.register_sha256,
  '--slot', 'change', '--slot', 'snapshot', '--slot', 'approval', '--slot', 'review', '--slot', 'receipt')
$held = @('--file', "$src/inbox/request.json", '--file', "$src/inbox/copy.dat", '--file', "$src/inbox/state.json")
$first = & $py -I -S -B -X utf8 $desk inspect @selection @held --out "$project/manual-1" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $first.missing -ne 3) { throw '检查首批来件' }
$reply = @('--reply', "$src/config/state.json", '--reply', "$src/config/approval.bin")
$second = & $py -I -S -B -X utf8 $desk add @selection @held --folder $first.folder --expect-report-sha256 $first.report_sha256 @reply --out "$project/manual-2" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $second.missing -ne 1) { throw '检查配置方的两份补件' }
$second.html
```

`--slot` 可重复选行。不要用交来的内容指定调查目标。两行共用同一原件时只发一项请求。原登记中有保管人冲突或 `unknown`，即使只选其中一行也不猜保管人。保管人明确时，`request-01.json` 等文件只列各自的代号和指纹，带格式版本与禁止写入标记。工具不会发送文件。发送前请确认收件人以及可披露范围。不要转发整份内部核对记录。

### 用 openJiuwen 调度同一批工具

需完整可信源码及[已核验的 SDK](../../docs/项目源文件/RUNBOOK.md#准备-openjiuwen)。在同一个终端中，`$sdkPy` 为该环境的解释器。普通 Python 路径直接执行原插件命令，下面的路径另由框架调度。两次接手同一份上一批记录，结果指纹应相同。

```powershell
$native = & $py -E -S -B -X utf8 -m demo.evidence_desk add @selection @held --folder $first.folder --expect-report-sha256 $first.report_sha256 @reply --out "$project/framework" --sdk-python $sdkPy | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $native.report_sha256 -ne $second.report_sha256) { throw '核对 SDK 环境和输入' }
$native.calls
```

预期依次调用 `rp_evi_request` 查原件、`rp_evi_changes` 查清单变化、`rp_evi_reconcile` 查补交。初查和复查引用集合相同就省去变更核对。没有收到需要的原件就省去补交核对。框架收到选定行的替代编号、保管人代号和所需指纹。来件正文、路径和其他文件的指纹不发给插件。工具输出由原包的独立 Python 命令逐步复算。使用本地规则选择工具，无在线模型请求。

## 独立复算

接手人准备可信版本中的以下七个文件，保持相对路径。无需 SDK、Node.js、业务库或发送方的程序。前面的 Node.js 示例另外使用两个 `.mjs` 文件。

```text
review_evidence.py
evidence.py
evidence_view.py
evidence_view.html
refund_ledger.py
joint_check.py
packages/runproof-evidence-desk-1.0.0.zip
```

另收原登记、完整来件、来件顺序和整个 `handover/` 目录。该目录只保存核对记录、页面和分组请求，不含来件原文。扫描前按本地保管要求处理原件。通过独立渠道确认所选行、登记指纹和报告指纹。先用可信命令核对，再打开收到的页面。接着上面的合成例子复核第二批。

```powershell
$all = $held + @('--file', "$src/config/state.json", '--file', "$src/config/approval.bin")
$verified = & $py -I -S -B -X utf8 $desk verify @selection @all --folder $second.folder --expect-report-sha256 $second.report_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $verified.report_sha256 -ne $second.report_sha256) { throw '保留原件并核对顺序和指纹' }
$verified.status
```

`verify` 会逐批重建工具调用、请求、记录和网页。Python 命令退出 0 表示未见上述差异，2 表示仍需复核，3 表示无法核验。`CHECK_FILE_3` 表示第 3 件无法读取或超限。`INVENTORY_CHANGED` 时请找回原件并核对顺序，`WRONG_REGISTER` 或 `WRONG_REPORT` 时请向发送方核对独立指纹。不要用改过的文件重新算出一个期望值。旧输出不会被覆盖。失败后使用新目录。

同一来源限 16 行、16 个不同指纹、两版合计 64 次引用，每行至少一项，每列不重复。代号限 1–64 个字符，英文字母或数字开头，其余允许英文字母、数字、点、下划线和连字符。每轮核对累计最多 32 件、每件 16 MiB、来件总计 64 MiB，含首次在内最多 5 批。只传显式指定的本机普通文件，核对期间保持文件不变。超出容量请按业务范围另行准备可信登记，保留旧记录。工具无法发现始终未登记的材料，不能确定收到的是最新一批，也不判断配置是否生效或能否重试。

## English

For replies to a particular request, [match files on the custodian's side](EVIDENCE_REPLY.md#english) and use `add --parcel`. Loose intake below records duplicates as received.

From a trusted checkout, use Node.js and an absolute path to CPython 3.11 or 3.12. The parent directory must exist. Choose a new output name each time. For example, in a POSIX shell with a trusted `python3` on the path, run the following command.

```sh
node community/openjiuwen/examples/receive_evidence.mjs "$(python3 -I -S -c 'import sys; print(sys.executable)')" new-handover
```

Open the first `html` URL and select **English**. File 3 belongs to register row 6. Try looking up `source/config/state.json` instead. It matches rows 2 and 4, so the configuration custodian needs to supply just one copy. Save the two requests and inspect their contents. No message is sent.

The three batches leave **3, 1 and 0** originals missing. The approval is still missing from the second list and the wrong file remains in the intake record. Exit 0 from the walkthrough means the exercise matched these expectations. The actual review status remains `REVIEW_REQUIRED`.

To integrate, call [registerEvidence](examples/register_evidence.mjs) with rows of `[slot, custodian, beforeBuffers, reviewBuffers]`. Save `bytes` and keep `sha256` independently. Pass the paths, selected slots and trusted pins to [reviewOriginals](examples/receive_evidence.mjs). The seven files above suffice for separate verification. Use the original files in order, including earlier replies. Python exit 2 means review is needed, 3 means invalid input. Neither a matching file nor a checksum establishes the issuer or permits a retry.

[对照条件与结果](../../docs/project/STAGE_CLOSEOUT.md#从其他项目收原件) · [插件说明](runproof-evidence-desk/README.md) · [社区状态](ECOSYSTEM.md)
