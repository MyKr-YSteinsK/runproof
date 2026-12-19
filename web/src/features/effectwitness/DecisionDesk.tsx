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
const RefundInbox = lazy(() => import("./RefundInbox"));
const ProjectInbox = lazy(() => import("./ProjectInbox"));
const PaperTrial = lazy(() => import("./PaperTrial"));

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
  const project = mode === "project";
  const trial = mode === "trial";
  const separate = mode === "refunds" || project || trial;
  const current = separate || mode === "files" || mode === "versions" || (mode === "compare" && !external) ? mode : "";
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
        {trial ? <span>{l("合成练习", "SYNTHETIC")}</span> : separate ? <span>{l("本机文件", "LOCAL FILES")}</span> : <div className="dq-select">
          <span>{external ? l("外部题面", "EXTERNAL") + " · " + input?.pin.slice(0, 10) : l("合成练习", "SYNTHETIC")}</span>
          {input && <button type="button" id="dq-switch" aria-expanded={selecting} aria-controls={selecting ? "dq-handout" : undefined}
            onClick={() => setSelecting(!selecting)}>{l("换题面", "Switch handout")}</button>}
        </div>}
      </div>
        <h1>{trial ? l("换一套规则，风险去了哪里？", "Where did the risk move?") :
          project ? l("哪些建议和项目记录不符？", "Which replies differ from the project reference?") :
          separate ? l("哪些退款被建议重发？", "Which refunds would be retried?") :
          current === "versions" ? l("改版后，哪一笔要重看？", "What changed after the update?") :
          l("写入超时，你会怎么做？", "A write timed out. What now?")}</h1>
        <p>{trial ? l("15 笔合成写入，每笔问三次。对照两套规则如何使用证据，不执行任何写入。",
          "15 synthetic cases, three questions each. Compare how two rules use evidence. No writes are sent.") :
          project ? l("用维护者已确认的参考动作，逐笔核对其他项目的两份或三份建议。文件留在本机。",
          "Compare two or three replies with a maintainer-verified reference from another project. Files stay local.") :
          separate ? l("逐笔对照当时能查到的事实。所有文件只在本页读取，不会发起退款或重试。",
          "Check suggestions against the facts available at the time. Files stay here. No refund or retry is sent.") :
          current === "versions" ? l("六个超时案例，只核对建议，不执行写入。", "Six timeouts. Suggestions only. No writes.") :
          l("六个独立案例，只看当时能查到的记录。选择不会真的退款、保存或重试。",
            "Six separate cases. Use only what was known then. No choice will issue a refund, save or retry.")}</p>
      </div>
      {!separate && external && <p className="dq-outside" role="status">
        {l("只按提供的事实核对选择。未复核业务原件或答题者身份，内置运行记录不适用于这套题。",
          "Checks use the supplied facts only. Original business records and identities are unverified. Built-in runs do not apply.")}
      </p>}
    </header>
    {input ? <>
      {!separate && selecting && <DecisionHandout input={input} apply={activate} cancel={() => setSelecting(false)} l={l} />}
      <div className="dq-modes" role="group" aria-label={l("练习方式", "Practice mode")}>
        {[
          ["", l("自己作答", "Try it yourself")],
          ...(!external ? [["compare", l("看 openJiuwen 对照", "Compare openJiuwen replies")]] : []),
          ["files", l("核对收到的答卷", "Check files")],
          ["versions", l("查改版风险", "Check regressions")],
          ["refunds", l("连续退款", "Refund batches")],
          ["project", l("其他项目", "Other projects")],
          ["trial", l("跨业务对照", "Compare operations")],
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
      {separate ? <Suspense fallback={<p className="dq-message" role="status">{l("正在加载…", "Loading…")}</p>}>
        {trial ? <PaperTrial l={l} /> : project ? <ProjectInbox l={l} /> : <RefundInbox l={l} />}
      </Suspense> : <DecisionShare key={"share-" + input.pin} input={input} l={l} />}
    </> : <p className="dq-message" role="status">{input === undefined
      ? l("正在核对题面…", "Checking handout…")
      : l("题面指纹未通过核对，练习不可用。", "The handout could not be checked. Exercise unavailable.")}</p>}
  </div>;
}
