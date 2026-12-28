"""Run isolated product suites in one checkout and keep each test log intact."""
from contextlib import ExitStack
import os
import shutil
import subprocess
import sys
import tempfile


def split_modules(modules):
    # The refund suite builds its own case and private copies in its own temporary root.
    # Separate the entire module, never a subset of its shared class fixture.
    refund = "ci.test_refund_case"
    if len(modules) > 1 and modules.count(refund) == 1:
        return [m for m in modules if m != refund], [refund]
    return list(modules), []


def run_suites(python, browser, browser_env, refunds=None):
    results = {}
    with ExitStack() as stack:
        workers = []
        for name, command, env in (("browser", browser, browser_env), ("refunds", refunds, None)):
            if command is None:
                continue
            # Neither stream can block on a full pipe or split another suite's output.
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
    return run_suites(
        [*prefix, *other],
        ["node", "--test", "ci/test_rpf209_evidence_handoff.mjs"],
        env,
        [*prefix, *refunds] if refunds else None,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
