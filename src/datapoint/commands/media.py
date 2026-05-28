"""Media commands: upload."""

import json

import click

from datapoint._helpers import get_client, json_option
from datapoint.client import DatapointAPIError
from datapoint.errors import EXIT_GENERIC
from datapoint.formatting import describe_media_error, render_media_upload


@click.group()
def media():
    """Upload media for use in surveys."""


@media.command("upload")
@click.argument("files", nargs=-1, required=True, type=click.Path(path_type=str))
@json_option
@click.pass_context
def media_upload(ctx, files, as_json):
    """Upload local images, audio, or video and print their dp:// references."""
    client = get_client(ctx)
    uploaded: list[dict] = []
    errors: list[str] = []
    for path in files:
        try:
            result = client.upload_media(path)
            uploaded.extend(result.get("media", []))
        except FileNotFoundError as e:
            errors.append(f"{path}: {e}")
        except DatapointAPIError as e:
            errors.append(f"{path}: {describe_media_error(e.detail)}")

    if as_json:
        click.echo(json.dumps({"uploaded": uploaded, "errors": errors}, indent=2))
    else:
        click.echo(render_media_upload(uploaded, errors))
    if errors:
        raise SystemExit(EXIT_GENERIC)
