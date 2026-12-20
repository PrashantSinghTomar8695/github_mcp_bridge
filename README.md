# GitHub Bridge MCP & Telemetry Web Console

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/FastMCP-16%20Tools-22D3EE?style=for-the-badge&labelColor=090D16" alt="FastMCP 16 Tools" />
  <img src="https://img.shields.io/badge/FastAPI-Async%20REST-10B981?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React%2019-Telemetry%20Console-61DAFB?style=for-the-badge&logo=react&logoColor=090D16" alt="React 19" />
  <img src="https://img.shields.io/badge/Playwright-Chromium-6366F1?style=for-the-badge" alt="Playwright" />
</p>

A local-first **Model Context Protocol (MCP) server** and **Telemetry Web Console** (`http://127.0.0.1:8765`) for GitHub profile/README workflows, GitHub repo/PR/CI/release operations, safe local Git workflows, and deterministic Playwright UI screenshots — powered by one shared **Clean / Hexagonal Python core** (`github_bridge/core/`).

---

## Features at a Glance

- **16 MCP Tools (`github-bridge-mcp`)** for AI coding agents & IDEs (Antigravity, Cursor, Claude Code/Desktop, VS Code Copilot, Windsurf, Cline, Codex).
- **6-Workspace Telemetry Web Console (`github-bridge-web`)** with dark/light theme and **`Ctrl+K` Command Palette**:
  1. **Overview** — Authenticated GitHub identity, rate-limit telemetry, runtime health, and repository permission validator.
  2. **Profile & README Studio** — Live `Edit | Split | Preview` sanitized Markdown preview, 3 GitHub-safe presets (`Telemetry HUD`, `Cyber-Minimal`, `Monochrome Glass`), interactive **Telemetry HUD SVG Banner Builder**, LLM-free workspace signal scanner (preserving `<!-- BEGIN:NAME -->` blocks), and profile metadata editor.
  3. **GitHub Ops** — Preview-first Create Repo, Update Description/Topics, Commit Any Repo File, Open PRs, GitHub Actions CI Runs (with failed-job rerun), and Tagged Release Publisher (with commit-seeded draft notes).
  4. **Safe Git Workbench** — Bounded local repo discovery (`ALLOWED_REPO_ROOTS`) with pinned favorites, explicit-path staging (never implicit `git add .`), pre-commit **secret/private-key/large-file scanner**, inline file & commit diff viewer, branch switcher/creator, remote manager, safe `git stash push/pop`, `ff-only`/`rebase` pull, and non-force push with `main`/`master` gates.
  5. **Playwright Studio** — Single captures, multi-viewport × color-scheme **Capture Matrix**, and interactive Before/After visual comparison slider.
  6. **Activity & Audit Log** — Searchable local SQLite trail (`~/.github_bridge/state.db`) with automatic secret redaction.
- **Settings Drawer** — Safe masked token status, optional `.env` persistence (`chmod 600` on Unix), `ALLOWED_REPO_ROOTS` editor, and a 1-click auto-filled **`mcp.json` copier**.

---

## Requirements

- **Python 3.10+**
- **Node.js 18+ & npm** *(only required to build the React Web Console once; not needed for MCP-only use)*
- **Git**
- **Playwright Chromium** (`python -m playwright install chromium`)
- **GitHub Fine-Grained Personal Access Token (PAT)**

### Recommended Fine-Grained PAT Permissions

Create a token at **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens**:

| Feature | Required Token Permission |
| :--- | :--- |
| Repo inspection & validation | Repository: **Metadata (Read-only)** |
| Profile README & repo file commits | Repository: **Contents (Read and write)** |
| Branch protection checks & repo topics | Repository: **Administration (Read-only / Read and write)** |
| Pull Requests (list & create) | Repository: **Pull requests (Read and write)** |
| GitHub Actions CI runs & reruns | Repository: **Actions (Read and write)** |
| Profile metadata (`bio`, `name`, `location`, `blog`, `company`) | Account: **Profile (Read and write)** |

> **Never commit `.env` or paste a raw token into `mcp.json`, source code, or logs.**

---

## Installation

### 1. Clone & Install Backend + Playwright

#### Windows (PowerShell)

