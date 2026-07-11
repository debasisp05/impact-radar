import { useState } from "react";
import type { DownstreamAsset, GraphEdge, GraphNode } from "../types";
import "./BlastRadiusGraph.css";

interface BlastRadiusGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  downstreamAssets: DownstreamAsset[];
}

interface PositionedNode extends GraphNode {
  hop: number;
  x: number;
  y: number;
  isBusinessFacing: boolean;
}

const COLUMN_WIDTH = 260;
const ROW_HEIGHT = 70;
const NODE_WIDTH = 200;
const NODE_HEIGHT = 44;
const MARGIN = 24;
// Labels are now "platform.tablename" (e.g. "snowflake.customer_ltv_chart"),
// longer than the bare names this was originally tuned for — sized to fit
// NODE_WIDTH at fontSize 13 monospace with the 12px left offset below.
const LABEL_CHAR_BUDGET = 24;

const MIN_SCALE = 0.5;
const MAX_SCALE = 2;
const ZOOM_STEP = 1.25;

/**
 * hop_distance lives on `downstream_assets`, not on graph nodes, and the
 * contract doesn't specify how graph.nodes join to downstream_assets beyond
 * matching display name. We derive hop purely from edge topology (BFS from
 * nodes with no incoming edge = the changed asset) so layout doesn't depend
 * on that join, and use the name join only for the business-facing icon.
 */
export function computeLayout(nodes: GraphNode[], edges: GraphEdge[]): PositionedNode[][] {
  const hasIncoming = new Set(edges.map((e) => e.target));
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    if (!adjacency.has(edge.source)) adjacency.set(edge.source, []);
    adjacency.get(edge.source)!.push(edge.target);
  }

  const roots = nodes.filter((n) => !hasIncoming.has(n.id));
  const hopById = new Map<string, number>();
  const queue: string[] = [];
  for (const root of roots) {
    hopById.set(root.id, 0);
    queue.push(root.id);
  }

  while (queue.length > 0) {
    const id = queue.shift()!;
    const hop = hopById.get(id)!;
    for (const next of adjacency.get(id) ?? []) {
      if (!hopById.has(next)) {
        hopById.set(next, hop + 1);
        queue.push(next);
      }
    }
  }

  const maxKnownHop = Math.max(0, ...Array.from(hopById.values()));
  for (const node of nodes) {
    if (!hopById.has(node.id)) hopById.set(node.id, maxKnownHop + 1);
  }

  const columns = new Map<number, GraphNode[]>();
  for (const node of nodes) {
    const hop = hopById.get(node.id)!;
    if (!columns.has(hop)) columns.set(hop, []);
    columns.get(hop)!.push(node);
  }

  const sortedHops = Array.from(columns.keys()).sort((a, b) => a - b);
  return sortedHops.map((hop) =>
    columns.get(hop)!.map((node, row) => ({
      ...node,
      hop,
      x: MARGIN + hop * COLUMN_WIDTH,
      y: MARGIN + row * ROW_HEIGHT,
      isBusinessFacing: false,
    })),
  );
}

const RISK_COLOR_VAR: Record<GraphNode["risk_color"], string> = {
  neutral: "var(--border-strong)",
  low: "var(--risk-low)",
  medium: "var(--risk-medium)",
  high: "var(--risk-high)",
};

