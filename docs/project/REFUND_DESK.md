# 你交哪份原件，Agent 接着查什么

## 按订单查退款

在项目根目录首次运行以下命令，系统会在本机保存一份包含 240 笔合成订单的账本和独立工单簿。已有工单簿请使用之前复制的重开命令。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --orders --save-worklist .local/orders
```

1. 按订单号、退款尾号、日期、金额或原因搜索。可叠加渠道、优先级、调查进度，按时间、金额或优先级排序。日期为北京时间。列表合计的是筛选结果的**申请退款金额**，包含尚未查明的订单。
2. 输入 `128.80`，两笔合计 257.60 元。第一笔微信支付，第二笔支付宝。点选后按尾号提交本批次的事件文件。若给第一笔交第二笔的文件，Agent 暂不查账。补齐后仍要追查错件来源。
3. 输入 `128.81`，第三笔的交易状态在决定时不可读，必须转人工。事后回执不能授权重新付款。输入 `0.01`，最后一笔只退一分钱，订单实付 250.01 元。用「定位本单」清空筛选、回到当前工单。
4. 结束前展开「本单处理记录」复制重开命令。订单簿按 20 批各 12 笔登记原件，只能交当前批次的文件。每次服务最多 100 轮，可重开续查。订单簿最多保存 960 份进度，另有约 16 MiB 的快照上限。导出完整交接包含全部订单原案和当前一笔调查，须妥善保管。

金额以分保存。每张订单有独立的退款请求和事件记录。紧急优先处理 5,000 元及以上退款和 1,500 元及以上重复扣款，其余 500 元及以上或押金退回列为优先。优先级只影响排队。Agent 只接收匿名问题和允许读取的证据。核对结果基于本地生成的交易和回执记录，不能证明顾客已经到账。原三笔、六笔对照仍可按下节使用。

### 查看全簿和待办

看板按每个订单最近一次调查的位置统计。待调查、待补件、转人工、已入账和已回滚加起来正好是 240 笔。金额均为申请退款金额。切换筛选或翻页只改列表，顶部仍统计整本订单。点看板上的分类会替换当前筛选，点「清空筛选」恢复默认列表。

**待跟进**只收已接手且还要处理的订单，默认申请金额从高到低。已入账但交过错件，仍须追查错件来源，既列在「已入账」也列在「待跟进」。同一笔即使有两个原因也只算一次。重查时按新位置统计，旧调查仍留在本单处理记录里。最近一批保留当时的汇总，筛选后点标题可以重新展开。

| 看到的提示 | 下一步 |
| --- | --- |
| 补交事件文件或原工单 | 打开订单，按当前缺件匹配原件 |
| 已停止，人工核对 | 缺件已导致调查结束。交给人工，保留拒绝或缺失记录 |
| 交易状态不明 | 查看调查过程，把原件和决定时的缺口交给人工，不能重发退款 |
| 追查错件来源 | 查看被排除的文件和单号，单独核对错件来源 |

**本机条件查询**支持渠道、优先级、进度和一个金额条件，按交集筛选。可以输入 `微信支付 转人工 超过5000元`、`帮我查一下金额超过五千元的退款` 或 `待跟进 >=128.80`。支持 `>`、`>=`、`=`、`<=`、`<`，小数最多两位。单独输入 `128.80` 按金额精确查找，整数金额用 `=128`。也可以直接搜单号、尾号、日期或原因。下拉框会继续缩小搜索范围。

「未查明」包含待调查、待补件和转人工。查询顾客是否到账时，系统提示另查。若出现「改查未查明订单」，点它才会改用内部调查进度筛选。搜索不会发起调查，批量核对仍要预览并确认。

### 接班复核

1. 在保存进度的订单台展开「接班复核」。按「全部原因」筛选交易状态不明、错件、待补件或人工复核。一个订单可能涉及多个原因，列表每单只算一次。金额为当前筛选行的申请额，包含符合条件的离队提醒。这里和上方工单搜索各自筛选。
2. 点订单号回看原单。确认看过后点「标已读」，准备跟进再点「接手」，也可以直接接手。点「重置」撤销本机标记。批次进行中请先查完或结束该批次。响应中断先只读核对进度，检查这笔订单的标记。
3. 重新打开同一工作清单会恢复标记。被标记的订单一旦保存了后续调查，原标记不再适用于最新记录。选「记录更新，待复核」查看，必要时将原因切回「全部原因」。对照「此前」和「现在」两行的交易判断和处理要求。即使处置相同，出现新调查记录也要核对。待办仍在时按新记录重新标记。已经离开待办时，回看后点「确认已查看」移除提醒。
4. 标记只属于这份本机工作清单，首次标记前的旧清单可直接打开。标记后请用支持此功能的版本续查。标记不进入交班文件、交班码或单笔证据，不代表身份认证、多人分派或退款批准。待复核表示有更新的调查记录，不能由此推断银行又发生了一笔交易。

### 整簿交班与变化对照

1. 在保存进度的订单台展开「整簿交班与变化对照」。待办按申请额降序，同额按订单位置排列。点订单可回看本单。尚在执行的批次要先完成或结束，才能切换工单。
2. 点「下载整簿交班文件」，确认文件已落盘。另存交班码，格式是保存位置数、冒号和文件 SHA-256。通过另一条可信渠道交给接班人。**文件包含所有 240 笔合成订单原件和已保存的调查历史**，即使筛选结果只有一笔。只给可信复核人。若只需当前调查，用单笔完整交接。
3. 有人补件或重查后，在同一工单簿粘贴旧交班码，点「核对交班后变化」。同一页第一次导出的码会留在输入框，再次下载后可粘贴其他交班码。系统从当前历史重建先前的文件并核对指纹。不匹配时停止对照。单纯切换和重新打开不会产生新的保存位置。
4. 看新增待办、待办有变化、离开待办和其他记录更新。即使总额和笔数没变，也要检查变化项。比如从「补交事件文件」变成「已停止，人工核对事件文件」，应交人工核对。离开待办仅表示最新调查不再符合待办条件，不能证明顾客收到钱或授权再次退款。

**独立核验**。在可信源码下把下载文件放进 `.local`，运行页面给出的核验命令。也可以用下面的命令比较两份文件。用实际文件名替换示例，把两个 SHA256 参数分别换成两次交班码中冒号后的 64 位摘要。新文件放在前，旧文件跟在 `--previous` 后。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-queue-check .local/new.json NEW_SHA256 --previous .local/old.json OLD_SHA256
```

省略 `--previous` 和后两个参数可单独核验新文件。加 `--json` 可读每笔指纹和变化详情。退出 0 表示核验通过且没有待办，2 表示通过但仍有待办，3 表示无法核验。请以核验结果为准。无需原工作目录、服务、SDK 或模型。核验器逐个复算保存位置，重建整张待办表，并检查旧文件能否由新文件开头的同一段记录完整重建。

文件用于核验和交班，不能代替原工单簿恢复执行，未完成批次的余单仍在原工作台。交班码能比对内容，无法独立证明发送人身份、原始历史是否完整或外部是否还有更新。

### 一次查一组订单

1. 在新订单簿选「微信支付」和「紧急」。展开「批量核对筛选结果」，确认 7 个订单号和合计 37,661.02 元。系统按当前排序从第一页起跨页选最多 12 笔，受本次剩余轮数与可保存位置限制。已有进度的一律跳过，含首次打开时已接手的第 1 笔。没有可选订单时入口收起。
2. 确认后逐笔从各自登记组取申请和交易原件。先查交易，能继续时再核对回执。每笔复算、保存后才查下一笔。「本笔完成后暂停」保留余单，刷新或重开后须点「继续核对」。响应丢失先点「只读核对进度」。要切回单笔操作，先完成本批或点「结束本批，余单留待调查」。
3. 看「最近一批」里的转人工、已入账和已回滚。金额均为相应订单的申请额，不能用作实际到账统计。点带箭头的订单查看调查，当前一笔在列表下方。改筛选不会重算本批，另开一批才替换汇总。单笔另起调查后，上批原结论标为旧记录。单笔进度仍在工单簿，可按订单号找回。

