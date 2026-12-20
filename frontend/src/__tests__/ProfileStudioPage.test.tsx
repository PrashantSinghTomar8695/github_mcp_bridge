import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetCsrfCache } from "../api/client";
import { ConsoleProvider } from "../context/ConsoleContext";
import { ProfileStudioPage } from "../pages/ProfileStudioPage";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
  resetCsrfCache();
});

describe("ProfileStudioPage", () => {
  it("generates preset markdown and opens two-phase diff confirmation modal", async () => {
    const user = userEvent.setup();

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
              allowed_repo_roots: [],
              context_max_files: 80,
              data_dir: "C:/data",
              screenshot_dir: "C:/shots",
              token_status: { configured: true, source: "env", token_hint: "github_pat_***" },
            },
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/github/auth")) {
        return new Response(
          JSON.stringify({
            authenticated: true,
            login: "octocat",
            token_type: "fine-grained PAT",
            permissions_note: "note",
            rate_limit: {},
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/profile/readme/generate")) {
        return new Response(
          JSON.stringify({
            style: "Telemetry HUD",
            path: "README.md",
            content: "# OCTOCAT\nGenerated content",
            github_markdown_safe: true,
            notes: [],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/profile/readme/preview")) {
        return new Response(
          JSON.stringify({
            repository: "octocat/octocat",
            path: "README.md",
            exists: true,
            diff: "--- a/README.md\n+++ b/README.md\n+# OCTOCAT",
            new_content: "# OCTOCAT\nGenerated content",
            warning: "Public README change.",
            preview_token: "tok_preview_12345678",
            expires_at: new Date(Date.now() + 300_000).toISOString(),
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
          <ProfileStudioPage />
        </ConsoleProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByDisplayValue("octocat")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Generate Preset Markdown" }));
    await waitFor(() =>
      expect(screen.getByDisplayValue(/Generated content/)).toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: /Preview README Diff & Publish/i }));
    await waitFor(() =>
      expect(screen.getByText(/Confirm README Commit/i)).toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "Commit README to GitHub" })).toBeDisabled();
  });

  it("skips /github/auth when unconfigured and sends empty string when clearing a loaded bio", async () => {
    const user = userEvent.setup();
    const seenUrls: string[] = [];
    let previewBody: Record<string, string> | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      seenUrls.push(url);
      if (url.endsWith("/session/bootstrap")) {
        return new Response(
          JSON.stringify({
            csrf_token: "test-csrf",
            version: "0.2.0",
            config: {
              github_api_url: "https://api.github.com",
              github_default_repo: "",
              allowed_repo_roots: [],
              context_max_files: 80,
              data_dir: "C:/data",
              screenshot_dir: "C:/shots",
              token_status: { configured: false, source: "none", token_hint: "not configured" },
            },
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/github/profile")) {
        return new Response(JSON.stringify({ bio: "Existing bio", name: "Octo" }), { status: 200 });
      }
      if (url.endsWith("/github/profile/preview")) {
        previewBody = JSON.parse(String(init?.body || "{}")) as Record<string, string>;
        return new Response(
          JSON.stringify({
            dry_run: true,
            would_update: previewBody,
            current: { bio: "Existing bio" },
            warning: "Public profile change.",
            preview_token: "tok_clear_12345678",
            expires_at: new Date(Date.now() + 300_000).toISOString(),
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
          <ProfileStudioPage />
        </ConsoleProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(seenUrls.some((u) => u.endsWith("/session/bootstrap"))).toBe(true));
    expect(seenUrls.some((u) => u.endsWith("/github/auth"))).toBe(false);

    await user.click(screen.getByRole("button", { name: "Profile Metadata" }));
    await user.click(screen.getByRole("button", { name: "Load Current Profile" }));
    const bioBox = await screen.findByDisplayValue("Existing bio");
    await user.clear(bioBox);

    await user.click(screen.getByRole("button", { name: "Preview Profile Update" }));
    await waitFor(() => expect(previewBody).toEqual({ bio: "" }));
  });
});
