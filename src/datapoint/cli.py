"""Top-level Datapoint CLI entry point."""

import os
import sys

import click

from datapoint import __version__
from datapoint.client import DatapointAPIError
from datapoint.commands import auth, billing, filters, media, survey
from datapoint.errors import handle_api_error


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "--version", prog_name="datapoint")
@click.option("--base-url", metavar="URL", help="Override the API base URL for this invocation.")
@click.option(
    "--api-key",
    metavar="KEY",
    help="Override the API key for this invocation (leaves a copy in shell history).",
)
@click.pass_context
def cli(ctx, base_url, api_key):
    """Run human-evaluation surveys with Datapoint AI.

    Get real human opinions — A/B preference tests, ratings, rankings, and
    classification — on text, images, audio, and video, from your terminal.
    """
    ctx.obj = {"base_url": base_url, "api_key": api_key}


# Authentication (top-level verbs).
cli.add_command(auth.login)
cli.add_command(auth.logout)
cli.add_command(auth.whoami)

# Billing.
cli.add_command(billing.balance)
cli.add_command(billing.subscription)
cli.add_command(billing.credits)
cli.add_command(billing.billing)

# Media, surveys, filter discovery.
cli.add_command(media.media)
cli.add_command(survey.survey)
cli.add_command(filters.filters)


def main():
    """Console-script entry point."""
    try:
        cli(prog_name="datapoint")
    except DatapointAPIError as e:
        # Safety net — commands normally route errors through handle_api_error.
        handle_api_error(e)
    except Exception as e:
        # Top-level guard: no traceback in normal mode (set DATAPOINT_DEBUG=1 for one).
        if os.environ.get("DATAPOINT_DEBUG"):
            raise
        click.echo(f"Unexpected error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
