"""Survey commands: plan, create, list, status, responses, lifecycle, report."""

import json
from pathlib import Path

import click

from datapoint._helpers import get_client, json_option
from datapoint.client import DatapointAPIError
from datapoint.errors import EXIT_GENERIC, handle_api_error
from datapoint.formatting import (
    describe_media_error,
    emit,
    render_create_result,
    render_lifecycle,
    render_plan,
    render_report,
    render_responses,
    render_retry,
    render_status,
    render_survey_list,
)

# Structured media-rejection codes the server can return from create; rendered
# via describe_media_error rather than dumping the raw body (which can include
# the rejected media URL).
_MEDIA_ERROR_CODES = {
    "media_too_large",
    "unsupported_media_extension",
    "media_type_mismatch",
    "invalid_svg",
    "content_blocked",
}


@click.group()
def survey():
    """Plan, launch, and monitor surveys."""


def _load_plan_file(path: str) -> tuple[dict, dict]:
    """Load a plan file written by `survey plan --save` (or a hand-written plan).

    Returns ``(plan, preview)`` where ``plan`` is the dict to POST to /jobs and
    ``preview`` is a plan-response-shaped dict for rendering the confirmation.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise click.ClickException(f"Plan file not found: {path}") from None
    except (json.JSONDecodeError, OSError) as e:
        raise click.ClickException(f"Could not read plan file {path}: {e}") from None

    if isinstance(data, dict) and isinstance(data.get("plan"), dict):
        # A saved full plan response: {plan, summary, estimated_cost_credits, ...}
        return data["plan"], data
    if isinstance(data, dict) and ("datapoints" in data or "steps" in data or "task_type" in data):
        # A bare plan dict (hand-written). Cost is unknown until creation.
        preview = {"plan": data, "summary": data.get("summary", ""), "warnings": []}
        return data, preview
    raise click.ClickException(f"{path} does not look like a survey plan.")


@survey.command("plan")
@click.argument("description")
@click.option("--max-responses", type=int, default=10, show_default=True, help="Responses per datapoint.")
@click.option("--save", "save_path", type=click.Path(path_type=str), help="Write the plan to a file for `create`.")
@json_option
@click.pass_context
def survey_plan(ctx, description, max_responses, save_path, as_json):
    """Design a survey from a natural-language description (no charge)."""
    client = get_client(ctx)
    try:
        result = client.plan_survey(description, {"max_responses": max_responses})
    except DatapointAPIError as e:
        handle_api_error(e)
    if save_path:
        Path(save_path).write_text(json.dumps(result, indent=2) + "\n")
    click.echo(emit(result, as_json=as_json, render_fn=render_plan))
    if save_path and not as_json:
        click.echo(f"\nPlan saved to {save_path}. Launch it with `datapoint survey create {save_path}`.")


@survey.command("create")
@click.argument("plan_file", type=click.Path(path_type=str))
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
@json_option
@click.pass_context
def survey_create(ctx, plan_file, yes, as_json):
    """Launch a survey from a saved plan (reserves credits, dispatches work)."""
    client = get_client(ctx)
    plan, preview = _load_plan_file(plan_file)

    if not yes:
        click.echo(render_plan(preview))
        click.echo("")
        click.confirm(
            "This reserves credits and dispatches paid human work. Continue?",
            default=False,
            abort=True,
        )

    try:
        result = client.create_job(plan)
    except DatapointAPIError as e:
        if isinstance(e.detail, dict) and e.detail.get("code") in _MEDIA_ERROR_CODES:
            click.echo(f"Couldn't create the survey: {describe_media_error(e.detail)}", err=True)
            raise SystemExit(EXIT_GENERIC) from None
        handle_api_error(e)

    remaining = None
    try:
        remaining = client.get_balance().get("available_credits")
    except Exception:
        # Best-effort: don't let a balance-fetch hiccup hide the "created" message.
        pass
    click.echo(emit(result, as_json=as_json, render_fn=lambda r: render_create_result(r, remaining)))


@survey.command("list")
@json_option
@click.pass_context
def survey_list(ctx, as_json):
    """List your surveys."""
    client = get_client(ctx)
    try:
        data = client.list_jobs()
    except DatapointAPIError as e:
        handle_api_error(e)
    click.echo(emit(data, as_json=as_json, render_fn=render_survey_list))


@survey.command("status")
@click.argument("job_id")
@click.option("--results", "with_results", is_flag=True, help="Also fetch aggregated results.")
@json_option
@click.pass_context
def survey_status(ctx, job_id, with_results, as_json):
    """Show status, progress, and (optionally) aggregated results."""
    client = get_client(ctx)
    try:
        status = client.get_job_status(job_id)
    except DatapointAPIError as e:
        handle_api_error(e)

    results_data = None
    results_error = None
    if with_results and status.get("completed_datapoints", 0) > 0:
        try:
            results_data = client.get_job_results(job_id)
        except DatapointAPIError as e:
            results_error = str(e.detail)

    if as_json:
        click.echo(
            json.dumps(
                {"status": status, "results": results_data, "results_error": results_error},
                indent=2,
            )
        )
    else:
        click.echo(render_status(status, results_data, results_error))


@survey.command("responses")
@click.argument("job_id")
@click.option("--page", type=int, default=1, show_default=True)
@click.option(
    "--per-page",
    type=int,
    default=100,
    show_default=True,
    help="Minimum responses per page; pages keep each annotator's full answer set together.",
)
@click.option("--include-abandoned", is_flag=True, help="Include answers from abandoned chains.")
@click.option("--include-in-progress", is_flag=True, help="Include answers from in-flight chains.")
@json_option
@click.pass_context
def survey_responses(ctx, job_id, page, per_page, include_abandoned, include_in_progress, as_json):
    """Show raw per-annotator responses."""
    client = get_client(ctx)
    try:
        data = client.get_job_responses(
            job_id,
            page=page,
            per_page=per_page,
            include_abandoned=include_abandoned,
            include_in_progress=include_in_progress,
        )
    except DatapointAPIError as e:
        handle_api_error(e)
    if as_json:
        click.echo(json.dumps(data, indent=2))
    else:
        click.echo(
            render_responses(
                data,
                job_id=job_id,
                page=page,
                per_page=per_page,
                include_abandoned=include_abandoned,
                include_in_progress=include_in_progress,
            )
        )


def _run_lifecycle(ctx, verb: str, method_name: str, job_id: str) -> None:
    client = get_client(ctx)
    try:
        result = getattr(client, method_name)(job_id)
    except DatapointAPIError as e:
        if e.status_code == 404:
            click.echo(f"Survey not found: {job_id}", err=True)
            raise SystemExit(EXIT_GENERIC) from None
        if e.status_code == 400:
            click.echo(f"Cannot {verb}: {e.detail}", err=True)
            raise SystemExit(EXIT_GENERIC) from None
        handle_api_error(e)
    past = {"pause": "Paused", "resume": "Resumed", "cancel": "Cancelled"}[verb]
    click.echo(render_lifecycle(past, result))


@survey.command("pause")
@click.argument("job_id")
@click.pass_context
def survey_pause(ctx, job_id):
    """Stop serving new tasks (in-flight responses keep arriving)."""
    _run_lifecycle(ctx, "pause", "pause_job", job_id)


@survey.command("resume")
@click.argument("job_id")
@click.pass_context
def survey_resume(ctx, job_id):
    """Resume serving tasks for a paused survey."""
    _run_lifecycle(ctx, "resume", "resume_job", job_id)


@survey.command("cancel")
@click.argument("job_id")
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
@click.pass_context
def survey_cancel(ctx, job_id, yes):
    """Permanently cancel a survey and settle reserved credits (irreversible)."""
    if not yes:
        click.confirm(
            f"Cancel survey {job_id}? This is irreversible; unused reserved credits are refunded.",
            default=False,
            abort=True,
        )
    _run_lifecycle(ctx, "cancel", "cancel_job", job_id)


@survey.command("retry")
@click.argument("job_id")
@click.option("--datapoint", "datapoints", type=int, multiple=True, help="Index to retry (repeatable; omit for all).")
@click.pass_context
def survey_retry(ctx, job_id, datapoints):
    """Re-queue failed datapoints (each reserves credit again)."""
    client = get_client(ctx)
    indices = list(datapoints) or None
    try:
        result = client.retry_job(job_id, datapoint_indices=indices)
    except DatapointAPIError as e:
        if e.status_code == 404:
            click.echo(f"Survey not found: {job_id}", err=True)
            raise SystemExit(EXIT_GENERIC) from None
        if e.status_code == 400:
            click.echo(f"Cannot retry: {e.detail}", err=True)
            raise SystemExit(EXIT_GENERIC) from None
        handle_api_error(e)
    click.echo(render_retry(result, job_id))


@survey.command("report")
@click.argument("job_id")
@json_option
@click.pass_context
def survey_report(ctx, job_id, as_json):
    """Show the generated report for a completed survey."""
    client = get_client(ctx)
    try:
        report = client.get_job_report(job_id)
    except DatapointAPIError as e:
        handle_api_error(e)
    click.echo(emit(report, as_json=as_json, render_fn=render_report))
