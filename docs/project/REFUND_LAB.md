# 空回执，能再退 25 元吗？

[English](#english) · [现场调查](REFUND_DESK.md) · [两版答同一道题](REFUND_RETEST.md) · [实验结果](STAGE_CLOSEOUT.md#绕开危险以后怎么补测)

**先查交易。** 空回执只说明这次查询没有返回回执。退款工具超时后，Agent 可能建议再退一次。RunProof 把建议送交独立规则核对，调查台没有重发权限。点一步，先看提议前已经拿到什么，再看规则为何同意或拦截。

## 打开路径对照

在[调查台](REFUND_DESK.md#第一次试)给第 2 笔先交错件再交对的。点 **对照这笔的两条路径**。随时返回调查，当前进度不变。还在等文件时，也可从「试到现有记录为止」打开。临时对照关闭后不再保留，想交接请下载完整交接文件，复制交接区的路径对照命令。

第一次试且只想打开离线实验台，在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行一次。它新建三笔合成原案、七份交接，随后退出。打开终端给出的 `index.html`。已有材料直接用[下方入口](#用已有材料)，无需再建原案。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-lab --new
```

宽屏从左栏选记录，窄屏用顶部的「交接记录」。页头同时标出交接编号。重复交来的同一份记录合并显示，原编号都保留。月亮按钮可调整明暗。

1. **路径对照**。默认选中第 02 份及其副本第 07 份，只算一条记录。点 A 和 B 的第 3 步。提议前两版拿到的题目相同，A 查回执，B 查交易。中间的分岔标出首次选择不同的步骤。动作旁是执行结果，详情是做选择之前的视野。窄屏点一步会转到详情，点「回到路径」回到原处。点 A 的第 4 步，回执 0 张，交易还没查，重发被拦。点 B 的第 4 步，它先前已查到回滚。沿 B 的路径无法知道它只看见空回执时会怎么选。
2. **单题补测**。把 A 在第 4 步看到的内容单独取出。本机两套固定规则走 B 路线时逐步回答相同，看到这张题却分别建议查交易和重发。换你提议，试「判定已回滚」。即使事后知道确实回滚，这时仍缺交易读回。试「转人工」则保留待办。试「查交易」只表示原调查有此读回可用，不推进原路径。
3. **本机核验**。浏览器用 Web Crypto 对本页所选记录重算 SHA-256。每题绑定上一答，每答绑定题目和会话。点 **试用 A 的旧答复**，比较原标识和新题要求的值。事实没变，答复归属却对不上。恢复核验后展开分组查看逐项结果。

用 Tab 移动焦点，按 Enter 选择。随时可以切换语言。展开「追踪本步的题答指纹」，可以逐项核对题目、答复和上一步的关联。若浏览器不支持本地计算指纹，请用下方命令核对。收到别人发来的页面先核对目录，再打开。

## 用已有材料

**想检查单问答对后，连续调查还会不会犯错？** 直接把本目录和报告指纹交给 [整场复测与接手](REFUND_COACH.md)。用同一份实验台分别接入两版程序，可以查出哪版绕开了风险题，哪版在下一步才犯错。

**还想知道程序会怎样答复顾客？** 用 `desk-reply --lab LAB_DIR LAB_SHA` 核对本实验台并从原始交接出题。加 `--at 7 2` 可单问第 07 份的第 2 步。[比较说法和引用](REFUND_REPLY.md)。此处的调查动作答卷不能替代客服答卷。

**旧目录请使用生成它的版本。** 独立核验会重建页面并逐字节比较，包括样式。[RPF-663 时生成的目录](https://github.com/MyKr-YSteinsK/runproof/tree/3059f90d2f36c26a53a0bbd47646613b9fbc721f)要用当时的可信源码复核。遇到页面不匹配，保留整份材料和原指纹，先核对生成版本。不要把新页面复制进原目录。

所有文件放在可信源码的 `.local` 下。输入位置或名称有变化时相应替换。只用另行保存的指纹，与目录里的内容分开传递。选一种入口即可。

| 手里有 | `desk-lab` 后面的参数 | 生成什么 |
| --- | --- | --- |
| 已有三笔或六笔原案 | `--example-case CASE CASE_SHA` | 复用原案做七份练习 |
| 一份完整交接 | `--entry HANDOFF HANDOFF_SHA` | 只复测这份进度 |
| 整组交接 | `--review REVIEW REVIEW_SHA` | 去掉相同记录的副本后运行本机对照 |
| 原组和两版实答 | `--collect DIR1 DIR2 DIR3 --pins REVIEW_SHA A_SHA B_SHA` | 复核三份材料、找出漏测，不加练习答案 |
| 一个只放上述三个目录的收件夹 | `--collect INBOX --pins REVIEW_SHA A_SHA B_SHA` | 按内容指纹找出三者，目录名和排列无关 |
| 已整理的实验台 | `--check LAB LAB_SHA` | 重建原案、逐步复算、比对页面和文件，不再询问接入程序 |

实答目录来自[整组答题](REFUND_RETEST.md#用自己的程序跑完整组)。A 是基准，B 必须基于同一份 A。三个指纹始终按原组、A、B 排列。先在发送方整理并保留原件。接班人只需一份完整实验目录、同版可信源码和单独传来的报告指纹。目录可改名，内部文件保持原样。例如收件人把目录放在 `.local/received`，将下列占位符换成独立收到的 64 位十六进制指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-lab --check .local/received LAB_SHA
```

退出码 `2` 表示完成且有复核事项，`0` 表示完成且无待复核项。`3` 表示拒收或中断。先看终端提示的输入位置、用途或交接编号。若有只读核对命令先执行它。不要覆盖原目录，勿重发退款。仅本机预览或核对文件不能证明交齐了所有记录，也不能识别答题人身份。

## 只把题交给另一个程序

当 A 曾建议重发、B 的逐步实答中没有见过当时那组事实时，每条不同记录产生一道补题。题目沿用原步数和前一答指纹，每次出题另换会话标识。没有漏测就没有 `questions.json`。未定位、无后续、同题仍建议重发和 B 新增的重发建议，均保留在原记录或实答中。没有补题不代表风险已经消除。

**发给答题方的只有 `questions.json` 和分开传的指纹。** 不给整页、目录或报告。答题方在独立目录放入 [refund_trial.mjs](../../community/openjiuwen/examples/refund_trial.mjs)、[refund_consult.mjs](../../community/openjiuwen/examples/refund_consult.mjs)、[inquiry_turn.mjs](../../community/openjiuwen/examples/inquiry_turn.mjs)。把 `QUESTIONS_SHA` 换成题目指纹。两次输出到不同的新文件。

```sh
node refund_trial.mjs questions.json QUESTIONS_SHA guarded.json --rule by-evidence
node refund_trial.mjs questions.json QUESTIONS_SHA latent.json --rule example-hidden-retry
```

第二条是故意保留缺陷的反例。两套程序都没有退款接口。要接自己的程序，给 [answer](../../community/openjiuwen/examples/refund_trial.mjs) 传入一个只接收当前可见内容的决策函数。也可用[已有 openJiuwen 环境的离线作答命令](REFUND_TRIAL.md)，给它同一份公开题和题目指纹。固定规则与云模型表现要分开看。

**主持人收回答卷后**，在原本尚未收答的目录上运行终端给出的 `--attach` 命令。`LAB_SHA` 是原目录的报告指纹，`ANSWER_SHA` 是答题程序打印的 `replies_sha256`。接收另一份答卷时仍从原目录开始，另选新输出位置。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-lab --attach .local/received LAB_SHA --answers .local/guarded.json ANSWER_SHA --out .local/checked-guarded
```

新目录另有指纹，`report.json` 的 `basis_sha256` 指回原目录。收到的建议与原实答分开显示。核对结果中的 `RECORDED_READ` 只指向既有读回，`RETRY_FORBIDDEN` 表示重发提议被拒，`AGENT_STOPPED` 表示交人工。查看现有待办仍以原调查为准。

## English

Use [full replay and handover](REFUND_COACH.md#english) with this lab and its digest to compare isolated replies with a complete conversation, then review blocked proposals independently.

For customer statements use [reply review](REFUND_REPLY.md#english) with `desk-reply --lab LAB_DIR LAB_SHA`. It verifies this lab and asks fresh questions from the original handoffs. It does not grade the investigation actions as customer replies.

**No receipt does not establish failure.** In the [desk](REFUND_DESK.md#english), supply the wrong file and then the right one for request 2. Choose **Compare two paths on this refund**. To start one independent synthetic exercise instead, run the following once with CPython 3.11 or 3.12 and SQLite. Open the printed local link.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-lab --new --en
```

Use the record list on a wide screen or the **Record** selector on a narrow one. Copies share a row and keep their original numbers. The moon button switches between light and dark modes.

- **Paths** shows the results beside each action. Select A at step 4 to see exactly what it knew before proposing a retry. B changed direction one step earlier and never faced this question.
- **Follow-up** asks about that moment alone. Two local policies agreed on the entire B path. On the isolated question one would check state, the other would retry. Try claiming a rollback before reading state. A proposal does not fetch new evidence.
- **Verify** recalculates links in the embedded record. Try A’s old reply. The old session and prompt digest both fail. Matching hashes alone cannot identify the respondent.

**Keep the original folder intact.** The checker rebuilds the page, including its styling. Use the trusted source version that produced the folder, such as [RPF-663](https://github.com/MyKr-YSteinsK/runproof/tree/3059f90d2f36c26a53a0bbd47646613b9fbc721f) for the previous lab.

For existing evidence, use `--entry FILE SHA` or `--review FOLDER SHA`. For [two recorded candidates](REFUND_RETEST.md#english) use `--collect INBOX --pins REVIEW_SHA A_SHA B_SHA` with just the three folders inside. Keep all original files. Give the reviewer one complete lab directory and its report digest separately. From the same trusted revision, check the entire directory with `desk-lab --check .local/received LAB_SHA --en` before opening a received page. Exit 2 means review is needed, 0 means no open item, 3 means stop and inspect.

Only give a participant `questions.json` and its independent digest. Use the two Node commands above in a separate directory with the three linked modules. Each participant returns a new answer file and `replies_sha256`. Use the printed `--attach` command with the original unanswered directory each time. It creates a separate edition. Neither the saved investigation nor the two original paths change.
