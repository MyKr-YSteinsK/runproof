# RunProof evidence in JiuwenSwarm

## Verify a saved Reference Agent request

Download the investigation and the original Witness from the Reference Agent session page. Get both SHA-256 values from a trusted handoff. The local preparation command verifies those files against the current RunProof checkout and checks that they describe the same execution. [Offline verification commands](../../docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)

From the RunProof root in PowerShell, set `$mcpPython` to the absolute path of the verified Python with `mcp==1.30.0`. Set `$file` and `$witness` to the two saved paths and `$anchor` and `$witnessAnchor` to their trusted hashes. Set `$witness` and `$witnessAnchor` to `$null` to prepare while the original Witness is still missing.

```powershell
$prepare = @($file, '--investigation-sha256', $anchor)
if ($null -ne $witness -or $null -ne $witnessAnchor) {
    if (!$witness -or !$witnessAnchor) { throw 'Provide the Witness path and its trusted SHA-256 together' }
    $prepare += @('--witness', $witness, '--witness-sha256', $witnessAnchor)
}
& $mcpPython -B -m integrations.jiuwenswarm.prepare_saved_request @prepare
```

The command takes the request ID from the verified investigation, copies the checked bytes into a fresh directory under `.local/jiuwenswarm-handoff/jiuwenswarm/`, and prints one entry for JiuwenSwarm's `mcp.servers`. A rejected preparation exits 3 with a reason before returning an entry. `WITNESS_PAIR_MISMATCH` means you need the original Witness for this exact investigation session.

Register the entry and call `inspect_saved_request` with `{"request_id":"<original request ID>"}` from its `--request-id` argument. Keep the evidence directory private to the operator. Run preparation again when selecting a different request or replacing the saved report.

| Result | What the saved files show |
| --- | --- |
| `SAVED_EFFECTS_CONFIRMED` | The two pinned files describe the same execution. The saved readbacks contain the expected state and receipts for both effects. |
| `NEEDS_REVIEW` | Check the artifact status, pairing result and `saved_readback` gaps. Preserve the original request and review the missing evidence before any further action. |
| `REQUEST_NOT_AVAILABLE` | Check the original request ID and select its saved investigation in the server configuration. |

