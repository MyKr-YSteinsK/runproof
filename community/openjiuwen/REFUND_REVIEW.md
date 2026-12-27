# 两次退款导出，哪一行需要查

如果问题是“旧表上没有这笔，是漏了还是当时还没记录”，请在本页核对导出后再[对照财务方独立保存的流水与审批](REFUND_CUTOFF.md)。两张表也可能一起抄错。

已开始财务流水核对、还在等表或审批时，用[从原调查继续](REFUND_PROGRESS.md)。本页的 `supplement` 仅处理两版导出，不携带另一次调查索取的流水。

三条通知，每条 25 元。第 1、2 行是同一张回执的相同副本，第 3 行才是另一笔。按回执数，合计 50 元。两笔都能对上请求，订单上限也恰好是 50 元。为什么还不能结案？

上次导出的第 2 行写着 **25.01 元**。本期同一回执出现在第 3 行，金额变成了 **25.00 元**。需要财务确认修改原因。仅看本期，找不到这一分钱的差异。

两版相同也有例外。两张表可能抄了同一个错误的回执号。独立插件只检验交给它的原件。持有 RunProof 会话和单笔登记条件时，可再用[回执归属核对](../../docs/project/REFUND_ORIGIN.md#接收已有的财务记录)对照业务原件。多笔登记表仍按本页核对，不能当作单笔范围使用。

**English quick start.** Run the first command at the project root with Python 3.11 or 3.12. Open `proof/index.html`, choose **English** and compare prior row 2 with current row 3. Exit 2 means review is needed. Change `changed` to `same` and use a new output folder for a clean control. The offline checker uses two local plugin packages. The [interactive openJiuwen session](../../docs/项目源文件/RUNBOOK.md#连续核对两版退款账本) accepts `--language en-US`.

## 先运行，再改变一个条件

在可信源码根目录运行。下文的 `python` 指已核对的普通 CPython 3.11 或 3.12。无需网络、模型密钥、SDK 或第三方库。每次输出到一个**尚不存在**的新目录。

```sh
python -I -S -B -X utf8 community/openjiuwen/review_refunds.py example --scenario changed --cap-minor 5000 --out .local/refund-change
```

命令返回 `REVIEW_REQUIRED`，退出码 2。打开 `.local/refund-change/proof/index.html`。先看两版行号和差额，再看工具调用顺序。调整 `--scenario` 和以分为单位的 `--cap-minor`，同时改掉 `--out` 的目录名。

| 场景 | 上限 | 预期结果 | 为什么 |
| --- | ---: | --- | --- |
| `same` | 5000 | 0 · 登记范围内通过 | 两张回执共 5000 分，重复通知不多算。 |
| `same` | 4999 | 2 · `limits` | 逐笔仍相符，订单合计超了 1 分。 |
| `changed` | 5000 | 2 · `revisions` | 回执 R2 的原金额不同。 |
| `missing` | 4999 | 2 · `request`、`limits` | 缺旧表，仍能确认本期超限。补回后会发现另一处差异。 |
| `conflict` | 5000 | 2 · `match`、`limits` | 本期同号回执的金额矛盾。相关合计留空，停止比较两版。 |

退出码 0 仅表示所查内容未发现差异。2 表示调查完成且需人工核对。3 表示输入、环境或核验无效，不能使用结果。没有一种结果允许重试退款或确认客户到账。

## 补回原件再看一次

以下为 PowerShell 练习。`$first` 保存第一次调查的指纹，模拟接收方在另一条可信渠道事先得到它。`finance` 目录里的文件由合成样例单独保管，首次调查没有读它。

```powershell
$tool = 'community/openjiuwen/review_refunds.py'
$first = python -I -S -B -X utf8 $tool example --scenario missing --cap-minor 4999 --out .local/refund-start | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $first.missing[0] -ne 'previous') { throw '核对初查输入' }
$next = python -I -S -B -X utf8 $tool supplement --folder $first.folder --expect-report-sha256 $first.report_sha256 --original $first.example_original --out .local/refund-next | ConvertFrom-Json
if ($LASTEXITCODE -ne 2) { throw '核对补件结果' }
$next | Select-Object html, unresolved, prior_report_sha256, report_sha256
python -I -S -B -X utf8 $tool verify --folder $first.folder --expect-report-sha256 $first.report_sha256
```

前后都还有两项要查，但原因变了。新版的 `limits` 和 `revisions` 表示超限、旧金额不同。最后一行仍应退出 2 并指出缺旧表，证明第一次调查没有被覆盖。把补件换成另存或改过的旧表，原始字节不符就不能补入。

## 换成外部项目的导出

[独立的 JavaScript 示例](examples/register_refunds.mjs)只使用 Node.js 内置模块，不导入 RunProof。它模拟财务系统导出两份原件并单独登记。下面两组是互斥的合成对照。请各自保存，不能混为一次业务。仅生成这个外部例子需要 Node.js，本机用 Node.js 24 验证。

```powershell
$tool = 'community/openjiuwen/review_refunds.py'
New-Item -ItemType Directory -Path .local/refund-partner | Out-Null
foreach ($mode in 'aligned', 'swapped') {
    $inputDoc = node community/openjiuwen/examples/register_refunds.mjs $mode ".local/refund-partner/$mode" | ConvertFrom-Json
    if ($LASTEXITCODE) { throw '检查输入目录是否已存在' }
    python -I -S -B -X utf8 $tool inspect --source $inputDoc.source --expect-register-sha256 $inputDoc.register_sha256 --out ".local/refund-partner/$mode-result"
}
```

两组的 O17、O18 各 3700 分，R7 都有两条相同通知。`aligned` 应退出 0。`swapped` 只互换本期 Q7、Q8 的归属，应退出 2。两笔订单金额均未超限，仍需按原行核对两次变更。试把第一组的登记指纹传给第二组，预期退出 3 并报 `WRONG_REGISTER`。

要让 openJiuwen 在相同输入上选择并执行工具，先[准备受检环境](../../docs/项目源文件/RUNBOOK.md#准备-openjiuwen)，沿用上方循环最后一次的 `$inputDoc`，运行以下命令。预期 `engine` 为 `OPENJIUWEN_REACT_OFFLINE_POLICY`，报告指纹应与同一输入的普通 Python 结果一致。

```powershell
& $py -E -S -B -X utf8 -m demo.refund_ledger inspect --sdk-python $sdkPy --source $inputDoc.source --expect-register-sha256 $inputDoc.register_sha256 --out .local/refund-partner/sdk-result
```

### 由已有的导出程序登记原件

在自己的 Node.js 程序里导入 `registerRefunds`，把导出时拿到的两个 `Buffer` 直接传入。下面的例子在源码根目录运行，复用刚才的 `aligned` 练习。把程序保存成新的 `.mjs` 文件，使用一个全新的目标目录。

```js
import { readFile } from "node:fs/promises";
import { registerRefunds } from "./community/openjiuwen/examples/register_refunds.mjs";

const terms = {
  ledger: "SHOP9", window: "D2",
  orders: [["O17", "CNY", 3700], ["O18", "CNY", 3700]],
  requests: [["Q7", "O17", "CNY", 3700], ["Q8", "O18", "CNY", 3700]]
};
const load = name => readFile(".local/refund-partner/aligned/" + name + ".json");
const captured = await registerRefunds(".local/partner-registered", terms,
  { revision: 12, bytes: await load("previous") },
  { revision: 13, bytes: await load("current") });
console.log(JSON.stringify(captured));
```

`terms` 取自已约定的账本、账期、订单上限及请求。程序在第一次异步写入前复制原件，不会改写空格、行尾或字段顺序。两份文件各限 256 KiB，版本必须递增。登记表最后写入。若中断，保留现场，另用空闲路径重做。返回的 `register_sha256` 要由导出方单独留存和传递。登记能核对字节，无法确认签发人或证明归属。

把返回的 `source` 和 `register_sha256` 用在上面的 `inspect` 命令里，接收方会校验内容和范围。两张表可能一起写错。已有 RunProof 合成会话时，可用[原工单直接核对两份导出](../../docs/project/REFUND_ORIGIN.md#不记得第几笔时怎么接手)，独立比对这笔请求、回执归属和原行。

### 登记和原件格式

用合成或获准使用的脱敏标识，输入目录只放以下 UTF-8 JSON。每个文件最多 256 KiB，无额外字段和重复键。登记前先固定订单、请求与来源，按每份导出的**原始文件字节**计算 SHA-256，最后单独保全登记表的指纹。信任来源需要另行确认，收到材料后自己算出的指纹不能证明是谁导出的。

| 文件 | 必需字段 | 数组行格式 |
| --- | --- | --- |
| `register.json` | `schema` 固定为 `runproof-refund-register/v1`，另有 `ledger`、`window`、`orders`、`requests`、`previous`、`current`。后两项分别含 `revision` 和 `sha256`。 | `orders` 每行为订单号、币种、上限。`requests` 每行为请求号、订单号、币种、金额。两表非空且各自主键唯一。 |
| `previous.json`、`current.json` | `ledger`、`window`、`revision`、`receipts`。须与登记表逐项一致。 | `receipts` 每行为回执号、请求号、订单号、币种、金额。按原顺序保留副本，不先去重。 |

每表至多 16 行。标识以英文字母或数字开头，最多 24 个字符，其余还可用 `.`、`_`、`-`。币种为三位大写英文字母，金额为 1 至 10¹² 的整数最小货币单位。版本为 1 至 10⁹ 的整数，当前版本必须较大。文件指纹为 64 位小写十六进制。一个目录对应同一账本、同一范围。缺本期文件时只查缺件。旧表为空时当前插件无法逐行比较，结果保持待核对。

## 交给另一人复算

交接 `proof/` 和独立取得的 `report_sha256`。接收人从受信源码的同一版本取下面七个文件，保留 `packages` 层级。无需复制提交方的 SDK、运行目录或任何模型配置。先核验后打开收到的 HTML。

- [review_refunds.py](review_refunds.py)、[joint_check.py](joint_check.py)、[refund_ledger.py](refund_ledger.py)、[refund_view.py](refund_view.py)、[refund_view.html](refund_view.html)
- [packages/runproof-settlement-1.0.0.zip](packages/runproof-settlement-1.0.0.zip)、[packages/runproof-evidence-desk-1.0.0.zip](packages/runproof-evidence-desk-1.0.0.zip)

从有 `review_refunds.py` 和收到的 `proof` 的目录执行。

```powershell
$pin = (Read-Host '独立取得的报告 SHA-256').Trim()
python -I -S -B -X utf8 review_refunds.py verify --folder proof --expect-report-sha256 $pin
```

复算检查原件、插件、工具次序、参数指纹、返回、结论及整页字节。SDK 和普通 Python 调用的是同一版插件。两者一致能帮助发现调度和交接错误，仍可能共享算法缺陷。`proof` 刻意不依赖运行环境。要检查是否确实运行过 SDK，另核对 `run.json`、运行日志与受检代码，不能凭相同的报告指纹认定执行者。

[包内代码与授权范围](ECOSYSTEM.md#两个可独立运行的新插件) · [实现与测试](../../ci/test_refund_ledger.py) · [浏览器和外部输入检查](../../ci/refund_ledger_browser.mjs)
