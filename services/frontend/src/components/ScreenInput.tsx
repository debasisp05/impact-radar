import { useEffect, useState } from "react";
import type { ParseError } from "../types";

interface ScreenInputProps {
  onSubmit: (text: string) => void;
  loading: boolean;
  parseError: ParseError | null;
  /** Text pushed in from the asset tree; syncs into the box when it changes. */
  prefill?: string | null;
}

const SAMPLE_PROMPTS = [
  "Rename customer_id to cust_uid in the orders table.",
  "Drop the legacy_flag column from the shipments table.",
  "Deprecate the orders dataset.",
];

export function ScreenInput({ onSubmit, loading, parseError, prefill }: ScreenInputProps) {
  const [text, setText] = useState(prefill ?? "");

  // When the tree pushes a new prefill, replace the box contents.
  useEffect(() => {
    if (prefill) setText(prefill);
  }, [prefill]);

  const submit = () => {
    if (text.trim().length === 0) return;
    onSubmit(text.trim());
  };

  return (
    <div className="card screen-input">
      <h2>Describe a change</h2>
      <p className="text-secondary">
        Plain English. Rename column, drop column, or deprecate dataset are supported.
      </p>
      <textarea
        aria-label="Change request"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={3}
        placeholder="e.g. Rename customer_id to cust_uid in the orders table."
      />
      <div className="chip-row">
        {SAMPLE_PROMPTS.map((prompt) => (
          <button key={prompt} type="button" className="chip" onClick={() => setText(prompt)}>
            {prompt}
          </button>
        ))}
      </div>
      {parseError && (
        <p className="parse-error" role="alert">
          {parseError.message} Supported: {parseError.supported_change_types.join(", ")}
        </p>
      )}
      <button type="button" className="btn-primary" onClick={submit} disabled={loading}>
        {loading ? "Analyzing…" : "Analyze impact"}
      </button>
    </div>
  );
}
