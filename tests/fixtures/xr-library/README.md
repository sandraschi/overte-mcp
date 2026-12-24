# Shared cases for the `~/.xr-library` file format, version 1

`cases.json` lists files both overte-mcp and xrcraft must accept (`valid`) and refuse (`invalid`,
with the expected `code`). `id` is the file name without `.json`; `raw` is file text that cannot be
written as normal JSON. xrcraft carries a copy: change both, and raise `version`.
