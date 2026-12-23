# Latest release notes

## [0.4.1] - 2026-12-22 - Desktop app starts again; bundle carries its dependencies

### Fixed
- Desktop app (NSIS installer): the app ended itself within seconds of every start, with no
  window and no log. At startup it killed processes by its own image name
  (`overte_mcp-native`) to clear stale instances, and so killed itself. The kill now leaves
  out the running app's own process. **The 0.4.0 installer has this defect; use 0.4.1.**
- Desktop app: the backend's output is now written to `backend-spawn.log` in the app's log
  folder. It was piped and never read, so it was lost, and a full pipe could have stalled
  the backend.
- mcpb bundle: 0.4.0 shipped with no dependencies and only started where they were already
  installed. The bundle now runs through `uv run` with its own runtime `pyproject.toml`.

### Changed
- Build: `native/build.ps1` and `scripts/release.ps1` no longer stop under Windows
  PowerShell 5.1 when a build tool writes to stderr; the bundle hash is computed with .NET.

### Not verified
- The installer was not installed on a clean machine. The built app was started from the
  build folder and its backend answered `/api/health`.

Everything in 0.4.0 (world map, entity controller, prop catalogue) is unchanged; see
`CHANGELOG.md`.
