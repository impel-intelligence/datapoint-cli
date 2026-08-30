"""Rendering helpers for the Datapoint CLI.

Pure stdlib — no third-party formatting deps. Every read command renders
human-readable text by default and emits the raw server payload under ``--json``.

Cost is always integer credits (``render_cost``); never a currency symbol.

These renderers are adapted from the editor integration's formatters, with two
deliberate differences: there is no sanitization step (output goes straight to a
human terminal, not into an AI context), and none of the "wait for confirmation"
agent-instruction text is carried over (the CLI owns confirmation via ``[y/N]``).
"""

import json

# Geo-only subset external clients can filter and balance on across deployments.
# Keys outside this set may not be honored everywhere; we annotate them inline so
# someone hand-editing a plan sees the risk before submitting.
BROADLY_SUPPORTED_FILTER_KEYS = {
    "country",
    "country_name",
    "region",
    "city",
}


def _pluralize(n: int, word: str) -> str:
    """English plural for ``word`` based on count ``n`` (no irregular forms)."""
    return f"{n} {word}{'s' if n != 1 else ''}"


def render_cost(n: int) -> str:
    """Render an integer credit amount, e.g. ``1 credit`` / ``5 credits``."""
    return _pluralize(n, "credit")


def render_table(rows: list[dict], columns: list[tuple[str, str]]) -> str:
    """Render a list of dicts as a fixed-width text table.

    ``columns`` is a list of ``(field_name, header)`` pairs. Column widths are
    sized to the widest cell. Returns an empty-state note when there are no rows.
    """
    if not rows:
        return "(none)"

    headers = [header for _, header in columns]
    cells = [[str(row.get(field, "")) for field, _ in columns] for row in rows]
    widths = [max(len(headers[i]), *(len(cells[r][i]) for r in range(len(cells)))) for i in range(len(columns))]

    def line(values: list[str]) -> str:
        return "  ".join(v.ljust(widths[i]) for i, v in enumerate(values)).rstrip()

    out = [line(headers), line(["-" * w for w in widths])]
    out.extend(line(c) for c in cells)
    return "\n".join(out)


def render_kv(items: list[tuple[str, str]]) -> str:
    """Render label/value pairs with the value column aligned."""
    if not items:
        return ""
    width = max(len(label) for label, _ in items) + 1
    return "\n".join(f"  {(label + ':').ljust(width)} {value}" for label, value in items)


def emit(payload, *, as_json: bool, render_fn) -> str:
    """Return the JSON dump of ``payload`` when ``as_json`` else ``render_fn(payload)``."""
    if as_json:
        return json.dumps(payload, indent=2)
    return render_fn(payload)


# --------------------------------------------------------------------------
# Audience targeting
# --------------------------------------------------------------------------


def _render_filter_values(vals: list) -> str:
    rendered = []
    for v in vals:
        if isinstance(v, bool):
            rendered.append("true" if v else "false")
        else:
            rendered.append(str(v))
    return ", ".join(rendered)


def format_audience_targeting(plan: dict) -> list[str]:
    """Render annotator_filter / annotator_distribution as user-visible lines."""
    out: list[str] = []
    annotator_filter = plan.get("annotator_filter")
    if annotator_filter:
        parts = []
        for col, vals in annotator_filter.items():
            clause = f"{col} in [{_render_filter_values(vals)}]"
            if col not in BROADLY_SUPPORTED_FILTER_KEYS:
                clause += " (limited support)"
            parts.append(clause)
        out.append(f"Targeting: {'; '.join(parts)}")
    distribution = plan.get("annotator_distribution")
    if distribution:
        annotated = [
            col if col in BROADLY_SUPPORTED_FILTER_KEYS else f"{col} (limited support)" for col in distribution
        ]
        out.append(f"Balanced by: {', '.join(annotated)}")
    return out


def _format_skip_if(skip_if: dict) -> str:
    """Render a canonical or shorthand ``skip_if`` dict as a short human string."""
    if "when_answer_in" in skip_if:
        return f"answer in {skip_if['when_answer_in']}"
    if "when_answer_equals" in skip_if:
        return f"answer == {skip_if['when_answer_equals']!r}"
    if "predicate" in skip_if:
        return f"predicate {json.dumps(skip_if['predicate'])}"
    return json.dumps(skip_if)


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------


