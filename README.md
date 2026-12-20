# GitHub Bridge MCP & Telemetry Web Console

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/FastMCP-13%20Tools-22D3EE?style=for-the-badge&labelColor=090D16" alt="FastMCP" />
  <img src="https://img.shields.io/badge/FastAPI-Async%20REST-10B981?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React%2019-Telemetry%20Console-61DAFB?style=for-the-badge&logo=react&logoColor=090D16" alt="React 19" />
  <img src="https://img.shields.io/badge/Playwright-Chromium-6366F1?style=for-the-badge" alt="Playwright" />
</p>

A local-first **MCP server** and **Telemetry Console web application** (`http://127.0.0.1:8765`) for GitHub profile/README workflows, safe local Git operations, and deterministic Playwright UI screenshots — powered by a shared **Clean / Hexagonal Python core** (`github_bridge/core/`).

## Highlights

- **Shared Clean / Hexagonal Core (`github_bridge/core/`)**: Single source of truth consumed by both the 13-tool FastMCP server (`github-bridge-mcp`) and the async FastAPI web backend (`github-bridge-web`).
- **Two-Phase Safety Engine**: Every mutating operation (`profile update`, `README write`, `git pull`, `git stage/commit`, `git push`) previews first and issues a single-use, payload-bound `preview_token` before execution with explicit `confirm=true`.
- **Localhost Defense-in-Depth**: Loopback-only binding (`127.0.0.1`), `Host` allowlisting, `Origin` checks, per-session `X-Bridge-CSRF` protection, `ALLOWED_REPO_ROOTS` path containment, explicit-path Git staging (never implicit `.`), no force push, and `main`/`master` push gates.
- **Zero-Secret Leakage**: Tokens stay strictly in `.env` or server memory (never sent to the browser), embedded remote URL credentials are redacted, and local SQLite audit logs (`~/.github_bridge/state.db`) sanitize secrets automatically.

## What it does

- Authenticated GitHub identity and repository-access checks.
- Profile metadata preview/update (`bio`, `name`, `location`, `blog`, `company`).
- Profile README diff preview and explicit write to `username/username`.
- Workspace inventory to seed context-aware README synthesis. It does **not** call an LLM; your IDE/chat model can synthesize from the returned signals.
- Three GitHub-safe README presets: `Cyber-Minimal`, `Telemetry HUD`, `Monochrome Glass`.
- Git status, local auth/remote inspection, pull, explicit-path stage/commit, non-force push, and bounded local repository discovery (`ALLOWED_REPO_ROOTS`) with pinned favorites.
- Playwright Chromium screenshots for desktop/tablet/mobile and dark/light modes.
- Local SQLite Activity & Audit Log (`~/.github_bridge/state.db`), server-enforced two-phase preview tokens, and localhost `Host`/`Origin`/CSRF protection in the web console.

## Web Console Quick Start

Build the React 19 + TypeScript + Tailwind frontend once, then launch the local-first console on `127.0.0.1`:

```powershell
cd frontend
npm install
npm run build
cd ..
.venv\Scripts\github-bridge-web.exe --open
```

For hot-reload frontend development against the local FastAPI backend:

```powershell
# Terminal 1 (API on 127.0.0.1:8765)
.venv\Scripts\github-bridge-web.exe --reload

# Terminal 2 (Vite dev server on 127.0.0.1:5173 proxying /api -> 8765)
cd frontend
npm run dev
```

## Requirements

- Python 3.10+
- Git
- A GitHub fine-grained PAT or GitHub App installation token
- Playwright Chromium browser

For profile updates, the token needs permission to edit the authenticated user's profile (fine-grained PAT account permission where supported). For profile README writes, grant **Contents: Read and write** on the `username/username` repository. For repository inspection, grant **Metadata: Read** and repository access. GitHub App installation tokens can access repositories but generally cannot edit a personal user profile.

## Install

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m playwright install chromium
Copy-Item .env.example .env
notepad .env
```

### WSL / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m playwright install --with-deps chromium
cp .env.example .env
chmod 600 .env
${EDITOR:-nano} .env
```