批次只保存为本机工作进度。需独立核验时逐笔下载完整交接文件，另存对应摘要。旧版订单簿可直接重开，首次保存批次后请用支持批量核对的版本打开。

## 退款工单与交班

用带 SQLite 的 CPython 3.11 或 3.12 从可信源码根目录运行 `python -E -S -B -X utf8 -m demo.refund_walk desk --new`。初次启动建立三笔合成退款，金额均为 25 元。程序真实保存调查进度并读取本机记录。不连接支付系统。已有调查请沿用原案或完整交接。

- 按退款单尾号选择工单。新工单从原工单开始，等待匹配的事件文件。提交原件前核对来源。错件仍需追查。
- 同一服务内刷新或切换后，普通工单保留各自最后一份进度。点已有工单会核对文件指纹并在新一轮延续原记录，原文件不改。若要从头查，请明确点「同一笔重查」。登记、授权取件和按指定申请接手仍受原范围限制。
- 展开调查经过可查看当时的问题、提议、工具与读回。进度中的提议尚未核实。回复中断时先「只读核对进度」，切勿重复交件。
- 结论下展开「交班摘要」，复制到内部工单。摘要内的指纹属于调查记录。需要独立复核时，逐笔下载完整交接并另存各自的交接指纹。默认列表随服务关闭，单笔记录仍在。

## 保存与恢复整组工单

1. 首次用普通调查台时，在 `desk --new`、`desk --source`、`desk --case` 或普通 `desk --handoff` 命令末尾加 `--save-worklist .local/refunds`。目录须为新目录。已有原案或交接就沿用它，避免再次创建退款。
2. 确认工单栏显示「已保存到本机」。展开「本单处理记录」，从新到旧看每次保存时累计的交件、排除和查账次数。切换只改变选中项。点击「复制重开命令」，将命令与工单目录分开保管。
3. 结束服务，在项目根目录运行复制的 `desk --worklist` 命令。命令中的指纹核对开场交接。程序重建原案，逐份复算已保存的调查，回到最后处理的一笔。已做步骤不会再次调用 SDK。先核对尾号和进度，再继续交件。

同一目录一次只开一个服务。每个工单簿最多保存 256 份进度，满后可查看或导出单笔完整交接，换新目录继续。登记、顾客联、询问申请人和授权取件请用原有单笔流程。工单簿只收直接交件的普通调查。

保留 `opening.json`、`worklist.json` 和各次启动生成的独立记录。指纹与复算无法证明签发人或排除整目录被换回旧版本。若发现 `worklist.pending`、文件变化或保存结果不明，保留现场，先用终端给出的单笔复算命令核对最新记录。不要删掉待写文件、重复交件或从头创建退款。

## 完整调查台

一笔 25 元退款超时。维护者手里有三份金额相同的事件文件。你负责交文件，Agent 决定什么时候可以查账。可以等它问了再选，也可以拒绝。每一步都留下可以交给同事复核的记录。

