# Configuration

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `11110` | Backend service port |
| `MCP_PORT` | `11110` | MCP host port for dual-transport (set by Tauri `backend.rs` at spawn) |
| `MCP_HOST` | `127.0.0.1` | MCP host bind address |
| `SERVER_API_URL` | `http://127.0.0.1:11110` | HTTP daemon URL the stdio proxy probes on startup — see [ARCHITECTURE.md](ARCHITECTURE.md)'s dual-transport section |
| `OVERTE_MCP_BACKEND` | `http://127.0.0.1:11110` | Backend the MCP tools call for bridge, prop and LLM routes |
| `OVERTE_MCP_PLAN_PROVIDER` | first running | Local LLM provider for `overte_sampling_assist`: `ollama`, `lmstudio` or `vllm` |
| `OVERTE_MCP_PLAN_MODEL` | provider's first non-embedding model | Model id for `overte_sampling_assist` |
| `XR_LIBRARY_DIR` | `~/.xr-library` | Saved locations and projects, shared with xrcraft |
| `OVERTE_DIRECTORY_URL` | `https://mv.overte.org/server` | Places directory behind the Discover tab |

Copy `.env.example` to `.env` and edit as needed.

## Overte domain-server connection

Not an env var — passed per-call to `overte_domain_status`:

| Field | Default | Description |
|-------|---------|-------------|
| `host` | `localhost` | Domain-server host |
| `port` | `40100` | Domain-server admin port |
| `username` | none | HTTP Basic Auth username |
| `password` | none | HTTP Basic Auth password |

Local sandbox convention is `admin`/`admin`, set at
`http://localhost:40100/settings` the first time you run the domain-server.

## Ports (fixed, fleet-registered — don't change)

| Service | Port |
|---------|------|
| FastAPI backend + bridge WebSocket | `11110` |
| Vite dashboard | `11111` |
| Overte domain-server admin | `40100` |

## Claude Desktop config (dev checkout — end users: use the README one-liner)

```json
{
  "mcpServers": {
    "overte-mcp": {
      "command": "python",
      "args": ["-m", "overte_mcp"],
      "env": {
        "PYTHONPATH": "<checkout>/src",
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```
Replace `<checkout>` with the repo location. Other clients: `uvx --from git+https://github.com/sandraschi/overte-mcp.git overte-mcp` (see README).
