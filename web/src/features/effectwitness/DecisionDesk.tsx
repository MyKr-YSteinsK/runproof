import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { useI18n } from "../../i18n";
import { navigate } from "../../app/navigation";
import { domainFromSearch, workbenchHref } from "./workbenchModel";
import { DecisionSamples } from "./DecisionSamples";
import { DecisionInbox } from "./DecisionInbox";
import { openHandout, practicePin, type Handout } from "./decisionFiles";
import { DecisionHandout } from "./DecisionHandout";
import { DecisionExercise } from "./DecisionExercise";
import { DecisionShare } from "./DecisionShare";
import "./decisionDesk.css";

const DecisionVersions = lazy(() => import("./VersionDesk"));

export default function DecisionDesk({ back, search }: { back: ReactNode; search: string }) {
  const domain = domainFromSearch(search);
  const query = new URLSearchParams(search);
  const mode = query.get("mode");
  const incoming = query.get("source") === "files";
  const versions = (files: boolean) =>
    navigate(workbenchHref("?view=decisions&mode=versions" + (files ? "&source=files" : ""), domain));
  const { locale } = useI18n();
  const l = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [input, setInput] = useState<Handout | null>();
  const [selecting, setSelecting] = useState(false);
  const external = Boolean(input && input.pin !== practicePin);
  const current = mode === "files" || mode === "versions" || (mode === "compare" && !external) ? mode : "";
  const activate = (next: Handout) => {
    setInput(next);
    setSelecting(false);
    if (mode === "compare") navigate(workbenchHref("?view=decisions", domain));
    requestAnimationFrame(() => document.getElementById("dq-switch")?.focus());
  };
  useEffect(() => {
    let active = true;
    openHandout().then(data => { if (active) setInput(data); }, () => { if (active) setInput(null); });
    return () => { active = false; };
  }, []);
  return <div className="ew-workbench dq-desk">
    <header className="dq-head">
      <div><div className="dq-kicker">{back}
        <div className="dq-select">
          <span>{external ? l("外部题面", "EXTERNAL") + " · " + input?.pin.slice(0, 10) : l("合成练习", "SYNTHETIC")}</span>
          {input && <button type="button" id="dq-switch" aria-expanded={selecting} aria-controls={selecting ? "dq-handout" : undefined}
            onClick={() => setSelecting(!selecting)}>{l("换题面", "Switch handout")}</button>}
        </div>
      </div>
        <h1>{current === "versions" ? l("改版后，哪一笔要重看？", "What changed after the update?") :
          l("写入超时，你会怎么做？", "A write timed out. What now?")}</h1>
        <p>{current === "versions" ? l("六个超时案例，只核对建议，不执行写入。", "Six timeouts. Suggestions only. No writes.") :
          l("六个独立案例，只看当时能查到的记录。选择不会真的退款、保存或重试。",
            "Six separate cases. Use only what was known then. No choice will issue a refund, save or retry.")}</p>
      </div>
      {external && <p className="dq-outside" role="status">
        {l("只按提供的事实核对选择。未复核业务原件或答题者身份，内置运行记录不适用于这套题。",
          "Checks use the supplied facts only. Original business records and identities are unverified. Built-in runs do not apply.")}
      </p>}
    </header>
    {input ? <>
      {selecting && <DecisionHandout input={input} apply={activate} cancel={() => setSelecting(false)} l={l} />}
      <div className="dq-modes" role="group" aria-label={l("练习方式", "Practice mode")}>
        {[
          ["", l("自己作答", "Try it yourself")],
          ...(!external ? [["compare", l("看 openJiuwen 对照", "Compare openJiuwen replies")]] : []),
          ["files", l("核对收到的答卷", "Check files")],
          ["versions", l("查改版风险", "Check regressions")],
        ].map(([value, label]) => <button type="button" key={value} aria-pressed={current === value} onClick={() => {
          if (current !== value) navigate(workbenchHref("?view=decisions" + (value ? "&mode=" + value : ""), domain));
        }}>{label}</button>)}
      </div>
      <DecisionExercise key={input.pin} input={input} l={l} visible={current === ""} />
      {current === "compare" && <DecisionSamples input={input} l={l} />}
      {current === "versions" && <Suspense fallback={<p className="dq-message" role="status">{l("正在加载…", "Loading…")}</p>}>
        <DecisionVersions input={input} key={input.pin} l={l} incoming={incoming} changeSource={() => versions(!incoming)}
          receivePage={() => navigate(workbenchHref("?view=decisions&mode=files&source=page", domain))} />
      </Suspense>}
      {current === "files" && <DecisionInbox key={input.pin + search} input={input} l={l}
        initialPage={!external && query.get("source") === "page"} versions={() => versions(true)} />}
      <DecisionShare key={"share-" + input.pin} input={input} l={l} />
    </> : <p className="dq-message" role="status">{input === undefined
      ? l("正在核对题面…", "Checking handout…")
      : l("题面指纹未通过核对，练习不可用。", "The handout could not be checked. Exercise unavailable.")}</p>}
  </div>;
}
