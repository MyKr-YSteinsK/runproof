"""Keep EffectWitness test owners and sandboxes in a new temporary workspace."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import contracts, lab_exploration, lab_store, ops, orders, provider


@contextmanager
def effectwitness_workspace():
    transport = patch.object(
        provider.http.client.HTTPSConnection, "connect",
        side_effect=AssertionError("physical provider transport disabled"),
    )
    with TemporaryDirectory(prefix="effectwitness-") as scratch, transport:
        root = Path(scratch).resolve()
        try:
            yield root
        finally:
            # Start removal at the absolute fixture path so the audit hook sees
            # the owned directory instead of a relative ".local" entry.
            storage = root / ".local"
            if storage.exists():
                if storage.resolve() != storage:
                    raise ValueError("Fixture storage is linked outside its path")
                rmtree(storage)


@contextmanager
def lab_workspace():
    with effectwitness_workspace() as root, ExitStack() as patches:
        # Rebind the storage roots. The production path checks and sandbox code still run.
        for module in (contracts, lab_exploration, lab_store, ops):
            patches.enter_context(patch.object(module, "ROOT", root))
        patches.enter_context(patch.object(orders, "LOCAL_ROOT", root / ".local" / "rpf-41"))
        yield root
