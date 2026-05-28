"""Command tests: survey plan/create/list/status/responses/lifecycle/report."""

import json
from pathlib import Path

import httpx

from datapoint.cli import cli

PLAN_FIXTURE = str(Path(__file__).parent / "fixtures" / "plan_sample.json")


def test_plan_renders_and_saves(env, runner, api, tmp_path):
    api(
        "POST",
        "/surveys/plan",
        json={
            "plan": {"task_type": "comparison", "datapoints": [{}], "max_responses_per_datapoint": 20},
            "summary": "Compare A and B",
            "estimated_cost_credits": 100,
            "warnings": [],
        },
    )
    out_file = tmp_path / "plan.json"
    result = runner.invoke(cli, ["survey", "plan", "Compare A and B", "--save", str(out_file)])
    assert result.exit_code == 0
    assert "100 credits" in result.output
    saved = json.loads(out_file.read_text())
    assert saved["estimated_cost_credits"] == 100


def test_create_with_yes_skips_prompt(env, runner, api):
    api(
        "POST",
        "/jobs",
        json={"job_id": "job_1", "status": "pending", "total_datapoints": 1, "estimated_cost_credits": 100},
    )
    api("GET", "/billing/balance", json={"available_credits": 900})
    result = runner.invoke(cli, ["survey", "create", PLAN_FIXTURE, "--yes"])
    assert result.exit_code == 0
    assert "Survey created" in result.output
    assert "900 credits" in result.output


def test_create_aborts_on_no_and_does_not_post(env, runner, api):
    calls = []

    def handler(_request):
        calls.append(1)
        return httpx.Response(200, json={"job_id": "job_1", "status": "pending", "total_datapoints": 1})

    api("POST", "/jobs", handler=handler)
    result = runner.invoke(cli, ["survey", "create", PLAN_FIXTURE], input="n\n")
    assert result.exit_code != 0  # aborted
    assert calls == []  # never POSTed
    assert "100 credits" in result.output  # showed the cost preview first


def test_create_proceeds_on_yes_input(env, runner, api):
    api(
        "POST",
        "/jobs",
        json={"job_id": "job_1", "status": "pending", "total_datapoints": 1, "estimated_cost_credits": 100},
    )
    api("GET", "/billing/balance", json={"available_credits": 900})
    result = runner.invoke(cli, ["survey", "create", PLAN_FIXTURE], input="y\n")
    assert result.exit_code == 0
    assert "Survey created" in result.output


def test_create_insufficient_credits(env, runner, api):
    api("POST", "/jobs", status=402, json={"detail": {"needed_credits": 100, "available_credits": 5}})
    result = runner.invoke(cli, ["survey", "create", PLAN_FIXTURE, "--yes"])
    assert result.exit_code == 3
    assert "Insufficient credits" in result.output


def test_create_media_rejection(env, runner, api):
    api("POST", "/jobs", status=422, json={"detail": {"code": "unsupported_media_extension", "extension": ".exe"}})
    result = runner.invoke(cli, ["survey", "create", PLAN_FIXTURE, "--yes"])
    assert result.exit_code == 1
    assert "unsupported file type" in result.output.lower()


def test_list(env, runner, api):
    api(
        "GET", "/jobs", json={"jobs": [{"status": "active", "job_id": "job_1", "name": "S", "task_type": "comparison"}]}
    )
    result = runner.invoke(cli, ["survey", "list"])
    assert result.exit_code == 0
    assert "job_1" in result.output


def test_status_without_results(env, runner, api):
    api(
        "GET",
        "/jobs/job_1",
        json={
            "name": "S",
            "status": "active",
            "total_responses": 3,
            "total_datapoints": 1,
            "max_responses_per_datapoint": 10,
            "completed_datapoints": 0,
        },
    )
    result = runner.invoke(cli, ["survey", "status", "job_1"])
    assert result.exit_code == 0
    assert "3/10" in result.output


