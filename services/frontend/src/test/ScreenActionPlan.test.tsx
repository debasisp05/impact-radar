import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ScreenActionPlan } from "../components/ScreenActionPlan";
import { mockClient } from "../api/mocks";
import type { ChangeAnalysis } from "../types";

async function analysisFor(text: string): Promise<ChangeAnalysis> {
  const result = await mockClient.submitChangeRequest(text);
  if (result.kind !== "analysis") throw new Error("expected analysis");
  return result.data;
}

describe("ScreenActionPlan", () => {
  it("shows visibly different recommendations for a rename vs a drop-column scenario", async () => {
    const renameAnalysis = await analysisFor("Rename customer_id to cust_uid in the orders table.");
    const dropAnalysis = await analysisFor("Drop the legacy_flag column from the shipments table.");

    const { unmount } = render(<ScreenActionPlan analysis={renameAnalysis} onNext={() => {}} />);
    const renameActions = screen
      .getAllByText(/./, { selector: ".recommendation-action" })
      .map((el) => el.textContent);
    unmount();

    render(<ScreenActionPlan analysis={dropAnalysis} onNext={() => {}} />);
    const dropActions = screen
      .getAllByText(/./, { selector: ".recommendation-action" })
      .map((el) => el.textContent);

    expect(renameActions).not.toEqual(dropActions);
    expect(renameActions.some((a) => a?.toLowerCase().includes("alias"))).toBe(true);
    expect(renameActions.some((a) => a?.toLowerCase().includes("cutover"))).toBe(true);
    expect(dropActions.some((a) => a?.toLowerCase().includes("deprecation window"))).toBe(true);
  });
});
