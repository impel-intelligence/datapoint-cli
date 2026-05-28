"""Tests for the device-auth flow."""

import httpx
import pytest

from datapoint import auth
from datapoint.config import get_api_key


@pytest.fixture(autouse=True)
def no_browser_no_sleep(monkeypatch):
    monkeypatch.setattr(auth.webbrowser, "open", lambda _url: True)
    monkeypatch.setattr(auth.time, "sleep", lambda _s: None)


def test_authenticated_saves_key(env, api, monkeypatch):
    # The env fixture sets DATAPOINT_API_KEY; unset it so get_api_key reads the saved file.
    monkeypatch.delenv("DATAPOINT_API_KEY", raising=False)
    api(
        "POST",
        "/auth/device/start",
        json={
            "device_code": "dc",
            "user_code": "ABCD",
            "verification_url": "https://example.test/verify",
            "expires_in": 60,
            "poll_interval": 2,
        },
    )
    api("POST", "/auth/device/poll", json={"status": "authorized", "api_key": "dp_live_new"})
    result = auth.run_device_auth(base_url="https://api.example.test")
    assert result["status"] == "authenticated"
    assert get_api_key() == "dp_live_new"


def test_expired_code_fails(env, api):
    api(
        "POST",
        "/auth/device/start",
        json={
            "device_code": "dc",
            "user_code": "ABCD",
            "verification_url": "https://example.test/verify",
            "expires_in": 60,
            "poll_interval": 2,
        },
    )
    api("POST", "/auth/device/poll", json={"status": "expired"})
    result = auth.run_device_auth(base_url="https://api.example.test")
    assert result["status"] == "failed"
    assert "expired" in result["error"].lower()


def test_start_failure_is_reported(env, api):
    api("POST", "/auth/device/start", status=500, json={"detail": "boom"})
    result = auth.run_device_auth(base_url="https://api.example.test")
    assert result["status"] == "failed"


def test_refuses_non_https_verification_url(env, api):
    api(
        "POST",
        "/auth/device/start",
        json={
            "device_code": "dc",
            "user_code": "ABCD",
            "verification_url": "http://evil.example.com/verify",
            "expires_in": 60,
        },
    )
    result = auth.run_device_auth(base_url="https://api.example.test")
    assert result["status"] == "failed"
    assert "https" in result["error"].lower()


def test_poll_retries_then_gives_up(env, api, monkeypatch):
    api(
        "POST",
        "/auth/device/start",
        json={
            "device_code": "dc",
            "user_code": "ABCD",
            "verification_url": "https://example.test/verify",
            "expires_in": 60,
            "poll_interval": 2,
        },
    )

    def boom(_request):
        return httpx.Response(500, json={"detail": "transient"})

    api("POST", "/auth/device/poll", handler=boom)
    result = auth.run_device_auth(base_url="https://api.example.test")
    assert result["status"] == "failed"
