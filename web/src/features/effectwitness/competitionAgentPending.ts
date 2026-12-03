const pendingKey = "runproof-competition-agent-pending:";
const transient = new Map<string, string>();

export function readPendingRequest(owner: string) {
  try {
    return transient.get(owner) ?? window.localStorage.getItem(pendingKey + owner);
  } catch {
    return transient.get(owner) ?? null;
  }
}

export function savePendingRequest(owner: string, request: string | null) {
  try {
    if (request === null) window.localStorage.removeItem(pendingKey + owner);
    else window.localStorage.setItem(pendingKey + owner, request);
  } catch {
    if (request !== null) {
      transient.set(owner, request);
      return;
    }
  }
  transient.delete(owner);
}

export function subscribeToPendingRequest(owner: string, changed: (request: string | null) => void) {
  let storage: Storage;
  try {
    storage = window.localStorage;
  } catch {
    return;
  }
  const key = pendingKey + owner;
  function onStorage(event: StorageEvent) {
    if (event.storageArea === storage && (event.key === key || event.key === null)) {
      changed(readPendingRequest(owner));
    }
  }
  window.addEventListener("storage", onStorage);
  return () => window.removeEventListener("storage", onStorage);
}
