"""Where the shipped data lives: the prop catalogue, the script depot and the bridge script.

A repo checkout (start.ps1 / `uv run` from the repo) uses the repo's own data/ and scripts/,
which stay editable. A wheel or uvx install has no repo, so it falls back to the read-only
copy hatch force-includes into the package as overte_mcp/_data (see pyproject.toml).
"""

from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
REPO_ROOT = _PKG_DIR.parent.parent
REPO_DATA_DIR = REPO_ROOT / "data"
PACKAGED_DATA_DIR = _PKG_DIR / "_data"


def shipped_dir(name: str) -> Path:
    """data/<name> from the repo when it exists, else the packaged copy."""
    repo = REPO_DATA_DIR / name
    return repo if repo.is_dir() else PACKAGED_DATA_DIR / name


def bridge_file() -> Path:
    """The bridge script: scripts/overte-mcp-bridge.js in a checkout, else the packaged copy."""
    repo = REPO_ROOT / "scripts" / "overte-mcp-bridge.js"
    return repo if repo.is_file() else PACKAGED_DATA_DIR / "bridge" / "overte-mcp-bridge.js"


def is_packaged(path: Path) -> bool:
    """True if `path` is inside the packaged (read-only) data copy."""
    return path.resolve().is_relative_to(PACKAGED_DATA_DIR.resolve())
