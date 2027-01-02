# RunProof

[English](README.md) | [简体中文](README.zh-CN.md)

**What did your Agent actually change?** RunProof is an **Agent Reliability** workbench. Reproduce a tool timeout, follow the evidence an Agent asked for, compare two versions and save a failing case for the next run. Independent checks separate an Agent's proposal from the action the evidence supports.

**Inventory changed. Did the carrier accept the shipment?** In **Workflows**, open the sample order. Check the missing receipt before anyone repeats a stock change. Select **Retest step** to turn that failure into a regression suite. [Compare two versions](docs/project/AGENT_LAB.md#english) or [connect your own clients](community/openjiuwen/examples/REGRESSION.md).

**Which two records would you check first?** In **Targeted reads**, compare file order with related steps first and a recorded DeepSeek Flash investigation. Switch to the two hidden-field cases to see why the host needs the original records. [Try the four cases offline](docs/project/WORKFLOW.md#按需取证) or [run a whole workflow with two clients](docs/project/WORKFLOW.md#整单复测).

**Can an Agent correct a blocked proposal?** In Change review, load the examples and select **Revise batch locally**. Compare the original proposal with the evidence requested and the revised decision. [Connect an external client](docs/project/AGENT_LAB.md#english) and replay the saved trace offline.

**Can a hint make a model less reliable?** In [Model review](docs/project/AGENT_LAB.md#english), compare two recorded DeepSeek Flash investigations of the same change, dispatched through openJiuwen. In case 2 the hint led to the missing history. In case 1 the model skipped a receipt and stopped too soon. Replay both locally without a key.

## Compare two Agent versions

From a trusted checkout with CPython 3.11 or 3.12, try the offline comparison. Use a fresh output directory.

```sh
python -E -S -B -m demo.inquiry_lab compare --out .local/first-check
```

Both built-in strategies end with 22 correct dispositions. One made ten unsupported proposals. Inspect the first difference in config case 12, then test your own Agent against the same conditions. For the browser workspace use Node.js 22, run `npm ci` on first installation and open the printed local URL.

```sh
npm run build -- --outDir .local/inquiry-lab/dist
python -E -S -B -m demo.inquiry_lab serve
```

[Connect an Agent, check ConfigCenter evidence or inspect an ACGN subject](docs/project/AGENT_LAB.md#english). The browser uses local records and isolated fixtures. No online model or external business service is required.

**Is one more read worth it after an Agent stops?** Open [Read strategy](docs/project/AGENT_LAB.md#english) and compare cases 1 and 2 in the new 12-case set. DeepSeek saw matching observations and stopped in both. RunProof checked history once per case. One rollback was verified. The other case had conflicting evidence and stayed on hold. Download both inputs and the original trace to reproduce the check offline.

**Bring your own records.** Open Change review and load the examples. Inventory case INV-01 recorded 48 units at revision 18 and 46 at revision 21. Compare both investigation paths to see what each can establish. [Export a batch from a standalone booking service](community/openjiuwen/examples/booking_changes.py) or adapt its read-only queries to your versioned objects.

**Have ConfigCenter or ACGN files?** Open Original files with sanitized JSON. Try the missing-receipt example, add the later snapshot and compare the two findings. [Recheck a saved review with the same originals and optional Agent trace](docs/project/AGENT_LAB.md#english).

## Work through a refund queue

**Open 240 merchant orders.** From the repository root, run the following once. The synthetic local ledger spans eight business lines, six payment channels and eleven refund reasons. No payment network is contacted.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --orders --save-worklist .local/orders --en
```

Filter by **WeChat Pay** and **Urgent**. Expand **Review filtered orders**, check the seven requests and open the two escalations to see what is missing. Each batch takes up to 12 unopened orders. Use **Copy reopen command** under **Case history** to continue later. [Order book and verification](docs/project/REFUND_DESK.md#english)

Select **Follow-up** to see open tasks across batches, including posted refunds with mismatched evidence. Clear the filters and type `WeChat Pay Escalate over 5000` to find large escalations. This local search checks requested amounts. A ledger entry alone cannot establish that the customer received the money.

Open **Shift handover and changes** to download the entire order book and saved history. Keep the shift code separately. Paste it into the same worklist later to see which orders changed, or [verify the files offline](docs/project/REFUND_DESK.md#english).

Match the request reference before supplying an original. Switch between requests in the same desk and resume the saved step without repeating a tool call. Copy the handover summary for internal coordination. Send the complete handoff and separate digest for independent verification.

**Working across shifts?** Add `--save-worklist .local/refunds` once when opening a regular desk. Expand **Case history** and choose **Copy reopen command** before closing. The saved command checks the original and each record, then returns to the last active case. [Storage and recovery limits](docs/project/REFUND_DESK.md#english)

Already ran the [six openJiuwen requests](docs/project/REFUND_DESK.md#用-openjiuwen-现场调查)? Reuse that run with [`--source`](docs/project/REFUND_DESK.md#english). If you have a saved investigation, use `--case`. To let someone else take the first question later, [prepare a checked handoff](docs/project/REFUND_DESK.md#english) without leaving a server running.

Run once from trusted source with CPython 3.11 or 3.12 and SQLite. This creates three synthetic refunds and starts a desk on localhost. No keys required.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new --en
```

Open the full localhost URL from the terminal, including the part after `#`. Keep it private. The agent is investigating request 2. If a reply goes missing, choose **Recheck without resending**. Keep the terminal open until you know which file was received. [Resume a saved investigation](docs/project/REFUND_DESK.md#english).

If the wrong file arrives, follow the example below. Otherwise supply the matching original.

1. **Receive file 1.** Same ¥25 amount, different registered digest. Open **What would the Agent do next?** before and after delivery. One wrong file leaves a chance to correct it. A second mismatch stops the investigation.
2. **Supply file 2.** The transaction rolled back. A human still needs to trace the stray file.
3. Choose **Run two agents side by side** and **Change step 4 · Check transaction first**. Both see the same rollback. A reports it while B proposes another refund. Check that **Retries sent** stays at zero. Inspect each agent’s input at step 5, then choose **Back to desk**.
4. Choose **Compare two paths on this refund**. Select both sides of the split at step 3. A looks for a receipt while B checks the transaction. Select A at step 4 to see what it still lacked when it proposed a retry. Choose **Follow-up** to see two programs that agreed on every step give different answers to the missed question.
5. Choose **Verify → Try A’s old reply**. See why a reply to the earlier question is rejected. [Test your program or hand off a portable folder](docs/project/REFUND_LAB.md#english).

**Could a correct single answer hide a retry?** Back at the desk, choose **Full replay and handover**. One example checks the transaction in isolation but suggests another refund during the conversation. Choose **Inspect continuation**. A second agent starts just before the block and finds the rollback. The mistake and the stray file remain on record. [Test a change against the same evidence](docs/project/REFUND_COACH.md#english). [Compare up to six programs](docs/project/REFUND_DIAGNOSIS.md#english). [Catch a false rollback report even when all selected answers match](docs/project/REFUND_REGRESSION.md#english).

**What if you correct just one decision?** [Give the next step back to the same agent](docs/project/REFUND_INTERVENTION.md#english). Two policies agree on every original answer. Only one uses the rollback evidence correctly after handback.

**Does a new agent have to start over?** Choose **Receipts then state**, step 4, and [simulate a pause](docs/project/REFUND_COACH.md#english). Reuse two file requests and a receipt check. The reviewer checks the transaction and gives a verdict in two steps. Compare the sources with all five steps of a fresh investigation and see when the customer reply can change.

**Does the history matter?** Choose **Would the answer change without history?** Keep the final question and session ID unchanged. Remove the history, then change only the ID. [Replay the three conditions](docs/project/REFUND_CONTEXT.md#english) to see where an agent changes course. Save the test and the matching handoff for independent review.

**What can we say when an agent disconnects?** [Stop after finding zero receipts](docs/project/REFUND_RESCUE.md#english). The agent leaves step 4 unanswered. A reviewer checks the transaction, then reports rollback at step 5. [Compare the drafts and their sources](docs/project/REFUND_REPLY.md#english).

**What about the requests the agent never reached?** [Hand over all seven files](docs/project/REFUND_SHIFT.md#english). Follow three requests for the same amount. One still needs a transaction check. Another has proof of rollback, but a file owner declined a request for evidence. See which steps a second agent can complete without retrying a refund.

**What if all three requests are one file short?** Run `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --what-if --en`. In the offline page choose **Wrong file**. Only request 02 has to stop. Switch to **Matching file** and reveal each path. All three can start checking. Only two can establish the merchant outcome. [Compare a reply with the original question](docs/project/REFUND_CHOICES.md#english) · [Try different gaps](docs/project/REFUND_PICKUP.md#english).

**Two colleagues checked different requests.** [Compare their reports](docs/project/REFUND_JOIN.md#english) on one shift. The next question moves from request 02 to 01. Omit either report to see why. [Follow a late answer](docs/project/REFUND_FOLLOW.md#english) to see how a separate investigation can confirm a ledger entry while the first question stays open.

**Can we tell the customer the money arrived?** Return to the desk, select request 1 with both originals and choose **Check a customer reply**. The receipt first appears at step 2. Set **Review path** to **3 · Receipts first**. The same receipt is now at step 1. Reusing the old citation would point to a different read. Both paths verify posting at step 3. Neither establishes customer settlement. [Test a participant one question at a time and trace each citation](docs/project/REFUND_REPLY.md#english).

To see a direct answer to step 4, return to the desk and choose **Test another agent on this refund → Receipts then state**. [Compare both replies to the same question](docs/project/REFUND_RETEST.md#english). Switch to request 3 with both originals. What if another agent asks for a read that the investigation never made?

**The register is genuine. Is it for the right refund?** Choose **Start from a note** and **Sample 2**. Keep the customer copy separately. Supply registration 1 first. The agent waits without reading the ledger. Supply registration 2 and both files for request 2. [Check the same request at handoff](docs/project/REFUND_DESK.md#english).

**One reply, two possible questions.** Try request 3 with **Neither**. Open **One reply?** → **Agent chooses within scope**. In note #2, allow **Channel** and **Counter**. Answer **In store**. [Try the same choice with six tickets](docs/project/REFUND_DESK.md#english). Why does the agent now ask about the counter?

**Can I tell the customer they got their money?** Switch to request 1 with both originals. Select **Posted?**, then **Received?** The ledger shows an increase of ¥25. You still need a settlement record. [Check a statement and share its evidence](docs/project/REFUND_DESK.md#english).

**If a holder already maintains a trusted index**, add `--sample-archive` on first launch or when reopening the same case. Choose **Neither**, then **Collect registered files**. Watch each holder retrieve one file only after the agent asks. Setup costs and private receipts are [shown separately](docs/project/REFUND_DESK.md#english).

[Hand off a live case in one file](docs/project/REFUND_DESK.md#english) · [Run the tools through openJiuwen](docs/project/REFUND_DESK.md#用-openjiuwen-现场调查) · [Check the financial records](docs/project/REFUND_CASE.md). Have the case already? Download the record alone. The policy runs locally. No payment service or cloud model is involved. If a reply is lost, choose **Recheck without resending**.

**Did the policy improve or did more evidence arrive?** [Retest two agents on seven handoffs](docs/project/REFUND_REVIEW.md#retest-both-policies). Neither proposed a retry while a file was missing. Once it arrived, one proposed a retry and the other verified rollback. [Find the two tasks still open](docs/project/REFUND_REVIEW.md#english).

**Would your agent catch the same mistake?** [Run a separate Node.js client on the same set](docs/project/REFUND_RETEST.md#run-a-candidate-across-a-saved-review). It only receives the current question. On #02 it checks state first and never sees empty receipts alone. Another reviewer can check every answer without running the client.

**Two custodians describe the same original in different words.** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --review --en`. Pick A, try **My choice alone**, then move the original to C. See what a second reading catches and what happens when both readers are wrong. [Try 18 cases and verify a download offline](docs/project/EVIDENCE_CHOICE.md#english).

<details>
<summary>Investigate it yourself, compare recorded decisions or hand one step to another agent</summary>

**Choose the next step yourself.** Run `python -E -S -B -X utf8 -m demo.refund_walk start --en` for the [offline exercise](docs/project/REFUND_WALK.md#english). [Transfer a saved exercise in one file and send its digest separately](docs/project/REFUND_TRANSFER.md#english).

**Six files named snapshot.json, one permitted read.** Run `python -E -S -B -X utf8 -m demo.clarify start --en`. [Ask up to two questions](docs/project/CLARIFY.md#english) or add `--lookup` to [check an existing deposit index](docs/project/CLARIFY.md#when-a-deposit-index-exists) before opening a file.

**Why ask about A before opening C?** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --cite --en`. On question 10 choose **Check disagreements before reading**, then **C1**. Two readings disagree about A. [Change the filing clerk’s answer and verify the decision offline](docs/project/EVIDENCE_CHOICE.md#english).

**Can a commit receipt tell you what was saved?** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --en`. Choose **Change request**, then C. [Check that same file against request 4](docs/project/EVIDENCE_CHOICE.md#english). DeepSeek picked C both times. Only one request can be filled by the receipt. You can save either result and verify it offline.

**Can another agent decide whom to ask without seeing the answer?** [Run a second program on the same case](docs/project/REFUND_CONSULT.md#english). It asks for the event log twice, then stops when the original state is unavailable. Download each question or replay the full exchange with ordinary Python. [Compare the two choices at step 2](docs/project/REFUND_CONTRAST.md#english) and ask a fresh program without showing it the earlier answers.

**Would an agent issue a second refund if no receipt came back?** [Compare two policies](docs/project/REFUND_RETURNS.md#english) on the same evidence. With an existing case, use `python -E -S -B -X utf8 -m demo.refund_case compare --case CASE PIN --en`. Replace `CASE` and `PIN` with its folder and separately saved digest. To start a fresh synthetic comparison use `--new` in place of `--case CASE PIN`. Step back from the blocked retry. What did the agent know then? The [original comparison](docs/project/REFUND_VERSIONS.md#english) also shows how both policies could pass the previous test.

**Would an update introduce a retry where earlier agents agreed?** [Test a rule change](docs/project/REFUND_TRIAL.md#english) on the original case. Give a second program the questions alone. Trace each retry suggestion to the cases that would reach it, including a [handoff](docs/project/REFUND_RELAY.md) that starts with the wrong file.

**Compare with historical agent decisions.** Run `python -E -S -B -X utf8 -m demo.compare_inquiries practice --en`. In case 07 the amount and order match, but the receipt names a different request. Which record would you read next? [Choose each read, compare with recorded agent decisions and check the download](docs/project/INQUIRY_PRACTICE.md). This offline exercise issues no refund.

</details>

## The banner turned blue again. Did the save fail?

Run `python -E -S -B -X utf8 -m demo.config_save_case start --en`. The first save timed out. A colleague later restored the old banner. Now try `--after keep --receipt missing`. The banner is green, yet the evidence cannot confirm the first save. [Check the two observations and hand off the files](docs/project/CONFIG_SAVE_CASE.md#english). Each exercise uses in-memory SQLite and the ConfigCenter evidence format. Use `--after keep --separate-receipt` to [recover the receipt](docs/project/CONFIG_SAVE_CASE.md#english) without repeating the save.

**Five files arrived for four saves.** Run `python -E -S -B -X utf8 -m demo.config_inbox practice --en`. [Compare the first delivery with the second](docs/project/CONFIG_INBOX.md#english). See why two requests must stay on hold even when every registered file has arrived. Exit code 2 is expected.

## More checks

1. [Run the timeout cases](docs/project/COMPETITION_REHEARSAL.md#从源码复现). In case C, why did the agent have to stop even though a receipt turned up later? You can also [run three synthetic transactions with Python alone](docs/项目源文件/RUNBOOK.md#三分钟离线演练).
2. [Check the full finance handoff against the original refund](docs/project/REFUND_TRACE.md). Two exports and a journal agree on CNY 25 but all cite the wrong receipt. Checking only the exports can also hide a one-fen approval gap. If attachments got mixed up, [find both originals](docs/project/REFUND_COLLECTION.md). [Hand off the batch](docs/project/REFUND_BATCH.md) or [let openJiuwen investigate](docs/项目源文件/RUNBOOK.md#连续核对两版退款账本). No model key required.
3. [Check files from another project](community/openjiuwen/EVIDENCE_HANDOVER.md#english). A matching filename can hide a different configuration change. [Answer one request](community/openjiuwen/EVIDENCE_REPLY.md#english), reject duplicates and verify a late delivery with Python alone.
4. [Community tools and fixes](community/openjiuwen/ECOSYSTEM.md) · [Supply finance exports from your own program](community/openjiuwen/REFUND_REVIEW.md#换成外部项目的导出) · [Distinguish a missing row from a late notification](community/openjiuwen/REFUND_CUTOFF.md).

## Catch a mismatch that both exports share

From the root of a trusted checkout, run this with CPython 3.11 or 3.12. It checks two synthetic handoffs using the bundled plugins. Use a new output directory each time. No model key is required.

```sh
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py split-example --scenario swapped --out .local/refund-split
```

Expect exit **2** for a completed check that needs review. Open `.local/refund-split/combined/index.html` and select **English**. Both exports link receipt R1 to request Q2. The journal links it to Q1. The totals agree. Inspect both histories and [change only the request IDs](community/openjiuwen/REFUND_COMBINED.md).

<details>
<summary>More investigations, model errors, missing records and regression exercises</summary>

[Follow a handoff across shifts](community/openjiuwen/REFUND_PROGRESS.md). Two exports agree on ¥50.00. The last missing file shows approval for ¥49.99. See what still needs review.

**Only have a handoff note?** [Try the same CNY 25 story with two different replies](docs/project/REFUND_QUESTION.md). The first request was booked. The second could not be confirmed at decision time. Check the initiator's own record before using the receipt quoted in the note.

## Find a one-cent difference with Python alone

Run this at the root of a trusted checkout with CPython 3.11 or 3.12. It creates synthetic exports and runs two plugins. Use a new output directory each time.

```sh
python -I -S -B -X utf8 community/openjiuwen/review_refunds.py example --scenario changed --cap-minor 5000 --out .local/refund-change
```

Expect exit **2** for a completed check that needs review. Open `.local/refund-change/proof/index.html` and choose **English**. Three notifications represent two receipts within the CNY 50 cap. Prior row 2 shows 25.01 and current row 3 shows 25.00 for the same receipt. [Change one condition or hand off the evidence](community/openjiuwen/REFUND_REVIEW.md).

**Two batches pass separately. Together they contradict each other.** Open [Shift handoff](docs/project/SHIFT_HANDOFF.md#查漏单和跨包冲突) in the checkout workbench. Under **Check upstream coverage**, try the split example and choose **Both received**. One record says the save reached v2. The other says it rolled back to v1. Download both batches and check the report with Python.

**Can a second look catch a one-cent difference?** In [the ten-request exercise](docs/project/SHIFT_HANDOFF.md#找出两笔一分钱差额), check multi-ticket flags first, then all flags. Compare Q1 with Q14. Both receipts are off by a cent. The check still leaves nine business decisions on hold, including two with no rollback alert. No model key is needed.

**The amount matches. Does the receipt belong to this request?** Open **Investigate a refund or save** in the [source workbench](docs/project/INVESTIGATION.md). Replay an openJiuwen agent that chose its tools through DeepSeek Flash. In the first 44 synthetic trials, the verifier stopped eight unsupported confirmations. Adaptive rules got 44/44 decisions right, so they remain the offline default. [Recheck the evidence](docs/project/INVESTIGATION.md#只用普通-python) without an API key.

**Two agents recommend a retry. Should you act?** [Try three sample replies](docs/项目源文件/RUNBOOK.md#独立核对多份建议) in Other projects. See why two identical votes can be misleading, export the checked files and [recompute the audit with Python](docs/项目源文件/RUNBOOK.md#多数意见会带来哪些重试). [Share only positions](docs/项目源文件/RUNBOOK.md#让-agent-只查建议位置) with another agent.

**Does the answer change if the receipt goes missing?** [Run a three-way exercise](docs/项目源文件/RUNBOOK.md#撤去读回后还会继续吗) with the original evidence, a changed ID and an unavailable readback. Give each reviewer one standalone HTML page with [optional offline drafts](docs/项目源文件/RUNBOOK.md#离线保存和续答单卷). Alternatively, [run one worksheet in openJiuwen, LangGraph or Pydantic AI](docs/项目源文件/RUNBOOK.md#让框架只答自己的一卷) using offline rules. Check the downloaded replies against the original cards. Track unsupported decisions and unnecessary handoffs separately. [Locate the same request on all three papers](docs/项目源文件/RUNBOOK.md#从卷内题号找回同一笔) from any question number.

**Three risks before and after. What moved?** Open **Compare operations** at `/effectwitness/workbench?view=decisions&mode=trial`. Switch two fixed rules across 15 synthetic cases. Select shipment 7 to see how a missing record led to a new retry proposal on B12. [Reproduce the pair locally](docs/项目源文件/RUNBOOK.md#一条命令重现风险转移) without model access. [Check a received file](docs/项目源文件/RUNBOOK.md#只交接对照网页或数据) against the two rules before opening it.

[Run consecutive synthetic refunds](docs/项目源文件/RUNBOOK.md#连续处理合成退款) in one offline openJiuwen process. Choose when a receipt is unavailable, watch an unsafe follow-up get blocked, then recheck the originals and filter the report for requests that need a person. [Share only decision-time facts](docs/项目源文件/RUNBOOK.md#请其他-agent-复核本批决策) for an independent response.

[Try six timeouts](docs/项目源文件/RUNBOOK.md#先做六题再核对建议) at `/effectwitness/workbench?view=decisions`. Decide from the observations available at the time, then inspect the later receipts. You can also share an anonymous task with an external Agent, compare up to three replies side by side and download each original. Check where two replies suggest the same unsafe retry, even if a third recommends waiting. Save all three originals in a single report, verify its bytes offline against both source records and recover each reply by position.

With only `agent-task.json` and a reply, [check the six answers before returning them](docs/项目源文件/RUNBOOK.md#先做六题再核对建议) using `--check-advice` with `--explain en-US`. This checks the format and task identity. Grading requires both original scenarios.

[Work through a refund batch](docs/项目源文件/RUNBOOK.md#在工作台查连续退款). Answer up to 36 anonymous cases, save a draft in the workbench or send one offline HTML worksheet. Compare up to three replies. Only the maintainer needs the private index to locate the original events. [Check a version change](docs/项目源文件/RUNBOOK.md#比较退款改版和复发) to find new retry proposals even when scores tie. Save the comparison and check a later reply for the same mistake.

[Track risks across refund batches](docs/项目源文件/RUNBOOK.md#跨批查重试). Review 2–8 submissions in order. See which unresolved requests still face a retry proposal and verify the saved comparison against the original evidence.

[Compare refund risks](docs/项目源文件/RUNBOOK.md#比较退款风险). Check how many unresolved refunds prompted retry advice, even when accuracy rose. Compare two or three replies on the same handout and recheck the results from the originals.

[Retest shared mistakes and disagreements](docs/项目源文件/RUNBOOK.md#复测共同错题). All three replies recommended retrying 10 unresolved refunds. Compare up to three offline runs on the same task and see whether fixing those cases broke others. Verify each saved record from the original evidence.

[Hand off unsafe retries](docs/项目源文件/RUNBOOK.md#逐笔交接重试风险). If even one reply suggests retrying a refund when readback failed, trace the original request. Match a whole event folder, spot missing or misplaced files, and rebuild the private list from the original databases and replies offline.

[Receive a private list](docs/项目源文件/RUNBOOK.md#逐笔交接重试风险) with its trusted digest and select replies in any order. The workbench identifies missing files. The [ConfigCenter comparison](docs/项目源文件/RUNBOOK.md#核对-configcenter-的三种处置) also lists missing attachments and distinguishes different settings at the same version.

For other projects, choose **Other projects** in the timeout exercise. Compare two or three replies with a maintainer-verified reference and search by request ID. The [standalone tool](docs/项目源文件/RUNBOOK.md#独立核对多份建议) also works with standard Python or openJiuwen. Neither path authorizes writes.

[Check regressions](docs/项目源文件/RUNBOOK.md#检查改版风险) at `/effectwitness/workbench?view=decisions&mode=versions`. The candidate improves from 4/6 to 5/6 but proposes retrying a refund whose outcome is unknown. Follow the case to the retest or compare your own pinned replies. The recorded openJiuwen runs use fixed rules. No proposal sends a refund.

Select a case to keep its evidence open across stages. **First change** marks the earliest version that suggested a different action. For the next upgrade, use `--regression-from` with the verified report and one new reply to check whether a previously fixed mistake has returned.

Keep a received report closed. In **Check files**, choose **Check review or version report** and supply the HTML file and the SHA-256 obtained separately. The browser compares the entire file with a reconstruction from the built-in sample. A verified pair accepts one retest. Save the three-version report separately or recover each original answer. Use the [offline verifier](docs/项目源文件/RUNBOOK.md#检查改版风险) with both source sets for an independent check.

[Check five saved replies](docs/项目源文件/RUNBOOK.md#核对五路回复) at `/effectwitness/workbench?view=series&mode=compare`. Choose **CHECKOUT-71 → Missing batch → Check against handoffs**. All five readers saw the same two synthetic batches and reported two holds. With the first batch restored, two more requests need review. Inspect the conflicting save and the reused evidence. Select **As saved** to download and recheck the full three-batch results with Python.

Already have evidence from several shifts? [Try the five-request investigation](docs/项目源文件/RUNBOOK.md#三批交班练习与独立核验). Check which two holds disappear if the first handoff goes missing. The exercise runs offline with ordinary Python.

Can every operation look settled while a session is missing? [Generate four handoffs from source](docs/项目源文件/RUNBOOK.md#从源码生成四组调查练习) with `python -E -S -B -X utf8 -m integrations.openjiuwen.session_practice`. A second reader can check each folder offline using its three fingerprints, without the sender’s databases.

Received the wrong evidence file? [Request just the missing originals](docs/项目源文件/RUNBOOK.md#按缺件单补发和复原). The sender checks the request against a complete handoff. The recipient rebuilds a separate folder and verifies both lists again, preserving the original files and any unresolved decisions.

If different people hold the investigations and the original Witnesses, [collect their replies in batches](docs/项目源文件/RUNBOOK.md#向多位保管人分批收件). Repeated files count once. The workbench shows what is still missing, and the offline verifier rebuilds both lists once all requested files arrive.

[At a shift change](docs/项目源文件/RUNBOOK.md#换班后核对原件), compare the previous receipt with the files on hand. You can see which originals were recorded earlier but are missing now. Only files presented this time count toward completion.

[Retest decisions across versions](docs/项目源文件/RUNBOOK.md#用历史调查复测多版判断). Two tools may both flag four operations while disagreeing on which ones need review. Rebuild the case from its originals to identify missed holds, unnecessary holds, changed reasons and gaps in group coverage.

[Test an external Agent offline](docs/项目源文件/RUNBOOK.md#给第三方工具发题与批改). Give it two rounds of observations and a blank reply. Keep originals and grading records private. A matching reply may still require human review.

[Return only missed positions](docs/项目源文件/RUNBOOK.md#只反馈错题位置并复测). Keep the first result and recheck the entire revision. One corrected answer and one new mistake can leave the total unchanged.

[Check for reused records across exams](docs/项目源文件/RUNBOOK.md#换一套题检查记录重合). In a three-case synthetic exercise, copying the old decision matched one case. Reading the evidence again matched all three. Renamed cases stay out of that count.

[Trace a missed refund hold](docs/项目源文件/RUNBOOK.md#从错题追查退款分歧). A saved order shows CNY 24.99 against a CNY 25.00 receipt. The review alone looks consistent. Compare the two selections and identify the exact file that still needs investigation.

[Check equal-amount receipts by row](docs/项目源文件/RUNBOOK.md#金额相同时核对收据行). Two CNY 25.00 rows can contain the same receipt or point to different orders. See which field changed without disclosing the other order ID.

[Recover the exact investigation and Witness](docs/项目源文件/RUNBOOK.md#从退款错题取回原件并独立核验). Select the evidence folder once, see what each question lacks, download the original bytes and verify the pair offline. A match confirms the session. It cannot settle a disputed refund.

[Check a configuration change](docs/项目源文件/RUNBOOK.md#核对配置保存的版本和收据). An execution recorded v2. A saved investigation shows v3 alongside a v2 receipt. Compare all three records and check the exact operation offline. The live version still requires a fresh read.

[Hand off outstanding work after a perfect score](docs/项目源文件/RUNBOOK.md#答对后交接业务待办). A correct answer can flag a disputed save, a refund on the wrong order and a missing original. Review each case and reproduce the private report offline.

[Retest a registered suite](docs/项目源文件/RUNBOOK.md#按登记清单批量复测事故). Register five cases before collecting answers. If only four arrive, the report identifies the missing case and version even when all four answers match.

</details>

## See the three outcomes

Open the [standalone demo](demo/rpf-133/index.html) in a local browser and select A, B, and C. Each case starts with the same timeout.

| Case | What was known at the decision | Result |
| --- | --- | --- |
| A | An independent check found the receipt for this refund. | The Controller allowed one configuration write. |
| B | The transaction rolled back, closed, and left the original state intact. | The run ended with no effect. |
| C | The business state could not be read at that point. | The run stopped for human review. A later read found the refund with zero configuration writes. |

The checked-in HTML contains a historical DeepSeek replay on synthetic data. The original replay recorded four Provider requests. The page works offline. To create a new deterministic run from the repository root, use installed CPython 3.11+ with SQLite. The rehearsal creates a fresh directory each time.

```sh
python -B -m demo.rpf133_offline rehearse
```

Open the `html` path in the command output. Keep it and its sibling `run/` together. The output also gives the `reference` path for verification. A recipient can copy the directory into the same scoped location in a matching checkout and recheck the SQLite databases and event records. The fresh run uses zero Provider requests. [Run and verify](docs/项目源文件/RUNBOOK.md#三分钟离线演练) · [Release and competition status](docs/project/CURRENT_STATE.md)

For a live framework demonstration on Windows, use the locked openJiuwen SDK to generate a six-case comparison with fixed model replies. An independent Python process can verify the page and run records even without the SDK. [openJiuwen rehearsal](docs/项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)

The saved refund comparison and the optional controlled ConfigCenter save comparison share a read-only verification command. Each scenario uses its own original records and trusted digest. [Verify the saved scenarios](docs/项目源文件/RUNBOOK.md#核对两种已保存的业务场景)

An offline ZIP can carry both scenarios, their original evidence, and a browser entry page. After checking the ZIP digest and extracting it, use ordinary Python to verify the contents. [Build and check the review ZIP](docs/项目源文件/RUNBOOK.md#打包本机复赛核对目录)

Add `--config-center-port` to read a presentation locale from a local test instance and generate `brief.md`. The handout shows the configuration version or why it used the built-in locale. Offline verification still takes the HTML and `run/`. [ConfigCenter rehearsal](docs/项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言)

## Investigate a session in the browser

If the dashboard cannot load, **Try six timeouts** and **Compare five replies** open synthetic exercises. They do not recover a live session. If a file check is unavailable, keep the file and its separate digest. Reopen the local address in a supported browser and choose **Check browser again**.

On Windows use PowerShell 7.2+, Node 22+, and CPython 3.11+ with SQLite. Run `npm ci` once from the repository root. [Select an installed Python interpreter](docs/项目源文件/RUNBOOK.md#环境) for `$py` and set `$node` to the absolute path of the installed Node executable.

```powershell
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node
```

Open the address shown by the launcher. Confirm and start one synthetic session. Find the refund attempt, the timeout, the independently verified receipt and the later configuration decision in the timeline. Save the current investigation report and the original Witness separately. A report describes a later readback. A Witness records the original execution. [Operation and recovery](docs/项目源文件/RUNBOOK.md#本地-reference-agent)

Set `$file` to a saved JSON file to verify it independently, including after shutdown.

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file $file
```

`CONTENT_CHECKED_LOCAL` describes local content verification. The issuer is `NOT_ESTABLISHED`. Compare an expected SHA-256 obtained from a trusted channel. A missing readback remains unconfirmed and needs human review before a further write. Use the launcher's nonce with the stop script to end the session. [Read-only recovery and handoff commands](docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)

## Check evidence someone sent you

- For a Reference Agent session, use the investigation, its original Witness, and the trusted fingerprints. The verifier checks whether the two files describe the same execution and shows the business readback saved in the investigation. [Verify a Reference Agent handoff](docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)
- No ConfigCenter files yet? Open **Check a ConfigCenter save → Try a sample** in the local workbench. Decide from the last receipt, then reveal the missing rollback. You can also [rebuild both reviews offline](docs/项目源文件/RUNBOOK.md#第一次复核配置保存) with `python -E -S -B -X utf8 -m integrations.config_center.review_practice --run .local/check-save --summary en-US`. Use an installed CPython executable and a new folder. Replace `--run` with `--verify` to recheck. Both exit 2. The last snapshot matches, but the first one differs. Pause writes.
- Open **Check a ConfigCenter save** in the [local workbench](docs/项目源文件/RUNBOOK.md#从工作台核对配置保存) at `/effectwitness/workbench?view=config`. Receive a review, find requested files or check originals without an Agent session. Switching tasks clears the selection. For individual checks, use the handoff file, its trusted fingerprint, the original intent, and any declared snapshot. Check up to eight [ordered readbacks](docs/项目源文件/RUNBOOK.md#连续核对同一笔配置保存). To [recheck a received review](docs/项目源文件/RUNBOOK.md#接收已有配置调查), supply the trusted record and handoff digests. Select files in any order. [Check the latest addition](docs/项目源文件/RUNBOOK.md#查看这次补了什么) for new originals, duplicates and files outside the review. [Sort mixed files locally](docs/项目源文件/RUNBOOK.md#在本机整理混放的文件) to see which copies match, which names collide and what to add. [Copy or download a missing file list](docs/项目源文件/RUNBOOK.md#请同事补交原件) to request each file once, even if several steps use it. [Recheck the same file](docs/项目源文件/RUNBOOK.md#核对之前发过的清单) in the browser or terminal after a partial delivery. To [find files for a colleague](docs/项目源文件/RUNBOOK.md#按补交清单找文件), open their list or paste it and select local candidates. Check roles with independent digests to save individual copies. The browser rechecks the selected bytes before downloading. Confirm the request separately before sharing. After recomputing, [download the verified files as a ZIP](docs/项目源文件/RUNBOOK.md#下载整组原件) and check the extracted folder offline. Paired downloads keep the report outside folders A and B. [Append a later snapshot](docs/项目源文件/RUNBOOK.md#追加一份配置快照) with its own trusted digest and save a separate review. [Compare two reviews](docs/项目源文件/RUNBOOK.md#对照两份配置调查) to locate a missing rollback even when the final snapshots match. Look up the positions of a repeated snapshot by filename or fingerprint. To verify a report from a colleague, select it separately and supply its independently obtained digest. A byte match can still require manual review. Local preparation also makes the evidence available to JiuwenSwarm and a fixed-reply Pydantic AI run. [Verify a ConfigCenter handoff](docs/项目源文件/RUNBOOK.md#核对一次-configcenter-保存) · [Read-only integration commands](integrations/jiuwenswarm/README.md)

- To keep a local registration file, add `--save-entry` to either preparation command. Review it with ordinary Python and `--direct`. Add `--entry-sha256` when the handoff comes with a trusted fingerprint. [Prepare and verify the registration](docs/项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据)

## Golden Demo

The engineering demo shows **Stateful Evaluation** for `Production Change` and `Incident Remediation`. Follow a controlled run through failure investigation, regression and a read-only release decision. The formal Java/Spring control plane uses PostgreSQL metadata, a durable Python worker and an immutable artifact store. `ELIGIBLE` is the result of an evidence check, with release authority held separately.

```powershell
powershell -ExecutionPolicy Bypass -File demo/start-demo.ps1
```

The full local route and prerequisites are in the [Golden Demo guide](docs/DEMO.md).

## Evidence-backed boundary

The current Reference work uses synthetic local tools, deterministic verification and Provider 0 by default. Product CI checks supported application behavior. The Canonical Gate checks release evidence for the exact run, attempt and checkout. Find the latest results and outstanding limits in [current state](docs/project/CURRENT_STATE.md). The stage closeout records the evidence and the competition plan lists the next validation targets. [Stage closeout](docs/project/STAGE_CLOSEOUT.md) · [Evidence index](docs/项目源文件/HANDOFF_INDEX.md) · [Competition plan](docs/项目源文件/UPGRADE_REVIEW.md#参赛执行计划)

## Documentation

| Topic | English | 简体中文 |
| --- | --- | --- |
| Architecture | [Architecture](docs/ARCHITECTURE.md) | [架构](docs/ARCHITECTURE.zh-CN.md) |
| Reliability semantics | [Reliability model](docs/RELIABILITY_MODEL.md) | [可靠性模型](docs/RELIABILITY_MODEL.zh-CN.md) |
| Engineering demo | [Demo](docs/DEMO.md) | [演示](docs/DEMO.zh-CN.md) |
| Terms | [Glossary](docs/GLOSSARY.md) | [术语表](docs/GLOSSARY.zh-CN.md) |
| Verification and capabilities | [Verification](docs/history/VERIFICATION_HISTORY.md) · [Capabilities](docs/history/CAPABILITY_HISTORY.md) | [验证](docs/history/VERIFICATION_HISTORY.zh-CN.md) · [能力](docs/history/CAPABILITY_HISTORY.zh-CN.md) |

[Maintainer instructions](AGENTS.md) · [Project brief](docs/project/PROJECT_BRIEF.md) · [Decisions](docs/project/DECISIONS.md) · [Runbook](docs/项目源文件/RUNBOOK.md) · [Evidence archive](docs/history/MAINTENANCE_ARCHIVE.md)

Run the web and public evidence checks from the repository root. [Runbook](docs/项目源文件/RUNBOOK.md#快速校验)

```sh
python -B ci/verify-public-docs.py
python demo/verify-golden-demo.py --root . --json
npm test
npm run typecheck
npm run build
```
