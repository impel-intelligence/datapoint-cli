"""Command tests: filters."""

import json

from datapoint.cli import cli


def test_filters_text(env, runner, api):
    api(
        "GET",
        "/jobs/annotator-filter-options",
        json={"filters": [{"field": "country", "values": ["US", "GB"], "has_more": False, "total": 2}]},
    )
    result = runner.invoke(cli, ["filters"])
    assert result.exit_code == 0
    assert "country" in result.output
    assert "US, GB" in result.output


def test_filters_error(env, runner, api):
    api("GET", "/jobs/annotator-filter-options", status=400, json={"detail": "bad params"})
    result = runner.invoke(cli, ["filters"])
    assert result.exit_code == 1
    assert "bad params" in result.output


def test_filters_json(env, runner, api):
    api(
        "GET",
        "/jobs/annotator-filter-options",
        json={"filters": [{"field": "country", "values": ["US"], "has_more": False, "total": 1}]},
    )
    result = runner.invoke(cli, ["filters", "--country", "US", "--field", "region", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output)["filters"][0]["field"] == "country"
