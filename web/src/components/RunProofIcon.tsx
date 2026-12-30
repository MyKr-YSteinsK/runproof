import { useState } from "react";
import { useI18n } from "../i18n";

const paths = {
  mark: "M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 7.8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z",
  moon: "M21.5 13.5a9.5 9.5 0 1 1-11-11 8 8 0 0 0 11 11Z",
  menu: "M3.5 5.5h17M3.5 12h17M3.5 18.5h17",
  close: "M6 6l12 12M6 18 18 6",
  overview: "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
  agent: "M12 3v4M3.5 10a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3zM8.5 12v2m7-2v2",
  list: "M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1",
  issue: "M12 3 2 20h20L12 3Zm0 6v4m0 3.5v.2",
  trace: "M2.5 12H7l3-8 4 16 3-8h4.5",
  history: "M4 5v5h5M4 10a8.5 8.5 0 1 1 .8 7M12 7v5l3 2",
  target: "M21 12a9 9 0 1 1-9-9M16 12a4 4 0 1 1-4-4m0 4 9-9m-4 0h4v4",
  stats: "M4 19v-6m5 6V5m6 14V9m5 10v-8",
  compare: "M3 7h17l-4-4M21 17H4l4 4",
  check: "M12 2 4 5v7q0 6 8 10 8-4 8-10V5ZM8 12l3 3 5-6",
  play: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM10 8l6 4-6 4Z",
  tools: "M3 6.5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm0 3h18m-12 0v10",
  branch: "M12 21v-5C12 9 5 13 5 7V3m7 13c0-7 7-3 7-9V3M2 6l3-3 3 3m8 0 3-3 3 3",
  time: "M21 13a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 8v5l3 2M8 2h8",
  stack: "M2 7l10-5 10 5-10 5L2 7Zm0 5 10 5 10-5M2 17l10 5 10-5",
  tune: "M3 7h4m6 0h8m-11 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-7 7h8m6 0h4m-7 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  file: "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  next: "m9 5 7 7-7 7",
  look: "M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5 5 6",
  card: "M3 5h18v14H3zM3 10h18M7 15h3",
  database: "M20 6a8 3 0 1 1-16 0 8 3 0 1 1 16 0ZM4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
  bolt: "M13.5 2 4 14h6.5L10 22l10-12h-7z",
  receipt: "M5 3v18l3.5-2 3.5 2 3.5-2 3.5 2V3H5Zm4 5h6m-6 5h4",
};
export type IconName = keyof typeof paths;

export function Icon({ name }: { name: IconName }) {
  const solid = name === "mark";
  return <svg aria-hidden="true" className="rp-icon" viewBox="0 0 24 24" width="18" height="18"
    stroke={solid ? "none" : "currentColor"} strokeWidth="1.8" fill={solid ? "currentColor" : "none"}
    strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}

export function Wordmark() {
  return <span className="rp-wordmark"><Icon name="mark" />RunProof</span>;
}

// The preference is visual only. Keep it across in-app routes without persisting any review state.
export function Appearance() {
  const { locale } = useI18n();
  const label = locale === "zh-CN" ? "深色模式" : "Dark mode";
  const [dark, setDark] = useState(() => typeof document !== "undefined" && document.documentElement.hasAttribute("data-dark"));
  return <button type="button" className="rp-scheme" title={label} aria-label={label} aria-pressed={dark}
    onClick={() => setDark(document.documentElement.toggleAttribute("data-dark"))}>
    <Icon name="moon" />
  </button>;
}
