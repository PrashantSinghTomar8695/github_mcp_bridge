import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetCsrfCache } from "../api/client";
import { ConsoleProvider } from "../context/ConsoleContext";
import { GitWorkbenchPage } from "../pages/GitWorkbenchPage";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
  resetCsrfCache();
});

describe("GitWorkbenchPage", () => {
  it("requires explicit file selection before enabling commit preview", async () => {
    const user = userEvent.setup();
    localStorage.setItem("github_bridge_selected_repo", "C:/repos/demo");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/session/bootstrap")) {
        return new Response(
          JSON.stringify({
            csrf_token: "test-csrf",
            version: "0.2.0",
            config: {
              github_api_url: "https://api.github.com",
              github_default_repo: "",
              allowed_repo_roots: ["C:/repos"],
              context_max_files: 80,
              data_dir: "C:/data",
              screenshot_dir: "C:/shots",
              token_status: { configured: false, source: "none", token_hint: "not configured" },
            },
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/git/status")) {
        return new Response(
          JSON.stringify({
            path: "C:/repos/demo",
            branch: "feature/test",
            status: "## feature/test\n M README.md",
            remotes: "origin https://github.com/a/b.git (fetch)",
            clean: false,
            files: [{ path: "README.md", index_status: " ", worktree_status: "M", untracked: false }],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/git/auth-status")) {
        return new Response(
          JSON.stringify({
            remotes: [{ name: "origin", url: "https://github.com/a/b.git", transport: "https" }],
            credential_helper_configured: true,
            note: "Config only",
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ConsoleProvider>
          <GitWorkbenchPage />
        </ConsoleProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByText("README.md")).toBeInTheDocument());

    const msgInput = screen.getByPlaceholderText("Commit message (required)");
    await user.type(msgInput, "docs: update readme");

    const previewBtn = screen.getByRole("button", { name: /Preview Diff & Commit/i });
    expect(previewBtn).toBeDisabled();

    // Check explicit file
    const fileCheckbox = screen.getByRole("checkbox", { name: /README\.md/i });
    await user.click(fileCheckbox);
    expect(previewBtn).toBeEnabled();
  });
});
