# 收到补件单后，哪些原件可以交

**配置方收到一张单，要快照和审批。** 文件夹里有两份同名快照，其中一份属于另一笔操作。执行方的回执也在里面。保管人先核实自己负责的范围，选出能交的那一份。晚到的补件仍可接收，重复交件不会占用下一批。

[核实一处分歧](#两份判断不一致时) · [按登记取件](#按登记取一份) · [先问再取](#先问再取) · [只取一份](#只读一个候选文件) · [跑一遍](#跑一遍) · [按单核对](#按单核对) · [换人接收](#换人接收) · [接到自己的程序](#接到自己的程序) · [English](#english)

## 按登记取一份

用[六份同名导出](examples/registered_copy.py)试跑，不需要密钥或服务。第 4 份才是要找的文件。三次练习分别是无权取件、文件被替换和原件仍在。看 `opened` 和 `missing`。第一次不打开任何文件，后两次都只打开第 4 份，只有最后一次补齐。

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/registered_copy.py
```

**前提**。归档人每次保存文件时，在私有目录记录位置代号和完整文件指纹。保管人独立确认目录的 SHA-256 和本地的准许范围。登记、请求和许可均由可信方提供。只拿到一堆没有登记的文件时，不能用这条路径。

```json
{"schema":"runproof-evidence-index/v1","entries":[["box-4","bc8d559b6f15b210a56e8292e99a6c5c03898927eb144e6cbcec8a0916aa5d37"]]}
```

上面是格式示意。每行两个值，代号和小写十六进制 SHA-256。共 1 至 16 行，最多 16 KiB。代号以英文字母或数字开头，后面也可用短横线和下划线，总长最多 40 个字符。大小写不同的同名代号不能并用。匹配时保留大小写。**目录里不写文件路径**。只有本地调用方能指定哪些文件可取及各自的位置。

在[六个文件](#接到自己的程序)旁加 [pick_evidence.py](pick_evidence.py) 和 [lookup_evidence.py](lookup_evidence.py)。在保管人目录中用下面的命令。大写占位符换成已独立确认的值，含空格的路径加引号。每个准许位置给一组 `--candidate`。例子只给一个位置。

```sh
python -I -S -B -X utf8 lookup_evidence.py locate --register REGISTER --expect-register-sha256 REGISTER_PIN --request REQUEST --owner OWNER --allow-slot SLOT --reference REFERENCE --index INDEX --expect-index-sha256 INDEX_PIN --candidate box-4 FILE
python -I -S -B -X utf8 lookup_evidence.py collect --register REGISTER --expect-register-sha256 REGISTER_PIN --request REQUEST --owner OWNER --allow-slot SLOT --reference REFERENCE --index INDEX --expect-index-sha256 INDEX_PIN --candidate box-4 FILE --expect-selection-sha256 SELECTION_PIN --out NEW --expect-original-sha256 FILE_PIN
```

1. `locate` 核对单项申请，按**许可清单顺序**返回位置，从 1 开始。退出 0 且为 `LOCATED` 才继续。位置和 `selection_sha256` 留在保管人一侧。停止时位置为 0。登记不全、没有对应指纹、超出范围和存在多个获准副本都退出 2，不开候选文件。
2. `collect` 用同一批参数和上一步的 `selection_sha256`，填入单独确认的所需原件指纹 `FILE_PIN` 及全新目录 `NEW`。匹配则退出 0，按[换人接收](#换人接收)操作。内容不符则退出 2，保留缺件，不再取别的。退出 3 请先核对输入、权限、路径和文件是否变化。出错时不要自动重试。省去最后两个选项可只做核验，但核验也会消耗这一次读取。
3. 收件人按原补件单、回件清单和实际收到的原件独立核对。无需提供私有目录、其他位置或选择摘要。程序只在本地准备回件，未发送任何文件。

从 Python 调用时，见[可运行例子](examples/registered_copy.py)。`locate` 和 `collect` 共用 `scope`、目录原始字节、可信摘要与准许代号。保持读取映射固定。若映射能变更，两步都用 `binding=` 传入对应映射的独立 SHA-256。调用方须控制跨进程、重启或多次调用的总读取次数，确保文件和目录在操作期间不被并发替换。摘要不证明授权或签发身份。

## 先问再取

导出的文件都叫 `snapshot.json`。若允许向申请人问两次，先问渠道，线上再问时段，门店再问窗口。运行[独立示例](examples/ask_first.py)看八条路径。每条都是全新的合成练习。也可[自己答题，接着核对配置或退款](../../docs/project/CLARIFY.md)。

要把每一次补问接入正在进行的调查，可参考 [RunProof 调查台](../../docs/project/REFUND_DESK.md#不知道文件位置时先问什么)。[保管人一侧](../../integrations/openjiuwen/inquiry/desk_clues.py)用 `ask_evidence.start` 生成候选表，收到最后一答后调用 `resolve` 重算并在唯一定位时取件。提问端独立工作，不保管原件或申请人提示。

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/ask_first.py
```

**只接入提问端**。单独复制 [clarify.py](clarify.py)，用 `python -I -S -B -X utf8 clarify.py` 从标准输入读一个不超过 16 KiB 的 UTF-8 JSON 对象，写出一个 JSON 对象。下面的会话号只供试跑。实际使用时，每次申请和目录变化后都要换成新的随机值。

```json
{"schema":"runproof-clarify/v1","session":"ec31108e239d4d37b048edc8daea5082","fields":["channel","station","period"],"rows":[["web","a","am"],["web","a","pm"],["shop","a","am"],["shop","b","am"]],"limit":2,"answers":[]}
```

第一步返回 `ask` 和字段 `channel`。每次只把当前的 `question_sha256`、`field` 和答复 `kind`、`value` 加到 `answers`，其余输入不变。答复类型为 `value` 时填分类代码。暂时不清楚用 `unavailable`，明确拒绝用 `refused`，后两种都填 `null`。拒绝后停止。答 `web` 后问 `period`，再答 `pm` 将得到 `pick` 和从 1 开始的位置 2。`stop` 的位置为 0。不合法或过期输入退出 3。

一次最多两问，支持 2 至 16 行、1 至 6 列。列名以小写英文字母开头，后接小写字母、数字或下划线，共 1 至 20 个字符。只给可披露的分类代码，限 1 至 24 个英文字母、数字、短横线或下划线。缺值用 `null`。当前组含缺值的列不能用来排除记录。不要把客户数据、原文、摘要答案或文件路径放入分类。

**连接可信保管人**。在[六个文件](#接到自己的程序)旁放 `pick_evidence.py`、`ask_evidence.py` 和 `clarify.py`。[resolve](ask_evidence.py) 先检查单项申请，将本次会话与原单和说明绑定。由调用方固定授权、文件顺序和索引，验证答复人身份，在多进程或重启之间管理读取次数。示例的单次调用限制不能代替生产环境的权限管理。

**单独试跑含收件核对的八个例子**。除上面的九个 Python 文件，按原有目录层级带上 `examples/ask_first.py`、`examples/one_read.py` 和 `packages/runproof-evidence-desk-1.0.0.zip`。从这个独立目录运行 `python -I -S -B -X utf8 examples/ask_first.py`。预期三次匹配、四次不取、一份错件被扣下。若启动时提示 `ValueError: FILE`，先检查插件包是否放在 `packages` 中并核实来源，勿解压替换包内文件。只用提问端时无需这个插件。

```python
scope = book, request_bytes, owner, reference
report, matched = ask_evidence.resolve(scope, notes, catalog, answer, fetch, chooser=worker)
```

`catalog` 只含 `session`、`limit`、`fields`、`rows`。`answer(step)` 用 `clarify.reply` 绑定当前问题。外部 `worker` 只能按同一协议提出建议。保管人复算后才调用一次 `fetch(position)`。只有登记与字节都相符才返回 `matched` 原文，其他情况返回 `None`。在同一 Python 进程内运行的回调必须可信。独立程序只能收到公开输入，进程隔离和系统权限由接入方负责。收件人仍按原补件单核对行号和摘要。

## 对方只能回答一次

四个文件都叫 `snapshot.json`。申请人能查时段。三个在上午，只有一个在下午，问到下午才有用。运行[配置快照示例](examples/one_answer.py)。

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_answer.py
```

会看到七组结果。下午能取对一份。上午仍有三份、环境没有唯一值、没有可问的栏、拒答和记不清这五种情况不会取件。第七次故意把下午的文件调换，保管人打开一次后扣下。接收方仍缺原件。单独运行时给上面的十二个文件加上 `examples/one_answer.py`，从独立目录执行 `python -I -S -B -X utf8 examples/one_answer.py`。

可信调用方把已同意询问的**字段名**和这次决定的独立指纹传给 `ask_evidence.one_question(catalog, field, context_sha256)`。字段填 `None` 就不问。工具把公开表限为这一栏，绑定原表、场次和选择。把返回的表传给已有的 `resolve`，只有收到实际问题才向答复人要值。接入者负责核实身份、可问范围和跨重启的一次限额。指纹不授予这些权限。[调查台的用法](../../docs/project/REFUND_DESK.md#申请人只能回答一次)

## 能答两项但只许问一项

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_answer.py --choose
```

找同一份东区下午保存的配置。两张表各有四份同名文件。第一张表只有一份在下午保存，就问时段。第二张表有两份在下午保存，只有一份属于东区，就问环境。两次都要拿到回答，保管人再核对原件。另四次分别试只准问不能区分的字段、没有许可、临时拒答和调换文件。前三次不打开文件，最后一次扣下错件。

在上面的命令末尾加 `--explain`，可逐项查看选问依据和停手原因。比如第一张表的时段能单独认出一份，环境一份也区分不开。说明还会显示实际开件数和核对结果。只用 `--choose` 时仍输出六条 JSON 记录，适合脚本复核。

沿用上例的十三个文件即可独立运行。可信调用方先核实许可，把可问字段名列表和本次决定的指纹交给 `ask_evidence.question_range(catalog, permitted, context_sha256)`。返回的表只给提问工具看允许的列，按原目录顺序排列。传空列表时所有行都显示同一占位符，不提问。负责人一栏即使能区分全部文件也不给提问工具。原目录变动会使旧回答失效。调用方仍负责控制原表、授权、转交和跨重启的次数。

## 两份判断不一致时

保管人收到一份要配置快照的申请。操作者选了 B。两份审阅都认可 B，其中一份也认可 A。先核 A 的保存时点。在可信源码根运行以下例子，使用带 SQLite 的 CPython 3.11 或 3.12。

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_dispute.py
```

看输出里的 `inspected`。第一组先查 `A.moment`，登记显示早于提交，才打开 B。第 2 至 5 组只有补问，没有开文件。最后一组打开 B 却得到错件，`missing` 仍为 1。可以在[双语练习](../../docs/project/EVIDENCE_CHOICE.md#引的是原话理由就成立吗)中换一个回答。

**接到自己的保管程序。** [示例](examples/one_dispute.py)用两份脚本答卷和单独的收件登记。一次调用只服务于一个请求。调用方须事先确认来源确实独立，核准能查哪个候选的哪个字段，限制每个请求只能用一次。没有这些条件时不要开放查询。

1. 用 [prepare](check_dispute.py) 核对原申请、授权范围、候选说明和两份逐项审阅。每次授权使用新的随机 `session`，只列出允许核实的字段、目标值和明确排除值。原选择必须绑定这次返回的 `binding`。
2. 调用 `resolve`。可选的 `chooser` 只看标签、范围、提议及已有核验结果。保管程序独立检查每一步。`lookup` 接收问题指纹、候选编号和字段，返回同一指纹、来源和该项值。原话复述、拒答、无记录、相互矛盾及未知值都无法排除候选。指纹用来核对答复对应的问题，无法证明登记的身份。
3. 只有原选择得到足够支持时才会调用一次 `fetch`。返回值中仅第二项可能包含核对相符的文件。保留第一项的步骤和登记回条，按原请求[交给接收人](#换人接收)。错件不改选。业务结果还须独立调查。

单独运行时保持本目录相对位置。需要 `check_dispute.py`、`pick_evidence.py`、`evidence.py`、`evidence_view.py`、`review_evidence.py`、`reply_evidence.py`、`refund_ledger.py`、`joint_check.py`、`examples/one_read.py`、`examples/one_dispute.py` 和 `packages/runproof-evidence-desk-1.0.0.zip` 原件。新增的程序放在 ZIP 外。

## 由程序找回所引的原话

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --cite
```

A 是提交时的快照，B 是保存前的版本。B1 说「由复核人保存」，B2 才说「保存前」。让核对者引用 A2 去解释 B，程序在读取前拒绝。改引 B1 或 B2，两个独立例子都能取对 A。只有 B2 解释了为什么排除 B。示例用固定答复，成功退出 0。

沿用[下文](#每条说明都要有依据)的选择、核对和收件步骤。只用源码中的七个文件，无需改装插件。

1. 保管人分别给 2 至 16 个候选文件写两段简短说明，例如 `--candidate "由复核人保存 | 保存前的完整快照" FILE`。分隔符是一个半角竖线，两侧各一个空格。每段 1 至 64 个可打印字符，首尾不留空白，至少含一个文字或数字。保留原话和顺序。
2. 在 `offer` 和 `pick` 两次都加 `--require-review --cite`。按 `question.passages` 里已经给出的位置引用。A 的第一段是 A1，第二段是 A2。核对者按原顺序交回以下结构。换入本题真实指纹。选择者仍单独交回原建议。
3. 在 `pick` 用 `--review-stdin SHA256` 接收完整答卷。Python 接口给两次调用都传 `require_review=True, cite=True`。漏项、跨文件引用、沿用逐字题面或变更候选顺序都会被拒绝。若合法但意见不合，读取 0 份。核对者不能换掉原建议。只有收件人能凭原请求复核打开的文件。

```json
{
  "question_sha256": "QUESTION_SHA256",
  "items": [
    {"finding": "fits", "source": "A1"},
    {"finding": "other_time", "source": "B2"}
  ]
}
```

当原文很长、保管人能标明分段时，这种方式可以省去抄写。它无法替代对语义的判断。[比较同一组说明的两份实际答卷](../../docs/project/EVIDENCE_CHOICE.md#引的是原话理由就成立吗)。

## 每条说明都要有依据

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --require-review
```

[例子](examples/one_read.py)用两套固定回答，替换选择者和逐条核对者。两份都像提交时的快照，读 0 份。补一句「这是保存前的设置」后可试取另一份。两次意见不同时不代选。换掉原件，或让两人一起误判，接收人都能拦下错件。五个合成对照互相独立。例子完成退出 0。

**接到自己的保管程序。** 使用下文的[七个文件](#只读一个候选文件)，在 `offer` 和 `pick` 都加 `--require-review`。仅传 `question` 给两个判断者，各自作答。保管方保存 `offer_sha256`，据此检查原有路径和顺序。选择者给出一个位置或 0。核对者收到同一个公开题面，看不到建议位置。返回以下结构，示例中的占位指纹要换成本次 `question_sha256`。三行摘录须分别来自三条实际说明。

```json
{
  "question_sha256": "QUESTION_SHA256",
  "items": [
    {"finding": "other_time", "quote": "提交前"},
    {"finding": "fits", "quote": "提交时封存"},
    {"finding": "other_time", "quote": "回改后"}
  ]
}
```

- `items` 按清单顺序逐一覆盖 2 至 16 份候选。摘录是 1 至 64 个字符的连续原文，至少含一个字母、汉字或数字。材料不明用 `unknown`，符合用 `fits`。明确排除的理由可为 `other_request`、`other_time`、`other_person`、`other_event`、`derivative` 或 `unrelated`。
- `pick` 另加 `--review-stdin SHA256`，由可信程序把核对者交来的 UTF-8 JSON 原始字节写入标准输入。上限 32 KiB。SHA256 是从独立渠道取得的这段输入的指纹，包括空格和换行。不要经过会添换行或改编码的管道。返回的 `review_sha256` 是规范编码后的内容指纹。Python 入口给两个调用都传 `require_review=True`，给 `pick` 另传解析后的 `review`。
- 只有一份符合、与原建议一致、其余均有排除理由，且通过同文检查，才可读取一次。保留 `proposed_position`，看 `review.reason` 与有效的 `position`。核对不充分时退出 2，实际位置 0。过期、漏行、摘录与原文不符或输入指纹错误时退出 3。均无回件。实际取到错件也退出 2，但 `reads` 为 1，不能继续试取。
- 这项检查能核对引用位置，无法确认解释、身份或来源。实际授权、调用总次数和两方的隔离由保管人控制。优先[按可信登记查找](#按登记取一份)。[自己体验两次判断都错的反例](../../docs/project/EVIDENCE_CHOICE.md#措辞不同也可能说的是同一份)。

## 两份说明相同先不打开

保管人只获准读取一份文件。助手指着 B，但 B 和 C 都写着「提交时的快照」。在可信源码根目录离线运行下面的例子。它模拟保管人和接收方，不联网。

```sh
python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --require-unique-description
```

提议一直是位置 2。先有两份相同说明，`same_claim` 显示 `SKIPPED`，读取 0 份。保管人核实了来源并更正另一份说明后，`distinct_claim` 显示 `MATCH`。保持更正后的说明，换掉文件，`substitution` 显示 `WRONG_FILE`。三次是独立的合成对照。示例完成退出 0。

接入自己的程序时，给[下面的命令](#只读一个候选文件)中 `offer` 和 `pick` **同时**加 `--require-unique-description`。也可以给两个 Python 调用都传 `require_unique=True`。清单指纹包含这项设置，拿旧指纹关掉保护会报 `STALE_OFFER`。更正说明后要重做清单，让选择者重新决定。

- 选中说明重复时，命令退出 2，`reason` 为 `DUPLICATE_DESCRIPTION`。保留原建议 `proposed_position`，实际 `position` 为 0。不打开候选，不生成回件。
- 只比较所选说明。统一 Unicode 字符形式、大小写和连续空白。措辞不同却含义相同可能漏过。别的两份重名，也不会阻止读取唯一的第三份。合规范围、访问次数、原件核对与交接仍须分别控制。
- 已有独立归档登记时可[直接查位置](#按登记取一份)。没有可靠线索就[请保管人补充](#先问再取)。第三方给出的说明和模型猜测都不能代替授权。

## 只读一个候选文件

收到的单只缺一种原件，且本人只获准从候选清单取一份时，可以先看说明再取。用 `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py` 运行[独立合成例子](examples/one_read.py)。四次从同一起点开始，依次是不取、取错、匹配、保持位置但调换原件。只有第三次补齐。也可[在页面上自己选](../../docs/project/EVIDENCE_CHOICE.md)。

**如果三份说明完全一样呢？** 在同一命令后加 `--same-notes`。四种情况只改变原件在后台的位置。输出里的 `original_position` 为 0 表示没有原件，1 至 3 分别表示原件在这三个位置。每种情况独立模拟不取、选 A、选 B、选 C。选择者看到的请求和说明完全相同。无论固定选哪个位置，都只匹配一种情况，另外三种耗费一次读取且仍缺件。若不能承受错取，先选 0，请保管人补充可核实的来源。此例没有调用模型，四种情况的排列也不代表发生概率。

已有本地登记、补件单和独立核对码时，保管人仅需[下文六个文件](#接到自己的程序)和 [pick_evidence.py](pick_evidence.py)。下面在 PowerShell 7 中建立一份全新的合成登记。只在本例里由同一人模拟双方。实际使用时，登记、读权限、位置清单和指纹要分别从可信渠道确认。

```powershell
$pick = 'community/openjiuwen/pick_evidence.py'
$desk = 'community/openjiuwen/review_evidence.py'
$dir = Join-Path $PWD ('.local/one-read-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($dir) | Out-Null
foreach ($n in 4,5,6) {
    Set-Content -LiteralPath "$dir/v$n.txt" -Value "version $n" -NoNewline -Encoding utf8NoBOM
}
$pin = (Get-FileHash "$dir/v5.txt").Hash.ToLowerInvariant()
$json = '{"references":[["snapshot","config",["' + $pin + '"],["' + $pin + '"]]]}'
Set-Content -LiteralPath "$dir/register.json" -Value $json -NoNewline -Encoding utf8NoBOM
$reg = @('--register', "$dir/register.json", '--expect-register-sha256', (Get-FileHash "$dir/register.json").Hash.ToLowerInvariant())
$first = & $py -I -S -B -X utf8 $desk inspect @reg --slot snapshot --out "$dir/first" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $first.missing -ne 1) { throw '先核对补件单' }
$notice = $first.issued[0]
$scope = @('--owner', 'config', '--allow-slot', 'snapshot', '--request', (Join-Path $first.folder $notice.file),
    '--reference', $notice.reference, '--candidate', '提交前', "$dir/v4.txt",
    '--candidate', '提交时封存', "$dir/v5.txt", '--candidate', '回改后', "$dir/v6.txt")
$menu = & $py -I -S -B -X utf8 $pick offer @reg @scope | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $menu.reads -ne 0) { throw '请核对保管人和范围' }
$menu.question | Format-List slot, candidates
```

只把 `question` 交给选择者。清单指纹 `offer_sha256` 绑定本地文件位置和顺序，保管人自己保留。这里选第 2 份。指定 `--out` 和独立的 `--expect-original-sha256` 才准备本地回件。省去这两项就只做核对。请使用 `inspect` 实际返回的 `folder`，它在输出目录下面的 `handover` 里。

```powershell
$parcel = & $py -I -S -B -X utf8 $pick pick @reg @scope --expect-offer-sha256 $menu.offer_sha256 --position 2 --out "$dir/parcel" --expect-original-sha256 $pin | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $parcel.status -ne 'MATCH' -or $parcel.reads -ne 1) { throw '不交件' }
$prior = @('--folder', $first.folder, '--expect-report-sha256', $first.report_sha256)
$result = & $py -I -S -B -X utf8 $desk add @reg --slot snapshot @prior --parcel "$dir/parcel" $parcel.reply_sha256 --out "$dir/second" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $result.complete) { throw '接收方需复核' }
$result | Format-List complete, missing, calls
```

清单支持 1 至 16 条已获准读取的本机候选，每份最多 4 MiB。位置 0 会跳过。取错退出 2，不会读下一份。清单已换、原单不符、读失败或输出已存在时退出 3。只从同一次读取保留的字节打包，回件中按单上的第 1 项命名为 `original-01.bin`。不会自动发送。每次调用各自计数，多人共用的限额和访问控制由宿主管理。

程序接入时，`offer` 只接收登记、原单、保管人、核对码和说明列表。把 `desk.digest(desk.encode(question))` 作为 `question_sha256`，连同位置交给 `pick`。`fetch(index)` 由宿主实施授权并返回原始字节。单据、保管人、顺序或位置不符时不会调用它。相同说明本身无法区分两个来源，宿主需另行绑定文件位置。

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

Run `python -I -S -B -X utf8 community/openjiuwen/examples/one_answer.py`. Four snapshots share a name. Only one was saved in the afternoon. Restrict the table with [one_question](ask_evidence.py) before calling `resolve`. Ask for a permitted detail, then wait for the actual answer. One reply identifies a match, five cases open nothing and one substitution is withheld. Pass `None` to withhold all fields. The caller authenticates the respondent and enforces the one-use limit across restarts. [Source example](examples/one_answer.py)

Append `--choose` to let the worker choose between two approved fields. The target is still the east-region afternoon snapshot. The first table calls for **period**, the second for **environment**. Call `ask_evidence.question_range(catalog, permitted, context_sha256)` on the custodian's side and give the worker only its result. Neither table exposes the owner column to the worker. An empty list stops questioning. Expect two matches, three skips and one wrong file withheld.

Run `python -I -S -B -X utf8 community/openjiuwen/examples/one_dispute.py`. Two reviews agree about B but disagree about A. A separate clerk may rule out A by checking the time of capture. Only the original proposal can then be opened. A copied statement, a missing reply or a record consistent with this request leaves both files closed. The caller authenticates the clerk, limits each request to one exchange and supplies a fresh grant. Return bytes only on a match. See [the adapter](check_dispute.py) and [the example](examples/one_dispute.py).

Try `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --require-review`. Pass `--require-review` on both `offer` and `pick`. Keep `offer_sha256` private and present the same question separately to a chooser and a reviewer. On pick, pass `--review-stdin SHA256` and feed the exact [UTF-8 review](#每条说明都要有依据) on stdin. Pin the bytes, including any newline, separately. The review must account for every description in order. A single fit, explicit exclusions, unique text and agreement permit one attempt within the original scope. No automatic substitution. A literal quote cannot prove the interpretation. Verify the file independently.

Try `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py --require-unique-description`. The same proposal is held before reading duplicate claims, accepted after clarification and rejected after substitution. Pass `--require-unique-description` to **both** `offer` and `pick` (in Python, `require_unique=True`). The custodian binds this setting to the offer. A duplicate selection returns `DUPLICATE_DESCRIPTION`, exit 2, zero reads and no reply. Reworded claims can still evade this check. Reconfirm the list after a change and verify any selected file against an independent register.

### Retrieve one registered copy

Run `python -I -S -B -X utf8 community/openjiuwen/examples/registered_copy.py`. Only box 4 holds the requested export. A restricted grant opens nothing. A replacement consumes the one read and leaves the request open. Only the original completes the request.

Use [the two commands above](#按登记取一份) from the custodian directory. The deposit index contains up to 16 pairs of local keys and lowercase SHA-256 digests. Confirm the index digest, original register, request reference and grant independently. Each `--candidate KEY FILE` grants one local position. Index entries cannot choose paths. Only continue on `LOCATED`. Keep the selection digest private and reuse it with identical arguments. The position is one-based in the approved list. `collect` retrieves at most that one file and prepares a parcel only for an exact match with both output options. Skipping and a wrong file both exit 2. Invalid inputs or changed mappings exit 3. No fallback follows a failed read. The host controls the total allowance across invocations. The recipient checks the parcel separately and does not need the index.

### Choose from descriptions

Try `python -I -S -B -X utf8 community/openjiuwen/examples/one_read.py`. A custodian may pass or fetch one approved candidate. In [the file example](#只读一个候选文件), `offer` inspects the request and descriptions without reading any candidate. Keep the local binding and approved paths private. Pass just `question` to the chooser. `pick` checks one position against the registered bytes. Only an exact match with an explicit output directory and expected original digest produces a local parcel. No file is sent.

Append `--same-notes` to try four inventories with a single identical question. The original may be in any of three positions or missing. Each fixed pick succeeds once and spends a read on a wrong file three times. Passing leaves the request open without a read. Ask for independent provenance before spending the allowance if a wrong fetch is costly. These are enumerated cases, not observed frequencies.

From a trusted checkout, run `node community/openjiuwen/examples/answer_request.mjs ABSOLUTE_PYTHON_PATH NEW_DIRECTORY` with CPython 3.11 or 3.12. Open the four local `html` links. Missing originals go from three to zero. A duplicate is rejected without consuming a batch. One omitted approval still needs review.

Confirm the register digest, custodian, allowed rows and the receiver's `issued[].reference` separately. Use `reply_evidence.py check` with one request and explicit local candidates. Review the numbered matches. Only then use `prepare` with the same inputs, `--expect-selection-sha256` and a new `--out` directory. Exit 2 can mean a partial selection. No transfer occurs. Share only authorized contents and confirm the manifest digest separately.

Use `review_evidence.py add --parcel DIRECTORY REPLY_SHA256` with all prior originals in order, the previous handover and its independently confirmed digest. The receiver checks historical requests and current needs. Use a fresh output, retain the parcels, and verify the delivered bytes in order. A checksum cannot prove identity or grant permission. [Study and limits](../../docs/project/STAGE_CLOSEOUT.md#保管人按单补件)
