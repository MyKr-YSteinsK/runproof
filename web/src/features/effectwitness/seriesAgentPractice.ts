import { openAgentComparison } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";
import banner from "./seriesBanner.json?raw";
import checkout from "./seriesCheckout.json?raw";
import { exerciseSha256 } from "./seriesPractice";
import partialBanner from "./seriesPartialBanner.json?raw";
import partialCheckout from "./seriesPartialCheckout.json?raw";

export const agentSamples = {
  "inspect_config_save:BANNER-72": {
    pin: "2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43",
    bytes: banner,
    partial: { bytes: partialBanner, pin: "a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c" },
  },
  "inspect_config_save:CHECKOUT-71": {
    pin: "00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2",
    bytes: checkout,
    partial: { bytes: partialCheckout, pin: "c32e995290f79a81b41315d38f14bc9b947ddbbe23cf8458f28a4a58af82cec4" },
  },
};

export async function recordedComparison(kit: OpenSeries, row: SeriesRow) {
  if (!Object.hasOwn(agentSamples, row.key)) throw new Error("NO_AGENT_SAMPLE");
  const sample = agentSamples[row.key as keyof typeof agentSamples];
  return openAgentComparison(kit, row, new Blob([sample.bytes]), sample.pin);
}

// Restore these saved replies only within their own verified two-batch scope.
// The exercise then checks those exact files against the three-batch originals.
export async function partialExample(kit: OpenSeries, row: SeriesRow) {
  if (kit.sha256 !== exerciseSha256 || !Object.hasOwn(agentSamples, row.key)) throw new Error("NO_AGENT_SAMPLE");
  const { bytes, pin } = agentSamples[row.key as keyof typeof agentSamples].partial;
  const { traceOmission } = await import("./seriesOmission");
  const found = await traceOmission(kit, row, JSON.parse(bytes).facts.dossier_sha256);
  if (found?.gap.batch !== 1) throw new Error("NO_AGENT_SAMPLE");
  const checked = await openAgentComparison(found.opened, found.row, new Blob([bytes]), pin);
  if (checked.reports.length !== 5) throw new Error("NO_AGENT_SAMPLE");
  return checked;
}
