import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataTable } from "./data-table";

afterEach(cleanup);

describe("DataTable", () => {
  it("activates a focused row with Enter", async () => {
    const user = userEvent.setup();
    const onRowActivate = vi.fn();
    render(
      <DataTable
        caption="People"
        columns={[{ id: "name", header: "Name", cell: (row: { id: string; name: string }) => row.name }]}
        rows={[{ id: "1", name: "Ada Admin" }]}
        rowKey={(row) => row.id}
        rowLabel={(row) => row.name}
        onRowActivate={onRowActivate}
      />,
    );
    const row = screen.getByRole("row", { name: "Ada Admin" });
    row.focus();
    await user.keyboard("{Enter}");
    expect(onRowActivate).toHaveBeenCalledWith({ id: "1", name: "Ada Admin" });
  });
});
