import type { WriteBackResult } from "../types";

interface ScreenWriteBackProps {
  onConfirm: () => void;
  result: WriteBackResult | null;
  loading: boolean;
  error: string | null;
}

/** Write-back only ever fires from this button — never automatically. */
export function ScreenWriteBack({ onConfirm, result, loading, error }: ScreenWriteBackProps) {
  return (
    <div className="card screen-write-back">
      <h2>Persist planned change to DataHub</h2>
      {!result && (
        <>
          <p className="text-secondary">
            This writes a planned-change record into DataHub metadata. Nothing is written until
            you confirm.
          </p>
          <button type="button" className="btn-primary" onClick={onConfirm} disabled={loading}>
            {loading ? "Writing…" : "Confirm write-back"}
          </button>
        </>
      )}
      {error && (
        <p className="parse-error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <div className={result.success ? "write-back-success" : "write-back-failure"} role="status">
          <p>{result.success ? "Write-back succeeded" : "Write-back failed"}</p>
          <p>{result.summary}</p>
          {result.error && <p className="parse-error">{result.error}</p>}
        </div>
      )}
    </div>
  );
}
