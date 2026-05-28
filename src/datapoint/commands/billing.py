"""Billing commands: balance, subscription, credits buy, billing portal."""

import json
import webbrowser

import click

from datapoint._helpers import get_client, json_option
from datapoint.client import DatapointAPIError
from datapoint.errors import handle_api_error
from datapoint.formatting import emit, render_balance, render_subscription


@click.command()
@json_option
@click.pass_context
def balance(ctx, as_json):
    """Show your account balance."""
    client = get_client(ctx)
    try:
        bal = client.get_balance()
    except DatapointAPIError as e:
        handle_api_error(e)
    # Pricing is best-effort; older deployments without /billing/pricing omit it.
    try:
        pricing = client.get_pricing()
    except Exception:
        pricing = None
    payload = {"balance": bal, "pricing": pricing}
    click.echo(emit(payload, as_json=as_json, render_fn=lambda p: render_balance(p["balance"], p["pricing"])))


@click.command()
@json_option
@click.pass_context
def subscription(ctx, as_json):
    """Show your subscription tier, status, and renewal date."""
    client = get_client(ctx)
    try:
        sub = client.get_subscription()
    except DatapointAPIError as e:
        handle_api_error(e)
    if as_json:
        click.echo(json.dumps(sub, indent=2))
        return
    if sub is None:
        click.echo("No active subscription. Run `datapoint credits buy` to view tiers.")
        return
    click.echo(render_subscription(sub))


@click.group()
def credits():
    """Buy credits or start a subscription."""


@credits.command("buy")
@click.argument("product_id", required=False)
@click.option("--open", "open_browser", is_flag=True, help="Open the checkout URL in your browser.")
@json_option
@click.pass_context
def credits_buy(ctx, product_id, open_browser, as_json):
    """Open a checkout link to purchase credits or start a subscription."""
    client = get_client(ctx)
    try:
        result = client.create_checkout(product_id=product_id)
    except DatapointAPIError as e:
        handle_api_error(e)
    url = result.get("checkout_url", "")
    if as_json:
        click.echo(json.dumps(result, indent=2))
        return
    click.echo("To complete your purchase, open this checkout URL:\n")
    click.echo(f"  {url}\n")
    click.echo("Once payment completes, run `datapoint balance` or `datapoint subscription` to confirm.")
    if open_browser and url:
        try:
            webbrowser.open(url)
        except Exception:
            # URL already printed above; don't crash if the browser launch fails.
            pass


@click.group()
def billing():
    """Manage your subscription and payment method."""


@billing.command("portal")
@click.option("--open", "open_browser", is_flag=True, help="Open the portal URL in your browser.")
@json_option
@click.pass_context
def billing_portal(ctx, open_browser, as_json):
    """Open a billing portal to upgrade, downgrade, cancel, or update payment."""
    client = get_client(ctx)
    try:
        result = client.create_portal_session()
    except DatapointAPIError as e:
        handle_api_error(e)
    url = result.get("portal_url", "")
    if as_json:
        click.echo(json.dumps(result, indent=2))
        return
    click.echo("To manage your subscription, open this billing portal URL:\n")
    click.echo(f"  {url}\n")
    click.echo("From there you can change tier, update payment, or cancel.")
    if open_browser and url:
        try:
            webbrowser.open(url)
        except Exception:
            # URL already printed above; don't crash if the browser launch fails.
            pass
