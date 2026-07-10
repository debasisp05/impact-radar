import type { WriteBackResult } from "../types";

interface ScreenWriteBackProps {
  onConfirm: () => void;
  result: WriteBackResult | null;
  loading: boolean;
  error: string | null;
  /** Resolved asset name, for the "Documentation updated on X" headline. */
  assetName?: string;
}

/** Write-back only ever fires from this button — never automatically. Once a
 * result exists the button is gone (write-back is terminal); revisiting the
 * step just shows the recorded outcome. */
export function ScreenWriteBack({ onConfirm, result, loading, error, assetName }: ScreenWriteBackProps) {
  return (
    <div className="card screen-write-back">
      <h2>Persist planned change to DataHub</h2>
      {!result && (
        <>
          <p className="text-secondary">
            This appends a planned-change note to the asset's documentation in DataHub. Nothing is
            written until you confirm.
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
          <p className="write-back-headline">
            {result.success
              ? `✓ Documentation updated on ${assetName ?? result.urn}`
              : "Write-back failed"}
          </p>
          <p>{result.summary}</p>
          {result.success && (
            <p className="text-secondary write-back-meta">
              Persisted as: <code>{result.applied_as}</code> · see the highlighted asset in the tree ←
            </p>
          )}
          {result.error && <p className="parse-error">{result.error}</p>}
        </div>
      )}
    </div>
  );
}
