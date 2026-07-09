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

    expect(await screen.findByText(/Write-back succeeded/)).toBeInTheDocument();
    expect(screen.getByText(/Planned rename \(customer_id -> cust_uid\)/)).toBeInTheDocument();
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
