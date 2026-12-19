import { useState } from "react";
import { requestLimit } from "./supplementRequest";

type Props = {
  label: (zh: string, en: string) => string;
  name: "earlierList" | "requestedList";
  value: string;
  onChange: (text: string) => void;
};

export function RequestInput({ label, name, value, onChange }: Props) {
  const [tooLong, setTooLong] = useState(false);
  const earlier = name === "earlierList";
  return <>
    <label>{earlier ? label("在本机比对，请只粘贴清单", "Paste only the list for local comparison")
      : label("粘贴对方的完整补交清单，修改会清空选择", "Paste the full missing file list. Editing clears the selection.")}
      <textarea name={name} rows={earlier ? 3 : 4} spellCheck={false} autoComplete="off"
        aria-invalid={tooLong} value={value} onChange={event => {
          // Native maxLength silently drops a pasted suffix before validation.
          const text = event.target.value;
          const reject = text.length > requestLimit;
          setTooLong(reject);
          onChange(reject ? "" : text);
        }} />
    </label>
    {tooLong && <p role="alert">{label(
      "清单超过 2,048 个字符，已整段清空。请只粘贴从 RunProof 到调查标识的完整清单。",
      "List exceeds 2,048 characters. Input cleared. Paste only the full list from RunProof through the review ID.")}</p>}
  </>;
}
