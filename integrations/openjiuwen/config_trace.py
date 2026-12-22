"""Private configuration version display for already verified session readbacks."""

import re


def version(record):
    if record is None:
        return None
    # Untrusted version fields may contain arbitrary strings. Only show reference
    # release labels. Preserve integer precision when the consumer is JavaScript.
    release, revision = record.get("release"), record.get("revision")
    return {
        "release": release if isinstance(release, str) and re.fullmatch(r"release-v[0-9]{1,64}", release) else None,
        "revision": str(revision) if type(revision) is int and revision >= 0 else None,
    }


def trace(execution, saved, same_as):
    return {
        "executed": version(execution["config"] if execution else None),
        "saved": version(saved["config"] if saved else None),
        "receipts": [version(r) for r in saved["receipts"]] if saved else None,
        "same_report_as": same_as,
    }


def explain(config, zh):
    def value(item):
        if item is None:
            return "无可用读回" if zh else "Readback unavailable"
        return (item["release"] or "?") + (" · 修订号 " if zh else " · Revision ") + (item["revision"] or "?")

    yield ("执行时 " if zh else "At execution ") + value(config["executed"])
    yield ("调查时 " if zh else "At investigation ") + value(config["saved"])
    if config["receipts"] == []:
        yield "读回中没有收据" if zh else "No receipts in readback"
    for i, item in enumerate(config["receipts"] or [], 1):
        yield (f"收据 #{i} " if zh else f"Receipt #{i} ") + value(item)
    if previous := config["same_report_as"]:
        yield f"调查内容与第 {previous} 份相同" if zh else f"Same report content as observation {previous}"
