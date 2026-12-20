"""Unit tests never reach a real Overte domain.

GET /api/overte/bridge looks up `installed` in the domain's persistent scripts. Stub that to
None (unknown) for every test; tests of the lookup itself opt out with
@pytest.mark.real_bridge_installed. The 10 s cache is cleared around every test.
"""

import pytest

from overte_mcp import http_server


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "real_bridge_installed: use the real installed lookup (with a faked domain)"
    )


@pytest.fixture(autouse=True)
def _hermetic_bridge_installed(request, monkeypatch):
    http_server._invalidate_installed_cache()
    if request.node.get_closest_marker("real_bridge_installed") is None:

        async def unknown(url: str) -> None:
            return None

        monkeypatch.setattr(http_server, "_bridge_installed", unknown)
    yield
    http_server._invalidate_installed_cache()
