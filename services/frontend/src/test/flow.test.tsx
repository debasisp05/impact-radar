import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";

describe("end-to-end flow (against the mock API)", () => {
  it("AC1: walks the canonical demo input from screen 1 through screen 4", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(
      screen.getByRole("button", { name: /Rename customer_id to cust_uid in the orders table\./ }),
    );
    await user.click(screen.getByRole("button", { name: /Analyze impact/ }));

    expect(await screen.findByRole("heading", { level: 3, name: /downstream assets/ })).toBeInTheDocument();
    expect(screen.getByTestId("risk-pill")).toHaveTextContent("High risk");

    await user.click(screen.getByRole("button", { name: /View action plan/ }));
    expect(await screen.findByTestId("recommendation-list")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Proceed to write-back/ }));
    await user.click(await screen.findByRole("button", { name: /Confirm write-back/ }));

    expect(await screen.findByText(/Documentation updated on orders/)).toBeInTheDocument();
    // The recorded note is surfaced both in the write-back panel and, as the
    // highlight, under the updated asset's documentation in the tree.
    expect(
      screen.getAllByText(/Planned rename \(customer_id -> cust_uid\)/).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it("AC4: a disambiguation case shows a visible choice UI instead of silently picking a candidate", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /Deprecate the orders dataset\./ }));
    await user.click(screen.getByRole("button", { name: /Analyze impact/ }));

    const candidateList = await screen.findByTestId("candidate-list");
    expect(candidateList).toBeInTheDocument();
    // Both ambiguous candidates are shown — nothing was auto-selected.
    expect(screen.getAllByRole("button", { name: /Select/ })).toHaveLength(2);
    expect(screen.queryByRole("heading", { level: 3, name: /downstream assets/ })).not.toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: /Select/ })[0]);

    expect(
      await screen.findByRole("heading", { level: 3, name: /downstream assets/ }),
    ).toBeInTheDocument();
  });
});

describe("step navigation (free back/forth, write-back terminal)", () => {
  const analyzeRename = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(
      screen.getByRole("button", { name: /Rename customer_id to cust_uid in the orders table\./ }),
    );
    await user.click(screen.getByRole("button", { name: /Analyze impact/ }));
    await screen.findByRole("heading", { level: 3, name: /downstream assets/ });
  };

  it("disables analysis steps until an analysis exists, then enables them", async () => {
    const user = userEvent.setup();
    render(<App />);

    // Before any analysis, downstream steps are not reachable.
    expect(screen.getByRole("button", { name: /Impact view/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Action plan/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Write-back/ })).toBeDisabled();

    await analyzeRename(user);

    expect(screen.getByRole("button", { name: /Impact view/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Action plan/ })).toBeEnabled();
  });

  it("navigates back and forth between steps without losing the analysis", async () => {
    const user = userEvent.setup();
    render(<App />);
    await analyzeRename(user);

    // Jump straight to the action plan via the header nav.
    await user.click(screen.getByRole("button", { name: /Action plan/ }));
    expect(await screen.findByTestId("recommendation-list")).toBeInTheDocument();

    // Go back to the impact view — analysis is preserved.
    await user.click(screen.getByRole("button", { name: /Impact view/ }));
    expect(
      await screen.findByRole("heading", { level: 3, name: /downstream assets/ }),
    ).toBeInTheDocument();
  });

  it("makes write-back terminal: no confirm button after a successful write-back", async () => {
    const user = userEvent.setup();
    render(<App />);
    await analyzeRename(user);

    await user.click(screen.getByRole("button", { name: /Write-back/ }));
    await user.click(await screen.findByRole("button", { name: /Confirm write-back/ }));
    await screen.findByText(/Documentation updated on orders/);

    // The confirm button is gone (terminal). Navigate away and back — still gone.
    expect(screen.queryByRole("button", { name: /Confirm write-back/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Impact view/ }));
    await user.click(screen.getByRole("button", { name: /Write-back/ }));
    expect(await screen.findByText(/Documentation updated on orders/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm write-back/ })).not.toBeInTheDocument();
  });
});
