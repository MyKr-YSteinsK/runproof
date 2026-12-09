# RunProof evidence in JiuwenSwarm

## Verify a saved Reference Agent request

Download the investigation and the original Witness from the Reference Agent session page. Keep the original request ID and obtain both SHA-256 values from a trusted handoff. The tool checks the saved files against the RunProof source in the checkout running it. [Offline verification commands](../../docs/项目源文件/RUNBOOK.md#核对收到的调查和原凭证)

From the RunProof root in PowerShell, set `$mcpPython` to the absolute path of the verified Python with `mcp==1.30.0`. Set `$file`, `$witness`, `$requestId`, `$anchor` and `$witnessAnchor` to the two file paths, the original request ID and their trusted hashes. Set `$witness` and `$witnessAnchor` to `$null` to inspect a report while the original Witness is still missing. The output is one entry for JiuwenSwarm's `mcp.servers` configuration.

```powershell
$root = (Get-Location).Path
$folder = '.local/jiuwenswarm-handoff/jiuwenswarm/' + [guid]::NewGuid().ToString('N')
$owner = [IO.Directory]::CreateDirectory((Join-Path $root $folder)).FullName
Copy-Item -LiteralPath $file -Destination (Join-Path $owner 'investigation.json')
$startArgs = @('-B', '-m', 'integrations.jiuwenswarm.mcp_readonly', '--request-id', $requestId,
    '--investigation-sha256', $anchor.ToLowerInvariant())
if ($witness -and $witnessAnchor) {
    Copy-Item -LiteralPath $witness -Destination (Join-Path $owner 'witness.json')
    $startArgs += @('--witness-sha256', $witnessAnchor.ToLowerInvariant())
}
$mcpEnv = @{ PYTHONPATH = $root; PYTHONDONTWRITEBYTECODE = '1' }
foreach ($key in @('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME',
        'UV_CACHE_DIR', 'PIP_CACHE_DIR', 'TEMP', 'TMP')) {
    $mcpEnv[$key] = $owner
}
@{ name = 'runproof-saved-request'; enabled = $true; transport = 'stdio'; command = $mcpPython;
    args = $startArgs; cwd = $owner; env = $mcpEnv } | ConvertTo-Json -Depth 4
```

Register the entry and call `inspect_saved_request` with `{"request_id":"<original request ID>"}`. Keep the evidence directory private to the operator. Start a new server configuration when selecting a different request or replacing the saved report.

| Result | What the saved files show |
| --- | --- |
| `SAVED_EFFECTS_CONFIRMED` | The two pinned files describe the same execution. The saved readbacks contain the expected state and receipts for both effects. |
| `NEEDS_REVIEW` | Check the artifact status, pairing result and `saved_readback` gaps. Preserve the original request and review the missing evidence before any further action. |
| `REQUEST_NOT_AVAILABLE` | Check the original request ID and select its saved investigation in the server configuration. |

`WITNESS_MATCHED` establishes the file pair. The `saved_readback` fields describe the effects at collection time. The original files remain available for independent terminal verification, and `issuer` is `NOT_ESTABLISHED`. For `INVESTIGATION_SOURCE_MISMATCH` or `WITNESS_SOURCE_MISMATCH`, use the Runbook to find the matching local source for the terminal check. [Source matching](../../docs/项目源文件/RUNBOOK.md#从本地-git-候选定位源码)

## RPF-95 historical samples

For the sample mode, run `python -B -m integrations.jiuwenswarm.mcp_readonly` with the verified Python in a new `.local/rpf-95-jiuwenswarm/<32-hex-owner>` directory. Set `PYTHONPATH` to RunProof and use the same isolated home, cache and temporary paths as above.

The sample tools are `get_capabilities`, `inspect_recorded_experiment` and `verify_witness`. They use fixed source IDs and the RPF-47 and offline Witness verifiers. RPF-46 is a redacted summary. RPF-43 and RPF-44 are separate historical sessions. [Pinned manager and dependency record](../../spikes/rpf-95/rev-2/RESULT.md)

Run `python -B -m unittest -v integrations.jiuwenswarm.tests.test_saved_request` from RunProof with CPython 3.12 for the saved evidence tests. The original stdio tests use the task-owned Python with `mcp==1.30.0` under the historical owner and run from the repository root with `python -B -m unittest discover -s integrations/jiuwenswarm/tests -p 'test_*.py' -v`.
