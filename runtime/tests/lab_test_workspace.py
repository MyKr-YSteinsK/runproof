"""Keep Lab test owners and sandboxes in a new temporary workspace."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import contracts, lab_exploration, lab_store, ops, orders, provider


@contextmanager
def lab_workspace():
    with TemporaryDirectory(prefix="effectwitness-lab-") as scratch, ExitStack() as patches:
        root = Path(scratch).resolve()
        # Rebind the storage roots. The production path checks and sandbox code still run.
        for module in (contracts, lab_exploration, lab_store, ops):
            patches.enter_context(patch.object(module, "ROOT", root))
        patches.enter_context(patch.object(orders, "LOCAL_ROOT", root / ".local" / "rpf-41"))
        patches.enter_context(patch.object(
            provider.http.client, "HTTPSConnection", side_effect=AssertionError("physical provider transport disabled"),
        ))
        try:
            yield root
        finally:
            # Start removal at the absolute fixture path so the audit hook sees
            # the owned directory instead of a relative ".local" entry.
            storage = root / ".local"
            if storage.exists():
                if storage.resolve() != storage:
                    raise ValueError("Lab fixture storage is linked outside its path")
                rmtree(storage)
