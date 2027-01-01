# 交件前，能判断下一步吗

[English](#english) · [收到接班清单](REFUND_SHIFT.md) · [按登记取件](REFUND_PICKUP.md) · [本机对照](../项目源文件/HANDOFF_INDEX.md#交错一次后还有机会吗)

三笔 25 元退款都差一份事件文件。**交对后，三笔都可以开始查账。交错后，有一笔要停。** 申请 02 在上一步已经交错过一次。现在是维护者的第 2 次询问，也是这份合成练习中的最后一次。

## 从一场练习开始

在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 执行一次。Windows 可按[环境说明](../项目源文件/RUNBOOK.md#环境)把 `python` 换成 `& $py`。下面的命令会新建三笔**合成**退款。已有记录时直接看[已有接班清单](#已有接班清单)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --what-if --out .local/choices-01
```

记下报告指纹，打开自己刚生成的 `.local/choices-01/index.html`。左右方向键可以切换答复，回车键选申请。按 Tab 找到「查看这条模拟调查」。

1. 选「交件不符」。按申请看结果。#01 和 #05 指同一份进度。#02 是先前的问题，申请 02 目前在 #04。再交同一份错件也要停。
2. 选「交件相符」。先看三笔的共同建议，再分别展开模拟调查。对照下表。切换申请或答复时，刚才的调查会收起。
3. 选「明确拒交」或「无法提供」，两者都转人工，原因分别保存。选「暂不交件」回到原状，不扣一次询问，不记作拒交。
4. 展开「查看 Agent 的输入与依据」。用第 1 笔和第 2 笔对照 `events`。展开「复核这份交接」，从同版可信源码和另存的报告指纹独立重算。

| 申请 | 交错后的紧邻一步 | 交对后，模拟调查实际查到什么 |
| --- | --- | --- |
| 01 | 仍等维护者更正 | 商家账增加 25 元，有一张相符回执 |
| 02 | 停止追问，转人工 | 交易回滚，变化 0 元，无相符回执。先前的错件仍要追查 |
| 03 | 仍等维护者更正 | 交易状态读不到，保留未知。没有接着拿回执猜结果 |

有原案目录和独立的原案指纹，可用 `--example-case CASE CASE_PIN` 替换 `--new`，同时换一个新输出目录。六笔原案用第 04、05、06 笔作同样比较。新练习会从原案单独建立练习问题，不能拿来冒充原来那一次提问。要在原调查里看建议，打开[本机调查台](REFUND_DESK.md#第一次试)，在直接交件问题下展开「交件后，Agent 下一步做什么？」。

## 已有接班清单

以下示例均须替换大写参数。先按原版本复算清单。目录和文件保存在 `.local/` 下，输出必须是新目录。只接收可信渠道单独提供的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check SHIFT SHIFT_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --next SHIFT SHIFT_PIN --what-if --out .local/before-reply
```

这里的 `SHIFT` 是接班清单，包含原始交接和 `report.json`。手里只有练习或单次补件目录时，先对整份目录运行 `desk-shift --check DIR REPORT_PIN --json`，再用返回的 `before_check` 核对里面的 `before` 清单。多份报告合并后的目录走[合并后续查](REFUND_FOLLOW.md)。遇到取件断线要[先核对保管记录](REFUND_PICKUP.md#上一班尝试过取件吗)。

**先另存条件判断指纹和报告指纹。** 如果后来收到[完整交接](REFUND_DESK.md#把现场交给另一个人)，用**同一份清单**对照。交接文件不能用单份工单或单份事件文件代替。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --next SHIFT SHIFT_PIN --what-if --received HANDOFF FILE_PIN --out .local/after-reply
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/after-reply REPORT_PIN
```

- 前后两次的 `forecast_sha256` 应相同。后一次的整份报告多了来件，复核用后一次的 `report_sha256`。在「看原问与来件」里核对紧接着做的那一步。先交错、后补对，两步分开记录。
- 收到的是另一场调查时，即使商家结果相同也不计为答复。重复交接不算新答复。已有争议时，先看原始进度与分歧，保留人工核对。
- `--check` 从 `before/` 和可选的 `after.json` 重新算出条件判断、答复关系及页面。退出 2 时查看 `CHOICES_SAVED` 或 `CHOICES_CHECKED` 和人工待办。退出 3 表示未通过，保留原件，检查终端指出的文件。旧预览页与当前版本不符时，先用生成时的可信源码复核。若给出恢复命令，只从核对通过的清单另建只读预览。不要重做取件。
- 用 `--json` 可核对各条记录。单凭事后生成的报告无法证实判断在交件前就存在，也无法确认谁签发了材料。要证明当时已有那份判断，需有独立保管的事前记录。

## Agent 收到哪些信息

`rp_desk_prioritize` 只收两类笔数。新工具 `rp_desk_if_answered` 只收 `ticket` 和 `events` 两个整数。0 表示该原件已齐，1 或 2 表示包含当前问题在内的剩余次数。比如 `{"events":1,"ticket":0}` 表示工单已齐，事件文件这次再错就得停。相同条件共用一次判断。主程序核对原问、分配结果，再核对后续交接。没有额外的取件或重试许可。

默认只用 Python。在[准备好的环境](REFUND_DESK.md#用-openjiuwen-现场调查)中，可在练习或交件前的推演命令加 `--sdk-python SDK_PYTHON`，由本机 openJiuwen 按固定策略调用工具。`--received` 和 `--check` 不启动 SDK。所有路径均不调用云模型，不访问保管目录，不证明顾客到账。

## English

For a fresh synthetic exercise, run the first command with `--en`. Open the generated page and choose **Wrong file**. Request 02 already used its first question. A second mismatch requires a human. **No reply** leaves the question open. Switch to **Matching file** and reveal the simulated paths separately. The first shows a ¥25 merchant credit and one receipt. The second shows a rollback and a prior mismatch. For the third, transaction state remains unavailable. None proves customer settlement.

For an existing shift, use the commands above with `--en`. Supply the original shift and its independently saved digest. Save the forecast digest before delivery. Compare a later **complete handoff** and its own digest against the same shift. Check the first action after the original question, even if a correction followed. A separate investigation can establish the merchant outcome without answering that question.

Use `--check` with trusted code of the same version, the entire folder and the independently saved report digest. Exit 2 with `CHOICES_CHECKED` means the report was reconstructed and needs review. Exit 3 means stop. Never repeat a pickup or refund to repair a failed check. The optional local openJiuwen run dispatches scripted tools. No cloud calls, archive access or authority to retry.
