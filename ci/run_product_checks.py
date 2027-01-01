"""Run all product suites locally or one independently logged suite per CI checkout."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SUITES = ("python", "browser", "refunds", "refunds_b")


def split_modules(modules):
    # Only the full refund suite has a known private fixture. Leave explicit filters alone.
    refund = "ci.test_refund_case"
    if len(modules) > 1 and modules.count(refund) == 1:
        return [m for m in modules if m != refund], [refund]
    return list(modules), []


def refund_groups(tests):
    """Keep discovery order within each private fixture and assignments stable as tests are added."""
    groups = ([], [])
    seen = set()
    for test in tests:
        if not test.startswith("ci.test_refund_case.RefundCaseTests.test_") or test in seen:
            raise ValueError(f"Unexpected or duplicate refund test: {test}")
        seen.add(test)
        groups[sha256(test.encode()).digest()[0] % len(groups)].append(test)
    if not all(groups):
        raise ValueError("Expected two nonempty refund groups")
    return groups


def refund_commands(prefix, modules):
    if not modules:
        return None, None
    # The workflow starts this file with -I. Discover in the trusted source tree,
    # without running setUpClass or creating any business data in this process.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromNames(modules)
    finally:
        sys.path.pop(0)
    if loader.errors:
        raise RuntimeError("\n".join(loader.errors))

    def names(item):
        if isinstance(item, unittest.TestSuite):
            for child in item:
                yield from names(child)
        else:
            yield item.id()

    groups = refund_groups(names(suite))
    # A separate unittest process builds and verifies its own six-case original.
    # No mutable state, tool replies, files or class cleanups cross processes.
    return tuple([*prefix, *g] for g in groups)


def run_suites(python, browser, browser_env, refunds=None, refunds_b=None):
    results = {}
    with ExitStack() as stack:
        workers = []
        for name, command, env in (("browser", browser, browser_env), ("refunds", refunds, None),
                                   ("refunds_b", refunds_b, None)):
            if command is None:
                continue
            # No stream can block on a full pipe or split another suite's output.
            output = stack.enter_context(tempfile.TemporaryFile())
            proc = stack.enter_context(subprocess.Popen(command, env=env, stdout=output, stderr=subprocess.STDOUT))
            workers.append((name, proc, output))
        try:
            results["python"] = subprocess.call(python)
        finally:
            for name, proc, output in workers:
                results[name] = proc.wait()
                print(f"Product suite log [{name}]", flush=True)
                output.seek(0)
                shutil.copyfileobj(output, sys.stdout.buffer)
                sys.stdout.buffer.flush()
    print("Product exit codes:", *(f"{k}={v}" for k, v in results.items()), flush=True)
    return 1 if any(results.values()) else 0


def browser_environment():
    env = os.environ.copy()
    env["RPF209_PYTHON"] = sys.executable
    for key, program in (("RPF209_BROWSER", "google-chrome"), ("RPF209_PWSH", "pwsh")):
        path = env.get(key) or shutil.which(program)
        if not path:
            raise SystemExit(f"Missing {program} for browser tests.")
        env[key] = path
    return env


def product_commands(modules):
    if not modules:
        raise SystemExit("Specify the product unittest modules.")
    other, refunds = split_modules(modules)
    prefix = [sys.executable, "-B", "-m", "unittest", "-v"]
    commands = refund_commands(prefix, refunds)
    if refunds:
        print("Refund tests per isolated process:", *(len(cmd) - len(prefix) for cmd in commands), flush=True)
    browser = ["node", "--test", "ci/test_rpf209_evidence_handoff.mjs"]
    return dict(zip(SUITES, ([*prefix, *other], browser, *commands), strict=True))


def verify_receipts(head, receipts):
    """Require all four successful workers. Never infer their checkouts from the workflow ref."""
    if not re.fullmatch("[0-9a-f]{40}", head) or receipts != dict.fromkeys(SUITES, head):
        raise ValueError("Incomplete product results or different source revisions")
    print("Verified product checkouts:", *SUITES, head, flush=True)


def main(args):
    if args == ["--verify-receipts"]:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        verify_receipts(head, json.loads(os.environ["PRODUCT_CHECKOUTS"]))
        return 0
    if args[:1] == ["--suite"]:
        modules = args[2:]
        if (len(args) < 3 or args[1] not in SUITES or len(set(modules)) != len(modules)
                or not split_modules(modules)[1]):
            raise SystemExit("Specify a product suite and the complete module list.")
        name = args[1]
        tasks = product_commands(modules)
        print(f"Product suite log [{name}]", flush=True)
        # Stream immediately. A timed-out browser must not hide completed refund tests.
        code = subprocess.call(tasks[name], env=browser_environment() if name == "browser" else None)
        print(f"Product exit codes: {name}={code}", flush=True)
        return int(code != 0)
    tasks = product_commands(args)
    return run_suites(tasks["python"], tasks["browser"], browser_environment(), tasks["refunds"], tasks["refunds_b"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
