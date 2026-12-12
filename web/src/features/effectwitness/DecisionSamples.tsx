import { useState } from "react";
import type { Label } from "./DecisionExercise";
import { reviewDecisions } from "./decisionAssessment";
import type { Handout, Reply } from "./decisionFiles";
import { DecisionReview } from "./DecisionReview";
import { useTrace } from "./DecisionTrace";

function strategy(l: Label, i: number) {
  return i === 0 ? l("按读回判断", "Follow readback") : l("一律继续", "Always proceed");
}

export function DecisionSamples({ input, l }: { input: Handout; l: Label }) {
  const trace = useTrace(input);
  return <section className="dq-samples">
    <h2>{l("同样六个案例，策略会怎么选？", "How did the two policies handle the same six cases?")}</h2>
    <p>{l("这是 openJiuwen 0.1.21 工作流在同一份题面上运行两种固定策略的记录。未调用大模型，答卷只表达建议。",
      "Two fixed policies ran through openJiuwen 0.1.21 on the same handout. No model calls. Each reply is advice only.")}</p>
    {trace ? <DecisionReview input={input} trace={trace} review={reviewDecisions(input, trace.replies)}
      labels={[strategy(l, 0), strategy(l, 1)]} l={l} /> :
      <p role="status">{trace === null ? l("对照记录核对失败，已隐藏结果。", "Sample check failed. Results hidden.")
        : l("正在核对两份原始答卷…", "Checking both original answers…")}</p>}
  </section>;
}

export function MyDecisions({ input, reply, l, edit }: {
  input: Handout; reply: Reply; l: Label; edit: (index: number) => void;
}) {
  const trace = useTrace(input);
  const [other, setOther] = useState<number | null>(null);
  const selected = other !== null && trace?.replies[other];
  const labels = [l("我的答卷", "My answers")];
  if (selected && other !== null) labels.push(strategy(l, other));
  const review = reviewDecisions(input, selected ? [reply, selected] : [reply]);
  return <>
    {trace && <div className="dq-opponent">
      <p>{l("与 openJiuwen 0.1.21 离线固定策略的答卷对照。题号栏只标记你自己的选择。",
        "Compare with a recorded openJiuwen 0.1.21 policy. The case list marks your choices only.")}</p>
      <div className="dq-filter" role="group" aria-label={l("选择对照策略", "Comparison policy")}>
        <button type="button" aria-pressed={other === null} onClick={() => setOther(null)}>{l("只看我的", "Mine only")}</button>
        {trace.replies.map((r, i) => <button type="button" key={r.pin} aria-pressed={other === i}
          onClick={() => setOther(i)}>{strategy(l, i)}</button>)}
      </div>
    </div>}
    <DecisionReview key={String(other)} input={input} review={review} labels={labels} edit={edit} l={l} trace={trace} />
  </>;
}
