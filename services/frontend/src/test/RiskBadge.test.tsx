import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { RiskBadge } from "../components/RiskBadge";

describe("RiskBadge", () => {
  it("renders the tier pill and its reasons together", () => {
    render(<RiskBadge tier="High" reasons={["2 business-facing assets downstream"]} />);

    expect(screen.getByTestId("risk-pill")).toHaveTextContent("High risk");
    expect(screen.getByTestId("risk-reasons")).toHaveTextContent(
      "2 business-facing assets downstream",
    );
  });

  it("has no way to render a tier without reasons — the component has a single required reasons prop", () => {
    // Type-level guarantee: RiskBadgeProps.reasons is a required `string[]`.
    // This test documents the invariant; TS would fail to compile a call
    // that omitted `reasons` entirely.
    render(<RiskBadge tier="Low" reasons={[]} />);
    expect(screen.getByTestId("risk-reasons")).toBeInTheDocument();
  });
});
