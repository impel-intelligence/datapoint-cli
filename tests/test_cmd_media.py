"""Command tests: media upload."""

import httpx

from datapoint.cli import cli


def test_upload_single_file(env, runner, api, tmp_path):
    f = tmp_path / "logo.png"
    f.write_bytes(b"fakepng")
    api(
        "POST",
        "/media",
        json={"media": [{"filename": "logo.png", "media_ref": "dp://media/abc.png", "type": "image", "size_bytes": 7}]},
    )
    result = runner.invoke(cli, ["media", "upload", str(f)])
    assert result.exit_code == 0
    assert "dp://media/abc.png" in result.output


def test_upload_missing_file_exits_1(env, runner, api, tmp_path):
    api("POST", "/media", json={"media": []})
    result = runner.invoke(cli, ["media", "upload", str(tmp_path / "nope.png")])
    assert result.exit_code == 1
    assert "Failed" in result.output


def test_upload_too_large_friendly_message(env, runner, api, tmp_path):
    f = tmp_path / "big.png"
    f.write_bytes(b"x")

    def handler(_request):
        return httpx.Response(413, json={"detail": {"code": "media_too_large", "max_bytes": 10_485_760}})

    api("POST", "/media", handler=handler)
    result = runner.invoke(cli, ["media", "upload", str(f)])
    assert result.exit_code == 1
    assert "exceeds the upload cap" in result.output
