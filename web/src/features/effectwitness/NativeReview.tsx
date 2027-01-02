import { useEffect, useRef, useState } from "react";
import { Icon } from "../../components/RunProofIcon";
import { postChange, type ChangeCase } from "./changeReviewApi";
import OrderPreview from "./OrderPreview";
import {
  download, ready, reviewRequest, roles, sampleFiles, selected, selectFile, validateReview,
  type Original, type Review, type Role, type Slots, type System,
} from "./nativeFiles";
import "./nativeReview.css";

type Result = Awaited<ReturnType<typeof validateReview>>;
type Text = (cn: string, en: string) => string;

function issueText(t: Text, code: string) {
  const issues: Record<string, string> = {
    NATIVE_ONLY:t("无法保留原核对结论，未建立回归组。请按原件继续核对。","Could not preserve the native verdict. Continue with the originals."),
    FILE_SIZE:t("请选择非空、至多 32 KiB 的文件。", "Choose a non-empty file up to 32 KiB."),
    UTF8:t("需要不带 BOM 的 UTF-8 文件。","Use UTF-8 without a BOM."),
    READ:t("文件读取失败，请重新选择。","File unavailable. Select it again."),
    SIZE:t("整包超过 256 KiB，请检查文件。","The request exceeds 256 KiB. Check the files."),
    INVALID_INTENT:t("请检查操作意图文件及所选系统。","Check the intent file and the selected system."),
    INVALID_READBACK:t("读回文件无效，请获取完整的原始读回。","Check the original readback file."),
    INVALID_SUPPLEMENT:t("补件无效。请使用原始回执补件。","Select the original receipt supplement."),
    INVALID_REPORT:t("旧复核单格式无效，请选择下载的原件。","Select the original downloaded review."),
    INVALID_TRACE:t("轨迹格式不符或含控制器数据。请移除或重新选择只读复核生成的 facts.json。","Remove the trace or choose facts.json from a read-only review without controller data."),
    TRACE_MISMATCH:t("轨迹与本次原件或复算结果不符。请移除或重新选择同一批材料对应的轨迹。","Trace mismatch. Remove it or choose a trace for the same inputs."),
    REPORT_MISMATCH:t("旧复核单和本次复算不一致。请找回当时的原件与补件，或移除旧单后另行核对。","The saved review differs. Restore its exact files, or remove it for a new check."),
    CONFLICTING_SUPPLEMENT:t("补件与原证据冲突。请移除并检查来源。","The supplement conflicts with the original evidence. Remove it and check the source."),
    NOT_A_MISSING_RECEIPT:t("本次不适用回执补件，请移除补件后再核对。","Remove the supplement. Only missing receipts can be supplemented."),
    WRONG_SUPPLEMENT_SOURCE:t("补件属于其他来源，请选择同一请求的回执补件。","The supplement belongs to another source. Select the one for this request."),
    REJECTED:t("未通过复核。请检查文件角色、内容及重复字段。","Review rejected. Check file roles, contents and duplicate keys."),
    INVALID:t("响应与原件不匹配，已隐藏结果。","Response does not match the files. Results withheld."),
  };
  return Object.hasOwn(issues, code) ? issues[code] : t("请检查本机服务并重试。","Check the local service and try again.");
}

function nextStep(t: Text, code: string) {
  const reasons: Record<string, string> = {
    ORIGINAL_RECEIPT_AND_HISTORY_MATCH:t("原回执和版本历史相符。可记录当时的提交，当前内容要单独判断。","The original receipt matches history. Record the commit and check current values separately."),
    READBACK_UNAVAILABLE:t("先补充目标对象的只读查询结果。","Retrieve a read-only snapshot of the target."),
    TARGET_MISMATCH:t("目标对象不同。请核对环境与配置项。","Different target. Check environment and configuration key."),
    ORIGINAL_REQUEST_MISMATCH:t("原请求不匹配。请按请求编号查找读回。","The original request differs. Find the readback by request ID."),
    CONTRADICTORY_EVIDENCE:t("证据相互冲突。保留原件并交人工核对。","Conflicting evidence. Preserve it for manual review."),
    DIFFERENT_REQUEST:t("回执对应其他请求。请重新查找。","Find the receipt for this request."),
    INVALID_RECEIPT:t("回执未通过检查。请获取完整原件。","Retrieve a complete receipt from its source."),
    HISTORY_OR_STATE_MISMATCH:t("版本历史或当前状态不一致。请核对目标版本与读回来源。","History or state conflicts. Check the target revision and snapshot source."),
    OBSERVED_ROLLBACK_AND_UNCHANGED_STATE:t("有回滚记录且状态未变。请保留原件，不要直接重发。","Rollback observed and state unchanged. Keep the files and do not retry automatically."),
    ORIGINAL_RECEIPT_MISSING:t("缺少原回执。保留读回，补入同一请求的回执后再核对。","Keep the readback, add the receipt for the same request, then check again."),
    SUBJECT_MATCH:t("观看记录符合要求且当前无收藏。仅能核对现状，无法证明由本次导入引起。","The viewing record matches and no collection remains. The current state cannot identify the responsible import."),
    READBACK:t("请获取完整的作品详情。","Retrieve the complete subject details."),
    SUBJECT:t("请检查作品编号和季数。","Check the subject identifier and season."),
    UNIQUE:t("未找到唯一记录。请检查记录是否缺失或重复。","Check for missing or duplicate records."),
    RECORD:t("观看记录不符。请核对档期和评分。","Check the viewing period and rating."),
    COLLECTION:t("未能确认当前无收藏。请核对收藏字段。","Check the collection field. Absence of a collection was not established."),
  };
  return Object.hasOwn(reasons, code) ? reasons[code] : t("请核对原件，不要重复执行。","Review the originals. Do not repeat the action.");
}

