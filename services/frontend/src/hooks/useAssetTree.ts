import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { AssetDetail, PlatformGroup } from "../types";

const SEED_QUERY = "orders";

export interface AssetTreeState {
  query: string;
  groups: PlatformGroup[];
  loading: boolean;
  error: string | null;
  expandedPlatforms: Set<string>;
  expandedAssets: Set<string>;
  detailByUrn: Record<string, AssetDetail>;
  detailLoading: Set<string>;
  selectedUrn: string | null;
  updatedUrn: string | null;
}

/** Drives the left-pane asset tree: a seeded search (platform -> asset roots)
 * plus lazy per-asset detail (columns + docs) loaded on first expand. Kept
 * separate from the wizard flow hook — the two panes share only the URN of the
 * asset written back (markUpdated). */
export function useAssetTree() {
  const [query, setQuery] = useState(SEED_QUERY);
  const [groups, setGroups] = useState<PlatformGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedPlatforms, setExpandedPlatforms] = useState<Set<string>>(new Set());
  const [expandedAssets, setExpandedAssets] = useState<Set<string>>(new Set());
  const [detailByUrn, setDetailByUrn] = useState<Record<string, AssetDetail>>({});
  const [detailLoading, setDetailLoading] = useState<Set<string>>(new Set());
  const [selectedUrn, setSelectedUrn] = useState<string | null>(null);
  const [updatedUrn, setUpdatedUrn] = useState<string | null>(null);

  const search = useCallback(async (q: string) => {
    setQuery(q);
    setLoading(true);
    setError(null);
    try {
      const result = await api.searchAssets(q);
      setGroups(result.groups);
      // Expand every platform group by default so the tree reads as a catalog.
      setExpandedPlatforms(new Set(result.groups.map((g) => g.platform)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Asset search failed.");
      setGroups([]);
    } finally {
      setLoading(false);
    }
  }, []);

  // Seed on mount.
  useEffect(() => {
    void search(SEED_QUERY);
  }, [search]);

  const togglePlatform = useCallback((platform: string) => {
    setExpandedPlatforms((prev) => {
      const next = new Set(prev);
      next.has(platform) ? next.delete(platform) : next.add(platform);
      return next;
    });
  }, []);

  // In-flight URNs tracked in a ref, not state: a functional setState updater
  // does not run synchronously in React 18, so reading a flag it sets right
  // after the call is unreliable. A ref reads/writes immediately.
  const inFlight = useRef<Set<string>>(new Set());

  const loadDetail = useCallback(async (urn: string) => {
    if (inFlight.current.has(urn)) return; // dedupe concurrent fetches
    inFlight.current.add(urn);
    setDetailLoading((prev) => new Set(prev).add(urn));
    try {
      const detail = await api.getAssetDetail(urn);
      setDetailByUrn((prev) => ({ ...prev, [urn]: detail }));
    } catch {
      // Leave uncached; the row shows no columns. Non-fatal for browsing.
    } finally {
      inFlight.current.delete(urn);
      setDetailLoading((prev) => {
        const next = new Set(prev);
        next.delete(urn);
        return next;
      });
    }
  }, []);

  const toggleAsset = useCallback(
    (urn: string) => {
      // Decide expand/collapse from the current closure value, not from inside
      // the updater (which runs later) — otherwise the lazy-load never fires.
      const willExpand = !expandedAssets.has(urn);
      setExpandedAssets((prev) => {
        const next = new Set(prev);
        willExpand ? next.add(urn) : next.delete(urn);
        return next;
      });
      if (willExpand && !detailByUrn[urn]) {
        void loadDetail(urn);
      }
    },
    [expandedAssets, detailByUrn, loadDetail],
  );

  const select = useCallback((urn: string) => {
    setSelectedUrn(urn);
  }, []);

  /** Called after a successful write-back: highlight the asset, expand it, and
   * make sure its detail (documentation) is loaded so the note is visible. */
  const markUpdated = useCallback(
    (urn: string) => {
      setUpdatedUrn(urn);
      setExpandedAssets((prev) => new Set(prev).add(urn));
      if (!detailByUrn[urn]) void loadDetail(urn);
    },
    [detailByUrn, loadDetail],
  );

  const state: AssetTreeState = {
    query,
    groups,
    loading,
    error,
    expandedPlatforms,
    expandedAssets,
    detailByUrn,
    detailLoading,
    selectedUrn,
    updatedUrn,
  };

  return { state, search, togglePlatform, toggleAsset, select, markUpdated };
}