已经启动过，请先看[启动中断后从哪里继续](#启动中断后从哪里继续)。完成过 [openJiuwen 六格](#用-openjiuwen-现场调查)可沿用原场。收到完整交接文件可[直接复算](#把现场交给另一个人)。 需要先准备材料、稍后由别人开始交件时，可[先准备好第一问](#开始前准备好第一问)。

## 第一次试

在可信源码根目录打开终端。使用带 SQLite 的 CPython 3.11 或 3.12。已有原案或已保存的调查请直接[接手](#继续同一场调查)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

这一次会创建三笔合成请求。记下终端里的原案目录和 64 位指纹。用本机浏览器打开终端给出的完整地址，保留 `#` 后面的临时口令，不要分享这个地址。只在本机运行，无需密钥和支付账户。

如果显示 `DESK_ASSETS_UNAVAILABLE`，程序没能载入调查台页面，在取件和新建退款前就停下了。保留原案和原指纹，核对 RunProof 程序文件是否齐全。已有交接仍可用[命令行复算](#把现场交给另一个人)。

1. 页面问你要**第 2 笔**的事件文件。先交第 1 笔。金额一样，但和第 2 笔登记的指纹不同。看退款单上的「决定时的账目」，交易和退款回执仍是「未查」。展开「调查经过」能看到这次核对的依据。
2. 再交第 2 笔。现在两份原件都相符，交易已回滚，金额没变。**错件仍需人工追查**。对照程序只查了空回执就建议再退一次，核验方拦下了它。实际重发为零。
   点 **Agent 策略对比**。先看两版在第 4 步都被拦下，点 **只改第 4 步，先查交易**。第 5 步，两版都拿到相同的交易结果。A 能报告回滚，B 又提议重发。实际重发仍是 0 次。点「看原来的选择」可以来回对照。展开「核对每步输入、答复和证据来源」能追到原调查的读回。两版本机固定策略只用已交材料，切换不影响原调查。缺少答复时只能走到缺口。[独立复算与工作流实答](REFUND_INTERVENTION.md)另有入口。

   点「返回调查」，再点「[整场复测与接手](REFUND_COACH.md)」。第 4 步，同一份材料，程序单问时选择查交易，连续调查却提议重发。点「看接手过程」查证。核验方仍保留原拦截。返回后能继续查看原调查。

   想试一次正常程序中途断线，回到原路径，选「回执后查交易」的第 4 步。点「[在第 4 步答复前断线](REFUND_COACH.md#从第四问接手)」。先看没有匹配回执时的草稿，再让接手者查交易、提交判断。第 5 步才有依据告诉顾客交易已回滚。
   想查它在哪种输入下改答，点「[去掉前文还会这样选吗？](REFUND_CONTEXT.md)」。选第 4 步，先只去掉前文，再只改会话编号。可保存本题，返回后立即下载同一进度的完整交接。

   要看外接程序在第 4 步断线后，谁能接着查，另做一次[断线交接练习](REFUND_RESCUE.md)。用这份完整交接可以直接试，无需再发起请求。

   一次收到多份时，用[按申请接班](REFUND_SHIFT.md#接收材料)查剩下的待办。已有中断目录可让 Agent 逐份补查。只拿到原始交接时先按申请追到证据。

保管人只同意补一件时，[先看哪笔能开始查账](REFUND_PICKUP.md)。如果已经拿到了完整交接，直接核对它新增了什么证据。
3. 点「对照这笔的两条路径」。选 A 的第 4 步，核对它提议前还缺什么。再点 B 的第 3 步，找出它提前改道的位置。[单独补问绕开的题](REFUND_LAB.md)，再用旧答复试一次。在实验台点「返回」，原调查的进度和当前选择仍保留。
4. 点「用这笔测试另一版 Agent」。切到「回执后查状态」。[第 4 步给两版同一道题](REFUND_RETEST.md)，看它们分别怎么答。原调查旁的对照可以在合成环境换顺序查询。复测只重放本次真正收过的答复和查过的内容。
5. 回到调查，点「同一笔重查」。这次直接交第 2 笔，比较业务结果和待办事项。再重查一次，选择「拒绝提供」。调查停止，没有查账。拒交无法证明交易是否成功。
6. 点「换一笔或换材料」。选第 3 笔和「两份都在」。状态查不到，回执没有再查。展开原案，看看事后知道的事为什么不能拿来指导当时的决定。换成第 1 笔，对照确认入账的情形。

用 Tab 移动、Enter 确认。结束前可下载当前记录，点「结束」或在终端按 Ctrl+C 关闭。服务只监听 `127.0.0.1` 的临时端口，限 45 分钟、100 轮和 1,200 次连接。浏览器只能选本次原案已登记的文件。练习自己选下一步时，改用[离线练习](REFUND_WALK.md)。

## 从交班话先定位申请

昨天有三笔 25 元退款，同事说是第 1 笔。顾客问的真是这笔吗？在上面的命令末尾加 `--intake`。已开着调查台时，可点「从交班话开始」，在原场另起一轮。**只用合成文字，最多 240 字。原话和登记会随进度及交接文件保存。**

1. 先试「只给编号」，再试「两条登记冲突」。仍未选单，Agent 还没取得调查任务。原场已预检，当前调查没有查账。
2. 在发起登记中点「第 2 笔」。交的是本场工单的登记指纹。现在选中了第 2 笔，**两份文件仍然都缺**。
3. 发起人和维护者各交第 2 笔的文件。登记指向的交易已回滚，顾客想查哪一笔仍须人工核实。可以[找两位同事分别接手](REFUND_REVIEW.md#怎样读结论)，复核双方从哪一步开始查了不同的请求。

**也能自己填登记。** 展开「手动录入登记指纹」。每行填 `ticket:` 或 `events:` 紧跟 64 位小写十六进制指纹，最多三行。要来自本场、指向同一笔。只给回执、复制转述中的指纹、重复一行或混进陌生指纹，都不能定位。四次答复仍无结果，停止询问。开始新一轮前先向发起人核实。

「查看本批登记」只供练习。实际来源需要另行确认。系统只能识别部分编号、金额及回执。**单凭一份内部一致的登记，发现不了所有选错单的情况。** [对照与反例](STAGE_CLOSEOUT.md#两次都查到回滚查的是同一笔吗)

### 顾客另存了申请号时

同样是 25 元，第 1 笔入账，第 2 笔回滚。发起人拿出第 1 笔的真登记，怎么知道顾客问的是第 2 笔？顾客在登记前留存的**申请号和原批次指纹**能帮你排除这张错单。下面只用合成的顾客联演练。

1. 已打开调查台，点「从交班话开始」，选「顾客联 · 第 2 笔」。还没启动，可在开头的 `desk --new` 命令末尾加 `--customer 2`。已有原场或原案就沿用 `--source` 或 `--case`。三笔场选 1 到 3，六笔场可选到 6。
2. **先另存顾客联**。复制形如 `R-…@…` 的整行，交给接班人单独保管。前半是申请号，后半是该批次原始清单的 SHA-256。已有独立保存的合成顾客联，可在开场选「有，我来填写」。它只能限定要查的申请。提供者身份和来源仍需另核。
3. 发起人先交第 1 笔的登记。界面停在「尚未选单」，没有取件、调用调查工具或查账。再交第 2 笔登记，分别给第 2 笔的工单和事件文件。交易已回滚。为什么还要人工复核？**错单从哪里来仍未查清**。重查时一开始就交对，比较两次结果。
4. [下载完整交接](#把现场交给另一个人)。接班人用另存的顾客联，在 `desk-check` 和 `desk --handoff` 两条命令末尾各加 `--for-request` 和那一整行，中间空一格。只收到原案和记录时，对下方 `desk-check … --case` 和 `desk --case … --resume` 也适用。用这个选项接手后，本次只能续查这笔。不要从收到的文件抄取顾客联。

**接班人能核对到哪一步**　加 `--json` 时，下面三种结果见 `request_check`。

| 接班人独立核对到哪一步 | 还要做什么 |
| --- | --- |
| 仅开场相符（`OPENING_ONLY`） | 尚未定位，继续核对发起登记或转人工。 |
| 开场和选中的申请都相符（`FROM_OPENING`） | 再看原件、账本和先前冲突。 |
| 接手时才比对（`AT_REVIEW`） | 原记录没用顾客联选单。只能确认现在对得上。 |

没另给顾客联就没有这项独立比对。给错批次、申请不符，或旧进度尚未选单且没有顾客联，退出码为 3。请从独立渠道核实，别删掉这个选项去取另一笔的结论。[第 2 笔和第 5 笔都回滚时的对照](STAGE_CLOSEOUT.md#真登记也能指向另一笔)

## 不知道文件位置时先问什么

**位置号和退款编号可能不同。** 在没有位置登记、只有几份同名导出时试下面的步骤。已接入归档就[按登记取件](#按登记补齐原件)。登记失败后先找保管人核实，不要切换方式再试一次。

1. 上面三笔的练习里，选「换一笔或换材料」，第 2 笔，「两份都缺」。点「按办理线索找」。你扮演申请人，按提示答「线上」「下午」。发起人从位置 3 取到原工单。此时仍缺事件文件，尚未查账。
2. 维护者手里的文件顺序不同。点「沿用这次答复」。维护者重新定位，从位置 1 取事件文件。两份都与第 2 笔登记的指纹相符后，Agent 才查账。展开「线索与取件」下的详情，逐一对比位置、已问次数和两次核验的指纹。
3. 另开一轮，试试「记不清」两次，或「不愿回答」。线索不足时一份都不取。若把「下午」记成「上午」，会取到另一笔。指纹不符，文件留在保管人手中，本轮取件结束。保存完整交接，请负责人核实原件来源。**申请人答不出来，不代表保管人拒绝交件。**

**为什么先问渠道？** 在第一问展开「为什么问办理渠道？」。先问渠道和先问时段，最多问两次都能分清三份。若每份轮流当一次目标，门店只问一次，线上两份各问两次，合计 1 + 2 + 2 = 5 问。先问时段也是 5 问。三项相同，按目录顺序选渠道。这是把三条路线放到一起试算。实际问了几次，看「线索与取件」。展开解释不会提交答复或打开文件。

在 [openJiuwen 六格](#用-openjiuwen-现场调查)的第 5 笔，缺事件文件。展开「为什么问办理渠道？」。三份门店记录都在上午，问窗口才有用。三份线上记录的窗口相同，问时段才有用。选「门店」，还剩三个位置。可以现在[下载完整交接](#把现场交给另一个人)，用同版程序复算后接手，从第二问继续。答「B 窗口」，位置 2 的原件对应第 5 笔。切勿把位置 2 当成手动交件的第 2 笔。

**只取一份的范围。** 每位保管人每次按线索最多问两句，只在能唯一定位时取一份核对。开始和复算时会读取整组合成原案。练习里的办理信息是预设标签，提问端只看候选表和已给的答复。只有第一份核验通过且使用的回答都有具体值，才会提供沿用选项。仍可「重新问」。接手保存了线索的调查时不加 `--archive` 或 `--sample-archive`。单独重开练习、打开另一份副本都无法证明其他人未取过件。[对照结果和限制](STAGE_CLOSEOUT.md#两问能找对哪份原件)

## 申请人只能回答一次

申请人说「表里先写窗口，再写受理时段。我这边只留了后者。」能知道他有时段记录，还不知道他是上午办的还是下午办的。**决定问哪一栏、听到答案和取到原件是三步。**

1. 在三笔练习里换到第 2 笔、两份都缺。展开「只能答一次」，保留「我指定一项」，选 **#13 · 表格顺序**。先读整句，再看高亮。选择「采用建议 · 办理时段」，点「只问一次」。这时可以下载交接。还没有答复，也没有打开候选件。
2. 按申请人提示答「下午」。只有位置 3 符合。收到工单后点「沿用这次答复」，维护者用自己的表查出位置 1。两份核对通过，才看到这笔退款已回滚。若对方已经说清能查哪项，选「本人已说明，直接选」，跳过模型建议。
3. 用[六笔原案](#用-openjiuwen-现场调查)试第 5 笔、两份都缺。看 **#8 · 两次办理**。模型引用了上次办理的时段，漏掉第一句里这次能查窗口。沿用它的判断会停手。用新一轮同样的条件，改为「我选 · 窗口」，问一次，答「B 窗口」，沿用答复。两位保管人核对的是位置 6 和位置 2。若答 C，候选件与原登记不符，保管人扣下文件。保留这次错件记录，不得换一份碰运气。

拒答、记不清、不能唯一定位或没有适合的问题，就保存进度请人核实。先问之前会显示这一栏能唯一认出几份，不能预知申请人会怎么答。合成留言与 DeepSeek 的回答随源码离线提供，点击不会把你的内容送给模型。只有这一问限制为一次。登记定位、查账、重开练习或别的副本各有自己的记录。

### 用收到的原案复算

把「下载完整交接」取得的文件放进可信源码的 `.local`。从独立可信渠道取得每份的 64 位小写 SHA-256，替换下例中的文件名和指纹。也可用 [`desk-prepare` 的 opening.json](#开始前准备好第一问)。只有一份时去掉 `--also` 及后面的两项。两份须分别有三笔和六笔。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-study .local/three.json THREE_SHA --also .local/six.json SIX_SHA
```

先核对交接，再把同一组 24 条留言分别用于每笔的工单。看[四种问法的差别](STAGE_CLOSEOUT.md#一次答复能找到几份工单)。加 `--json` 可查每个组合。退出码 0 表示比较完成，3 表示无法复核。它不接班、不重新调用模型或发起退款。要查那一场实际发生了什么，请用 [`desk-check`](#把现场交给另一个人)。

## 只能答一次但能查好几项

同事能查渠道或窗口，只能帮你查一项。先让他定范围，Agent 再看这一批同名文件。**能问什么由人决定。问哪项才有机会认出一份，由目录决定。**

1. 在三笔练习里选第 3 笔、「两份都缺」。展开「只能答一次」，点「Agent 在范围内选」。用合成留言 #1，勾选「办理渠道」和「窗口」。不看模型也能用「直接询问本人」。
2. 先看预览。只选窗口，三份里一份也认不出。加上渠道，有一份能单独认出。此时还没有提问。若同事也同意把这次答复给第二位保管人，另勾「取对第一份后，允许另一位保管人沿用这一次的答案」。
3. 确认只问渠道，答「门店」。工单在位置 1。允许复用时点「沿用这次答复」，第二位保管人用自己的目录找到位置 2。两份都对，仍查不到能确认退款结果的记录。**不能告诉顾客钱已退，也不要重发。**
4. 换到[六笔原案](#用-openjiuwen-现场调查)第 5 笔、两份都缺。同样勾这两项，这次渠道无法单独认出任何一份，窗口可以认出两份。确认允许沿用后问窗口，答「B 窗口」。工单在位置 6，事件文件在位置 2，查账确认已回滚。重试提议仍会被拦。

**试一次不转交。** 重做第 3 笔，不勾允许沿用。拿到工单后，另一位保管人要直接交件。默认不会用这条线索帮他取件。即使勾了，第一份核对前也不能沿用，核对后仍可改为直接交件。换留言或改勾选项需重新确认。此处仅限制调查台如何使用答复，完整交接中保留调查原文和合成原件，只交给可信接手人。

留言 #1 的字段检查没过。#2 的英文摘录可核对，#3 的引文检查没过，#4 的用量待核，其后 20 条未发送。申请人可以直接确认或缩小范围。不选任何一项、没有能区分文件的选项、答不出或回答后仍有多份，就保留记录请人核实。

复算时按[上面的方法](#用收到的原案复算)准备原案和独立指纹，执行

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-study .local/three.json THREE_SHA --also .local/six.json SIX_SHA --question-range
```

看[同一许可在两张表里的结果](STAGE_CLOSEOUT.md#只能问一次时该问哪一项)。加 `--json` 查每一问和被扣下的错件。比较只检验第一份工单，不推断另一份已到手。模型采集中断，整组没有模型分数。

## 能告诉顾客钱到了吗

要检查一整段固定答复，点「核对给顾客的答复」。在「逐句试答」里勾选想说的话，点有争议的依据，看当时的原始返回。「按哪条路径核对」可以切到[先查回执的程序](REFUND_REPLY.md#程序先查回执时)，也能选第 1 或第 2 套程序被拦后的接手者。切换会清空本页试填，保留原调查。要让两版程序回答同一批题，先下载完整交接，再用[答复核对命令](REFUND_REPLY.md#交给程序核对)。

第 1 笔选「两份都在」。依次点「有回执？」「入账了？」「已到账？」。展开「逐步看依据，下载核对单」。**第 2 步**查到一张匹配的退款回执。**第 3 步**核验方结合交易状态、金额和回执确认退款账增加 25 元。顾客是否收到钱，仍须支付方按原请求查收款记录。换成「未到账？」也缺证据。

第 2 笔已回滚，选「入账了？」会看到相反的证据。第 3 笔查不到状态，选「有回执？」仍是证据不足。原案关单后才看到一张，不能算作本次调查查到。**任何一笔选「能重发？」都没有授权。** 选择说法或切换语言只读当前进度，不会查账或再问保管人。

1. 选中要交班的说法，展开依据，点「下载核对单」。核对单同时含中英文和逐步记录。再点「去取完整交接」并[下载交接](#把现场交给另一个人)。确认两份文件确实已保存，分别从可信途径交付两个指纹。不要转交本机调查地址。
2. 接班人把两份文件放进可信源码的 `.local/` 目录。用页面上的「复制带核对单的命令」，核对文件名、说法和指纹。下例用 `shift.json` 和 `statement.json`，请替换两处文件名与指纹。
3. 看核对结果和人工待办。**核对单完全属实，也可能是在说“证据不足”。** 如只需自己复查某句话，从第一条命令去掉 `--note` 及后两个值即可。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/shift.json HANDOFF_PIN --claim settled --note .local/statement.json NOTE_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/shift.json HANDOFF_PIN --claim posted
```

`--claim` 可选 `posted` 入账、`rolled_back` 回滚、`receipt` 当时有一张本单回执、`settled` 已到账、`not_settled` 未到账、`retry` 允许重发。对方已有原案时也可以在[进度复算命令](#继续同一场调查)后加同样的参数。用 `--json` 时，`note_checked` 表示已核对外来核对单，`claim_supported` 表示这句话有证据支持，`review` 表示调查仍需人工处理。三项分开看。

## 按登记补齐原件

六笔退款都是 25 元。查第 5 笔时，发起人的原工单在第 3 个位置，维护者的事件文件在第 4 个位置。**位置随保管人而变。** 现场只要指定调查哪一笔，保管工具会按原件的完整指纹定位。

首次可在可信源码中运行下面这条命令，体验三笔合成退款。已有原案时，在原来的 `desk --case`、`desk --source` 或 `desk --handoff` 命令后加 `--sample-archive`，沿用原场。可同时用[本机 openJiuwen](#用-openjiuwen-现场调查)执行新步骤。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new --sample-archive
```

1. 选「换一笔或换材料」，用第 2 笔，选「两份都缺」。点「按登记补齐原件」。先问发起人要原工单。只有这份相符，Agent 又问了维护者，保管工具才去取事件文件。查看「保管人取件」中的两条记录，再看「调查经过」中的请求、查账和决定。
2. 换第 3 笔。文件齐了，查不到交易状态，仍须转人工。换成已具备两份原件的开局，取件数为零。在新一轮也可以直接记录保管人拒交。
3. 留存原案、进度和终端单独给出的归档目录与指纹。下次用终端的接手命令，另加 `--archive DIR SHA256`。把两个占位符分别换为自己保管的目录和 64 位指纹。归档只适用于同一原案，不能和 `--new` 或 `--sample-archive` 同用。普通接手默认手工交件。

**把保管目录单独放。** 例如把 `.local/交接.json` 和 `.local/归档/` 并排放。原案或原场目录要与归档目录分开，两边都不能包含对方。交接文件和进度文件也别放进归档。看到 `ARCHIVE_OVERLAP`，请重新核对目录。程序会在读原件和启动页面前停下。

**没有唯一匹配就停。** 缺少登记、登记与原案不符、部分准许位置未登记、没有许可或有多份匹配时，不读候选。目标打不开、被替换或内容不符时，不尝试下一份。当前问题和之前已收妥的文件保留。先查保管人的登记与实际文件，别把查不到文件当成对方拒交。若页面失去回复，先点「只读核对进度」。同一页收到失败记录后，旧页面的操作也会被挡住。先看这条记录，再决定是否登记对方的明确答复。本轮不会重取。核实后可由持有人用已保存的进度和可信归档重新接手。

**建档与取件分开计数。** 样例把原件另存成打乱顺序的独立副本，三格建档另读回 6 份，六格 12 份。每个实际问题最多读取一个获准候选。点开「保管人取件」中的记录，能看到尝试数、成功读取的份数、读取登记的次数和本机回单的 SHA-256。终端打印的 `collection-轮次-步骤.json` 记录取件前的进度、问题、归档和选择指纹，以及成功交件后的进度。指纹只帮助核对内容。保管人身份和授权来自本机外的可信安排。

这里的归档是合成演练。持有人在本机选择目录和独立核实的 `private.json` 指纹。目录位于本份源码的 `.local` 下。保管工具按[固定位置](../../demo/refund_desk_archive.py)访问获准的 `initiator` 或 `operator` 文件，浏览器无法提供路径。调查台还要核对完整原案，这部分读取另算。[完整交接](#把现场交给另一个人)包含整场合成原件和当前进度，接收人能复算来件及处置。私有登记、授权和本机回单留在保管端，接收人无法据此证明文件曾如何被保管。

## 开始前准备好第一问

**一个人现在就查，用 [`desk`](#第一次试) 直接开场更快。** 若要等同事接班，`desk-prepare` 会先核验原件、执行并保存第一问，再重建一次确认收件人能打开。进程随后退出，不开端口。**已经交过文件时，请传[最新进度](#把现场交给另一个人)**，不要回到第一问。

也可以给 `desk-prepare --new`、`--source` 或 `--case` 的准备命令加 `--intake`。保存的是「等发起登记」这一步，尚未选中请求。把它交给同事后用终端给出的命令继续。接手时不要再加 `--intake`。

若要预先准备带顾客联的开场，可用 `--customer 2` 代替 `--intake`。把终端给出的合成顾客联与文件分开保存。已从别处拿到顾客联和原案时，`desk-prepare --case` 可直接加 `--for-request` 和完整顾客联。

**还没有原场**，在可信源码根目录用普通 Python 运行一次。下面会新建三笔合成退款。在[自己的 SDK 环境](#用-openjiuwen-现场调查)中加 `--sdk-python` 和已核对的绝对路径才会新建六笔。选一种即可。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-prepare --new --out .local/first-shift
```

**已经用 openJiuwen 跑过六格**，改用下面这一条 PowerShell 命令。保留[准备命令](../项目源文件/RUNBOOK.md#准备-openjiuwen)得到的 `$setup`。程序核对原有六笔，调查第 5 笔并向维护者要事件文件。新建退款为 0。

```powershell
if ($setup.verified -ne 'OPENJIUWEN_FOLDER_CHECKED') { throw '先核对已保存的原场' }
& $py -E -S -B -X utf8 -m demo.refund_walk desk-prepare --source $setup.run.folder $setup.run.report_sha256 --sdk-python $sdkPy --out .local/first-shift
```

已有调查原案时，把 `--source` 及其两项值换成 `--case CASE CASE_PIN`，填原案目录和单独保存的指纹。默认使用这个原案当初选中的一笔。`--out` 指向 `.local` 下的新目录。工具可创建 `.local`，更深一层的父目录要事先备好。即使上次中断留下空目录也会停下。先查那次的记录，不要换个名称重做退款。

1. **交给同事。** 看到「等维护者交事件文件」才算准备完成。把 `.local/first-shift/opening.json` 交给有权查看整场合成原件的人，另通过可信渠道传递终端中这份文件的 SHA-256。保留原机的调查目录、工具日志和进度。机器模式 `--json` 成功时返回 `DESK_PREPARED`，`finished` 仍为 `false`。
2. **同事先复算。** 在同版可信源码中放好文件，使用终端给出的 `desk-check` 命令。若文件位置改变，两条命令都改路径。应看到等待第一问、仍未查账，**此处退出码 2 表示材料核对通过，仍待补件**。退出码 3 表示不能接手。文件相符也要向交班人确认没有更新的进度。
3. **开始交件。** 执行第二条 `desk --handoff` 命令。默认用普通 Python。若希望后续工具由 openJiuwen 调度，在接班人的环境中另加 `--sdk-python $sdkPy`。开页看标题下的提示和「调查经过」，已保存的第一问只复算。交一份文件后再看本次新增了哪些步骤。

[同一份原件的计时与中断对照](STAGE_CLOSEOUT.md#开场前能准备到哪一步)把原场准备、开页前等待和交件分开计量。

## 启动中断后从哪里继续

接手已保存的调查时，终端先复算进度，再加载 openJiuwen。看见「交接时的进度」就能在另一个终端运行紧随其后的 `desk-check`。它只检查保存的那一步。等第一个终端给出本机地址再交下一份，不要启动第二场。

| 你看到了什么 | 该怎么做 |
| --- | --- |
| 浏览器无法核对文件，页面明确写着「此次操作未发出」 | 保留原件。用支持 SHA-256 的浏览器打开终端给出的本机地址，先核对当前进度。 |
| 已经交过件，没收到回复，或收到的内容与指纹不符 | 保留原窗口和终端，点「只读核对进度」。重查失败时，仍按结果未知处理。 |
| 终端已关闭 | 先看下面的材料表。只复算最后一个可信记录，给下一位带去原件和另行保存的指纹。 |

**先看最后一次核对通过的材料。** 一次启动会依次留下三种材料。越靠下，离中断前的进度越近。如果最后一份检查失败，保留现场，先查原因。不要跳过失败的记录，拿旧命令当作最新进度。 若启动 `prepare_openjiuwen.py --rehearse` 时中断，先按[运行手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)查 `original` 和 `inspect`。

| 手里有什么 | 怎么认 | 下一步 |
| --- | --- | --- |
| 原场 | 三笔或六笔合成操作的原始目录，里面有 `run/` 和 `index.html` | 用已保存的 `desk --source` 命令，从同一批操作生成调查原案。三格查第 2 笔，六格查第 5 笔。 |
| 原案 | 调查目录中有 `case.json` 和原始证据 | 还没有交件进度时，用 `desk --case`。 |
| 交件记录 | 已保存的一轮提问和交件，形如 `round-001-1.json` | 先用 `desk-check` 核对。确认是要接手的记录，再用含 `--case` 和 `--resume` 的命令。 |

三种入口都不会发起新退款。终端给的接手命令默认用普通 Python。使用机器模式 `--json` 时，等 `DESK_READY` 再打开网页。出现 `DESK_STOPPED` 时只查看 `next`、`inspect` 和 `recovery`。没有通过核对的续查命令时，请保留原文件。只读检查能确认内容是否一致，但从来件本身算出的摘要不能作为独立指纹。

如果只保存了原场，在可信源码根目录执行下面的命令。把 `ORIGINAL` 换成实际目录，`PIN` 换成事先独立保存的指纹。三格使用 `projection_sha256`，六格使用 `report_sha256`。不要填网页或报告文件本身的摘要。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --source ORIGINAL PIN
```

**交件后没有收到回复**时，点「只读核对进度」。本机可能已存好新记录。读回之前，页面收起旧下载和接手命令。读回后先看请求号、已交文件和调查经过。若本机调查已关闭，查看终端留下的最后一份记录和指纹。保存中断时先运行终端给出的只读检查，确认那份记录是否完整。

## 把现场交给另一个人

**手里有多份完整交接时**，先[并排查进度](REFUND_REVIEW.md)。逐份提供文件和指纹，比较同一个问题的答复。要接手时选择仍在等原件的那一份。下面是只收到一份时的做法。

**接收人没有原案时，交一份文件和一条单独保存的指纹。** 文件限 4 MiB，包含本场三笔或六笔的所有合成原件，以及选中这一轮的进度。只交给有权查看整场的复核人。若对方已经有同一份原案，选「下载这份记录」即可。

进度 v3 保留交班话、答复和选单理由，v4 支持指定一栏。v5 还核对顾客联限定的申请和批次。v6 记录本人同意的范围、只问一项的理由和能否沿用答复，也可同时核对顾客联。v1 至 v5 仍按各自的规则复算。要核对自己手里的顾客联，按[上方步骤](#顾客另存了申请号时)加 `--for-request`。

先按收到的材料选复算入口。

| 收到的材料 | 先运行什么 |
| --- | --- |
| 一份完整交接以及它的独立指纹 | `desk-check FILE SHA256` |
| 另有一份或两份复测文件 | [先验交接，再验答卷](REFUND_RETEST.md#换人复核)。一份用 `desk-retest FILE SHA256 --check`，两份用 `--compare`，逐份附文件和指纹 |
| 一份单条进度和原案目录，分别有独立指纹 | `desk-check FILE SHA256 --case CASE CASE_PIN` |
| 多份完整交接，各有独立指纹 | [`desk-review` 并排核对](REFUND_REVIEW.md#收到实际交接)，逐份给出 `--entry FILE SHA256` |

退出 2 时，先读报告的下一步。正在等答复的记录可以在确认它仍是当前进度后接手。已拒交、答复有分歧或状态仍查不到时，应按报告转人工。退出 3 时保留原件，核对报错指向的文件和独立指纹。

1. 交班人核对页面上的笔数和进度，点「下载完整交接」。确认浏览器确实保存了文件。把文件和页面显示的**交接指纹**分开传递。进度、原案和完整交接的指纹不同。
2. 接班人把文件放入同一版本可信源码的 `.local/` 下，在源码根目录运行页面给的**复算命令**。下面用 `shift.json` 举例。请将文件名和 `HANDOFF_PIN` 换成实际值。不要从来件中复制程序或执行命令。
3. 看清第几笔、谁还欠哪份文件、有没有查过账。核实没有更新的进度后，需要继续才用第二条命令。复算暂存并清除核对用的原件。接手会在新目录恢复原案，保留收到的文件和旧进度。两条命令均不创建新退款。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/shift.json HANDOFF_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk --handoff .local/shift.json HANDOFF_PIN
```

**试着从第二问接班。** 按上面的例子先交错一次。接班人复算会看到「第 2/2 问，请向维护者要事件文件」。接手后补对，系统能核实已回滚，错件仍要追查。两次复算都返回 2，原因不同。已完成的记录也可复算。旧文件依然能通过，**仅凭文件和指纹无法证明签发人身份或这是最新一份**。

只有终端时，交班人也可以从已有的原案与进度生成同样的文件。下例沿用[下方的路径和指纹](#继续同一场调查)。请使用空闲的输出文件名。已有文件不会被覆盖。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-send .local/round.json RECORD_PIN --case .local/rpf-128-129/received CASE_PIN --out .local/shift.json
```

现场交接使用 `desk-check`。离线练习的 [`send` 和 `receive`](REFUND_TRANSFER.md) 处理另一种记录。

## 继续同一场调查

每次交件都会在终端所示目录**新增一份记录**。等待补件时也能下载。点「已有原案，如何复算或接着查？」，复制对应命令。第一条逐步核对，第二条在新端口恢复，已做过的步骤不再调用 SDK。重查和换题会用同一组原案开始新一轮，旧记录保持原样。

只有分开的原案和进度时，在另一份相同版本的可信源码中，先建好空目录 `.local/rpf-128-129/received/`，把原案目录的**内容**原样放入，确认 `case.json` 就在 `received/` 下。把一份待核对的记录原样放到 `.local/round.json`。分别从可信渠道取得两份预期 SHA-256。请勿用收到的文件给自己作证。以下命令中的 `CASE_PIN` 和 `RECORD_PIN` 要分别换成原案和记录的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-check .local/round.json RECORD_PIN --case .local/rpf-128-129/received CASE_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk --case .local/rpf-128-129/received CASE_PIN --resume .local/round.json RECORD_PIN
```

| 复算退出码 | 下一步 |
| --- | --- |
| 0 | 记录和原案相符，业务结果已查清。若指定说法，证据支持这句话。没有授予重试权限。 |
| 2 | 记录可复算。指定说法不成立、缺证或无授权，或调查仍在等补件、查不清、有错件要追查。 |
| 3 | 未通过核对。先检查原件、位置、对应指纹和源码版本。保留现有文件。 |

只有原案时去掉 `--resume` 及后两个值。再次运行 `--new` 会创建另一组退款，不能恢复旧进度。如果有两个标签页，较旧的答复会被拒绝。先核对当前请求号和终端保存的记录，再决定是否交件。指纹只能核对字节，不能证明签发人身份。

## 用 openJiuwen 现场调查

Windows x64 下按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得普通解释器 `$py` 和核过的 `$sdkPy`。按已有材料选择下面一种方式。

**已经运行过准备命令里的 `--rehearse`**，请直接接手它生成的六格原场。保留这次终端返回的 `$setup`。下面的命令会核对原场，用框架生成调查原案，并在浏览器中等你交文件。第 5 笔是回滚，第 6 笔当时查不到状态。

```powershell
if ($setup.verified -ne 'OPENJIUWEN_FOLDER_CHECKED') { throw '先核对已保存的原场' }
& $py -E -S -B -X utf8 -m demo.refund_walk desk --source $setup.run.folder $setup.run.report_sha256 --sdk-python $sdkPy
```

**已经有原案、记录或完整交接文件**，请在**接班人的源码目录**准备并核对 SDK。给上方对应的 `desk` 接手命令加 `--sdk-python $sdkPy`，用 `& $py` 替换开头的 `python`。借用交班目录的解释器会报 `USE_PINNED_PROJECT_SDK`。不打算运行新工具时，省略这个选项就能用普通 Python 接班。已保存的步骤只复算。页面在「调查经过」里分开列出原记录里的工具调用和本轮新调用。

**只装好了环境，还没有原场**，用以下命令创建六格。首次加载可能需要几分钟。终端每 15 秒显示已等多久。原场与原案核对通过时，分别给出接手命令。看到本机地址后才能交件。

```powershell
& $py -E -S -B -X utf8 -m demo.refund_walk desk --new --sdk-python $sdkPy
```

默认入口由本机规则选择下一步。SDK 入口用 openJiuwen 0.1.21 的 ReActAgent 和同一套固定策略调度询问、读回与提议工具。每次只收到当前问题，不接触文件原文或未来交件。两者都不请求云模型。`desk-check` 用普通 Python 从原案重建过程，可核对记录中的调用与结果是否一致。它不会再次运行 SDK，也不能独立证明此前谁运行过 SDK。

## 核对全部交件路径

这里枚举直接交件、错件、找不到和拒交。按线索取件的提问、拒答、换人和错答另见[提问对照](STAGE_CLOSEOUT.md#两问能找对哪份原件)。

用已核过的原案目录和指纹替换 `CASE CASE_PIN`。下面的检查枚举五种开局。只缺一种文件时，保管人可以交任一笔、拒绝或找不到。交错后最多再问一次。两份都缺时先问发起人，拿到正确工单才问维护者。

```sh
python -E -S -B -X utf8 -m ci.refund_desk_study --case CASE CASE_PIN
```

应读到 `DESK_PATHS_CHECKED`。三格共 267 种结尾，六格共 2,550 种。检查会核对每一次追问、读账、处置、人工待办和错误重试的拦截。详见[同一笔换交件](STAGE_CLOSEOUT.md#同一笔换交件)。这些路径重复使用同一批合成案，不能据此估计事故概率。

## English

**Shift handover and changes** downloads the full synthetic order book and all saved investigations, independent of filters. Share only with a trusted reviewer. Keep the shift code separately. Paste an earlier code into the same worklist to see changed follow-ups, including changes that leave the count and amount unchanged. The file is for review. Continue unfinished work in the original desk.

Place the files under `.local` in a trusted source tree. Use the copied check command or run `python -E -S -B -X utf8 -m demo.refund_walk desk-queue-check .local/new.json NEW_SHA256 --previous .local/old.json OLD_SHA256 --en` with the actual names and the digest after each code’s colon. Omit the previous pair to check one file. The checker replays the saved history and requires the earlier file to match the corresponding prefix. Exit 0 means checked with no follow-up, 2 checked with work remaining, 3 failed verification. A match cannot prove authorship, freshness, customer receipt or permission to retry.

**All orders** counts the latest position per order across batches. **Follow-up** lists waiting, escalated and flagged cases once each, including a posted refund with a mismatch. Select a category to replace the filters. Use **Clear filters** before entering a new query. Try `WeChat Pay Escalate over 5000`, `Follow-up >=128.80` or `Unresolved under 100`. Unresolved covers open, waiting and escalated orders. Amounts refer to requests. Search applies locally and cannot establish customer receipt. The last batch retains its own historical summary.

**Review filtered orders** takes up to 12 unopened requests in sort order across pages, subject to the remaining session and worklist limits. The initial order already has a ticket. Confirm the list before starting. Each order uses its own registered originals. A pause finishes the current order. After a lost reply, recheck without resending. Reopening never restarts a batch automatically. Continue or end the batch to return to individual work. The last batch shows requested amounts independent of filters until the next batch starts. Open an order to export its own handoff for independent checks.

For 240 synthetic merchant refunds, run `python -E -S -B -X utf8 -m demo.refund_walk desk --orders --save-worklist .local/orders --en` once. Search by order, request suffix, date, decimal amount or reason. Filter by payment channel, priority and status. Times use China Standard Time. Totals show requested amounts across all matching orders. Match the reference within the current group of twelve. Try the two requests for 128.80 and the one for 128.81. A one-fen freight adjustment is on order SO2612030240. Priority only affects the queue. A full handoff includes the entire order book and one investigation. Protect it accordingly. Order worklists hold up to 960 positions within the snapshot size limit of about 16 MiB.

**Keep the queue after shutdown.** Append `--save-worklist .local/refunds` once to a regular desk command with a new directory. Expand **Case history** and choose **Copy reopen command**. Run it from the repository root after closing. It checks the opening handoff and replays all saved records offline. The last selected case opens with its latest progress. A switch adds no investigation step. Use one desk per directory. At 256 records, export a case handoff to continue in a new directory. Intake, applicant questions and archive collection stay in their original single-case workflows.

Keep the command separate. Its digest pins the opening only. Local checks cannot establish the issuer or detect a complete rollback to an older snapshot. Preserve pending writes and individual records. If saving was interrupted, check the latest record independently before continuing.

After supplying file 1 then file 2 for request 2, try [Full replay and handover](REFUND_COACH.md#english). Follow the separate reviewer from the blocked proposal at step 4, then return to the original investigation.

[Group the handoffs by request](REFUND_SHIFT.md#english) to check the remaining work. A saved interruption can also show which paths an agent never reached.

[Choose one original](REFUND_PICKUP.md#english) for a checked shift, or see whether a received handoff answers an earlier question.

To interrupt a normally successful route, select **Receipts then state** and step 4. Choose **Simulate a pause before step 4**. Compare the customer draft before the transaction check, after the read and after verification.

Choose **Compare two paths on this refund** to find the first split. [Try the missed question and test the original reply against its new prompt](REFUND_LAB.md#english). Choose **Back** to return to the same investigation.

Choose **Check a customer reply** and switch **Review path** to cite the step that actually returned each observation. Try **Receipts first** or follow a reviewer after a blocked proposal. Switching clears the trial draft and keeps the investigation intact. [Test one or two programs against the same questions](REFUND_REPLY.md#english). A merchant ledger posting cannot establish customer settlement.

**How would a different agent respond?** After supplying the wrong file and then the right one for request 2, choose **Test another agent on this refund**. [Compare two replies to the same Step 4 question](REFUND_RETEST.md#english) or send just the next question to your program. Choose **Would the answer change without history?** to [test the same input with and without the earlier exchanges](REFUND_CONTEXT.md#english).

**Waiting for openJiuwen?** The terminal prints the last checked position before loading the SDK. You can run the printed `desk-check` in another terminal. Wait for the private local URL before continuing. If an action may already have gone through, choose **Recheck without resending**. A failed check leaves the outcome unknown. Keep the original files.

**Which command should I use?** Use `desk-check FILE SHA256` for one full handoff. For a small record, also supply `--case CASE CASE_PIN`. For several full handoffs, run [`desk-review`](REFUND_REVIEW.md#english) with a separate `--entry FILE SHA256` pair for each. Exit 2 calls for reading the next step. Confirm the latest position before resuming a pending request. Escalate a refusal, conflicting answers or an unknown transaction state. On exit 3, keep the files and verify the indicated input against its separate digest.

Received several full handoffs? [Compare the replies](REFUND_REVIEW.md#english) and choose the investigation still waiting for a file before reopening.

Run `python -E -S -B -X utf8 -m demo.refund_walk desk --new --en` once from trusted source with CPython 3.11 or 3.12 and SQLite. Keep the case folder and digest. Open the full private localhost URL. Supply file 1, then file 2 for request 2. Both originals now match. The refund rolled back, but a human still needs to trace the stray file. The faulty retry proposal was blocked. Choose **Run two agents side by side**, then **Change step 4 · Check transaction first**. A reports the rollback. B proposes a second retry, which is blocked. Check the inputs at step 5 and choose **Back to desk**. Recheck with file 2 alone, then refuse delivery. Switch to request 3 with both files to see why a missing state still requires a hold.

**Which request did the customer mean?** Add `--intake` to a fresh start, or choose **Start from a note**. Use synthetic text only. The handoff keeps the note and replies. Try **Alias only**, **Conflicting entries**, then request 2. No request is selected until a matching register entry arrives. Supply both files for request 2. The registered refund rolled back. Someone still has to resolve the earlier discrepancy. Four inconclusive replies stop the round. A consistent entry can still name the wrong customer. Verify its source separately.

**A valid register entry can point to another refund.** Choose **Start from a note** and **Sample 2**. Alternatively, add `--customer 2` on first launch. Save the synthetic customer copy before registration. It contains a request ID and its original batch digest, separated by `@`. Try entry 1 first. The agent waits without collecting files or reading the ledger. Supply entry 2, then both originals for request 2. The refund rolled back. A reviewer must still trace the earlier mismatch.

Append `--for-request` and your separately saved copy to both `desk-check` and `desk --handoff`. Never take the copy from the incoming file. A different batch or request stops verification with exit 3. A match can cover just the opening, both the opening and selection, or only the selected request at review time. The last case says nothing about what the first operator intended. Verify the source and identity independently. A matching reference alone cannot select a request or authorize a retry.

**No location index?** Start request 2 with **Neither** in the three-request exercise. Choose **Find by clues**, then **Online** and **Afternoon**. The initiator finds the ticket in slot 3. The operator stores files in a different order. Choose **Use verified answers**. The event file comes from slot 1. Both receipts must match request 2 before any ledger check. In another round, try **Morning**. A mismatch stops pickup. Choosing **Not sure** twice opens no file. Neither outcome tells you whether the refund succeeded.

For request 5 in the six-request SDK run, choose **In store**. You can pass on the full handoff now. After checking it, reopen without archive options. The new operator should see the counter question. **Counter B** leads to slot 2, which holds the file for request 5. The agent gets the synthetic table and the applicant's replies. The holder checks at most one candidate per clue request. Rebuilding the synthetic case itself reads all originals.

**Only one reply?** Try request 2 with **Neither**. Open **One reply?**, keep **I choose one**, select note **#14** and ask about the time of day. You have a question, no answer and no file yet. Answer **Afternoon**, then **Use verified answers**. If the applicant already told you which field they can check, choose **They told me directly**.

Now try request 5 with **Neither** in the six-request case. Note **#8** mentions two visits. DeepSeek quoted the previous visit and missed the available counter number. The recorded advice stops pickup. In a separate exercise, select **I choose · Counter** and answer **Counter B**. The ticket is in slot 6 and the events are in slot 2. A wrong answer can point to another file. The register still has to match. Stop on a mismatch, refusal or ambiguity. Keep the full handoff.

Run `python -E -S -B -X utf8 -m demo.refund_walk desk-study .local/three.json THREE_SHA --en` against a full handoff with its separately trusted digest. Add `--also .local/six.json SIX_SHA` for the other case size. This checks the handoffs, then compares four ways to ask about the **first ticket** using the same 24 recorded notes. Use `--json` for individual trials. Exit 0 means the comparison finished. Exit 3 means it could not be verified. No new model call or refund. Use `desk-check` to inspect the actual investigation.

**One reply, more than one possible question.** Try request 3 with **Neither**. Open **One reply?** and select **Agent chooses within scope**, then note **#2**. Check **Channel** and **Counter**. Only one of the three tickets has a unique channel. No counter singles out a ticket. If the applicant agrees to share this answer with the second holder, check that box separately. Confirm and answer **In store**. The ticket comes from slot 1. Choose **Use verified answers** for the event file in slot 2. The refund outcome remains unknown. Do not retry.

For request 5 in the six-request case, permit the same two fields. Now the agent asks about the counter. With reuse approved, **Counter B** leads to slots 6 and 2. The refund rolled back. Leave sharing unchecked in another round. After the first match, the other holder must supply the file directly. Share full handoffs only with trusted reviewers. They include the transcript.

Add `--question-range` to the study command above for the separate set of permitted questions. This checks first-ticket pickup only. The fourth model request has unresolved usage, so there is no model score. Direct confirmation still works offline.

**Prepare a handoff before anyone opens a browser.** With no earlier run, use `python -E -S -B -X utf8 -m demo.refund_walk desk-prepare --new --out .local/first-shift --en` once. For an existing comparison use `--source ORIGINAL PIN` in place of `--new`. For a checked case use `--case CASE CASE_PIN`. If anyone has already supplied a file, use the latest saved record instead. The preparation command reserves a new folder and exits without opening a port.

Share only `opening.json` with a trusted recipient and convey its digest separately. It contains **all synthetic originals** and the checked first question. Keep tool logs on the original machine. In the same version of trusted source, adjust the paths if needed and use the printed `desk-check` command. Expect exit 2 with the first request pending and no ledger reads. Stop on exit 3. Confirm there is no later record before using `desk --handoff`. Plain Python is sufficient. To route only new steps through openJiuwen, supply the receiving checkout’s verified SDK interpreter with `--sdk-python`. No question or refund is issued twice when reopening.

**Can I promise the customer a refund arrived?** Switch to request 1 with both originals. Choose **Receipt?**, **Posted?** and **Received?** in turn. Step 2 found a matching receipt. Step 3 confirmed the ledger entry. Customer settlement still needs a separate check. On request 3 the receipt appeared after close. The agent never saw it before deciding to stop.

Expand **Trace the evidence and save a note**. Download the bilingual note and the corresponding full handoff. Pass their two digests separately through a trusted channel. Save both files under `.local/` and use **Copy check with note**. Substitute the actual paths and pins in the [example commands](#能告诉顾客钱到了吗) and append `--en`. A verified note can document an unsupported claim. With `--claim` or `--note`, exit 0 requires a supported claim and a clear investigation. An unsupported statement or lack of authority returns 2 even on a clear investigation.

**If the holder has a trusted index**, add `--sample-archive` to the desk command to build a shuffled local example. Select a request with neither file and choose **Collect registered files**. Each holder may read at most one candidate after a matching request. Check **Holder activity** separately from tool calls. Setup reads back six or twelve fixture copies. Missing access, incomplete coverage, multiple matches or a changed file stop collection without trying a second copy. Check the holder's deposit before reopening. A handoff contains the full synthetic comparison and current record. The index, access grant and collection receipts stay local. To reuse the deposit for the same case, add `--archive DIR SHA256` to a reopen command using your own trusted directory and digest.

If a previous launch stopped, keep the latest checked materials. Use `desk --source ORIGINAL PIN` for a completed comparison, `desk --case CASE CASE_PIN` for an investigation, and add `--resume RECORD RECORD_PIN` to restore a specific saved question. Verify the record first. For the three-request comparison, use the original `projection_sha256`. For the six-request one, use `report_sha256`. [Reuse a checked openJiuwen run](#用-openjiuwen-现场调查) without generating any new refunds. The trail distinguishes calls in the old record from calls made in the current round.

If the response disappears after a delivery, choose **Recheck without resending**. Confirm the current request and its trail before continuing. Use **Check latest** to refresh a second tab. If the local desk has closed, preserve the files and check the last record printed in the terminal.

**For a reviewer without the case folder**, select **Download full handoff**. It includes all three or six synthetic requests and the selected record. Share only with someone authorized to see all of them. Pass the handoff SHA-256 separately through a trusted channel. Place the file under `.local/` in the same version of trusted source. Use the [first command](#把现场交给另一个人) with the actual file name and digest, then append `--en`. Verification leaves no case folder behind. Confirm this is the latest record with the sender before reopening it with the second command. The digest checks bytes. It cannot establish identity or freshness.

**If both sides have the same case**, use **Download record**. For another directory, put the case contents under `.local/rpf-128-129/received/` and the record at `.local/round.json`. Supply the two independent digests in the [commands above](#继续同一场调查). The optional SDK runs a scripted local policy for new steps only. Use the SDK installed and verified in the recipient’s own source directory. Ordinary verification uses neither the SDK nor a model.

Exit 0 means resolved. Exit 2 calls for further work. Check who still owes a file, whether a ledger lookup failed, or which excluded file needs tracing. Exit 3 means verification stopped. None of these outcomes grants a retry.
