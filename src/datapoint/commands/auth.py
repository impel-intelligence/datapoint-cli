"""Authentication commands: login, logout, whoami."""

import json

import click

from datapoint._helpers import json_option, resolve_base_url
from datapoint.auth import run_device_auth
from datapoint.config import clear_api_key, get_api_key
from datapoint.errors import EXIT_GENERIC, EXIT_NOT_AUTHENTICATED


@click.command()
@click.pass_context
def login(ctx):
    """Sign in to Datapoint AI (opens your browser)."""
    result = run_device_auth(base_url=resolve_base_url(ctx))
    if result["status"] == "authenticated":
        click.echo(f"Authenticated. API key saved to {result['config_path']}.")
        if not result.get("browser_opened"):
            click.echo(f"\nBrowser didn't open automatically. Visit: {result['verification_url']}")
            click.echo(f"Verification code: {result['user_code']}")
        return
    click.echo(f"Login failed: {result.get('error', 'unknown error')}", err=True)
    raise SystemExit(EXIT_GENERIC)


@click.command()
def logout():
    """Remove the saved API key from this machine."""
    if clear_api_key():
        click.echo("Logged out. Saved API key removed.")
    else:
        click.echo("No saved API key to remove.")


@click.command()
@json_option
@click.pass_context
def whoami(ctx, as_json):
    """Show the active API key fingerprint and base URL."""
    obj = ctx.obj or {}
    api_key = obj.get("api_key") or get_api_key()
    if not api_key:
        click.echo("Not authenticated. Run `datapoint login`.", err=True)
        raise SystemExit(EXIT_NOT_AUTHENTICATED)
    fingerprint = f"...{api_key[-4:]}" if len(api_key) >= 4 else "set"
    base_url = resolve_base_url(ctx)
    if as_json:
        click.echo(json.dumps({"api_key_fingerprint": fingerprint, "base_url": base_url}, indent=2))
    else:
        click.echo(f"API key:  {fingerprint}")
        click.echo(f"Base URL: {base_url}")
