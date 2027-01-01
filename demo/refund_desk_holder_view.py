"""Terminal-only holder notes. Keep them out of portable HTML, including its embedded data."""

from demo import refund_desk_recovery as recovery

FINDING = {
    "MATCH": ("相符原件已交回", "Matching file supplied"),
    "NO_GRANT": ("没有取件许可", "No grant"),
    "OUTSIDE_GRANT": ("登记位置不在许可内", "Outside the grant"),
    "NO_ENTRY": ("没有相符登记", "No matching entry"),
    "MULTIPLE_COPIES": ("多个位置都匹配", "Several matching locations"),
    "INCOMPLETE_INDEX": ("登记不全", "Incomplete index"),
    "INDEX_INVALID": ("归档登记未通过核对", "Invalid archive index"),
    "WRONG_FILE": ("原件不符", "Wrong file"),
    "FILE_UNAVAILABLE": ("未完整读回原件", "No complete file read"),
    "INPUT_CHANGED": ("取件时无法确认输入稳定", "Input stability not confirmed"),
}
FOLLOW_UP = {
    "NO_GRANT": ("由保管人核对当时的许可，不再索取。", "Ask the holder to check the original permission, not for the file."),
    "OUTSIDE_GRANT": ("请保管人核对许可范围，不扩大范围。", "Check the old grant scope with the holder. Do not widen it."),
    "NO_ENTRY": ("请登记人核对原问题和登记条目。", "Ask the registrar to reconcile the request with the index."),
    "MULTIPLE_COPIES": ("请登记人区分重复登记，不任选一份。", "Ask the registrar to distinguish the copies. Do not pick one."),
    "INCOMPLETE_INDEX": ("请登记人核对缺失的登记项。", "Ask the registrar about missing entries."),
    "INDEX_INVALID": ("请保管人核对归档指纹、来源和登记格式。", "Ask the holder to confirm the deposit digest, source and format."),
    "FILE_UNAVAILABLE": ("保留这次尝试。请保管人核对当时的可用性。", "Keep the attempt on record. Ask the holder about availability."),
    "INPUT_CHANGED": ("请保管人核对当时的版本和留存副本。", "Check versions and preserved copies with the holder."),
    "WRONG_FILE": ("请保管人按原问题核对错件来源。", "Trace the wrong file with the holder using the original question."),
    "MATCH": ("用交回的调查核对后续，仍缺的依据另列。", "Review the returned investigation and any remaining gaps."),
}


def inventory(result, en):
    for key, label in (("present", ("在场", "Present")), ("missing", ("缺少", "Missing"))):
        print(label[en], ", ".join(result[key]) or "—")
    print(("只查了三个文件名。未读内容，取件经过未知。请向保管人核对独立留存的结果指纹，勿再取件。",
           "Only file names checked. Contents unread. Pickup history unknown. Ask for the saved result digest. Do not collect again.")[en])


def review(summary, owner, en):
    def say(zh, english):
        return english if en else zh

    print(say("只读核对保管记录", "Read-only holder check"), "·", say("申请", "Request"),
          f'{summary["turn"]:02}', summary["request"])
    print(f'#{summary["slot"]:02}', owner, say("原问题步骤", "Question step"), summary["step"])
    print(say("与报告相符的输入", "Inputs matching this report"), summary["submitted"],
          "·", say("不同记录", "Distinct records"), summary["distinct"])
    if summary["reconcile_separately"]:
        if len(summary["candidate_stages"]) > 1:
            print(say("记录中的尝试或读回情况不同。", "Records differ on attempts or completed reads."))
        print(say("请保管人逐份核对。不能推断先后或统计为实际访问次数。",
                  "Reconcile each record with the holder. No chronology or physical access count is established."))
    explained = set()
    for row in sorted(summary["records"], key=lambda r: r["inputs"][0]):
        numbers = ", ".join(map(str, row["inputs"]))
        print(say("记录", "Input"), numbers, "·", FINDING[row["reason"]][en])
        print("  " + say("尝试", "Attempts"), row["attempts"], say("完整读回", "Complete reads"), row["reads"],
              "·", say("登记读取", "Index reads"), row["metadata_reads"], say("样例建档", "Sample setup reads"), row["setup_reads"])
        if row["reason"] not in explained:
            print("  " + FOLLOW_UP[row["reason"]][en])
            explained.add(row["reason"])
    print(say("只核对已交来的记录。不能证明实际访问、签发人或记录完整，勿据此再次取件。",
              "Only the supplied records were checked. No proof of physical access, issuer or complete history. Do not collect again."))


def stopped(result, en):
    if "holder_number" in result:
        print(("未通过的保管记录", "Rejected holder input")[en], result["holder_number"])
    if result["next"] == "RECONCILE_HOLDER_LOG":
        if result["reason"] in ("HOLDER_NEEDS_PICKUP", "HOLDER_NO_CHOICE"):
            print(("请核对原取件报告，普通清单和主动来件没有对应取件。", "Check the original pickup report. A shift or voluntary arrival has no pickup.")[en])
        elif result["reason"] in ("HOLDER_READ_ONLY", "HOLDER_NEEDS_CHECK"):
            print(("用 --check 配合最多 12 组 --holder-log，不加取件、输出或 SDK 选项。", "Use --check with up to 12 --holder-log pairs. Omit pickup, output and SDK options.")[en])
        print(("取件经过未核实。请保管人核对原件与另存的两种指纹，勿再次取件。",
               "Pickup history unknown. Check originals and both independent digests with the holder. Do not collect again.")[en])
    for key in ("holder_files", "holder_check"):
        if key in result:
            print(recovery.desk_command(result[key], en))
