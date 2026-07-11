import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

  it("detects business-facing nodes by urn even when label differs from downstream_assets[].name", () => {
    // node.label is "platform.tablename" while downstream_assets[].name is
    // the bare name — the join must go through urn (node.id <-> asset.urn),
    // not label/name, or this would silently stop matching.
    const rootUrn = "urn:li:dataset:(urn:li:dataPlatform:postgres,orders,PROD)";
    const dashboardUrn = "urn:li:dashboard:(looker,revenue)";
    render(
      <BlastRadiusGraph
        nodes={[
          { id: rootUrn, label: "postgres.orders", entity_type: "dataset", risk_color: "neutral" },
          { id: dashboardUrn, label: "looker.revenue_dashboard", entity_type: "dashboard", risk_color: "high" },
        ]}
        edges={[{ source: rootUrn, target: dashboardUrn }]}
        downstreamAssets={[
          {
            urn: dashboardUrn,
            name: "revenue_dashboard",
            entity_type: "dashboard",
            hop_distance: 1,
            is_business_facing: true,
          },
        ]}
      />,
    );

    const dashboardNode = screen
      .getAllByTestId("graph-node")
      .find((n) => n.getAttribute("data-node-id") === dashboardUrn);
    expect(dashboardNode?.getAttribute("data-business-facing")).toBe("true");
    expect(screen.getAllByTestId("business-facing-icon").length).toBe(1);
  });

  it("truncates a long platform.tablename label and exposes the full label via a title tooltip", () => {
    const rootUrn = "urn:li:dataset:(urn:li:dataPlatform:snowflake,customer_ltv_chart,PROD)";
    const fullLabel = "snowflake.customer_ltv_chart_extended_name";
    render(
      <BlastRadiusGraph
        nodes={[{ id: rootUrn, label: fullLabel, entity_type: "dataset", risk_color: "neutral" }]}
        edges={[]}
        downstreamAssets={[]}
      />,
    );

    const node = screen.getByTestId("graph-node");
    expect(node.textContent).not.toBe(fullLabel);
    expect(node.textContent).toContain("…");
    expect(node.querySelector("title")?.textContent).toBe(fullLabel);
  });

  it("renders auto-fit initially, and zoom in/reset toggle between fit and explicit sizing", async () => {
    const user = userEvent.setup();
    const impact = await getCanonicalImpact();
    render(
      <BlastRadiusGraph
        nodes={impact.graph.nodes}
        edges={impact.graph.edges}
        downstreamAssets={impact.downstream_assets}
      />,
    );

    const svg = screen.getByTestId("blast-radius-graph");
    const resetBtn = screen.getByRole("button", { name: "Reset zoom to fit" });

    // Initial: auto-fit — same "width=100%, browser-scaled" rendering as
    // before zoom controls existed.
    expect(svg.getAttribute("width")).toBe("100%");
    expect(resetBtn.textContent).toBe("Fit");

    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    const widthAfterFirstZoom = Number(svg.getAttribute("width"));
    expect(widthAfterFirstZoom).toBeGreaterThan(0);
    expect(resetBtn.textContent).toBe("100%");

    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(Number(svg.getAttribute("width"))).toBeGreaterThan(widthAfterFirstZoom);

    await user.click(resetBtn);
    expect(svg.getAttribute("width")).toBe("100%");
    expect(resetBtn.textContent).toBe("Fit");
  });

  it("disables zoom out/in buttons once the scale bounds are reached", async () => {
    const user = userEvent.setup();
    const impact = await getCanonicalImpact();
    render(
      <BlastRadiusGraph
        nodes={impact.graph.nodes}
        edges={impact.graph.edges}
        downstreamAssets={impact.downstream_assets}
      />,
    );

    const zoomOut = screen.getByRole("button", { name: "Zoom out" });
    const zoomIn = screen.getByRole("button", { name: "Zoom in" });

    for (let i = 0; i < 10; i++) {
      await user.click(zoomOut);
    }
    expect(zoomOut).toBeDisabled();

    for (let i = 0; i < 15; i++) {
      await user.click(zoomIn);
    }
    expect(zoomIn).toBeDisabled();
  });
});
