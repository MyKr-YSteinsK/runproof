import { controlPlaneDataSourceMode } from "../data/controlPlaneApi";

// Both standalone viewers serve evidence pages without the live lab or job service.
export const isReviewPackage = () =>
  import.meta.env.VITE_RPF_RECORDED_DELIVERY === "1" || import.meta.env.VITE_RPF_COMPLETE_DELIVERY === "1";

export const DATA_SOURCE_MODE = controlPlaneDataSourceMode();
export const DATA_SOURCE_LABEL = DATA_SOURCE_MODE === "api" ? "Control Plane API" : "reviewed fixture corpus";
export const DATA_SOURCE_FOOTNOTE = DATA_SOURCE_MODE === "api" ? "Control Plane API + verified immutable artifact" : "reviewed fixture artifact";
