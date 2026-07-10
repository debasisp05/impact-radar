import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";

describe("asset tree pane (left pane, against the mock API)", () => {
  const treeRegion = () => screen.getByRole("complementary", { name: /Asset catalog/i });

  it("seeds the tree with platform groups on load", async () => {
    render(<App />);
    const tree = treeRegion();
    // Seeded "orders" search groups by platform.
    expect(await within(tree).findByRole("button", { name: /postgres/ })).toBeInTheDocument();
    expect(within(tree).getByRole("button", { name: /snowflake/ })).toBeInTheDocument();
    expect(within(tree).getByRole("button", { name: /dbt/ })).toBeInTheDocument();
  });

  it("lazily reveals columns (incl. customer_id) when an asset is expanded", async () => {
    const user = userEvent.setup();
    render(<App />);
    const tree = treeRegion();

    // Expand the first asset named exactly "orders" (postgres/dbt both qualify).
    const ordersNodes = await within(tree).findAllByRole("button", { name: "orders" });
    await user.click(ordersNodes[0]);

    expect(await within(tree).findByRole("button", { name: "customer_id" })).toBeInTheDocument();
    expect(within(tree).getByText(/Documentation/)).toBeInTheDocument();
  });

  it("prefills the change-request input when a column is used", async () => {
    const user = userEvent.setup();
    render(<App />);
    const tree = treeRegion();

    const ordersNodes = await within(tree).findAllByRole("button", { name: "orders" });
    await user.click(ordersNodes[0]);
    await user.click(await within(tree).findByRole("button", { name: "customer_id" }));

    // Prefill lands in the input box (right pane).
    const input = screen.getByRole("textbox", { name: /Change request/i }) as HTMLTextAreaElement;
    expect(input.value).toMatch(/Rename customer_id to .* in the orders table\./);
  });
});
