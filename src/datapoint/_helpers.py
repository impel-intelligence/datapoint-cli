"""Shared building blocks for command modules.

Kept separate from ``cli.py`` so command modules can import these without a
circular dependency (``cli`` imports the command groups to register them).
"""

import click

from datapoint.client import DatapointClient
from datapoint.config import get_api_key, get_base_url, is_https_or_localhost
from datapoint.errors import EXIT_GENERIC, EXIT_NOT_AUTHENTICATED

# Reusable --json flag, stored on the parameter named ``as_json``.
json_option = click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Output raw JSON instead of formatted text.",
)


def resolve_base_url(ctx) -> str:
    """Base URL for this invocation: CLI override, else env/config default."""
    override = (ctx.obj or {}).get("base_url")
    if override:
        if not is_https_or_localhost(override):
            click.echo("--base-url must use HTTPS (localhost excepted).", err=True)
            raise SystemExit(EXIT_GENERIC)
        return override
    return get_base_url()


def get_client(ctx) -> DatapointClient:
    """Build an authenticated client, or exit 2 if no API key is available."""
    obj = ctx.obj or {}
    api_key = obj.get("api_key") or get_api_key()
    if not api_key:
        click.echo("Not authenticated. Run `datapoint login` to connect your account.", err=True)
        raise SystemExit(EXIT_NOT_AUTHENTICATED)
    return DatapointClient(api_key=api_key, base_url=resolve_base_url(ctx))
