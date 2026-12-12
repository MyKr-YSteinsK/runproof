// Route before loading any control plane datasets. Recorded packages retain the guarded fallback.
export function workbenchRoute(pathname: string, recorded: boolean) {
  if (pathname === "/effectwitness/workbench" || (recorded && pathname === "/")) return "workbench";
  if (recorded && pathname.startsWith("/effectwitness") && pathname !== "/effectwitness/recorded") return "restricted";
  return null;
}