export function BlastRadiusGraph({ nodes, edges, downstreamAssets }: BlastRadiusGraphProps) {
  // null = auto-fit: the svg fills its container width and shrinks/grows
  // proportionally via the browser's native viewBox scaling, same as the
  // graph's original (pre-zoom-controls) behavior. A zoom click "un-fits"
  // it to an explicit pixel size from there; the reset button returns to
  // auto-fit rather than to a fixed 100%, since 100% may not be what was
  // showing initially for a wide graph.
  const [scale, setScale] = useState<number | null>(null);

  // Joined by urn, not display name: graph.nodes[].id and
  // downstream_assets[].urn are always the same urn (both come from the
  // same DownstreamAsset server-side), whereas node.label now carries a
  // "platform.name" prefix that no longer equals the bare asset name.
  const businessFacingByUrn = new Set(
    downstreamAssets.filter((a) => a.is_business_facing).map((a) => a.urn),
  );

  const columns = computeLayout(nodes, edges).map((col) =>
    col.map((n) => ({ ...n, isBusinessFacing: businessFacingByUrn.has(n.id) })),
  );
  const positioned = columns.flat();
  const positionById = new Map(positioned.map((n) => [n.id, n]));

  const width = MARGIN * 2 + (Math.max(0, ...positioned.map((n) => n.hop)) + 1) * COLUMN_WIDTH;
  const maxRows = Math.max(1, ...columns.map((c) => c.length));
  const height = MARGIN * 2 + maxRows * ROW_HEIGHT;

  return (
    <div className="blast-radius-graph">
      <div className="graph-toolbar">
        <button
          type="button"
          className="btn-secondary"
          aria-label="Zoom out"
          disabled={scale !== null && scale <= MIN_SCALE}
          onClick={() =>
            setScale((s) => (s === null ? 1 / ZOOM_STEP : Math.max(MIN_SCALE, s / ZOOM_STEP)))
          }
        >
          −
        </button>
        <button
          type="button"
          className="chip"
          aria-label="Reset zoom to fit"
          onClick={() => setScale(null)}
        >
          {scale === null ? "Fit" : `${Math.round(scale * 100)}%`}
        </button>
        <button
          type="button"
          className="btn-secondary"
          aria-label="Zoom in"
          disabled={scale !== null && scale >= MAX_SCALE}
          onClick={() => setScale((s) => (s === null ? 1 : Math.min(MAX_SCALE, s * ZOOM_STEP)))}
        >
          +
        </button>
      </div>
      <div className="graph-viewport">
        <svg
          role="img"
          aria-label="Blast radius graph"
          width={scale === null ? "100%" : width * scale}
          height={scale === null ? undefined : height * scale}
          viewBox={`0 0 ${width} ${height}`}
          style={{ background: "var(--bg-page)" }}
          data-testid="blast-radius-graph"
        >
          <g data-testid="graph-edges">
            {edges.map((edge) => {
              const source = positionById.get(edge.source);
              const target = positionById.get(edge.target);
              if (!source || !target) return null;
              return (
                <line
                  key={`${edge.source}-${edge.target}`}
                  x1={source.x + NODE_WIDTH}
                  y1={source.y + NODE_HEIGHT / 2}
                  x2={target.x}
                  y2={target.y + NODE_HEIGHT / 2}
                  stroke="var(--border-strong)"
                  strokeWidth={1}
                  data-testid="graph-edge"
                  data-source={edge.source}
                  data-target={edge.target}
                />
              );
            })}
          </g>
          <g data-testid="graph-nodes">
            {positioned.map((node) => (
              <g
                key={node.id}
                data-testid="graph-node"
                data-node-id={node.id}
                data-risk-color={node.risk_color}
                data-business-facing={node.isBusinessFacing}
              >
                <rect
                  x={node.x}
                  y={node.y}
                  width={NODE_WIDTH}
                  height={NODE_HEIGHT}
                  rx={8}
                  fill="var(--bg-surface)"
                  stroke={RISK_COLOR_VAR[node.risk_color]}
                  strokeWidth={node.risk_color === "neutral" ? 1 : 2}
                />
                <text
                  x={node.x + 12}
                  y={node.y + NODE_HEIGHT / 2 + 4}
                  fill="var(--text-primary)"
                  fontSize={13}
                  fontFamily="var(--font-mono)"
                >
                  {node.label.length > LABEL_CHAR_BUDGET
                    ? `${node.label.slice(0, LABEL_CHAR_BUDGET - 1)}…`
                    : node.label}
                </text>
                {/* Full, untruncated label on hover for every node — the label
                   truncates at LABEL_CHAR_BUDGET chars above, so this is the only
                   way to recover a long "platform.tablename" label. */}
                <title>{node.isBusinessFacing ? `${node.label} is business-facing` : node.label}</title>
                {node.isBusinessFacing && (
                  <circle
                    cx={node.x + NODE_WIDTH - 10}
                    cy={node.y + 10}
                    r={4}
                    fill="var(--accent-teal)"
                    data-testid="business-facing-icon"
                  />
                )}
              </g>
            ))}
          </g>
        </svg>
      </div>
    </div>
  );
}