def render_plan(result: dict) -> str:
    """Render a survey-plan response (standalone or chain) for review.

    Shows the summary, structure, and estimated cost. Confirmation is the
    command's job, so there is no "spend / confirm" instruction text here.
    """
    plan = result.get("plan", {})
    summary = result.get("summary", "")
    cost = result.get("estimated_cost_credits", 0)
    warnings = result.get("warnings", [])
    if plan.get("steps"):
        lines = _render_chain_plan(plan, summary, cost)
    else:
        lines = _render_standalone_plan(plan, summary, cost)
    if warnings:
        lines.append("")
        lines.append("Warnings:")
        lines.extend(f"  - {w}" for w in warnings)
    return "\n".join(lines)


def _render_standalone_plan(plan: dict, summary: str, cost: int) -> list[str]:
    lines = [
        "Survey plan",
        "",
        f"Summary: {summary}",
        f"Task type: {plan.get('task_type', '?')}",
        f"Datapoints: {len(plan.get('datapoints', []))}",
        f"Responses per datapoint: {plan.get('max_responses_per_datapoint', '?')}",
        f"Estimated cost: {render_cost(cost)}",
    ]
    lines.extend(format_audience_targeting(plan))
    return lines


def _render_chain_plan(plan: dict, summary: str, cost: int) -> list[str]:
    steps = plan.get("steps", [])
    datapoints = plan.get("datapoints", [])
    max_resp = plan.get("max_responses_per_datapoint", 0)
    lines = [
        "Chain survey plan",
        "",
        f"Summary: {summary}",
        f"Chain length: {len(steps)} step(s) in order",
        f"Datapoints: {len(datapoints)} (each answered by up to {max_resp} annotators)",
        f"Estimated cost: {render_cost(cost)} (upper bound — responses ended early via skip_if cost less)",
    ]
    lines.extend(format_audience_targeting(plan))
    lines.append("")
    lines.append("Chain structure:")
    for idx, step in enumerate(steps):
        task_type = step.get("task_type", "?")
        instruction = step.get("instruction", "(no instruction)")
        line = f"  {idx + 1}. [{task_type}] {instruction}"
        opts = step.get("response_options")
        if opts:
            line += f"  — options: {opts}"
        lines.append(line)
        skip_if = step.get("skip_if")
        if skip_if:
            lines.append(f"     -> skip_if: {_format_skip_if(skip_if)}")
    return lines


