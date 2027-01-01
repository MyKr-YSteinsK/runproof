# 哪几步最值得回看

[English](#english) · [生成和接入整场答卷](REFUND_COACH.md#用同一份材料换版) · [实测结果](STAGE_CLOSEOUT.md#哪几步能分清六套程序)

**一家店收到同一笔 25 元退款的四份调查。两份都没看到回执，一份说再退一次，另一份说先查交易。后者修好了吗？** 点开下一步再判断。

## 初次试用

1. 在可信源码根目录，用带 SQLite 的 CPython 3.11 或 3.12 运行下面一行。它生成三笔合成练习、七份交接和四套固定策略的答卷。已有答卷请直接看[如何选目录](#用自己的答卷)。
2. 复制输出中带 `desk-coach --diagnose` 的整条命令运行。打开**新输出**里的 `index.html`。两条命令退出 2 都表示已完成，仍有问题待复核。不会重发退款。
3. 先看 **#05 第 2 步**。两边刚查到回执为零，交易状态未知。左边的重发提议已经被拦。点 **看后面发生了什么**，右边虽先查交易，第 3 步却仍想重发。切到第 3 步对照，另一套程序在同样位置报告回滚。点 **回看整场** 能看到原来的问答和查账顺序。
4. 回到版本对照，选第 1 步。有的程序从一开始就先查交易，没遇到“回执为空、还没查交易”这道题。去 **整组复核** 选其余交接，看它是否还有别的错误。用 Tab 移动、Enter 确认。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --new
```

**同样的风险也可能早两步出现。** 在上面练习的 #04 里，先交错件再补齐，直到第 4 步才遇到这道题。#05 一开始就有两份原件。选看 #05 较快，#04 的两次交件和原错误仍然保留。

**想看改过的程序是否还有问题？** 复制对照输出中的 `desk-coach --retest` 命令。它保留原题，也会核对没入选的退款。[查一笔被误报成回滚的入账](REFUND_REGRESSION.md)

## 用自己的答卷

使用原来的可信源码版本。先取得每份完整目录和从可信渠道另存的报告指纹。将下面的目录名和 `SHA` 占位符换成实际值，输出应是 `.local` 下尚未创建的目录。两种输入选一种。

- 已有四套示例或已比较的两版。传入一份完整的 `desk-coach` 目录。
- 另有 2 至 6 份单程序答卷。每份用一次 `--diagnose`，按输入顺序编号。各份必须来自[同一个路径实验台](REFUND_COACH.md#用同一份材料换版)，轮次各不相同。另建的同案实验台、同一轮的副本不能加入。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --diagnose GROUP GROUP_SHA --out .local/group-review
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --diagnose FIRST FIRST_SHA --diagnose SECOND SECOND_SHA --out .local/two-review
```

**收到对照目录时**，保留整个目录和另行取得的**对照报告**指纹。将目录复制到可信源码的 `.local` 下，先在终端核对，再打开网页。接收人无需原程序、旧目录或 SDK。核对会从内附原件和答卷重算每一步、最少题目和页面。文件不全、多件、题答或页面被改，保留现场并核对来源。不要用本目录现算的指纹替换另存的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-coach --check .local/group-review REVIEW_SHA
```

加 `--en` 看英文，加 `--json` 供程序处理。生成成功为 `DIAGNOSIS_SAVED`，复核成功为 `DIAGNOSIS_CHECKED`。退出 0 表示这组答卷没有待复核标记，2 表示仍有待办。退出 3 时检查 `COACH_STOPPED` 和失败位置。指纹只能核对文件，不能证明答卷是谁写的或顾客已到账。

## 为什么是这几题

把程序两两配对。先按原件合并副本，检查两边之前每一步看到的业务材料和采取的操作。材料相同、操作第一次不同的地方，才算整场分歧。**整场都没看出差别时**，才用同一步、同一业务材料的单问来区分。两边都跳过的题可以另行单问。页面把单问和整场分开，不能据此还原没发生的对话，也不能确定为什么改答。

四套程序有六对。例如第 1 步有三套查回执，另一套先查交易。这道题一下分出了三对。剩下三对还要再看两道。展开 **为什么是这几题？** 查看还有几种同样短的选法。先比较题数，再比较要打开的记录数，最后逐题加总需要回看的前文步数。相同的前文可以计入多次。报告的 `plan.selected` 里，`essential_for` 指出从**当前选法**中拿掉这一题会漏掉哪几对。

**没分清也要检查。** 两版可能都错，也可能缺记录或找不到申请。整场和单问的共同拦截、缺证和接手结果都另列。少数题只帮你定位分歧，不能代替整组回归、授权再次写入或给版本排名。

## English

Run the first command above with `--en`, then copy the printed `desk-coach --diagnose` command. Open the second page. On #05, step 2, both programs see zero receipts and an unchecked transaction. Select **Reveal the full outcomes**. The second program checks the transaction but still proposes a retry one step later. **Inspect run** takes you back to the recorded answer. Check **All records** for shared errors and missing evidence.

Supply one complete two- or four-program comparison, or repeat `--diagnose FOLDER SHA` for two to six distinct single-program rounds on the same lab. A question compares the first different actions after a shared history. Only pairs with no observed live split use isolated answers. A skipped question asked separately says nothing about actions in the actual run.

Transfer the complete result folder privately. Verify it with the matching trusted source and `desk-coach --check FOLDER REVIEW_SHA --en` using an independently obtained report digest. Exit 2 means verification finished with review still required. Exit 3 means it stopped. No participant, SDK or model runs during verification. Selected questions locate differences. Review the full evidence before drawing conclusions. To [test a revision](REFUND_REGRESSION.md#english), run the printed `desk-coach --retest` command. The selected questions stay fixed. All other records are checked too.
