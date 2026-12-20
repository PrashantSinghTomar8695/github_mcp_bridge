import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommandPalette } from "../components/layout/CommandPalette";
import { ConsoleProvider } from "../context/ConsoleContext";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CommandPalette", () => {
  it("filters workspaces and executes command on click", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ConsoleProvider>
          <MemoryRouter>
            <CommandPalette open={true} onClose={onClose} />
          </MemoryRouter>
        </ConsoleProvider>
      </QueryClientProvider>,
    );

    const input = screen.getByPlaceholderText(/Jump to workspace/i);
    await user.type(input, "GitHub Ops");
    expect(screen.getByText("Go to GitHub Ops")).toBeInTheDocument();
    expect(screen.queryByText("Go to Playwright Studio")).not.toBeInTheDocument();

    await user.click(screen.getByText("Go to GitHub Ops"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