```powershell
git clone https://github.com/PrashantSinghTomar8695/github_mcp_bridge.git
cd github_mcp_bridge

python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m playwright install chromium

Copy-Item .env.example .env
# Edit .env and set GITHUB_TOKEN, GITHUB_DEFAULT_REPO, ALLOWED_REPO_ROOTS
```

#### macOS / Linux / WSL

```bash
git clone https://github.com/PrashantSinghTomar8695/github_mcp_bridge.git
cd github_mcp_bridge

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m playwright install --with-deps chromium

cp .env.example .env
chmod 600 .env
# Edit .env and set GITHUB_TOKEN, GITHUB_DEFAULT_REPO, ALLOWED_REPO_ROOTS
```

### 2. Build & Launch the Telemetry Web Console

```bash
cd frontend
npm install
npm run build
cd ..
```

Start the local-only console (`127.0.0.1:8765`):

```powershell
# Windows
.venv\Scripts\github-bridge-web.exe --open

# macOS / Linux / WSL
.venv/bin/github-bridge-web --open
```

> **Tip:** You can also skip editing `.env` manually—launch `github-bridge-web --open`, open **Settings** in the bottom-left sidebar, enter your PAT + `ALLOWED_REPO_ROOTS`, and check **"Also save to local `.env`"**.

---

## Setup with AI Agents & IDEs (MCP)

The easiest way to get an exact, OS-correct config is to open the Web Console **Settings Drawer** and click **Copy JSON** under **IDE MCP Config (`mcp.json`)**.

Alternatively, copy the snippet for your agent/IDE below and replace `/ABS/PATH/TO/github_mcp_bridge` with your clone path (use `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on macOS/Linux). Keep `GITHUB_TOKEN` in `.env` or your OS environment rather than hardcoding it in JSON.

### Google Antigravity

Add to `~/.gemini/config/mcp_config.json` (global across all projects) or `.agents/mcp_config.json` (per workspace):

```json
{
  "mcpServers": {
    "github-bridge": {
      "command": "/ABS/PATH/TO/github_mcp_bridge/.venv/bin/python",
      "args": ["-m", "github_bridge.server"],
      "env": {
        "GITHUB_TOKEN": "${GITHUB_TOKEN}",
        "GITHUB_DEFAULT_REPO": "owner/repository",
        "ALLOWED_REPO_ROOTS": "/ABS/PATH/TO/YOUR/PROJECTS"
      }
    }
  }
}
```

### Cursor

Add to `~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project). Windows example:

```json
{
  "mcpServers": {
    "github-bridge": {
      "command": "C:/PATH/TO/github_mcp_bridge/.venv/Scripts/python.exe",
      "args": ["-m", "github_bridge.server"],
      "env": {
        "GITHUB_TOKEN": "${GITHUB_TOKEN}",
        "GITHUB_DEFAULT_REPO": "owner/repository",
        "ALLOWED_REPO_ROOTS": "C:/Users/you/projects"
      }
    }
  }
}
```

For **Cursor with WSL**, point `command` at `wsl.exe` with args `["--distribution", "Ubuntu", "--", "bash", "-lc", "cd /home/USER/github_mcp_bridge && .venv/bin/python -m github_bridge.server"]`.

### Claude Code CLI

```bash
claude mcp add github-bridge \
  -e GITHUB_DEFAULT_REPO=owner/repository \
  -e ALLOWED_REPO_ROOTS=/ABS/PATH/TO/YOUR/PROJECTS \
  -- /ABS/PATH/TO/github_mcp_bridge/.venv/bin/python -m github_bridge.server
```

### Claude Desktop

Add the same `mcpServers` block above into:
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

### VS Code (GitHub Copilot MCP)

Add to `.vscode/mcp.json` (or user `mcp.json`):

```json
{
  "servers": {
    "github-bridge": {
      "type": "stdio",
      "command": "/ABS/PATH/TO/github_mcp_bridge/.venv/bin/python",
      "args": ["-m", "github_bridge.server"],
      "env": {
        "GITHUB_TOKEN": "${env:GITHUB_TOKEN}",
        "GITHUB_DEFAULT_REPO": "owner/repository",
        "ALLOWED_REPO_ROOTS": "/ABS/PATH/TO/YOUR/PROJECTS"
      }
    }
  }
}
```

