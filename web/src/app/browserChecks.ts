// A failure to calculate a digest says nothing about the supplied evidence.
// Only the read-only evidence views subscribe. Live sessions retain their recovery controls.
const failures = new EventTarget();
export function onDigestFailure(report: () => void) {
  failures.addEventListener("unavailable", report);
  return () => failures.removeEventListener("unavailable", report);
}

export async function sha256Hex(bytes: BufferSource): Promise<string> {
  try {
    if (globalThis.isSecureContext === false) throw new Error();
    const digest = new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256", bytes));
    if (digest.length === 32) return Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
  } catch {
    // A policy can reject a present API. Never expose the browser exception or fall back to a weaker check.
  }
  failures.dispatchEvent(new Event("unavailable"));
  throw new Error("WEBCRYPTO_UNAVAILABLE");
}

export async function checkDigests(): Promise<boolean> {
  try {
    // Known SHA-256 of an empty byte string, independent of the user's file.
    return await sha256Hex(new ArrayBuffer(0)) === "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
  } catch {
    return false;
  }
}

export function newRequestId(normalize?: (id: string) => string | null): string | null {
  try {
    if (globalThis.isSecureContext === false) return null;
    const id = globalThis.crypto.randomUUID();
    if (typeof id !== "string" || !id) return null;
    if (normalize) return normalize(id) === id ? id : null;
    return /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/i.test(id) ? id : null;
  } catch {
    return null;
  }
}
