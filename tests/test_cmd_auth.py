"""Command tests: login, logout, whoami."""

from datapoint import auth, config
from datapoint.cli import cli


def test_whoami_shows_fingerprint(env, runner):
    result = runner.invoke(cli, ["whoami"])
    assert result.exit_code == 0
    assert "...oken" in result.output  # last 4 of dp_live_testtoken
    assert "dp_live_testtoken" not in result.output  # never the full key


def test_whoami_no_key_exits_2(env, runner, monkeypatch):
    monkeypatch.delenv("DATAPOINT_API_KEY", raising=False)
    result = runner.invoke(cli, ["whoami"])
    assert result.exit_code == 2


def test_logout_removes_file_key(env, runner, monkeypatch):
    monkeypatch.delenv("DATAPOINT_API_KEY", raising=False)
    config.save_config(api_key="dp_live_filekey")
    result = runner.invoke(cli, ["logout"])
    assert result.exit_code == 0
    assert "removed" in result.output.lower()
    assert config.get_api_key() is None


def test_logout_when_nothing_saved(env, runner, monkeypatch):
    monkeypatch.delenv("DATAPOINT_API_KEY", raising=False)
    result = runner.invoke(cli, ["logout"])
    assert result.exit_code == 0
    assert "no saved" in result.output.lower()


def test_login_happy_path(env, runner, api, monkeypatch):
    monkeypatch.setattr(auth.webbrowser, "open", lambda _u: True)
    monkeypatch.setattr(auth.time, "sleep", lambda _s: None)
    api(
        "POST",
        "/auth/device/start",
        json={
            "device_code": "dc",
            "user_code": "WXYZ",
            "verification_url": "https://example.test/verify",
            "expires_in": 60,
            "poll_interval": 2,
        },
    )
    api("POST", "/auth/device/poll", json={"status": "authorized", "api_key": "dp_live_new"})
    result = runner.invoke(cli, ["login"])
    assert result.exit_code == 0
    assert "Authenticated" in result.output