`WITNESS_MATCHED` establishes the file pair. The `saved_readback` fields describe the effects at collection time. The original files remain available for independent terminal verification, and `issuer` is `NOT_ESTABLISHED`. For `INVESTIGATION_SOURCE_MISMATCH` or `WITNESS_SOURCE_MISMATCH`, use the Runbook to find the matching local source for the terminal check. [Source matching](../../docs/项目源文件/RUNBOOK.md#从本地-git-候选定位源码)

`task_completion=VERIFIED_BY_ORIGINAL_WITNESS` verifies the original completed execution. A later saved readback can still require manual review. `REQUIRES_SUCCESS_WITNESS` indicates that the recorded completion needs the matching original Witness and its trusted fingerprint.

## Verify a saved ConfigCenter handoff

Download the `RunProof ConfigCenter save handoff v1` file from the investigation page, together with its original intent and any snapshot named in the note. Retain the note's displayed SHA-256 through the trusted handoff. When the sender uses the terminal's `--print-handoff` output, they can get the saved note's hash with `Get-FileHash -LiteralPath $handoff -Algorithm SHA256`. [Get and verify the original files](../../docs/项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

At the RunProof root, set `$mcpPython` to the verified MCP Python, `$handoffAnchor` to the trusted digest of the note, and `$handoff`, `$intent` and `$snapshot` to the file paths. Set `$snapshot` to `$null` when the note has no snapshot.

To compare another snapshot for the same request, set `$additional` to its path and `$additionalAnchor` to its independently retained SHA-256. Set both to `$null` when preparing only the original handoff.

```powershell
$prepare = @($handoff, $intent, '--handoff-sha256', $handoffAnchor)
if ($snapshot) { $prepare += @('--snapshot', $snapshot) }
if ($null -ne $additional -or $null -ne $additionalAnchor) {
    if (!$additional -or !$additionalAnchor) { throw 'Provide the extra snapshot path and its trusted SHA-256 together' }
    $prepare += @('--additional-snapshot', $additional, '--additional-snapshot-sha256', $additionalAnchor)
}
& $mcpPython -B -m integrations.jiuwenswarm.prepare_config_save @prepare
```

Preparation rechecks the note and the original files, saves the checked bytes in a new directory under `.local/jiuwenswarm-handoff/jiuwenswarm/`, and prints one entry for `mcp.servers`. The original request number comes from the checked note. A rejected preparation exits 3 with a reason before returning an entry.

Register the printed entry locally and call `inspect_config_save` with `{"request_id":"<original ConfigCenter request number>"}`. `handoffVerification` reports whether the note and its original files passed the recheck. `status` and `reason` report the evidence for the save. `CONFIRMED_COMMITTED` requires the original receipt and matching history. `NEEDS_REVIEW` with `READBACK_UNAVAILABLE` means the save still needs a trusted readback. The result includes the original and observed versions as decimal strings.

With an extra snapshot, `original` retains the rechecked handoff and `additional` reports the result from the selected snapshot. When `comparable` is true, each section gives its own status, `originalVersion` and `currentVersion`. `currentVersion` refers to the time of that snapshot. The top-level result follows the additional check. If that file becomes unreadable or fails verification after registration, `comparable` is false and `next` is `MANUAL_REVIEW_NO_REPLAY`, with the checked original still available. Each prepared directory can also be checked with the terminal. [Independent terminal check](../../docs/项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

## Review the local registration in Python

Add `--save-entry` to either preparation command to write `entry.json` beside the checked evidence. Read the path from the returned entry's `cwd`. With an installed CPython, set `$entryFile` to that file and `$entrySha256` to a fingerprint obtained from the trusted sender.

```powershell
& $py -B -m integrations.pydantic_ai.review_saved --entry $entryFile --entry-sha256 $entrySha256 --direct --summary en-US
```

The direct check uses the standard library. The summary goes to stderr and the evidence JSON goes to stdout. With newly received original artifacts, run preparation locally to bind the registration to the recipient's directory. [Independent review](../../docs/项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据)

## Triage several saved requests

Prepare each request with `--save-entry` and retain the trusted SHA-256 of each resulting `entry.json`.
From the RunProof root, give the verified MCP Python the paths and hashes for one to eight selected requests.

```powershell
& $mcpPython -B -m integrations.jiuwenswarm.prepare_saved_batch --entry $entryA $pinA --entry $entryB $pinB --save-entry
```

Register the returned entry in `mcp.servers`. Call `inspect_saved_batch` with `{}`.
The tool checks the selected registrations and original files again on every call. Its `cases` array
contains the individual results, and `manual_review` identifies the original requests that need attention.
A replaced registration returns `REJECTED`; prepare a new selection using independently retained hashes.
Use [the direct offline review](../../docs/项目源文件/RUNBOOK.md#批量核对已保存的原请求) to compare results.

For a [received batch evidence directory](../../docs/项目源文件/RUNBOOK.md#整目录交接并再次核验), use its independently retained index hash.

```powershell
& $mcpPython -B -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --save-entry
```

Call the same `inspect_saved_batch` tool with `{}`. It recomputes the batch from the recipient's copy on every call and returns the index and report fingerprints. Keep this copy in place while using the registration.

Before importing the entry, the same MCP Python can launch a temporary local server, discover the tool, and make one read-only verification call.

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.probe_saved_batch $incoming --index-sha256 $indexPin
```

Exit 0 reports a verified batch with no manual queue. Exit 2 reports the requests still needing attention. Exit 3 gives a rejection reason. `BATCH_MCP_SDK_UNAVAILABLE` identifies a missing MCP package for the selected interpreter. `BATCH_MCP_RESULT_MISMATCH` means the tool reply differed from the independent check of the same received evidence. The probe compares the complete results before showing the manual queue.

## Investigate one request across handoffs

An operator can select a single request from a kit containing two to eight handoffs. The MCP client gets a read-only tool called `inspect_handoff_request` with **no arguments**. Each call rechecks the saved files and reports the selected facts, hold reasons and group totals. Other request IDs, raw files, unrelated receipt digests and local paths stay out of the tool result.

With a checked Python that has the MCP SDK, run the following from the project root. In a complete Web archive, use `app/` as the working directory and prefix the practice path with `../source/`.

```powershell
$kit = 'web/src/features/effectwitness/seriesPractice.json'
$kitPin = 'e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d'
$key = 'inspect_config_save:CHECKOUT-71'
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --probe --summary en-US
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --register
```

Check for `verified_connections` of 1 on the probe. Registration creates a separate local `entry.json` and `workswarm.json`, reports their digests and sets `verified_connections` to 0. Keep the original file available. The registration includes machine paths and the selected key. For another request, create another registration with the appropriate key. For real handoffs, obtain the kit fingerprint separately from a trusted channel.

The exercise has conflicting readbacks in batches 1 and 3. Both commands exit 2 with four unresolved requests in the group, even if you select the confirmed request. An invalid kit or unknown key exits 3. To compare the same brief independently, use `python -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit $kit $kitPin --investigate-key $key --agent-brief`. No result authorizes a write or a replay.

To verify the **saved** desktop file, set `$connector` and `$connectorPin` from your retained registration record. Keep `entry.json` with the original registration. Test the saved connector and close and reopen the connection.

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --probe --connector $connector $connectorPin --reconnect --summary en-US
```

Both sessions must agree with the local verifier. Check for `verified_connections` of 2. A rejection after one success reports 1 and withholds the earlier verdict. If the project, interpreter or file moved, check the original evidence and create a separate registration for the new location.

## Check one request across handoffs

Use a verified investigation kit, its separately trusted SHA-256 and the exact request key. The local MCP tool `inspect_handoff_request` takes no arguments. The operator fixes the key before starting the tool. A reply carries one request and the group counts. It grants no permission to retry.

In PowerShell, set `$sdkPy` to the checked Python executable with MCP installed. Set `$kit`, `$kitPin` and `$key` as in the [practice case](../../docs/项目源文件/RUNBOOK.md#核对五路回复). Use fresh paths under `.local`.

```powershell
& $sdkPy -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --probe --save-brief .local/first.json
& $sdkPy -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --register
```

Keep `registration.connector` and `registration.sha256` separately. Registration prepares local files without contacting a desktop client. Keep these paths private. Assign the two saved values to `$connector` and `$connectorPin` before trying the connection again.

```powershell
& $sdkPy -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_series --kit $kit $kitPin --investigate-key $key --probe --connector $connector $connectorPin --reconnect --save-brief .local/reconnected.json
```

A successful reconnect records `verified_connections=2`. Keep the new reply digest in `saved_brief.sha256`. Check the status even when the process exits 2. Other requests may still be on hold. Recheck a changed kit, connector, registration or request before using it. The saved replies from these two commands both report MCP as their source, so check them separately.

## Import a received batch in WorkSwarm Desktop

With the verified MCP interpreter and the received directory still available, generate the desktop connector JSON from the RunProof root.

```powershell
& $mcpPython -B -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --format workswarm-json
```

In WorkSwarm Desktop 0.2.10, open **Extensions → My Extensions → Connectors → Create → Configure a connector** and paste the complete JSON. Save the connector and select **Connect**. The configured tool is `inspect_saved_batch` with an empty object as input.

WorkSwarm's import keeps the command, arguments, and environment. The generated arguments carry the isolated working directory explicitly. The connector checks a saved copy and needs no model provider.

### Check a moved folder and reconnect

Add `--save-entry` when generating the desktop JSON. Keep the resulting `workswarm.json` and its SHA-256 from stderr separately. This file contains local paths. Use it for desktop import and keep `entry.json` for the generic registration. Never place either file inside the received batch.

Run these commands in the current RunProof root with the verified MCP Python. Use the current received directory under `.local` and the original trusted index digest. The saved connector file must also be under `.local`. Use a separate copy if the project moved.

```powershell
$batch = @('--handoff-directory', $incoming, '--index-sha256', $indexPin)
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch @batch --check-connector $connector $connectorPin --summary en-US
```

`CONNECTOR_CURRENT` checks the settings and original evidence offline. It does not test the connection. For `CONNECTOR_STALE`, confirm which folder or interpreter changed. Only after confirming that move, use the same two fingerprints to save a replacement.

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch @batch --rebind-connector $connector $connectorPin --summary en-US
```

For `CONNECTOR_REBUILT`, use the new `connector` and `sha256` values as `$connector` and `$connectorPin` below. The previous file and desktop settings remain unchanged. If a digest or original fails verification, stop and recover the correct files.

```powershell
& $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.probe_saved_batch $incoming --index-sha256 $indexPin --connector $connector $connectorPin --reconnect --summary en-US
```

Expect `verified_connections` to be 2. The second read uses a fresh stdio session and reads the registration and evidence again. Exit 2 preserves the manual queue even after a successful connection. Exit 3 blocks the handoff. Keep writes paused for unresolved cases. A successful probe checks the local tool. Import the replacement into WorkSwarm separately. Use `--summary zh-CN` for Chinese instructions.

## RPF-95 historical samples

For the sample mode, run `python -B -m integrations.jiuwenswarm.mcp_readonly` with the verified Python in a new `.local/rpf-95-jiuwenswarm/<32-hex-owner>` directory. Set `PYTHONPATH` to RunProof and use the same isolated home, cache and temporary paths as above.

The sample tools are `get_capabilities`, `inspect_recorded_experiment` and `verify_witness`. They use fixed source IDs and the RPF-47 and offline Witness verifiers. RPF-46 is a redacted summary. RPF-43 and RPF-44 are separate historical sessions. [Pinned manager and dependency record](../../spikes/rpf-95/rev-2/RESULT.md)

Run `python -B -m unittest -v integrations.jiuwenswarm.tests.test_saved_request` from RunProof with CPython 3.12 for the saved evidence tests. The original stdio tests use the task-owned Python with `mcp==1.30.0` under the historical owner and run from the repository root with `python -B -m unittest discover -s integrations/jiuwenswarm/tests -p 'test_*.py' -v`.
