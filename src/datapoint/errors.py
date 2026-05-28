"""Central API-error handling for the CLI.

Every command funnels a ``DatapointAPIError`` through ``handle_api_error``, which
prints a user-readable message to stderr and exits with a stable code. The
server's ``detail`` is passed through as-is; tracebacks are never printed in
normal mode (set ``DATAPOINT_DEBUG=1`` for those, handled in ``cli.py``).
"""

import sys

import click

from datapoint.client import DatapointAPIError
from datapoint.formatting import render_cost

EXIT_OK = 0
EXIT_GENERIC = 1
EXIT_NOT_AUTHENTICATED = 2
EXIT_INSUFFICIENT_CREDITS = 3
EXIT_RATE_LIMITED = 4


def _echo_err(message: str) -> None:
    click.echo(message, err=True)


def handle_api_error(e: DatapointAPIError) -> None:
    """Print a user-readable error to stderr and exit. Never returns."""
    code = e.status_code
    detail = e.detail

    if code == 401:
        _echo_err("Not authenticated. Run `datapoint login` to connect your account.")
        sys.exit(EXIT_NOT_AUTHENTICATED)

    if code == 402:
        if isinstance(detail, dict):
            needed = detail.get("needed_credits", 0)
            available = detail.get("available_credits", 0)
            _echo_err(f"Insufficient credits — need {render_cost(needed)}, have {render_cost(available)}.")
        else:
            _echo_err("Insufficient credits.")
        _echo_err("Run `datapoint credits buy` to top up.")
        sys.exit(EXIT_INSUFFICIENT_CREDITS)

    if code == 403 and isinstance(detail, dict):
        # The checkout gate has used two codes across backend versions
        # (`subscription_required` and `credit_packs_disabled`); render whatever
        # message the server sent rather than hardcoding either one.
        _echo_err(detail.get("message") or "This action is not available on your account.")
        tiers = detail.get("eligible_tiers") or []
        if tiers:
            _echo_err(f"Available tiers: {', '.join(str(t).capitalize() for t in tiers)}.")
            _echo_err("Run `datapoint credits buy` (no PRODUCT_ID) to start a subscription, then try again.")
        sys.exit(EXIT_GENERIC)

    if code == 404 and isinstance(detail, dict) and detail.get("code") == "no_billing_customer":
        _echo_err("No billing account yet. Run `datapoint credits buy` first, then `datapoint billing portal` works.")
        sys.exit(EXIT_GENERIC)

    if code == 422 and isinstance(detail, dict):
        if detail.get("code") == "content_blocked":
            reason = detail.get("reason") or "policy violation"
            msg = f"Content review rejected this: {reason}"
            field = detail.get("field")
            if field:
                msg += f" (in {field})"
            _echo_err(msg)
        else:
            _echo_err(detail.get("message") or detail.get("reason") or "Request failed validation.")
            for w in detail.get("warnings") or []:
                _echo_err(f"  - {w}")
        sys.exit(EXIT_GENERIC)

    if code == 429:
        retry_after = e.headers.get("retry-after")
        if retry_after:
            _echo_err(f"Rate limited — retry in {retry_after}s.")
        else:
            _echo_err("Rate limited — retry shortly.")
        sys.exit(EXIT_RATE_LIMITED)

    if code == 503:
        _echo_err("Service temporarily unavailable, retry in ~30s.")
        sys.exit(EXIT_GENERIC)

    # Default: pass the server's detail through, no traceback.
    _echo_err(f"API error {code}: {detail}")
    sys.exit(EXIT_GENERIC)
