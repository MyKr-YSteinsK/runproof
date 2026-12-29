import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { checkDigests, newRequestId, onDigestFailure, sha256Hex } from "../app/browserChecks";
import { ControlPlaneApiError } from "../data/controlPlaneApi";
import { I18nProvider } from "../i18n";
import { readPinnedBytes } from "../features/effectwitness/decisionFiles";
import { DataSourceState } from "./DataSourceState";
import { readRecovery } from "../features/effectwitness/useRequestRegistration";

afterEach(() => vi.unstubAllGlobals());

describe("browser prerequisites", () => {
  it("does not treat an unreadable recovery record as an unused slot", () => {
    expect(readRecovery(() => null)).toBeNull();
    expect(readRecovery(() => "old-id")).toBe("old-id");
    expect(readRecovery(() => "  ")).toBeUndefined();
    expect(readRecovery(() => { throw Error("private"); })).toBeUndefined();
  });

  it("separates a real change to the evidence from a missing digest facility", async () => {
    const failed = vi.fn();
    const remove = onDigestFailure(failed);
    try {
      expect(await checkDigests()).toBe(true);
      const pin = await sha256Hex(new TextEncoder().encode("hello"));
      expect(pin).toBe("2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824");
      await expect(readPinnedBytes(new Blob(["hello "]), pin, 10)).rejects.toThrow("PIN_MISMATCH");
      expect(failed).not.toHaveBeenCalled();
      vi.stubGlobal("crypto", {});
      await expect(readPinnedBytes(new Blob(["hello"]), pin, 10)).rejects.toThrow("WEBCRYPTO_UNAVAILABLE");
      expect(failed).toHaveBeenCalledTimes(1);
    } finally {
      remove();
    }
    expect(await checkDigests()).toBe(false);
    expect(failed).toHaveBeenCalledTimes(1);
  });

  it("stops before using either API in an insecure context", async () => {
    const digest = vi.fn();
    const randomUUID = vi.fn();
    vi.stubGlobal("isSecureContext", false);
    vi.stubGlobal("crypto", { subtle: { digest }, randomUUID });
    expect(await checkDigests()).toBe(false);
    expect(newRequestId()).toBeNull();
    expect(digest).not.toHaveBeenCalled();
    expect(randomUUID).not.toHaveBeenCalled();
  });

  it("rejects denied, truncated and incorrect self-test results without echoing exceptions", async () => {
    const digest = vi.fn().mockRejectedValueOnce(new Error("private diagnostic"))
      .mockResolvedValueOnce(new ArrayBuffer(31)).mockResolvedValueOnce(new ArrayBuffer(32));
    vi.stubGlobal("crypto", { subtle: { digest } });
    await expect(sha256Hex(new ArrayBuffer(0))).rejects.toThrow(/^WEBCRYPTO_UNAVAILABLE$/);
    expect(await checkDigests()).toBe(false);
    expect(await checkDigests()).toBe(false);
  });

  it("uses a fresh browser UUID or withholds the request", () => {
    const id = "fded154c-4729-4fb5-99b6-3e3766d17f7a";
    vi.stubGlobal("crypto", { randomUUID: vi.fn().mockReturnValueOnce(id)
      .mockReturnValueOnce("not-an-id").mockImplementation(() => { throw new Error(); }) });
    expect(newRequestId()).toBe(id);
    expect(newRequestId()).toBeNull();
    expect(newRequestId()).toBeNull();
    vi.stubGlobal("crypto", undefined);
    expect(newRequestId()).toBeNull();
  });

  it("keeps an unavailable platform separate from the two explicit exercise routes", () => {
    const error = new ControlPlaneApiError("private diagnostic", "PLATFORM_UNAVAILABLE", 503, true);
    const html = renderToStaticMarkup(<I18nProvider><DataSourceState status="error" error={error} /></I18nProvider>);
    expect(html).toContain("PLATFORM_UNAVAILABLE · HTTP 503");
    expect(html).not.toContain("private diagnostic");
    expect(html.match(/href="[^"]+"/g)).toEqual([
      'href="/effectwitness/workbench?view=decisions"',
      'href="/effectwitness/workbench?view=series&amp;mode=compare"',
    ]);
    expect(html).not.toMatch(/BANNER-72|CHECKOUT-71|<form/);
  });
});
