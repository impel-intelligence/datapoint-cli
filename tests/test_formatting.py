"""Tests for the rendering helpers."""

import json

from datapoint import formatting as f


def test_render_cost_pluralization():
    assert f.render_cost(0) == "0 credits"
    assert f.render_cost(1) == "1 credit"
    assert f.render_cost(5) == "5 credits"


def test_render_table_empty():
    assert f.render_table([], [("a", "A")]) == "(none)"


def test_render_table_aligns_columns():
    out = f.render_table([{"a": "x", "b": "yy"}], [("a", "A"), ("b", "B")])
    lines = out.splitlines()
    assert lines[0].startswith("A")
    assert set(lines[1]) <= {"-", " "}


def test_emit_json_toggle():
    payload = {"k": 1}
    assert json.loads(f.emit(payload, as_json=True, render_fn=lambda _: "text")) == payload
    assert f.emit(payload, as_json=False, render_fn=lambda _: "text") == "text"


def test_render_balance_uses_credits_not_currency():
    out = f.render_balance(
        {"available_credits": 1250, "reserved_credits": 0, "total_purchased_credits": 2000, "granted_credits": 500},
        {"credits_per_response": 5},
    )
    assert "1250 credits" in out
    assert "5 credits" in out
    assert "Granted" in out
    assert "$" not in out


def test_render_plan_standalone_has_no_agent_instructions():
    out = f.render_plan(
        {
            "plan": {"task_type": "comparison", "datapoints": [{}], "max_responses_per_datapoint": 20},
            "summary": "Compare A and B",
            "estimated_cost_credits": 100,
            "warnings": [],
        }
    )
    assert "100 credits" in out
    assert "$" not in out
    # None of the editor-integration confirmation-instruction wording.
    assert "create_survey" not in out
    assert "WAIT" not in out


def test_render_plan_chain():
    out = f.render_plan(
        {
            "plan": {
                "steps": [
                    {"task_type": "comparison", "instruction": "Understandable?"},
                    {"task_type": "rating", "instruction": "Rate it", "skip_if": {"when_answer_equals": "no"}},
                ],
                "datapoints": [{}],
                "max_responses_per_datapoint": 20,
            },
            "summary": "Chain",
            "estimated_cost_credits": 200,
            "warnings": [],
        }
    )
    assert "Chain survey plan" in out
    assert "skip_if" in out


def test_render_status_progress_and_credits():
    out = f.render_status(
        {
            "name": "S",
            "status": "active",
            "total_responses": 5,
            "total_datapoints": 1,
            "max_responses_per_datapoint": 10,
            "cost_credits": 25,
        }
    )
    assert "5/10" in out
    assert "25 credits" in out


def test_render_responses_includes_label():
    out = f.render_responses(
        {
            "responses": [
                {"annotator_id": "abcdef12", "response": "0", "response_label": "Logo A", "datapoint_index": 0}
            ],
            "total_responses": 1,
        },
        job_id="job_1",
        page=1,
        per_page=100,
    )
    assert "Logo A" in out


def test_render_responses_groups_by_annotator():
    out = f.render_responses(
        {
            "responses": [
                {"annotator_id": "anon_a", "response": "yes", "datapoint_index": 0},
                {"annotator_id": "anon_a", "response": "no", "datapoint_index": 1},
                {"annotator_id": "anon_b", "response": "yes", "datapoint_index": 0},
            ],
            "total_responses": 3,
            "total_pages": 1,
        },
        job_id="job_1",
        page=1,
        per_page=100,
    )
    assert "Annotator anon_a (2 responses):" in out
    assert "Annotator anon_b (1 response):" in out
    # Blocks preserve the server's annotator order.
    assert out.index("anon_a") < out.index("anon_b")
    assert "More responses" not in out


def test_render_responses_uses_server_total_pages():
    # Pages overshoot per_page under annotator grouping: 8 of 12 rows on page
    # 1 of 2. The naive row-count estimate would claim 3 pages.
    row = {"annotator_id": "anon_a", "response": "yes", "datapoint_index": 0}
    out = f.render_responses(
        {"responses": [row] * 8, "total_responses": 12, "total_pages": 2},
        job_id="job_1",
        page=1,
        per_page=5,
    )
    assert "(page 1 of 2)" in out
    assert "--page 2" in out
    out_last = f.render_responses(
        {"responses": [row] * 4, "total_responses": 12, "total_pages": 2},
        job_id="job_1",
        page=2,
        per_page=5,
    )
    assert "(page 2 of 2)" in out_last
    assert "More responses" not in out_last


def test_render_subscription():
    out = f.render_subscription(
        {"tier": "pro", "status": "active", "monthly_credits": 1000, "current_period_end": "2026-07-01T00:00:00Z"}
    )
    assert "Pro" in out
    assert "1000" in out
    assert "2026-07-01" in out


def test_describe_media_error_codes():
    assert "exceeds the upload cap" in f.describe_media_error({"code": "media_too_large", "max_bytes": 10_485_760})
    assert "unsupported" in f.describe_media_error({"code": "unsupported_media_extension", "extension": ".exe"}).lower()
    assert "content review" in f.describe_media_error({"code": "content_blocked", "reason": "x"}).lower()
    assert f.describe_media_error("plain string") == "plain string"


def test_render_report_statuses():
    assert "not started" in f.render_report({"job_id": "j", "status": "not_started"}).lower()
    assert "generating" in f.render_report({"job_id": "j", "status": "generating"}).lower()
    assert "failed" in f.render_report({"job_id": "j", "status": "failed", "error": "oops"}).lower()
    ready = f.render_report(
        {
            "job_id": "j",
            "status": "ready",
            "headline": "People prefer A",
            "total_responses": 20,
            "completion_rate": 0.95,
            "recommendations": ["Ship A"],
        }
    )
    assert "People prefer A" in ready
    assert "Ship A" in ready


def test_render_filter_options():
    out = f.render_filter_options(
        {"filters": [{"field": "country", "values": ["US", "GB"], "has_more": False, "total": 2}]}
    )
    assert "country" in out
    assert "US, GB" in out


def test_render_survey_list_empty():
    assert "No surveys" in f.render_survey_list({"jobs": []})