### Windsurf / Cline / Codex / Generic stdio MCP Clients

Use the exact same `stdio` server entry:
- **Command:** `/ABS/PATH/TO/github_mcp_bridge/.venv/bin/python` *(or `.venv/Scripts/python.exe` on Windows)*
- **Args:** `["-m", "github_bridge.server"]`
- **Env:** `GITHUB_TOKEN`, `GITHUB_DEFAULT_REPO`, `ALLOWED_REPO_ROOTS`

*(You can also run via `uv` — see [mcp.json](mcp.json) for a ready-made `uv run` template.)*

---

## Available MCP Tools (16)

| Category | Tools |
| :--- | :--- |
| **GitHub Auth & Repos** | `github_auth_status`, `github_validate_repository`, `github_create_repository`, `github_update_repository_metadata`, `github_write_repository_file` |
| **Profile & README** | `github_update_profile`, `github_profile_readme_preview`, `github_profile_readme_write`, `profile_context_synthesis`, `generate_futuristic_profile` |
| **Safe Local Git** | `git_status`, `git_auth_status`, `git_pull`, `git_stage_and_commit`, `git_push` |
| **UI Screenshots** | `render_ui_screenshot` |

### Example Agent Prompts

Once connected in your IDE or AI agent, try prompts like:
- *"Check my GitHub auth status and validate `owner/repo`."*
- *"Scan my local workspace with `profile_context_synthesis`, draft a `Telemetry HUD` profile README preserving `<!-- BEGIN:ABOUT -->` blocks, and show me the diff before writing."*
- *"Show `git_status` for my repo, preview a commit of only `README.md` and `src/app.py`, and wait for my confirmation."*
- *"Capture desktop dark and mobile light screenshots of `http://127.0.0.1:5173`."*

---

## Safety Model & Guardrails

- **Two-Phase Preview & Confirmation:** Every mutating MCP tool defaults to `dry_run=True, confirm=False`. Every mutating Web API endpoint requires a preview call that issues a single-use, 5-minute TTL `preview_token` before `execute` with `confirm=true`.
- **TOCTOU Protection on GitHub File Writes:** README and repository file commits pass the exact `base_sha` captured during preview so concurrent remote edits are never silently overwritten.
- **Explicit-Path Git Commits & Secret Scanning:** `git_stage_and_commit` rejects `.` and path traversal, scans selected files for `.env`, API tokens, private keys, and >5 MB binaries, and commits **only** the selected paths (`git commit -- <paths>`).
- **No Force Push:** Push never uses `--force` or `--force-with-lease`, blocks `main`/`master` without `allow_main_push=true`, and checks branch protection best-effort.
- **Localhost Defense-in-Depth:** `github-bridge-web` binds strictly to loopback (`127.0.0.1`/`localhost`/`::1`) and enforces `Host` allowlisting, `Origin` checks, per-session `X-Bridge-CSRF` tokens, `ALLOWED_REPO_ROOTS` containment, and `SCREENSHOT_DIR` containment.

---

## Development & Testing

```powershell
# Install dev/test dependencies
python -m pip install -e ".[dev]"

# Backend lint + unit, integration, MCP-compat & Playwright E2E tests
ruff check --select E,F,W --ignore E501 github_bridge tests
pytest -v

# Frontend tests, typecheck & production build
cd frontend
npm test -- --run
npm run build
```

For hot-reload development:

```powershell
# Terminal 1: FastAPI backend with auto-reload (127.0.0.1:8765)
.venv\Scripts\github-bridge-web.exe --reload

# Terminal 2: Vite dev server (127.0.0.1:5173 proxying /api -> 8765)
cd frontend
npm run dev
```

---

## Troubleshooting

- **`GitHub API 401`**: `GITHUB_TOKEN` is missing, expired, or not passed to the server process.
- **`403` / `404`**: Check fine-grained PAT repository selection, required permissions table above, or SSO authorization.
- **Playwright browser missing**: Run `python -m playwright install chromium`.
- **MCP server not showing in your IDE**: Verify the absolute Python path inside `.venv`, confirm `ALLOWED_REPO_ROOTS` uses valid paths, and check your IDE's MCP server logs.
