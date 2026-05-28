"""Tests for the HTTP client wrapper."""

import httpx
import pytest

from datapoint.client import DatapointAPIError, DatapointClient


def test_get_balance(env, api):
    api("GET", "/billing/balance", json={"available_credits": 1250})
    assert DatapointClient().get_balance()["available_credits"] == 1250


def test_x_api_key_header_sent(env, api):
    seen = {}

    def handler(request):
        seen["key"] = request.headers.get("X-API-Key")
        return httpx.Response(200, json={})

    api("GET", "/billing/balance", handler=handler)
    DatapointClient().get_balance()
    assert seen["key"] == "dp_live_testtoken"


def test_error_parses_structured_detail(env, api):
    api("POST", "/jobs", status=402, json={"detail": {"needed_credits": 100, "available_credits": 5}})
    with pytest.raises(DatapointAPIError) as exc:
        DatapointClient().create_job({})
    assert exc.value.status_code == 402
    assert exc.value.detail["needed_credits"] == 100


def test_error_carries_response_headers(env, api):
    def handler(_request):
        return httpx.Response(429, json={"detail": "slow down"}, headers={"Retry-After": "30"})

    api("GET", "/billing/balance", handler=handler)
    with pytest.raises(DatapointAPIError) as exc:
        DatapointClient().get_balance()
    assert exc.value.headers.get("retry-after") == "30"


def test_responses_propagates_query_flags(env, api):
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json={"responses": [], "total_responses": 0})

    api("GET", "/jobs/job_1/responses", handler=handler)
    DatapointClient().get_job_responses("job_1", page=2, per_page=50, include_abandoned=True)
    assert seen["params"]["page"] == "2"
    assert seen["params"]["include_abandoned"] == "true"
    assert "include_in_progress" not in seen["params"]


def test_get_job_report(env, api):
    api("GET", "/jobs/job_1/report", json={"job_id": "job_1", "status": "ready"})
    assert DatapointClient().get_job_report("job_1")["status"] == "ready"


def test_list_annotator_filter_options_omits_unset(env, api):
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json={"filters": []})

    api("GET", "/jobs/annotator-filter-options", handler=handler)
    DatapointClient().list_annotator_filter_options(country="US", limit=50)
    assert seen["params"]["country"] == "US"
    assert seen["params"]["limit"] == "50"
    assert "region" not in seen["params"]


def test_lifecycle_endpoints(env, api):
    for verb, method in (("pause", "pause_job"), ("resume", "resume_job"), ("cancel", "cancel_job")):
        api("POST", f"/jobs/job_1/{verb}", json={"job_id": "job_1", "status": verb})
        result = getattr(DatapointClient(), method)("job_1")
        assert result["job_id"] == "job_1"