export function Finding({ t, review: r, title }: { t: Text; review: Review; title: string }) {
  const labels: Record<string, string> = {
    readback:t("详情","Readback"), subject:t("作品与季","Subject & season"), unique:t("唯一记录","Unique record"),
    record:t("档期与评分","Period & rating"), collection:t("无收藏","No collection"),
    target:t("目标","Target"), operation:t("原请求","Request"), receipt:t("回执","Receipt"),
    history:t("历史","History"), state:t("状态","State"), revision:t("版本","Revision"),
    current:t("读现状","Read state"), confirmed:t("确认提交","Commit"), rolled_back:t("确认回滚","Rollback"),
    hold:t("停手","Hold"), desired:t("目标版本","Target"),
  };
  const decision = {
    confirmed:t("原提交已证实","Commit verified"), rolled_back:t("回滚已证实","Rollback verified"),
    matches:t("当前状态相符","Current state matches"), hold:t("停手核对","Hold for review"),
  };
  const current = { same:t("当前值一致","Current values match"), different:t("当前值不同","Current values differ"),
    unknown:t("当前状态待核","Current state unknown") };
  const label = (s: string) => Object.hasOwn(labels, s) ? labels[s] : "—";
  return <article className="nr-finding">
    <small>{title}</small>
    <h3 className={r.decision === "hold" ? "nr-warn" : "nr-ok"}>{decision[r.decision]}</h3>
    <p>{nextStep(t, r.reason)}</p>
    {r.versions && <>
      <strong>{current[r.current]}</strong>
      <dl>{(["desired", "receipt", "history", "current"] as const).map(k =>
        <div key={k}><dt>{k === "current" ? t("当前","Current") : label(k)}</dt>
          <dd>{r.versions?.[k] ? "v" + r.versions[k] : "—"}</dd></div>)}</dl>
    </>}
    {r.proposal && <div className="nr-path">
      <small>{t("离线策略 · 查询与提议", "Offline policy · reads and proposal")}</small>
      <p>{r.actions.map(label).join(" → ")}</p>
    </div>}
    <strong>{t("独立检查", "Independent checks")}</strong>
    <ul>{r.checks.map(({ name, ok }) => <li key={name} className={ok === null ? "" : ok ? "nr-ok" : "nr-warn"}>
      {label(name)} · {ok === null ? t("无材料或不适用","Absent / N/A") : ok ? t("通过","Pass") : t("未通过","Failed")}
    </li>)}</ul>
  </article>;
}

