# EffectWitness 比赛演示

本包预编译了 Web 界面。运行需要 Windows PowerShell 7.2+、Node 22+ 和带 SQLite 的 CPython 3.11+。先用另行收到的 ZIP SHA-256 核对压缩包，再解压到一个全新的目录。在解压根的 PowerShell 中执行，替换两项绝对路径：

```powershell
.\start.ps1 -PythonExe <python.exe绝对路径> -NodeExe <node.exe绝对路径>
```

1. 打开启动器返回的本机链接。浏览器勾选一次性确认框，然后点击启动。启动器另行输出停止用的 nonce。
2. 检查订单的 `UNKNOWN_OUTCOME`、SQLite 只读收据、已验证反馈与 `SELECT_OPS`，再检查配置状态差异。进入 `RECONCILE_REQUIRED` 时仅使用只读刷新。
3. 完成后下载 Witness。另行取得可信 SHA-256 时传入；省略该参数仅执行本地内容验证。

```powershell
.\verify-witness.ps1 -PythonExe <python.exe绝对路径> -Witness <已下载文件路径> -ExpectedSha256 <独立取得的SHA-256>
.\stop.ps1 -Nonce <启动器返回的nonce>
```

每次解压只接受一次启动和一个新会话，业务库与进程收据保存在解压目录自己的 `.local`。浏览器打开 `127.0.0.1:4187`。当前两种包均由系统分配本机后台端口。启动器确认该端口属于刚启动的进程。若旧轻量包因系统保留 8780 而报错，保留原目录，改用新版轻量包在新目录操作。浏览器刷新和会话深链仍可只读打开已完成结果。

## 完整 Web 包的额外操作

从压缩包根直接运行 `start.ps1` 的轻量演练包到上面一步就完成了。它使用一次性受控会话，仅提供原始 Witness。下文需要完整 Web 包，在其中的 `app` 目录操作。

### 先试六题，保留一次运行机会

在参考 Agent 首屏点「试判六次超时」。看不到结果时先停写，再看事后收据。点「看 openJiuwen 对照」，六题中按读回处理有 6 题得到支持，一律继续只有 2 题。这是固定策略在合成记录上的表现。

展开「把同一套题交给其他人或 Agent」。只发答题页或包含空白答卷的任务文件，另行传递指纹。外部 Agent 只填六个 action，返回 reply_template 对象。点「核对收到的答卷」检查一份或两份文件。收到复核页先在工作台按文件字节核对，不要直接打开。完整独立核验需要退款与配置保存的原始材料。

## 在完整 Web 包中调查三批交班

进入证据工作台，打开「连续调查」，载入内置练习。它包含五笔合成请求。试着找出漏掉第一批会消失的两笔待办。可在完整包的 `app/` 目录用普通 Python 独立复核。先在 PowerShell 把 `$py` 设为已核对的 Python 绝对路径。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --assess-loss --summary zh-CN
```

退出码 2 表示原件核对通过，四笔仍需人工处理。退出码 3 表示核验失败，需要找回可信原件。不要把接手回执当作允许重试的凭据。

## 五路回复能否相信

在工作台点「核对五路回复」，选 CHECKOUT-71、选择「少一批」，再点「用交班材料核对」。点结果中的两笔请求，分别查冲突和重复证据。切回「原始记录」可核对完整三批。想试故意改错的副本时，选「全部漏报」。页面不调用模型，也不写业务库。

在完整包的 `app/` 目录打开 PowerShell，沿用已核对的 `$py`。用同一份原件核对五路回复。BANNER-72 补件后已确认，CHECKOUT-71 仍有跨批冲突。两次都应看到五份回复相符、整组四笔待人工，退出码均为 2。退出码 3 表示核验失败。保存的工具名和版本无法独立证明执行者身份。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:BANNER-72 --check-comparison ../source/web/src/features/effectwitness/seriesBanner.json 2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43 --summary zh-CN
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:CHECKOUT-71 --check-comparison ../source/web/src/features/effectwitness/seriesCheckout.json 00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2 --summary zh-CN
```

