import { lazy, Suspense, useEffect, useState } from "react";
import { readLocation } from "./app/navigation";
import { workbenchRoute } from "./app/workbenchRoute";
import { useI18n } from "./i18n";
import { WaitingPage } from "./components/DataSourceState";
import { BrowserCheck } from "./components/BrowserCheck";

const CanonicalApp = lazy(() => import("./CanonicalApp"));
const Workbench = lazy(() => import("./features/effectwitness/WorkbenchPage").then(m => ({ default: m.WorkbenchPage })));
const AgentPage = lazy(() => import("./features/effectwitness/CompetitionAgentPage").then(m => ({default: m.CompetitionAgentPage})));
const ProductPage = lazy(() => import("./features/effectwitness/ProductLocalPage").then(m => ({default: m.ProductLocalPage})));

export default function App() {
  const [location, setLocation] = useState(readLocation);
  const zh = useI18n().locale === "zh-CN";
  useEffect(() => {
    const update = () => setLocation(readLocation());
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  const local = import.meta.env.VITE_RPF_RECORDED_DELIVERY !== "1";
  const workbench = workbenchRoute(location.pathname, !local);
  const page = workbench ? <Workbench search={location.search} restrictedRoute={workbench === "restricted"} />
    : local && location.pathname === "/effectwitness/agent" ? <AgentPage search={location.search} />
    : local && location.pathname === "/effectwitness/live-local" ? <ProductPage search={location.search} />
    : <CanonicalApp location={location} />;
  // Keep the creation and recovery routes reachable even when the browser cannot verify files.
  const needsDigest = workbench || location.pathname === "/effectwitness/recorded";
  return <Suspense fallback={<WaitingPage message={zh ? "正在加载页面" : "Loading page"} />}>
    {needsDigest ? <BrowserCheck>{page}</BrowserCheck> : page}
  </Suspense>;
}
