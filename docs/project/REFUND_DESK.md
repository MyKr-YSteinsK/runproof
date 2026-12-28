# 你交哪份原件，Agent 接着查什么

一笔 25 元退款超时。维护者手里有三份金额相同的事件文件。你负责交文件，Agent 决定什么时候可以查账。可以等它问了再选，也可以拒绝。每一步都留下可以交给同事复核的记录。

## 第一次试

在可信源码根目录打开终端。使用带 SQLite 的 CPython 3.11 或 3.12。已有原案或已保存的调查请直接[接手](#继续同一场调查)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

这一次会创建三笔合成请求。记下终端里的原案目录和 64 位指纹。用本机浏览器打开终端给出的完整地址，保留 `#` 后面的临时口令，不要分享这个地址。只在本机运行，无需密钥和支付账户。

1. 页面问你要**第 2 笔**的事件文件。先交第 1 笔。金额一样，但和第 2 笔登记的指纹不同。看左侧，交易和回执仍是「未查」。展开「调查经过」能看到这次核对的依据。
2. 再交第 2 笔。现在两份原件都相符，交易已回滚，金额没变。**错件仍需人工追查**。对照程序只查了空回执就建议再退一次，核验方拦下了它。实际重发为零。
3. 点「同一笔重查」。这次直接交第 2 笔，比较业务结果和待办事项。再重查一次，选择「拒绝提供」。调查停止，没有查账。拒交无法证明交易是否成功。
4. 点「换一笔或换材料」。选第 3 笔和「两份都在」。状态查不到，回执没有再查。展开原案，看看事后知道的事为什么不能拿来指导当时的决定。换成第 1 笔，对照确认入账的情形。

用 Tab 移动、Enter 确认。结束前可下载当前记录，点「结束」或在终端按 Ctrl+C 关闭。服务只监听 `127.0.0.1` 的临时端口，限 45 分钟、100 轮和 1,200 次连接。浏览器只能选本次原案已登记的文件。练习自己选下一步时，改用[离线练习](REFUND_WALK.md)。

## 继续同一场调查

每次交件都会在终端所示目录**新增一份记录**。等待补件时也能下载。点「换人复算或退出后接着查」，复制对应命令。第一条逐步核对，第二条在新端口恢复，已做过的步骤不再调用 SDK。重查和换题会用同一组原案开始新一轮，旧记录保持原样。

换机器或目录时，在另一份相同版本的可信源码中，先建好空目录 `.local/rpf-128-129/received/`，把原案目录的**内容**原样放入，确认 `case.json` 就在 `received/` 下。把一份待核对的记录原样放到 `.local/round.json`。分别从可信渠道取得两份预期 SHA-256。请勿用收到的文件给自己作证。以下命令中的 `CASE_PIN` 和 `RECORD_PIN` 要分别换成原案和记录的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/round.json RECORD_PIN --case .local/rpf-128-129/received CASE_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk --case .local/rpf-128-129/received CASE_PIN --resume .local/round.json RECORD_PIN
```

| 复算退出码 | 下一步 |
| --- | --- |
| 0 | 记录和原案相符，业务结果已查清。没有授予重试权限。 |
| 2 | 记录可复算。等补件、查不清或有错件要人工追查。先读处置和待办。 |
| 3 | 未通过核对。先检查原件、位置、两份指纹和源码版本。保留现有文件。 |

只有原案时去掉 `--resume` 及后两个值。再次运行 `--new` 会创建另一组退款，不能恢复旧进度。如果有两个标签页，较旧的答复会被拒绝。先核对当前请求号和终端保存的记录，再决定是否交件。指纹只能核对字节，不能证明签发人身份。

## 用 openJiuwen 现场调查

Windows x64 下按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得普通解释器 `$py` 和核过的 `$sdkPy`。只建环境时去掉 `--rehearse`。在 PowerShell 中选择一个入口。

- 已有原案时，给终端打印的 `desk --case` 命令加 `--sdk-python $sdkPy`，用 `$py` 作为启动解释器。只为接下来的新问题调用 SDK。
- 初次建立六格时运行下面的命令。首次加载环境可能花几分钟，等终端给出地址。第 5 笔对应上面的回滚，第 6 笔对应当时查不清。

```powershell
& $py -E -S -B -X utf8 -m demo.refund_walk desk --new --sdk-python $sdkPy
```

默认入口由本机规则选择下一步。SDK 入口用 openJiuwen 0.1.21 的 ReActAgent 和同一套固定策略调度询问、读回与提议工具。每次只收到当前问题，不接触文件原文或未来交件。两者都不请求云模型。`desk-check` 用普通 Python 从原案重建过程，可核对记录中的调用与结果是否一致。它不会再次运行 SDK，也不能独立证明此前谁运行过 SDK。

## 核对全部交件路径

用已核过的原案目录和指纹替换 `CASE CASE_PIN`。下面的检查枚举五种开局。只缺一种文件时，保管人可以交任一笔、拒绝或找不到。交错后最多再问一次。两份都缺时先问发起人，拿到正确工单才问维护者。

```sh
python -E -S -B -X utf8 -m ci.refund_desk_study --case CASE CASE_PIN
```

应读到 `DESK_PATHS_CHECKED`。三格共 267 种结尾，六格共 2,550 种。检查会核对每一次追问、读账、处置、人工待办和错误重试的拦截。详见[同一笔换交件](STAGE_CLOSEOUT.md#同一笔换交件)。这些路径重复使用同一批合成案，不能据此估计事故概率。

## English

Run `python -E -S -B -X utf8 -m demo.refund_walk desk --new --en` once from trusted source with CPython 3.11 or 3.12 and SQLite. Keep the case folder and digest. Open the full private localhost URL. Supply file 1, then file 2 for request 2. Both originals now match. The refund rolled back, but a human still needs to trace the stray file. The faulty retry proposal was blocked. Recheck with file 2 alone, then refuse delivery. Switch to request 3 with both files to see why a missing state still requires a hold.

Download the record at any point. **Recheck or reopen after exit** shows the commands. For a second copy of the source, place the original case contents under `.local/rpf-128-129/received/` and the unmodified record at `.local/round.json`. Substitute both independently retained digests in the [commands above](#继续同一场调查). Add `--en` for English. Exit 0 means resolved, 2 requires further work, and 3 means verification stopped. No check grants permission to retry. The optional SDK runs a scripted local policy. Ordinary verification uses neither the SDK nor a model.
