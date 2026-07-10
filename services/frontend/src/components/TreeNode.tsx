import type { ReactNode } from "react";

interface TreeNodeProps {
  depth: number;
  label: ReactNode;
  /** undefined => leaf (no caret). true/false => collapsible row. */
  expanded?: boolean;
  onToggle?: () => void;
  /** Primary row click (browse). Falls back to onToggle when omitted. */
  onActivate?: () => void;
  selected?: boolean;
  updated?: boolean;
  icon?: ReactNode;
  /** Right-aligned meta (type, count, badge). */
  trailing?: ReactNode;
}

/** One indented, optionally collapsible row of the asset tree. Purely
 * presentational — the parent renders children below when `expanded`. */
export function TreeNode({
  depth,
  label,
  expanded,
  onToggle,
  onActivate,
  selected,
  updated,
  icon,
  trailing,
}: TreeNodeProps) {
  const collapsible = expanded !== undefined;
  const classes = ["tree-row"];
  if (selected) classes.push("tree-row-selected");
  if (updated) classes.push("tree-row-updated");

  return (
    <div className={classes.join(" ")} style={{ paddingLeft: `${8 + depth * 16}px` }}>
      {collapsible ? (
        <button
          type="button"
          className="tree-caret"
          aria-expanded={expanded}
          aria-label={expanded ? "Collapse" : "Expand"}
          onClick={onToggle}
        >
          <span className={expanded ? "tree-caret-open" : ""}>▸</span>
        </button>
      ) : (
        <span className="tree-caret-spacer" aria-hidden="true" />
      )}
      {icon && <span className="tree-icon" aria-hidden="true">{icon}</span>}
      <button
        type="button"
        className="tree-label"
        onClick={onActivate ?? onToggle}
      >
        {label}
      </button>
      {trailing && <span className="tree-trailing">{trailing}</span>}
    </div>
  );
}