def render_create_result(result: dict, remaining_balance: int | None = None) -> str:
    """Render the response from a successful survey create."""
    lines = [
        "Survey created.",
        "",
        f"  Job ID:         {result.get('job_id', '?')}",
        f"  Status:         {result.get('status', '?')}",
        f"  Datapoints:     {result.get('total_datapoints', '?')}",
        f"  Estimated cost: {render_cost(result.get('estimated_cost_credits', 0))}",
    ]
    if remaining_balance is not None:
        lines.append(f"  Remaining:      {render_cost(remaining_balance)}")
    lines.append("")
    lines.append(f"Run `datapoint survey status {result.get('job_id', '?')}` to monitor progress.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Status + aggregated results
# --------------------------------------------------------------------------


def _render_aggregation(agg: dict, task_type: str | None = None, indent: str = "    ") -> list[str]:
    lines: list[str] = []
    tt = task_type or ""
    is_voted = tt in ("comparison", "multiple_choice") or agg.get("consensus") is not None
    is_rated = tt == "rating" or agg.get("mean") is not None
    is_ranked = tt == "ranking" or agg.get("ranking_order") is not None

    if is_voted:
        votes = agg.get("votes", {})
        confidence = agg.get("confidence", 0) or 0
        if agg.get("consensus") is not None:
            lines.append(f"{indent}Consensus: {agg['consensus']} (confidence: {confidence:.0%})")
        if votes:
            lines.append(f"{indent}Votes: {votes}")
    if is_rated:
        if agg.get("mean") is not None:
            lines.append(f"{indent}Mean: {agg['mean']:.2f}, Median: {agg.get('median', 'N/A')}")
        if agg.get("distribution"):
            lines.append(f"{indent}Distribution: {agg['distribution']}")
    if is_ranked:
        if agg.get("ranking_order"):
            lines.append(f"{indent}Ranking: {agg['ranking_order']}")
        if agg.get("average_ranks"):
            lines.append(f"{indent}Average ranks: {agg['average_ranks']}")

    lines.append(f"{indent}Responses: {agg.get('total_responses', 0)}")
    return lines


def render_status(status: dict, results_data: dict | None = None, results_error: str | None = None) -> str:
    """Format a job-status response (and optional aggregated results page)."""
    chain_progress = status.get("chain_progress")
    if chain_progress is not None:
        got = chain_progress.get("completed_responses", 0)
        total = chain_progress.get("target_responses", 0)
        unit = "chain responses"
    else:
        got = status.get("total_responses", 0)
        total = status.get("total_datapoints", 0) * status.get("max_responses_per_datapoint", 0)
        unit = "responses"
    pct = (got / total * 100) if total > 0 else 0

    status_line = f"Status: {status.get('status', '?')}"
    if status.get("is_paused"):
        status_line += " (paused)"

    ready = status.get("ready_datapoints", 0)
    completed = status.get("completed_datapoints", 0)
    lines = [
        f"Survey: {status.get('name', status.get('job_id', '?'))}",
        status_line,
        f"Progress: {got}/{total} {unit} ({pct:.0f}%)",
        f"  Datapoints — queued: {status.get('processing_datapoints', 0)}, "
        f"active: {ready - completed}, "
        f"completed: {completed}, "
        f"failed: {status.get('failed_datapoints', 0)}",
        f"Cost so far: {render_cost(status.get('cost_credits', 0))}",
    ]
    lines.extend(format_audience_targeting(status))

    response_options = status.get("response_options")
    if response_options:
        lines.append(f"Response options: {response_options}")

    errors = status.get("errors", [])
    if errors:
        lines.append(f"\nErrors ({len(errors)}):")
        for err in errors[:5]:
            lines.append(f"  Datapoint {err['datapoint_index']}: {err['error']}")

    if results_error:
        lines.append(f"\n(Could not fetch results: {results_error})")
        return "\n".join(lines)
    if results_data is None:
        return "\n".join(lines)

    results = results_data.get("results", [])
    if results:
        top_task_type = results_data.get("task_type", "")
        lines.append(f"\nResults ({len(results)} datapoints):")
        lines.append(f"Task type: {top_task_type or 'unknown'}")
        lines.append("")
        for r in results:
            dp_line = f"  Datapoint {r.get('datapoint_index', '?')}"
            if r.get("context"):
                dp_line += f" ({r['context'][:60]})"
            lines.append(dp_line)
            steps = r.get("steps")
            if steps:
                for step in steps:
                    step_idx = step.get("step_index", "?")
                    step_tt = step.get("task_type", "?")
                    lines.append(f"    Step {step_idx} [{step_tt}]")
                    lines.extend(_render_aggregation(step, step_tt, indent="      "))
                lines.append("")
            else:
                lines.extend(_render_aggregation(r, top_task_type, indent="    "))
                lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Survey list
# --------------------------------------------------------------------------


def render_survey_list(data: dict) -> str:
    """Format a /jobs list response as a table."""
    jobs = data.get("jobs", [])
    if not jobs:
        return "No surveys found. Run `datapoint survey plan` to create one."
    rows = []
    for job in jobs:
        status = job.get("status", "")
        if job.get("is_paused"):
            status = f"{status} (paused)" if status else "paused"
        rows.append(
            {
                "status": status or "?",
                "job_id": job.get("job_id", "?"),
                "name": job.get("name", "Unnamed"),
                "type": job.get("task_type", "?"),
            }
        )
    return render_table(
        rows,
        [("status", "STATUS"), ("job_id", "JOB ID"), ("name", "NAME"), ("type", "TYPE")],
    )


# --------------------------------------------------------------------------
# Raw responses
# --------------------------------------------------------------------------


def _format_annotator_location(r: dict) -> str:
    parts = [
        r.get("annotator_city"),
        r.get("annotator_region"),
        r.get("annotator_country_name") or r.get("annotator_country"),
    ]
    return ", ".join(p for p in parts if p)


def _format_chain_outcome(r: dict) -> str:
    chain = r.get("chain_outcome")
    session = r.get("session_outcome")
    if not chain and not session:
        return ""
    if chain == "answered" and session == "completed":
        return ""
    parts: list[str] = []
    if chain:
        parts.append(chain)
    if session and session != "completed" and session != chain:
        parts.append(session)
    return f"chain: {' / '.join(parts)}" if parts else ""


def _format_response_row(r: dict) -> str:
    annotator = (r.get("annotator_id") or "?")[:8]
    timestamp = r.get("timestamp") or "?"
    response_text = r.get("response")
    label = r.get("response_label")
    rendered = f"{response_text!r}"
    if label and str(label) != str(response_text):
        rendered += f" ({label})"
    rt_ms = r.get("response_time_ms")
    rt_str = f" ({rt_ms / 1000:.1f}s)" if rt_ms is not None else ""
    location = _format_annotator_location(r)
    loc_str = f" — {location}" if location else ""
    chain_outcome = _format_chain_outcome(r)
    outcome_str = f" [{chain_outcome}]" if chain_outcome else ""
    return f"{annotator} @ {timestamp}: {rendered}{rt_str}{loc_str}{outcome_str}"


def render_responses(
    data: dict,
    job_id: str,
    page: int,
    per_page: int,
    include_abandoned: bool = False,
    include_in_progress: bool = False,
) -> str:
    """Format a /jobs/{id}/responses page."""
    responses = data.get("responses", [])
    total = data.get("total_responses", 0)
    if not responses:
        return f"No responses yet for job {job_id}."

    steps_meta = data.get("steps")
    is_chain = bool(steps_meta) or any(r.get("step_index") is not None for r in responses)

    lines = [
        f"Raw responses — job {job_id}",
        f"Showing {len(responses)} of {total} total (page {page}, {per_page} per page)",
    ]
    if include_abandoned:
        lines.append("Including answers from abandoned chains.")
    if include_in_progress:
        lines.append("Including answers from in-flight chains.")
    lines.append("")

    if steps_meta:
        lines.append("Chain structure:")
        for step in steps_meta:
            task_type = step.get("task_type", "?")
            instruction = step.get("instruction") or "(no instruction)"
            step_idx = step.get("step_index", "?")
            line = f"  Step {step_idx} [{task_type}] — {instruction}"
            opts = step.get("response_options")
            if opts:
                line += f"  — options: {opts}"
            lines.append(line)
            skip_if = step.get("skip_if")
            if skip_if:
                lines.append(f"     -> skip_if: {_format_skip_if(skip_if)}")
        lines.append("")
    elif not is_chain:
        instruction = data.get("instruction")
        opts = data.get("response_options")
        task_type = data.get("task_type")
        if instruction:
            label = f"Question [{task_type}]" if task_type else "Question"
            lines.append(f"{label}: {instruction}")
        if opts:
            lines.append(f"Options: {opts}")
        if instruction or opts:
            lines.append("")

    if is_chain:
        by_dp_step: dict[int, dict[int, list[dict]]] = {}
        for r in responses:
            dp = r.get("datapoint_index", -1)
            si = r.get("step_index", -1)
            by_dp_step.setdefault(dp, {}).setdefault(si, []).append(r)
        for dp_idx in sorted(by_dp_step):
            steps = by_dp_step[dp_idx]
            total_rows = sum(len(rs) for rs in steps.values())
            lines.append(
                f"Datapoint {dp_idx} ({_pluralize(total_rows, 'response')} across {_pluralize(len(steps), 'step')}):"
            )
            for step_idx in sorted(steps):
                items = steps[step_idx]
                tt = items[0].get("task_type", "?")
                lines.append(f"  Step {step_idx} [{tt}] — {_pluralize(len(items), 'response')}:")
                for r in items:
                    lines.append(f"    - {_format_response_row(r)}")
            lines.append("")
    else:
        by_datapoint: dict[int, list[dict]] = {}
        for r in responses:
            by_datapoint.setdefault(r.get("datapoint_index", -1), []).append(r)
        for idx in sorted(by_datapoint):
            items = by_datapoint[idx]
            lines.append(f"Datapoint {idx} ({_pluralize(len(items), 'response')}):")
            for r in items:
                lines.append(f"  - {_format_response_row(r)}")
            lines.append("")

    total_pages = -(-total // per_page) if per_page > 0 else 1
    if page < total_pages:
        lines.append(f"More responses available — re-run with --page {page + 1}.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Lifecycle (pause / resume / cancel)
# --------------------------------------------------------------------------


def render_lifecycle(verb: str, response: dict) -> str:
    """Render a pause/resume/cancel response. ``cost_credits`` shows on cancel."""
    job_id = response.get("job_id", "?")
    status = response.get("status", "?")
    is_paused = response.get("is_paused", False)
    line = f"{verb} survey {job_id}. Status: {status}, is_paused: {str(is_paused).lower()}."
    cost = response.get("cost_credits")
    if cost is not None:
        line += f" Settled cost: {render_cost(cost)}."
    return line


def render_retry(result: dict, job_id: str) -> str:
    retried = result.get("retried", 0)
    indices = result.get("datapoint_indices", [])
    if retried == 0:
        return f"No failed datapoints to retry on survey {job_id}."
    return f"Re-queued {_pluralize(retried, 'datapoint')} on survey {job_id}: {indices}."


# --------------------------------------------------------------------------
# Billing
# --------------------------------------------------------------------------


def render_balance(balance: dict, pricing: dict | None = None) -> str:
    items = [
        ("Available", render_cost(balance.get("available_credits", 0))),
        ("Reserved (in-flight surveys)", render_cost(balance.get("reserved_credits", 0))),
        ("Total purchased", render_cost(balance.get("total_purchased_credits", 0))),
    ]
    if balance.get("granted_credits") is not None:
        items.append(("Granted", render_cost(balance["granted_credits"])))
    if pricing is not None and pricing.get("credits_per_response") is not None:
        items.append(("Per-response rate", render_cost(pricing["credits_per_response"])))
    return "Account balance:\n" + render_kv(items)


_SUBSCRIPTION_STATUS_LABELS = {
    "active": "Active",
    "past_due": "Payment past due",
    "incomplete": "Payment pending",
}


def _humanize_subscription_status(status: str, cancel_at_period_end: bool) -> str:
    if cancel_at_period_end or status == "canceled_pending":
        return "Canceling at end of period"
    return _SUBSCRIPTION_STATUS_LABELS.get(status, status.replace("_", " ").capitalize())


def render_subscription(sub: dict) -> str:
    tier = (sub.get("tier") or "?").capitalize()
    cancel_at_period_end = bool(sub.get("cancel_at_period_end"))
    is_canceling = cancel_at_period_end or sub.get("status") == "canceled_pending"
    status_label = _humanize_subscription_status(sub.get("status") or "", cancel_at_period_end)
    items = [
        ("Tier", tier),
        ("Status", status_label),
        ("Monthly credits", str(sub.get("monthly_credits", 0))),
    ]
    period_end = sub.get("current_period_end")
    if period_end:
        date_only = period_end[:10] if isinstance(period_end, str) else str(period_end)
        items.append(("Active until" if is_canceling else "Renews", date_only))
    return "Active subscription:\n" + render_kv(items) + "\n\nRun `datapoint billing portal` to change or cancel."


# --------------------------------------------------------------------------
# Media
# --------------------------------------------------------------------------


def describe_media_error(detail) -> str:
    """Render a user-friendly message for a media rejection (upload or create).

    The server returns a structured ``{"code": ...}`` body for media rejections;
    map known codes to short messages and fall back to a human field.
    """
    if not isinstance(detail, dict):
        return str(detail)
    code = detail.get("code")
    if code == "media_too_large":
        max_bytes = detail.get("max_bytes")
        if max_bytes:
            return f"file exceeds the upload cap ({max_bytes / 1_048_576:.0f} MB max)"
        return "file exceeds the upload cap"
    if code == "unsupported_media_extension":
        ext = detail.get("extension")
        return f"unsupported file type ({ext})" if ext else "unsupported file type"
    if code == "media_type_mismatch":
        return "file contents do not match its extension"
    if code == "unsupported_video_format":
        return str(detail.get("message") or "unsupported video format (use H.264 MP4/MOV or VP8/VP9 WebM)")
    if code == "invalid_video":
        return str(detail.get("message") or detail.get("reason") or "invalid or unreadable video")
    if code == "video_validation_unavailable":
        return str(detail.get("message") or "video format validation is temporarily unavailable; please retry")
    if code == "invalid_svg":
        reason = detail.get("reason")
        return f"invalid SVG: {reason}" if reason else "invalid SVG"
    if code == "content_blocked":
        reason = detail.get("reason") or "content violates platform policy"
        return f"content review rejected this file: {reason}"
    return str(detail.get("message") or detail.get("reason") or detail)


def render_media_upload(uploaded: list[dict], errors: list[str]) -> str:
    lines: list[str] = []
    if uploaded:
        rows = [
            {
                "file": item.get("filename", "?"),
                "media_ref": item.get("media_ref", "?"),
                "type": item.get("type", "?"),
                "size": str(item.get("size_bytes", 0)),
            }
            for item in uploaded
        ]
        lines.append(
            render_table(
                rows,
                [("file", "FILE"), ("media_ref", "MEDIA REF"), ("type", "TYPE"), ("size", "SIZE")],
            )
        )
        lines.append("")
        lines.append("Pass the dp:// refs above to `survey plan` inside the description.")
    if errors:
        lines.append("")
        lines.append(f"Failed ({len(errors)}):")
        lines.extend(f"  {e}" for e in errors)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------


def _truncate_list(items: list, limit: int, label: str) -> list[str]:
    out = [f"  - {item}" for item in items[:limit]]
    if len(items) > limit:
        out.append(f"  ... and {len(items) - limit} more {label}")
    return out


def render_report(report: dict) -> str:
    """Render a /jobs/{id}/report response across its four status values."""
    status = report.get("status", "?")
    job_id = report.get("job_id", "?")
    if status == "not_started":
        return "Report not started yet. It generates once the survey completes."
    if status == "generating":
        return f"Report is generating. Re-run `datapoint survey report {job_id}` shortly."
    if status == "failed":
        return f"Report generation failed: {report.get('error') or 'unknown error'}"

    lines = []
    if report.get("headline"):
        lines.append(report["headline"])
        lines.append("")
    if report.get("overview"):
        lines.append(report["overview"])
        lines.append("")

    summary = report.get("summary") or []
    if summary:
        lines.append("Summary:")
        lines.extend(f"  - {s}" for s in summary)
        lines.append("")

    stats = [
        ("Total responses", str(report.get("total_responses", 0))),
        ("Qualified responses", str(report.get("qualified_responses", 0))),
        ("Completion rate", f"{report.get('completion_rate', 0.0):.0%}"),
    ]
    if report.get("median_completion_time"):
        stats.append(("Median completion time", report["median_completion_time"]))
    lines.append(render_kv(stats))

    themes = report.get("themes") or []
    if themes:
        lines.append("")
        lines.append("Themes:")
        lines.extend(_truncate_list([t.get("title", t) if isinstance(t, dict) else t for t in themes], 10, "themes"))

    recommendations = report.get("recommendations") or []
    if recommendations:
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(_truncate_list(recommendations, 10, "recommendations"))

    quotes = report.get("verbatim_quotes") or []
    if quotes:
        lines.append("")
        lines.append("Verbatim quotes:")
        lines.extend(_truncate_list(quotes, 10, "quotes"))

    if report.get("shareable_image_url"):
        lines.append("")
        lines.append(f"Shareable image: {report['shareable_image_url']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Annotator filter options
# --------------------------------------------------------------------------


def render_filter_options(data: dict) -> str:
    """Render an annotator-filter-options response, one section per facet."""
    filters = data.get("filters") or []
    if not filters:
        return "No filter values found."
    lines = []
    for facet in filters:
        field = facet.get("field", "?")
        values = facet.get("values") or []
        total = facet.get("total")
        header = f"{field} ({total} values):" if total is not None else f"{field}:"
        lines.append(header)
        if values:
            lines.append(f"  {', '.join(values)}")
        if facet.get("has_more"):
            lines.append(f"  ... more available — page with --field {field} --offset N")
        lines.append("")
    return "\n".join(lines).rstrip()
