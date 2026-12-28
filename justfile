set windows-shell := ["powershell.exe", "-NoProfile", "-Command"]
set allow-duplicate-recipes := true

default:
    @just --list

# Bootstrap python and webapp dependencies
bootstrap:
    uv sync
    uvx pre-commit install --install-hooks
    Set-Location '{{justfile_directory()}}\webapp'; if (Get-Command bun -ErrorAction SilentlyContinue) { bun install } else { npm install }

# Start both FastAPI backend and Vite frontend dashboard
serve:
    Set-Location '{{justfile_directory()}}'; powershell.exe -NoProfile -File .\start.ps1

# Unit + e2e tests
test:
    Set-Location '{{justfile_directory()}}'; uv run pytest -q

# Bridge protocol test without Overte (real bridge script in a fake agent engine under Node)
test-bridge-protocol:
    Set-Location '{{justfile_directory()}}'; uv run python tests/bridge_harness/run_harness.py

# Live headless end-to-end check against a real Overte domain (no Interface/GUI)
e2e-headless *ARGS:
    Set-Location '{{justfile_directory()}}'; uv run python scripts/headless_e2e.py {{ARGS}}

# Unit tests only (no subprocess server)
test-unit:
    Set-Location '{{justfile_directory()}}'; uv run pytest -q tests/unit

# Node Playwright smokes: World Map page and dashboard checklist, Locations, project saving (fake backend, no Overte)
smoke:
    Set-Location '{{justfile_directory()}}'; node scripts/map-smoke.mjs
    Set-Location '{{justfile_directory()}}'; node scripts/dashboard-smoke.mjs
    Set-Location '{{justfile_directory()}}'; node scripts/locations-smoke.mjs
    Set-Location '{{justfile_directory()}}'; node scripts/project-save-smoke.mjs

# Pyright typecheck (same command as CI)
typecheck:
    Set-Location '{{justfile_directory()}}'; uv run pyright src/

# Ruff + Pyright + Biome lint
lint: typecheck
    Set-Location '{{justfile_directory()}}'; uv run ruff check src/ tests/
    Set-Location '{{justfile_directory()}}\webapp'; bunx biome check src

# Ruff format + Biome write (applies fixes)
fmt:
    Set-Location '{{justfile_directory()}}'; uv run ruff format src/ tests/
    Set-Location '{{justfile_directory()}}\webapp'; bunx biome check --write src

# All gates in one go (lint + format-check + typecheck + tests)
gates-green: typecheck
    Set-Location '{{justfile_directory()}}'; uv run ruff check src/ tests/
    Set-Location '{{justfile_directory()}}'; uv run ruff format src/ tests/ --check
    Set-Location '{{justfile_directory()}}'; uv run pytest -q

# Bundle for Claude Desktop (pack from mcpb/ via fleet shim)
mcpb-pack:
    powershell.exe -NoProfile -File "{{justfile_directory()}}/scripts/mcpb-pack.ps1" -OutputDir dist

# -- Release ---
# Triple-play: mcpb bundle + Tauri NSIS installer + GitHub release. Run on Windows from a clean,
# up-to-date main. Points server.json at the new bundle (commit + push to main) before the tag.
release:
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{{justfile_directory()}}/scripts/release.ps1"

# Preflight checks only, then print what each release phase would do (builds and uploads nothing)
release-dry:
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{{justfile_directory()}}/scripts/release.ps1" -DryRun

# Build and smoke-test the bundle and installer without touching server.json, git or GitHub
release-build:
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{{justfile_directory()}}/scripts/release.ps1" -SkipUpload

# -- Tauri Native ---
build-native:
    Set-Location '{{justfile_directory()}}\native'; $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"; powershell.exe -NoProfile -File '{{justfile_directory()}}\native\build.ps1'

# CUA NSIS smoke (install -> launch -> checks -> uninstall; exit 2 = SKIP when no installer built)
cua-nsis-test:
    powershell.exe -NoProfile -File "{{justfile_directory()}}/scripts/just/cua-nsis-test.ps1"

# CUA webapp smoke (isolated backend + REST walk + dist bundle check)
cua-webapp-test:
    powershell.exe -NoProfile -File "{{justfile_directory()}}/scripts/just/cua-webapp-test.ps1"


# Put the hillside house into the running domain (needs backend + bridge)
house-spawn:
    Set-Location '{{justfile_directory()}}'; uv run python scripts/hillside_house.py spawn

# Take the hillside house out again
house-remove:
    Set-Location '{{justfile_directory()}}'; uv run python scripts/hillside_house.py remove

# Answer the live questions behind saved projects (needs backend + bridge in a real domain)
project-spikes:
    Set-Location '{{justfile_directory()}}'; uv run python scripts/project_spikes.py

# Pre-commit hook (ruff + pyright + biome)
precommit: typecheck
    uv run ruff check src/ tests/
    Set-Location '{{justfile_directory()}}\webapp'; bunx biome check src

# Bootstrap: install dev deps + pre-commit hook
