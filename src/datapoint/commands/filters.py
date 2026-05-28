"""Annotator-filter discovery: filters."""

import click

from datapoint._helpers import get_client, json_option
from datapoint.client import DatapointAPIError
from datapoint.errors import handle_api_error
from datapoint.formatting import emit, render_filter_options


@click.command()
@click.option("--country", help="Narrow regions to this country.")
@click.option("--region", help="Narrow cities to this region.")
@click.option("--city", help="Narrow postal codes to this city.")
@click.option("--postal", help="Narrow to this postal code.")
@click.option("--field", help="Return a single facet (country/region/city/postal) instead of all.")
@click.option("--offset", type=int, default=0, show_default=True, help="Pagination offset (single-facet mode).")
@click.option("--limit", type=int, default=100, show_default=True, help="Max values to return (1-1000).")
@json_option
@click.pass_context
def filters(ctx, country, region, city, postal, field, offset, limit, as_json):
    """Discover the geographic values an annotator filter can target."""
    client = get_client(ctx)
    try:
        data = client.list_annotator_filter_options(
            country=country,
            region=region,
            city=city,
            postal=postal,
            field=field,
            offset=offset,
            limit=limit,
        )
    except DatapointAPIError as e:
        handle_api_error(e)
    click.echo(emit(data, as_json=as_json, render_fn=render_filter_options))
