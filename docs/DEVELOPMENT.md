# Development Setup

## Tools required

```bash
# Windows (winget)
winget install astral-sh.uv
winget install Git.Git
winget install OpenJS.NodeJS
winget install Casey.Just

# Bun (webapp + Biome) — see https://bun.sh for the Windows installer
# Verify
uv --version
git --version
node --version
just --version
bun --version
```

## Setup

```powershell
git clone https://github.com/sandraschi/overte-mcp
Set-Location overte-mcp
uv sync
Set-Location webapp
bun install
Set-Location ..
```

Or in one step: `just bootstrap`.

## Running the full stack

```powershell
./start.ps1
```

Starts the FastAPI backend (`11110`) and Vite dashboard (`11111`), with
zombie-process cleanup, a health poll, and browser auto-open. See
`docs/ONBOARDING.md` for getting Overte itself running alongside it.

## Common tasks

```powershell
just lint       # pyright + Ruff (Python) + Biome (webapp), as CI
just test       # unit + e2e
just test-unit  # unit only
just mcpb-pack  # validate + pack Claude Desktop bundle → dist/overte-mcp.mcpb
```

## Releasing

Windows only (PyInstaller, Tauri NSIS, `gh`). From a clean `main` that matches `origin/main`,
with the version set in `pyproject.toml`, `mcpb/manifest.json`, `native/tauri.conf.json` and
`server.json`, and that version's notes in `CHANGELOG_LATEST.md`:

```powershell
just release-dry    # preflight checks, then what each phase would do
just release-build  # build + smoke the bundle and installer; no server.json, git or GitHub changes
just release        # the real thing
```

`scripts/release.ps1` runs, stopping at the first failure:

1. Preflight: version agreement, release notes, `gh` auth, clean tree, `main` in sync, tag and
   release free, no running backend/native exe.
2. mcpb: `just mcpb-pack` (fleet pack script), then `mcpb info` and an unpack check (manifest
   version, `src/overte_mcp/server.py` present), and `install.ps1` must download
   `releases/latest/download/overte-mcp.mcpb`.
3. NSIS: `native/build.ps1` (frontend, PyInstaller sidecar, Tauri installer).
4. Smoke gate: the new sidecar runs from an empty directory on 11110 (fails if anything
   already answers there); `/health` must answer and `/api/overte/props` must list props with
   no catalogue errors.
5. Release: `server.json` is pointed at the new bundle (URL + sha256), committed and pushed to
   `main`; a draft release gets `overte-mcp-vX.mcpb`, `overte-mcp.mcpb`, `install.ps1` and
   `overte-mcp-vX-x64-setup.exe`; publishing the draft creates the tag, which runs
   `publish-mcp-registry.yml`.

If a run fails after the draft exists, delete the draft (`gh release delete vX`) before
rerunning. The direct push of the `server.json` commit fails if `main` is protected against
pushes.

## Webapp and smoke tests

```powershell
cd webapp; bun test            # TS unit tests (map geometry, controller keys)
just smoke                     # = node scripts/map-smoke.mjs; node scripts/dashboard-smoke.mjs
```

The smokes are Node Playwright scripts (not Python). They drive headless Chromium against
the built webapp with a fake backend, so they check the pages and the 503 banner behaviour,
not a real Overte domain. `docs/superpowers/` holds the specs and plans behind them.

## Bridge protocol test (no Overte needed)

```powershell
just test-bridge-protocol   # = uv run python tests/bridge_harness/run_harness.py
```

Runs the real `scripts/overte-mcp-bridge.js` under Node inside a fake agent script engine
(`tests/bridge_harness/fake_overte.mjs`: `Agent`, `Entities`, `EntityViewer`, `Script`,
`WebSocket`) against the backend on port 11118, and drives the REST API: hello/agent
mode, spawn, read-back, edit, nearby (including discovery outside the standing
EntityViewer volume), inject, filtered reads, `no_avatar`, `position_required`, fixtures,
delete. It proves the bridge/backend protocol and the agent-mode logic, not Overte
itself. Needs Node 22+.

## Live headless end-to-end check

```powershell
just e2e-headless          # = uv run python scripts/headless_e2e.py
just e2e-headless --keep   # leave domain-server / assignment-client running afterwards
```

Needs Overte installed (`OVERTE_DIR`, default `C:\Program Files\Overte`). Starts what is
missing (backend, domain-server, `assignment-client -n 9`), installs the bridge as a
persistent script, waits for it to connect in agent mode, then checks against the real
domain: spawn, read-back, edit, nearby search, script inject, fixture refusal without a
position, delete, and (only when it started the domain-server itself) that a
`permanent=True` entity survives a domain-server restart. Writes
`reports/headless-e2e.json` and per-process logs under `reports/headless-e2e-logs/`.
Exit code 0 means every check passed. It stops only the processes it started.

If the admin API rejects the credentials and the script owns the domain-server, it edits
the domain-server `config.json` while it is stopped (timestamped backup kept next to it).

## Repo layout

See `ARCHITECTURE.md`'s "Workspace Directory Structure" section for the full
tree — the short version:

- `src/overte_mcp/` — canonical Python package (server, http_server, tools/)
- `webapp/` — Vite React SPA dashboard
- `scripts/` - the bridge script, `headless_e2e.py`, dance script, MCPB build scripts
- `native/` — Tauri 2.0 NSIS desktop wrapper
- `mcpb/` — Claude Desktop bundle pack root (synced from `src/overte_mcp`,
  never edited directly)
- `tests/unit/` and `tests/e2e/`

## Code standards

Fleet-wide standards live in `mcp-central-docs/standards/` — notably
`README_STRUCTURE.md` (this repo's own doc layout follows it),
`MCPB_PACKAGING_STANDARDS.md` for the `.mcpb` build, and
`WEBAPP_DIRECTORY_STANDARD.md` for the `webapp/` naming convention.

## A note on honesty in this repo

`STATUS.md` tracks what's actually been verified against a live Overte
instance vs. what's implemented-but-untested. When adding new Overte-facing
code, follow the same pattern already in `tools/domain.py`,
`tools/entities.py`, and `tools/scripting.py`: label unverified paths
honestly in code comments, and when something real cannot happen, return an error
that says why. Do not reintroduce a "simulated" success path: it was removed on
2026-10-31 because callers checking only `status` believed invented entities existed. Don't
mark something "verified" in `STATUS.md` without having actually tested it
against a running domain-server/Interface client — this repo has already had
to walk back overclaimed status once.
