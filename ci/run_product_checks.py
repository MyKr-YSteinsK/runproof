"""Run isolated product suites in one checkout and keep each test log intact."""
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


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


def main(modules):
    if not modules:
        raise SystemExit("Specify the product unittest modules.")
    env = os.environ.copy()
    env["RPF209_PYTHON"] = sys.executable
    for key, program in (("RPF209_BROWSER", "google-chrome"), ("RPF209_PWSH", "pwsh")):
        path = env.get(key) or shutil.which(program)
        if not path:
            raise SystemExit(f"Missing {program} for browser tests.")
        env[key] = path
    other, refunds = split_modules(modules)
    prefix = [sys.executable, "-B", "-m", "unittest", "-v"]
    commands = refund_commands(prefix, refunds)
    if refunds:
        print("Refund tests per isolated process:", *(len(cmd) - len(prefix) for cmd in commands), flush=True)
    return run_suites(
        [*prefix, *other],
        ["node", "--test", "ci/test_rpf209_evidence_handoff.mjs"],
        env,
        *commands,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
