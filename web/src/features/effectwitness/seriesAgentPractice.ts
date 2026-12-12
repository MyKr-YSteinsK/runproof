import { openAgentComparison } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

export const agentSamples = {
  "inspect_config_save:BANNER-72": {
    pin: "2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43",
    load: () => import("./seriesBanner.json?raw"),
  },
  "inspect_config_save:CHECKOUT-71": {
    pin: "00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2",
    load: () => import("./seriesCheckout.json?raw"),
  },
};

export async function recordedComparison(kit: OpenSeries, row: SeriesRow) {
  if (!Object.hasOwn(agentSamples, row.key)) throw new Error("NO_AGENT_SAMPLE");
  const sample = agentSamples[row.key as keyof typeof agentSamples];
  const { default: bytes } = await sample.load();
  return openAgentComparison(kit, row, new Blob([bytes]), sample.pin);
}
