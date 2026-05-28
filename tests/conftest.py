"""Shared test fixtures.

Tests never touch a real backend or the user's real config: ``env`` isolates the
config dir and base URL, and ``api`` swaps the client's transport for an
``httpx.MockTransport`` that answers registered routes.
"""

import httpx
import pytest
from click.testing import CliRunner

from datapoint.client import DatapointClient

TEST_BASE_URL = "https://api.example.test"


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Isolate config to a tmp dir; point the client at a test base URL + key."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("DATAPOINT_BASE_URL", TEST_BASE_URL)
    monkeypatch.setenv("DATAPOINT_API_KEY", "dp_live_testtoken")
    return tmp_path


@pytest.fixture
def api(monkeypatch):
    """Patch DatapointClient onto an httpx MockTransport.

    Returns a ``register(method, path, *, json=, status=, handler=)`` callable.
    Paths are matched verbatim against ``request.url.path`` (e.g. ``/billing/balance``).
    """
    routes: dict = {}

    def dispatch(request: httpx.Request) -> httpx.Response:
        route = routes.get((request.method, request.url.path))
        if route is None:
            return httpx.Response(404, json={"detail": f"not mocked: {request.method} {request.url.path}"})
        return route(request)

    transport = httpx.MockTransport(dispatch)
    orig_init = DatapointClient.__init__

    def patched_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        self._http = httpx.Client(transport=transport, timeout=5.0)

    monkeypatch.setattr(DatapointClient, "__init__", patched_init)

    def register(method, path, *, json=None, status=200, handler=None):
        if handler is None:

            def handler(_request, _json=json, _status=status):
                return httpx.Response(_status, json=_json)

        routes[(method, path)] = handler

    return register
