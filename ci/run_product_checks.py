"""Run the two longest, isolated product suites in the same checkout."""
import os
import shutil
import subprocess
import sys
import tempfile


def run_suites(python, browser, browser_env):
    # Keep TAP output intact. Combined live streams can split a unittest result
    # across multiple lines, and a browser pipe can fill before Python finishes.
    with tempfile.TemporaryFile() as tap:
        with subprocess.Popen(browser, env=browser_env, stdout=tap, stderr=subprocess.STDOUT) as handoff:
            try:
                tests = subprocess.call(python)
            finally:
                page = handoff.wait()
                tap.seek(0)
                shutil.copyfileobj(tap, sys.stdout.buffer)
    print(f"Product exit codes: python={tests} browser={page}", flush=True)
    return 0 if tests == page == 0 else 1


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
    return run_suites(
        [sys.executable, "-B", "-m", "unittest", "-v", *modules],
        ["node", "--test", "ci/test_rpf209_evidence_handoff.mjs"],
        env,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
