import { describe, expect, it } from "vitest";
import { workbenchRoute } from "./workbenchRoute";

describe("direct evidence desk loading", () => {
  it("leaves the main platform, recorded evidence and local Agent routes intact", () => {
    expect(workbenchRoute("/effectwitness/workbench", false)).toBe("workbench");
    for (const path of ["/", "/runs", "/effectwitness/recorded", "/effectwitness/agent",
      "/effectwitness/live-local", "/effectwitness/cross-domain", "/effectwitness/explorations"]) {
      expect(workbenchRoute(path, false)).toBeNull();
    }
  });

  it("keeps the static package fallback restricted, including unknown lab paths", () => {
    for (const path of ["/", "/effectwitness/workbench"]) expect(workbenchRoute(path, true)).toBe("workbench");
    for (const path of ["/overview", "/effectwitness/recorded"]) expect(workbenchRoute(path, true)).toBeNull();
    for (const path of ["/effectwitness", "/effectwitness/agent", "/effectwitness/live-local",
      "/effectwitness/cross-domain", "/effectwitness/workbench/unknown", "/effectwitness/recorded/"]) {
      expect(workbenchRoute(path, true)).toBe("restricted");
    }
  });
});
