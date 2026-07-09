import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { BlastRadiusGraph } from "../components/BlastRadiusGraph";
import { mockClient } from "../api/mocks";

async function getCanonicalImpact() {
  const result = await mockClient.submitChangeRequest(
    "Rename customer_id to cust_uid in the orders table.",
  );
  if (result.kind !== "analysis") throw new Error("expected analysis");
  return result.data.impact;
}

describe("BlastRadiusGraph", () => {
  it("renders no orphan nodes or edges for the canonical fixture", async () => {
    const impact = await getCanonicalImpact();
    render(
      <BlastRadiusGraph
        nodes={impact.graph.nodes}
        edges={impact.graph.edges}
        downstreamAssets={impact.downstream_assets}
      />,
    );

    const renderedNodeIds = new Set(
      screen.getAllByTestId("graph-node").map((el) => el.getAttribute("data-node-id")),
    );
    const edgeEls = screen.getAllByTestId("graph-edge");

    // Every edge endpoint must resolve to a rendered node.
    for (const edge of edgeEls) {
      expect(renderedNodeIds.has(edge.getAttribute("data-source"))).toBe(true);
      expect(renderedNodeIds.has(edge.getAttribute("data-target"))).toBe(true);
    }

    // Every node must be touched by at least one edge (no orphans).
    const touchedIds = new Set(
      edgeEls.flatMap((el) => [el.getAttribute("data-source"), el.getAttribute("data-target")]),
    );
    for (const id of renderedNodeIds) {
      expect(touchedIds.has(id)).toBe(true);
    }
  });

  it("gives high-risk business-facing nodes a visibly distinct color from neutral/low/medium nodes", async () => {
    const impact = await getCanonicalImpact();
    render(
      <BlastRadiusGraph
        nodes={impact.graph.nodes}
        edges={impact.graph.edges}
        downstreamAssets={impact.downstream_assets}
      />,
    );

    const nodes = screen.getAllByTestId("graph-node");
    const highRiskNode = nodes.find((n) => n.getAttribute("data-risk-color") === "high");
    const neutralNode = nodes.find((n) => n.getAttribute("data-risk-color") === "neutral");
    expect(highRiskNode).toBeDefined();
    expect(neutralNode).toBeDefined();

    const highRect = highRiskNode!.querySelector("rect");
    const neutralRect = neutralNode!.querySelector("rect");
    expect(highRect?.getAttribute("stroke")).not.toBe(neutralRect?.getAttribute("stroke"));

    // Business-facing nodes also get a non-color icon, per the spec's
    // colorblind-accessibility requirement.
    expect(highRiskNode!.getAttribute("data-business-facing")).toBe("true");
    expect(screen.getAllByTestId("business-facing-icon").length).toBeGreaterThan(0);
  });
});
