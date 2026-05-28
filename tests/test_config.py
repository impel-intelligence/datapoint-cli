"""Tests for config file handling."""

import json
import platform
import stat

import pytest

from datapoint import config


@pytest.fixture
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("DATAPOINT_API_KEY", raising=False)
    monkeypatch.delenv("DATAPOINT_BASE_URL", raising=False)
    return tmp_path


def test_save_and_load_roundtrip(clean):
    config.save_config(api_key="dp_live_abc", base_url="https://example.test/v1")
    loaded = config.load_config()
    assert loaded["api_key"] == "dp_live_abc"
    assert loaded["base_url"] == "https://example.test/v1"


@pytest.mark.skipif(platform.system() == "Windows", reason="POSIX permissions")
def test_save_uses_owner_only_permissions(clean):
    path = config.save_config(api_key="dp_live_abc")
    mode = stat.S_IMODE(__import__("os").stat(path).st_mode)
    assert mode == 0o600


def test_save_merges_existing_keys(clean):
    config.save_config(api_key="one", base_url="https://example.test/v1")
    config.save_config(api_key="two")
    loaded = config.load_config()
    assert loaded["api_key"] == "two"
    assert loaded["base_url"] == "https://example.test/v1"  # preserved


def test_env_var_overrides_file(clean, monkeypatch):
    config.save_config(api_key="from_file")
    monkeypatch.setenv("DATAPOINT_API_KEY", "from_env")
    assert config.get_api_key() == "from_env"


def test_clear_api_key_removes_only_key(clean):
    config.save_config(api_key="dp_live_abc", base_url="https://example.test/v1")
    assert config.clear_api_key() is True
    loaded = config.load_config()
    assert "api_key" not in loaded
    assert loaded["base_url"] == "https://example.test/v1"


def test_clear_api_key_when_absent(clean):
    assert config.clear_api_key() is False


def test_base_url_rejects_non_https(clean):
    config.save_config(api_key="x", base_url="http://insecure.example.com")
    with pytest.raises(ValueError):
        config.get_base_url()


def test_base_url_allows_localhost(clean):
    config.save_config(api_key="x", base_url="http://localhost:9011/v1")
    assert config.get_base_url() == "http://localhost:9011/v1"


def test_base_url_default(clean):
    assert config.get_base_url().startswith("https://")


def test_corrupt_config_is_ignored(clean):
    path = config._config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json")
    assert config.load_config() == {}


def test_save_config_content_is_valid_json(clean):
    path = config.save_config(api_key="dp_live_abc")
    assert json.loads(open(path).read())["api_key"] == "dp_live_abc"