def test_status_with_results_fetches_both(env, runner, api):
    api(
        "GET",
        "/jobs/job_1",
        json={
            "name": "S",
            "status": "completed",
            "total_responses": 10,
            "total_datapoints": 1,
            "max_responses_per_datapoint": 10,
            "completed_datapoints": 1,
        },
    )
    api(
        "GET",
        "/jobs/job_1/results",
        json={
            "task_type": "comparison",
            "results": [{"datapoint_index": 0, "consensus": "A", "confidence": 0.9, "total_responses": 10}],
        },
    )
    result = runner.invoke(cli, ["survey", "status", "job_1", "--results"])
    assert result.exit_code == 0
    assert "Consensus: A" in result.output


def test_responses(env, runner, api):
    api(
        "GET",
        "/jobs/job_1/responses",
        json={"responses": [{"annotator_id": "abcd1234", "response": "A", "datapoint_index": 0}], "total_responses": 1},
    )
    result = runner.invoke(cli, ["survey", "responses", "job_1"])
    assert result.exit_code == 0
    assert "Datapoint 0" in result.output


def test_pause(env, runner, api):
    api("POST", "/jobs/job_1/pause", json={"job_id": "job_1", "status": "active", "is_paused": True})
    result = runner.invoke(cli, ["survey", "pause", "job_1"])
    assert result.exit_code == 0
    assert "Paused survey job_1" in result.output


def test_resume(env, runner, api):
    api("POST", "/jobs/job_1/resume", json={"job_id": "job_1", "status": "active", "is_paused": False})
    result = runner.invoke(cli, ["survey", "resume", "job_1"])
    assert result.exit_code == 0
    assert "Resumed survey job_1" in result.output


def test_status_json_surfaces_results_error(env, runner, api):
    api(
        "GET",
        "/jobs/job_1",
        json={
            "name": "S",
            "status": "completed",
            "total_responses": 10,
            "total_datapoints": 1,
            "max_responses_per_datapoint": 10,
            "completed_datapoints": 1,
        },
    )
    api("GET", "/jobs/job_1/results", status=500, json={"detail": "results fetch failed"})
    result = runner.invoke(cli, ["survey", "status", "job_1", "--results", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["results"] is None
    assert "results fetch failed" in payload["results_error"]


def test_pause_not_found(env, runner, api):
    api("POST", "/jobs/job_x/pause", status=404, json={"detail": "nope"})
    result = runner.invoke(cli, ["survey", "pause", "job_x"])
    assert result.exit_code == 1
    assert "not found" in result.output.lower()


def test_cancel_requires_confirmation(env, runner, api):
    calls = []

    def handler(_request):
        calls.append(1)
        return httpx.Response(200, json={"job_id": "job_1", "status": "cancelled"})

    api("POST", "/jobs/job_1/cancel", handler=handler)
    result = runner.invoke(cli, ["survey", "cancel", "job_1"], input="n\n")
    assert result.exit_code != 0
    assert calls == []


def test_cancel_with_yes(env, runner, api):
    api("POST", "/jobs/job_1/cancel", json={"job_id": "job_1", "status": "cancelled", "cost_credits": 40})
    result = runner.invoke(cli, ["survey", "cancel", "job_1", "--yes"])
    assert result.exit_code == 0
    assert "40 credits" in result.output


def test_retry_all(env, runner, api):
    api("POST", "/jobs/job_1/retry", json={"retried": 2, "datapoint_indices": [3, 4]})
    result = runner.invoke(cli, ["survey", "retry", "job_1"])
    assert result.exit_code == 0
    assert "Re-queued 2 datapoints" in result.output


def test_report_ready(env, runner, api):
    api(
        "GET",
        "/jobs/job_1/report",
        json={
            "job_id": "job_1",
            "status": "ready",
            "headline": "People prefer A",
            "total_responses": 20,
            "completion_rate": 0.9,
        },
    )
    result = runner.invoke(cli, ["survey", "report", "job_1"])
    assert result.exit_code == 0
    assert "People prefer A" in result.output


def test_report_generating(env, runner, api):
    api("GET", "/jobs/job_1/report", json={"job_id": "job_1", "status": "generating"})
    result = runner.invoke(cli, ["survey", "report", "job_1"])
    assert result.exit_code == 0
    assert "generating" in result.output.lower()