再查两批材料的原始回复。五种工具只看了第 2、3 批合成原件，复核时仍用完整三批。两次都应拒收并退出 3，同时看到 possible_omission、batch 为 1、replies 为 5、pending 为 2 和 original_pending 为 4。少了第 1 批会漏掉两笔待办。CHECKOUT-71 的成功记录与回滚记录冲突，INVOICE-73 复用了旧证据。BANNER-72 补件后仍可确认。只看到退出 3 没有缺批线索时，请核对请求、文件和指纹。这里核对已保存的内容，不运行模型，不授权重试。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:BANNER-72 --check-comparison ../source/web/src/features/effectwitness/seriesPartialBanner.json a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c --summary zh-CN
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:CHECKOUT-71 --check-comparison ../source/web/src/features/effectwitness/seriesPartialCheckout.json c32e995290f79a81b41315d38f14bc9b947ddbbe23cf8458f28a4a58af82cec4 --summary zh-CN
```

## 在完整包中按请求号调查补件和人工接手

进入 `app`。在工作台打开「查看补件前后的保存对照」，核对前批回执，搜索原请求号，再展开「调查时间线与原件」。点击「用原件复核此请求」可以复制命令。

在 PowerShell 中把 $py 设为已核对的 Python 绝对路径。将前批和后批的原件目录设为 $earlier、$later，索引指纹设为 $earlierPin、$laterPin。把比较文件与指纹设为 $comparison、$comparisonPin，前批回执与指纹设为 $receipt、$receiptPin。所有文件置于本工程 .local 下。

将 $caseKey 设为带工具名的完整请求键，例如 inspect_config_save:rpf263-lost 或 inspect_saved_request:原请求号。没有前批回执时删去 --before-receipt 及其两个参数。退出码 2 表示整批仍有人工待办，暂停相关写入。退出码 3 表示无法核验。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.compare_saved_batches --before-handoff $earlier $earlierPin --after-handoff $later $laterPin --verify-comparison $comparison --comparison-sha256 $comparisonPin --before-receipt $receipt $receiptPin --investigate-key $caseKey --summary zh-CN
```

## 用完整 Web 包的原件连接 WorkSwarm

在 `app` 目录，把收到的批次解包到 `.local`，并从可信渠道取得索引指纹。把目录设为 `$incoming`，指纹设为 `$indexPin`。选用已装有 `mcp==1.30.0` 的 `$mcpPython`。

在工作台清点整个收件目录后，展开「在 WorkSwarm 中复核这批原件」即可按需复制命令。也可以在 PowerShell 中按以下步骤操作。

首次使用时生成配置。把终端给出的 `workswarm.json` 路径设为 `$connector`，单独保管的配置指纹设为 `$connectorPin`。两个值与批次的目录和索引指纹不同。

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --format workswarm-json --save-entry
```

已有配置时，先离线核对。路径变更时将旧配置副本放在当前工程的 `.local` 下，放在收件目录之外。指纹不符时找回原件。

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --check-connector $connector $connectorPin --summary zh-CN
```

仅在返回 `CONNECTOR_STALE` 且已确认搬迁时另存配置。改用返回的新路径和新指纹，旧文件保留。

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --rebind-connector $connector $connectorPin --summary zh-CN
```

测试两次独立连接。确认 `verified_connections` 为 2，再将已核对的 `workswarm.json` 内容导入桌面端。退出码 2 表示仍需人工接手，保持停写。退出码 3 表示核验未通过。

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.probe_saved_batch $incoming --index-sha256 $indexPin --connector $connector $connectorPin --reconnect --summary zh-CN
```

演示使用虚构订单和配置、真实本地 SQLite 与确定性规则策略。Provider 调用为零。离线验证建立内容和摘要绑定，外部签发者身份及发布资格未建立。
