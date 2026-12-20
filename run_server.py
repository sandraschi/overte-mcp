"""PyInstaller entry point — starts the HTTP/uvicorn server."""
import os
import sys

sys.path.insert(0, "src")

# The frozen exe is windowed (console=False). Started without stdio handles (double-click,
# Start-Process with no redirect) sys.stdout/stderr are None, and uvicorn's log formatter calls
# sys.stderr.isatty() while configuring logging, so the server died before binding the port.
for _stream in ("stdout", "stderr"):
    if getattr(sys, _stream) is None:
        setattr(sys, _stream, open(os.devnull, "w"))  # noqa: SIM115 - lives as long as the process

import uvicorn  # noqa: E402

from overte_mcp.http_server import app  # noqa: E402

port = int(os.getenv("MCP_PORT") or os.getenv("PORT") or "11110")
host = os.getenv("MCP_HOST", "127.0.0.1")
uvicorn.run(app, host=host, port=port, log_level="info")
