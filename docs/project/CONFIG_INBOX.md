# 五个同名文件，哪两笔保存能确认

四笔保存超时。接班人手里有四张停手的工单，原库保管人又分两次送来五份 `snapshot.json`。**文件都收齐了，能确认的仍只有两笔。**

## 看第 2 笔和第 3 笔

在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行。无需安装依赖或提供密钥。

```sh
python -E -S -B -X utf8 -m demo.config_inbox practice
```

打开终端打印的本地网页，先选**首批到件**，再选**补件后**。退出码 2 表示还有待查项。第 1 份和第 3 份来件是副本关系，合计只算一件。

| 请求 | 首批到件 | 补件后该怎么办 |
| --- | --- | --- |
| 01 | 收到可核对的原回执 | 沿用第一次调查。两批下载的工单字节相同。 |
| 02 | 第 2 个文件单独看支持提交，清单里却还有一份没到 | 第 4 个文件与原快照对第 3 版的描述有冲突。保存两份来件和原快照，查清差异，保持停写。 |
| 03 | 缺一份快照 | 第 5 个文件补齐原回执和历史，确认第 2 版曾提交。第 3 版又变回保存前的内容。 |
| 04 | 未获准补查 | 先联系有权限的保管人。缺件 0 只反映已登记的材料。 |

打开“核对文件和指纹”，按来件位置比对原始字节的 SHA-256。切换到“只看待查”应剩下 02 和 04。新调查只查 01 和 03。页面可离线保存整份记录，以及仍有证据支持的接续工单。新出现的未登记快照也会让同一请求转回待查，查看首批时留有原判断，旧工单的下载入口随之关闭。

练习每次新建四个隔离的内存库，每库执行一次原保存和一次独立修改，模拟丢失回复。第 4 个来件特意改动了说明，用来考查冲突处理。没有连接真实 ConfigCenter，没有重新保存任何一笔。要了解一笔请求的来龙去脉，见[单笔练习](CONFIG_SAVE_CASE.md)。

## 交给另一个人复算

1. 只复制本次的 `received` 整个目录，共 50 个文件。保管人的候选文件、选件明细、运行环境和日志留在原处。将终端打印的 `report.json` 指纹另外保存并核实来源。仅有网页、下载的记录或发件人自报的指纹，无法独立判断出具者身份。
2. 接班人把目录放在同一版可信源码的 `.local` 下，用终端最后打印的 `verify` 命令复算。换过位置时只改目录参数。接班人只需 Python，不需要原数据库、SDK 或模型。不要先在待核对的目录里增加笔记或下载件。
3. 复算会重建原工单、登记范围、两批来件、插件结果、接续工单、报告与页面。练习预期仍为 2 笔已提交、2 笔待查、0 份登记缺件。验证通过说明原件支持这份记录。要证明运行过 SDK，需另留执行命令、工具日志和审计记录。

## 自己选两笔并调换来件顺序

在 PowerShell 7 中按[环境说明](../项目源文件/RUNBOOK.md#环境)选定 `$py`。下面三个角色在同一台机器上用不同目录练习。命令只处理本机合成记录。真实交班时使用独立取得并核对过的指纹，先核准哪个人可以读取哪几份原件。

```powershell
$lab = Join-Path $PWD ('.local/inbox-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($lab) | Out-Null
$prefix = @('-E','-S','-B','-X','utf8','-m')
$one = & $py @prefix demo.config_save_case start --after keep --separate-receipt --out "$lab/one" --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2) { throw '检查原工单 1' }
$two = & $py @prefix demo.config_save_case start --after restore --separate-receipt --out "$lab/two" --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2) { throw '检查原工单 2' }

# 接班人按原顺序固定整份工单清单
$cases = @('--case',$one.folder,$one.case_sha256,'--case',$two.folder,$two.case_sha256)
$q = & $py @prefix demo.config_inbox ask @cases --out "$lab/ask" --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '检查原件与工单清单' }

# 保管人只取查询单、获准的行号和本地候选件，操作期间不需要工单目录
$lookup = @('--request',"$lab/ask/request.json",$q.request_sha256,'--allow-row',1,'--allow-row',2)
$replies = @('--candidate',$two.reply.path,$two.reply.sha256,'--candidate',$one.reply.path,$one.reply.sha256)
$items = & $py @prefix demo.config_inbox offer @lookup @replies --out "$lab/offer" --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $items.offered -ne 2) { throw '检查获准范围与文件' }

# 接收人按收到的顺序分两批核对，目录中只读取明确选中的文件
$arrival = @('--register',"$lab/offer/register.json",$items.register_sha256,'--file',"$lab/offer/capture-02.json",'--later',"$lab/offer/capture-01.json")
$result = & $py @prefix demo.config_inbox review @cases @arrival --out "$lab/review" --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $result.confirmed -ne 2) { throw '检查原请求与补件' }
$result.html
& $py @prefix demo.config_inbox review @cases @arrival --check $result.folder $result.report_sha256
```

`ask` 用完整目标与原请求计算查找标识，另绑定原清单顺序和首次快照的指纹。查询单没有业务键和配置内容。`offer` 对所有明确指定的本地候选件验原始字节，只保留获准且匹配的新增文件。未授权项和副本不会另交一份。保管人把登记与获准的文件交给接收人，`private_selection` 留在本机。命令不负责发送、鉴权或确认是否还有别处的材料。

`review` 使用同一顺序的原场和已核实的整份登记，按来件的先后指定 `--file` 和 `--later`。即使名字相同也要逐份列出。`--check` 只读重算已保存的结果，所用来件和顺序必须与原记录一致。新增材料时另选新输出目录。普通收件只处理传入的清单和文件，无法发现未提供的另一目录。`verify` 专供结构固定的整套练习。

最多 8 张缺回执的合成工单、24 个候选或来件。每份快照至多 32 KiB，原件和补件合计至多 16 个不同的登记指纹。两份不同的补件如果都能匹配同一笔，也要先确定采集先后。到件顺序无法替代采集时间。`review` 和 `verify` 退出 0 表示所选范围无需再查，2 表示还需处理，3 表示输入或复算失败。三个结果都不给写权限。

## 可选的框架核对

按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得锁定解释器 `$sdkPy` 后，给 `practice` 或生成结果的 `review` 加 `--sdk-python $sdkPy`。openJiuwen 先调[证据交接插件](../../community/openjiuwen/EVIDENCE_HANDOVER.md)查缺件，清单发生变化或有有效新件时再调对应工具。只有核对通过的明确请求，才让框架检查状态和原回执并提出判断。本机从原件复算工具输出。使用固定策略，无在线模型调用。详见[对照结果](STAGE_CLOSEOUT.md#四笔请求和五份来件)。

## English

Run `python -E -S -B -X utf8 -m demo.config_inbox practice --en` from this checkout. Open the printed URL. Compare **First delivery** with **After delivery**. Request 01 reuses the first decision. In 02, file 4 conflicts with the original version 3 even though file 2 has a matching receipt. Request 03 committed at version 2 and later reverted. Request 04 is outside the approved scope. No registered files are missing, yet 02 and 04 still require review.

Copy the entire `received` folder under `.local` in a trusted checkout of the same revision. Run the printed `verify` command with the new path and an independently obtained report digest. The expected exit code is 2 for both steps. No database, SDK or API key is needed to recheck the handoff. The exercise grants no permission to retry a save.