Set `GITHUB_TOKEN` in `.env` or the MCP process environment. Never put the token in `mcp.json`, source code, tool arguments, or logs. For IDE clients, prefer a secret/environment-variable facility. The sample config uses `${GITHUB_TOKEN}` as a placeholder; confirm your IDE expands environment variables in MCP server `env` values.

## Configure your IDE

Edit `mcp.json`, replacing the directory and repository values. Example for Cursor on Windows:

```json
{
  "mcpServers": {
    "github-bridge": {
      "command": "C:/PATH/TO/github_bridge_mcp/.venv/Scripts/python.exe",
      "args": ["-m", "github_bridge.server"],
      "env": {
        "GITHUB_TOKEN": "${GITHUB_TOKEN}",
        "GITHUB_DEFAULT_REPO": "owner/repository"
      }
    }
  }
}
```

For Cursor using WSL, configure the command to call the distro Python and point at the Linux project path, e.g. `wsl.exe` with args `["--distribution","kali-linux","--","bash","-lc","cd /home/USER/github_bridge_mcp && .venv/bin/python -m github_bridge.server"]`. Pass the token through the WSL environment or a secret manager rather than embedding it in the command string.

## Tool workflow examples

1. `github_auth_status`
2. `github_validate_repository(repository="owner/repo")`
3. `generate_futuristic_profile(username="your-login", style="Telemetry HUD", stack=["Python","Linux","Bash","Git"])`
4. `github_profile_readme_preview(username="your-login", new_content="...")`
5. Only after reviewing the diff: `github_profile_readme_write(..., dry_run=false, confirm=true)`

Profile synthesis:
- Call `profile_context_synthesis(workspace_path=..., username=...)`.
- Use its file inventory as input to your IDE/chat model to draft accurate project descriptions.
- Preserve user-maintained sections delimited by `<!-- BEGIN:NAME -->` and `<!-- END:NAME -->`.
- Preview with `github_profile_readme_preview`, then explicitly write.

Git workflow:
- `git_status` → `git_stage_and_commit(paths=[...], dry_run=true)` → repeat with `dry_run=false, confirm=true` → `git_push(dry_run=true)` → repeat with `dry_run=false, confirm=true`.
- `git_pull` defaults to preview. Use `strategy="ff-only"` (default) or `"rebase"`.
- Pushes never use `--force` or `--force-with-lease`. `main`/`master` requires `allow_main_push=true` plus `confirm=true`. GitHub branch-protection visibility depends on token permissions.

Screenshot workflow:
- Start your dev server locally, then call `render_ui_screenshot(url="http://127.0.0.1:5173", viewport="desktop", color_scheme="dark")`.
- `selector` captures one element; otherwise `full_page` controls the page capture.
- The tool returns a base64 PNG and saves the image to `output_path`.

## Safety model and limitations

- All GitHub writes and Git mutations are preview-first and require `dry_run=false` plus `confirm=true`.
- Profile changes are public. README writes use the GitHub Contents API and create a commit on the selected/default branch.
- Git push protection is best-effort: GitHub may return 404/403 if the token cannot inspect branch protection. Repository rulesets may add further constraints. The actual push remains subject to GitHub enforcement.
- No force-push tool exists. Stage/commit requires explicit paths; it does not stage `.` automatically.
- `git_auth_status` reports remotes and whether a credential helper is configured; it does not reveal credentials or prove that they work.
- `github_auth_status` never returns the token. GitHub does not expose a complete, reliable list of fine-grained token permissions for every token type; actual endpoint access is the practical test.
- `profile_context_synthesis` inventories selected project metadata and README excerpts, not every source file. It does not infer accomplishments or claim project functionality.
- The screenshot tool accepts HTTP(S) URLs. For local development, bind your server to loopback. Avoid exposing an untrusted browser endpoint to the public internet.
- Restrict local Git paths with `ALLOWED_REPO_ROOTS` when using this server with an agent.

## Troubleshooting

- `GitHub API 401`: token invalid, expired, or not sent to the server process.
- `403` / `404`: check token permissions, repository selection, SSO authorization, and rate limits.
- Playwright browser missing: run `python -m playwright install chromium`.
- MCP server not appearing: verify the absolute Python path, working directory, IDE environment expansion, and server logs.