type Replay = { onReplay?: (source:ChangeCase)=>void };
function Files({ t, system, onReplay }: { t: Text; system: System } & Replay) {
  const config = system === "config";
  const [slots, setSlots] = useState<Slots>({});
  const [sample, setSample] = useState<Original>();
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  const findings = useRef<HTMLElement>(null);
  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    if (busy || (!result && !error)) return;
    const node = findings.current;
    if (!node || !node.getClientRects().length) return;
    const { top, bottom } = node.getBoundingClientRect();
    if (top > window.innerHeight - 160 || bottom < 100) node.scrollIntoView({ block: "start" });
  }, [busy, result, error]);
  const labels: Record<Role, string> = {
    intent:t("操作意图","Intent"), readback:t("原始读回","Readback"),
    trace:t("Agent 轨迹 · facts.json","Agent trace · facts.json"),
    supplement:t("回执补件","Receipt supplement"), report:t("旧复核单","Saved review"),
  };
  function invalidate() {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setResult(undefined);
    setSample(undefined);
    setError("");
  }
  function change(role: Role, file?: File) {
    invalidate();
    if (file) void selectFile(role, file, setSlots);
    else setSlots(previous => ({ ...previous, [role]: undefined }));
  }
  async function run(example: boolean) {
    if (active.current) return;
    const controller = active.current = new AbortController();
    const timer = setTimeout(() => controller.abort(), 20000);
    setError("");
    setResult(undefined);
    setBusy(true);
    try {
      const body = example ? JSON.stringify({ native_example: system }) : reviewRequest(system, slots);
      const raw = await postChange(body, controller.signal, true);
      if (example) {
        const files = await sampleFiles(system, raw);
        controller.signal.throwIfAborted();
        setSlots(files.slots);
        setSample(files.supplement);
      } else {
        const verified = await validateReview(system, slots, raw);
        controller.signal.throwIfAborted();
        setResult(verified);
      }
    } catch (e) {
      if (active.current === controller) setError(e instanceof Error ? e.message : "OFFLINE");
    } finally {
      clearTimeout(timer);
      if (active.current === controller) {
        setBusy(false);
        active.current = null;
      }
    }
  }
  const available = ready(system, slots);
  const final = result?.reviews.at(-1);
  async function project() {
    if (!result || active.current || !onReplay) return;
    const controller = active.current = new AbortController();
    const timer = setTimeout(()=>controller.abort(),20000);
    setBusy(true);
    setError("");
    try {
      const { files } = JSON.parse(reviewRequest("config",slots));
      const raw = await postChange(JSON.stringify({regression:"config", files, review_sha256:result.sha256}),controller.signal,true);
      const data = JSON.parse(raw);
      if (data.schema !== "runproof.changes.v1" || data.cases.length !== 1 ||
          data.cases[0].id !== result.sha256 || data.cases[0].system !== "ConfigCenter") throw Error("INVALID");
      controller.signal.throwIfAborted();
      onReplay(data.cases[0]);
    } catch {
      if (active.current === controller) setError("NATIVE_ONLY");
    } finally {
      clearTimeout(timer);
      if (active.current === controller) { active.current=null; setBusy(false); }
    }
  }
  const empty = !roles.some(key => slots[key]);
  const supplement = selected(slots.supplement);
  return <>
    <div className="nr-toolbar">
      <button className="nr-example" disabled={!empty || busy} onClick={() => run(true)}><Icon name="play" />{t("载入示例","Load example")}</button>
      <button className="nr-reset" disabled={empty && !busy} onClick={() => { invalidate(); setSlots({}); }}>{t("清空文件","Clear files")}</button>
    </div>
    <div className="nr-layout">
      <section className="nr-files">
        <h2>{t("选择原件","Select originals")}</h2>
        <p>{t("UTF-8 JSON，无 BOM，每份最多 32 KiB。文件名只在此页显示。切换系统会清空选择。","UTF-8 JSON without BOM, up to 32 KiB each. Filenames stay here. Switching systems clears the selection.")}</p>
        {roles.filter(key => config || (key !== "supplement" && key !== "trace")).map(role => {
          const slot = slots[role];
          const data = selected(slot);
          const required = role === "intent" || (!config && role === "readback");
          return <div key={role} className="nr-slot" data-role={role}>
            <label><strong>{labels[role]}</strong>
              <small>{required ? t("必选","Required") : t("可选","Optional")}</small>
              <span>{slot ? t("重新选择","Replace") : t("选文件","Choose file")}</span>
              <input type="file" accept=".json,application/json" onChange={event => {
                const f = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (f) change(role, f);
              }} />
            </label>
            {role === "trace" && <small>{t("仅接受 config_inquiry review 生成的轨迹。","Only traces from config_inquiry review.")}</small>}
            {slot && <div className="nr-selected">
              {data ? <>
                <div><bdi>{data.name}</bdi> · {data.bytes} B</div>
                <details key={data.sha256}><summary>SHA-256 · {data.sha256.slice(0, 10)}…{data.sha256.slice(-6)}</summary>
                  <code>{data.sha256}</code></details>
                {data.example && <button className="nr-save" onClick={() => download(data.name, data.raw)}>{t("下载示例文件","Save example file")}</button>}
              </> : "issue" in slot ? <span role="alert">{issueText(t, slot.issue)}</span> :
                <span role="status">{t("正在计算指纹…","Hashing…")}</span>}
              <button className="nr-clear" aria-label={t("移除","Remove ") + labels[role]} onClick={() => change(role)}>{t("移除","Remove")}</button>
            </div>}
            {role === "supplement" && sample && <button className="nr-supply" onClick={() => {
              invalidate(); setSlots({ ...slots, supplement: sample });
            }}>{t("补入示例回执","Add example receipt")}</button>}
          </div>;
        })}
        <p>{t("重开时请选择当时的全部原件和旧复核单。修改任何文件都需要重新核对。","Reopen with every original file and the saved review. Recheck after each change.")}</p>
        {slots.supplement && !slots.readback && <p role="alert">{t("补件必须与原始读回一起核对。","A supplement needs the original readback.")}</p>}
        {supplement && supplement.sha256 === selected(slots.readback)?.sha256 &&
          <p role="status" className="nr-warn">{t("补件和首次读回是同一份文件，没有新增证据。","The supplement is identical to the initial readback. No evidence was added.")}</p>}
        <div className="nr-submit">
          <button className="nr-check" disabled={busy || !available} onClick={() => run(false)}>
            <Icon name="check" />{slots.report ? t("复核旧单","Recheck saved review") : t("核对","Verify")}
          </button>
        </div>
      </section>
      <section className="nr-results" aria-live="polite" ref={findings}>
        {busy && <p role="status">{t("正在本机处理…","Processing locally…")}</p>}
        {error && <p role="alert">{issueText(t, error)}</p>}
        {!busy && !error && !result && <>
          <h2>{config ? t("能否证实原保存？","Can the original save be verified?")
            : t("记录和收藏状态一致吗？","Do the record and collection agree?")}</h2>
          <p>{config ? t("先核对意图与读回。若缺原回执，再补入同一请求的回执，对比两次判断。只有意图时也能排查缺失的证据。",
            "Check intent and readback first. If the receipt is missing, add it and compare both decisions. Intent alone can reveal missing evidence.")
            : t("用意图和作品详情核对作品、档期、评分及收藏。即使当前一致，也不能据此认定由本次导入造成。",
              "Compare intent and subject detail for identity, viewing period, rating and collection. Matching values cannot establish which import caused them.")}</p>
          <p>{empty ? t("没有文件？载入示例即可开始。","Load an example if you have no files.")
            : available ? t("文件已就绪。点击「核对」提交到本机服务。","Ready. Select Verify to send files to the local service.")
            : t("请补齐必选文件，或移除读取失败的文件。","Choose required files and clear any failed reads.")}</p>
        </>}
        {result && <div className="nr-result">
          <h2>{result.reopened ? t("旧复核单逐字节一致","Exact match to saved review") : t("核对结果","Review result")}</h2>
          {result.engine !== undefined && <p>{result.engine === "openjiuwen/rules"
            ? t("已按原件复算所附 openJiuwen 固定策略轨迹，不认证执行者身份。","Replayed the openJiuwen fixed-policy trace from the originals. Runner identity is unverified.")
            : t("已按原件复算所附离线规则轨迹，不认证执行者身份。","Replayed the offline rule trace from the originals. Runner identity is unverified.")}</p>}
          <div className="nr-comparison">{result.reviews.map((review, i) =>
            <Finding key={i} review={review} t={t} title={i ? t("补件后","After supplement") : t("初次核对","Initial review")} />)}</div>
          <button className="nr-export" onClick={() => download("review.json", result.raw)}><Icon name="file" />{t("下载复核单","Save review")}</button>
          <code>SHA-256 · {result.sha256}</code>
          {config && onReplay && final && ["ORIGINAL_RECEIPT_MISSING","ORIGINAL_RECEIPT_AND_HISTORY_MATCH"].includes(final.reason) &&
            final.checks.every(c=>c.ok || (c.name==="receipt" && c.ok===null)) &&
            <button className="nr-export nr-replay" disabled={busy} onClick={project}>
              {t("用末次核对结果建脱敏回归组","Build a masked suite from the last review")}
            </button>}
          {config && slots.readback && <OrderPreview key={result.sha256} slots={slots} sha={result.sha256} t={t} />}
          <p>{t("复核单不含原件。请分开保存文件。指纹不能证明签发者身份，结论不授权重发。",
            "Keep originals separately. The review contains no originals. Digests do not verify the issuer and no retry is authorized.")}</p>
        </div>}
      </section>
    </div>
  </>;
}

export default function NativeReview({ zh, onReplay }: { zh: boolean } & Replay) {
  const t: Text = (cn, en) => zh ? cn : en;
  const [system, setSystem] = useState<System>("config");
  return <div className="nr-review">
    <div className="nr-systems" role="group" aria-label={t("业务系统","System")}>
      {(["config", "acgn"] as const).map(key =>
        <button key={key} data-system={key} aria-pressed={key === system} onClick={() => setSystem(key)}>
          {key === "config" ? "ConfigCenter" : "ACGN History Analyzer"}
        </button>)}
    </div>
    <Files key={system} system={system} t={t} onReplay={onReplay} />
  </div>;
}
