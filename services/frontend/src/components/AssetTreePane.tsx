import { useState } from "react";
import type { AssetSummary } from "../types";
import type { useAssetTree } from "../hooks/useAssetTree";
import { TreeNode } from "./TreeNode";

interface AssetTreePaneProps {
  tree: ReturnType<typeof useAssetTree>;
  /** Prefill the change-request input with a template built from an asset
   * (and optionally a column) and jump to the input step. */
  onUseAsset: (text: string) => void;
  /** The just-written planned-change note, shown under the updated asset's
   * documentation (the live description aspect won't reflect it in mock mode). */
  writeBackNote?: { urn: string; summary: string } | null;
}

function prefillText(assetName: string, column?: string): string {
  const col = column ?? "<column>";
  return `Rename ${col} to <new_name> in the ${assetName} table.`;
}

const PLATFORM_ICONS: Record<string, string> = {
  postgres: "🐘",
  snowflake: "❄️",
  dbt: "🧱",
  s3: "🪣",
  tableau: "📊",
  looker: "📈",
  bigquery: "🔵",
};

export function AssetTreePane({ tree, onUseAsset, writeBackNote }: AssetTreePaneProps) {
  const { state, search, togglePlatform, toggleAsset, select } = tree;
  const [queryInput, setQueryInput] = useState(state.query);

  const runSearch = () => {
    const q = queryInput.trim();
    if (q.length > 0) void search(q);
  };

  const renderAsset = (asset: AssetSummary, depth: number) => {
    const expanded = state.expandedAssets.has(asset.urn);
    const detail = state.detailByUrn[asset.urn];
    const isLoading = state.detailLoading.has(asset.urn);
    const isUpdated = state.updatedUrn === asset.urn;
    const noteForThis = writeBackNote && writeBackNote.urn === asset.urn ? writeBackNote : null;

    return (
      <li key={asset.urn} className="tree-asset">
        <TreeNode
          depth={depth}
          label={asset.name}
          icon="▤"
          expanded={expanded}
          onToggle={() => toggleAsset(asset.urn)}
          onActivate={() => {
            select(asset.urn);
            toggleAsset(asset.urn);
          }}
          selected={state.selectedUrn === asset.urn}
          updated={isUpdated}
          trailing={isUpdated ? <span className="tree-badge">updated</span> : null}
        />
        {expanded && (
          <div className="tree-detail" style={{ paddingLeft: `${8 + (depth + 1) * 16}px` }}>
            {isLoading && <p className="tree-hint">Loading columns…</p>}
            {detail && (
              <>
                <div className="tree-doc">
                  <span className="tree-doc-label">Documentation</span>
                  <p className="tree-doc-text">
                    {detail.description ?? "No documentation recorded."}
                  </p>
                  {noteForThis && (
                    <p className="tree-doc-note" role="status">
                      ✓ {noteForThis.summary}
                    </p>
                  )}
                  {detail.documentation_links.length > 0 && (
                    <ul className="tree-doc-links">
                      {detail.documentation_links.map((l) => (
                        <li key={l.title}>{l.title}</li>
                      ))}
                    </ul>
                  )}
                </div>
                {detail.columns.length > 0 && (
                  <ul className="tree-columns">
                    {detail.columns.map((c) => (
                      <li key={c.field_path} className="tree-column">
                        <button
                          type="button"
                          className="tree-column-name mono"
                          title={`Use ${c.field_path} in a change request`}
                          onClick={() => onUseAsset(prefillText(asset.name, c.field_path))}
                        >
                          {c.field_path}
                        </button>
                        {c.native_type && <span className="tree-column-type">{c.native_type}</span>}
                        {c.glossary_terms.map((t) => (
                          <span key={t} className="tree-term">{t}</span>
                        ))}
                      </li>
                    ))}
                  </ul>
                )}
                <button
                  type="button"
                  className="btn-secondary tree-use-btn"
                  onClick={() => onUseAsset(prefillText(asset.name))}
                >
                  Use in change request →
                </button>
              </>
            )}
          </div>
        )}
      </li>
    );
  };

  return (
    <aside className="asset-tree-pane" aria-label="Asset catalog">
      <div className="asset-tree-search">
        <input
          type="search"
          aria-label="Search assets"
          value={queryInput}
          placeholder="Search assets…"
          onChange={(e) => setQueryInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") runSearch();
          }}
        />
        <button type="button" className="btn-secondary" onClick={runSearch}>
          Search
        </button>
      </div>

      {state.loading && <p className="tree-hint">Searching…</p>}
      {state.error && (
        <p className="parse-error" role="alert">
          {state.error}
        </p>
      )}
      {!state.loading && !state.error && state.groups.length === 0 && (
        <p className="tree-hint">No assets match “{state.query}”.</p>
      )}

      <ul className="tree-root">
        {state.groups.map((group) => {
          const open = state.expandedPlatforms.has(group.platform);
          return (
            <li key={group.platform}>
              <TreeNode
                depth={0}
                label={group.platform}
                icon={PLATFORM_ICONS[group.platform] ?? "🗄️"}
                expanded={open}
                onToggle={() => togglePlatform(group.platform)}
                trailing={<span className="tree-count">{group.assets.length}</span>}
              />
              {open && (
                <ul className="tree-assets">
                  {group.assets.map((asset) => renderAsset(asset, 1))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
