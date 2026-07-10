import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";

describe("execution log pane (right pane, against the mock API)", () => {
  const logRegion = () => screen.getByRole("complementary", { name: /Execution log/i });

  it("shows the empty state before any change request is submitted", () => {
    render(<App />);
    expect(within(logRegion()).getByText(/No execution yet/)).toBeInTheDocument();
  });

  it("replays pipeline-stage events once the canonical analysis completes", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(
      screen.getByRole("button", { name: /Rename customer_id to cust_uid in the orders table\./ }),
    );
    await user.click(screen.getByRole("button", { name: /Analyze impact/ }));
    await screen.findByRole("heading", { level: 3, name: /downstream assets/ });

    const log = logRegion();
    expect(await within(log).findByText(/Resolved orders/)).toBeInTheDocument();
    expect(within(log).getByText(/downstream asset\(s\) found/)).toBeInTheDocument();
    expect(within(log).getByText(/Risk: High/)).toBeInTheDocument();
  });

  it("streams the write-back agent's tool-call activity during confirm write-back", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(
      screen.getByRole("button", { name: /Rename customer_id to cust_uid in the orders table\./ }),
    );
    await user.click(screen.getByRole("button", { name: /Analyze impact/ }));
    await screen.findByRole("heading", { level: 3, name: /downstream assets/ });

    await user.click(screen.getByRole("button", { name: /View action plan/ }));
    await screen.findByTestId("recommendation-list");
    await user.click(screen.getByRole("button", { name: /Proceed to write-back/ }));
    await user.click(await screen.findByRole("button", { name: /Confirm write-back/ }));
    await screen.findByText(/Documentation updated on orders/);

    const log = logRegion();
    expect(await within(log).findByText(/calling update_description/)).toBeInTheDocument();
    expect(within(log).getByText(/Write-back succeeded/)).toBeInTheDocument();
    // Analysis-phase lines are still there — one accumulating log across the flow.
    expect(within(log).getByText(/Risk: High/)).toBeInTheDocument();
  });
});
