"""Command tests: balance, subscription, credits buy, billing portal."""

import json

import httpx

from datapoint.cli import cli


def test_balance_text(env, runner, api):
    api(
        "GET",
        "/billing/balance",
        json={"available_credits": 1250, "reserved_credits": 0, "total_purchased_credits": 2000},
    )
    api("GET", "/billing/pricing", json={"credits_per_response": 5})
    result = runner.invoke(cli, ["balance"])
    assert result.exit_code == 0
    assert "1250 credits" in result.output
    assert "5 credits" in result.output
    assert "$" not in result.output


def test_balance_json(env, runner, api):
    api(
        "GET",
        "/billing/balance",
        json={"available_credits": 1250, "reserved_credits": 0, "total_purchased_credits": 2000},
    )
    api("GET", "/billing/pricing", json={"credits_per_response": 5})
    result = runner.invoke(cli, ["balance", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["balance"]["available_credits"] == 1250


def test_balance_survives_missing_pricing(env, runner, api):
    api("GET", "/billing/balance", json={"available_credits": 10, "reserved_credits": 0, "total_purchased_credits": 10})
    api("GET", "/billing/pricing", status=404, json={"detail": "no pricing"})
    result = runner.invoke(cli, ["balance"])
    assert result.exit_code == 0
    assert "10 credits" in result.output


def test_subscription_none(env, runner, api):
    # The backend returns a literal JSON `null` body when there's no subscription.
    api(
        "GET",
        "/billing/subscription",
        handler=lambda _r: httpx.Response(200, content=b"null", headers={"content-type": "application/json"}),
    )
    result = runner.invoke(cli, ["subscription"])
    assert result.exit_code == 0
    assert "No active subscription" in result.output


def test_subscription_none_json(env, runner, api):
    api(
        "GET",
        "/billing/subscription",
        handler=lambda _r: httpx.Response(200, content=b"null", headers={"content-type": "application/json"}),
    )
    result = runner.invoke(cli, ["subscription", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output) is None


def test_subscription_active(env, runner, api):
    api("GET", "/billing/subscription", json={"tier": "pro", "status": "active", "monthly_credits": 1000})
    result = runner.invoke(cli, ["subscription"])
    assert result.exit_code == 0
    assert "Pro" in result.output


def test_credits_buy_prints_url(env, runner, api):
    api("POST", "/billing/checkout", json={"checkout_url": "https://pay.example.test/abc"})
    result = runner.invoke(cli, ["credits", "buy"])
    assert result.exit_code == 0
    assert "https://pay.example.test/abc" in result.output


def test_credits_buy_credit_packs_disabled(env, runner, api):
    api(
        "POST",
        "/billing/checkout",
        status=403,
        json={"detail": {"code": "credit_packs_disabled", "message": "Off right now."}},
    )
    result = runner.invoke(cli, ["credits", "buy", "some_pack"])
    assert result.exit_code == 1
    assert "Off right now." in result.output


def test_billing_portal_no_customer(env, runner, api):
    api("POST", "/billing/portal", status=404, json={"detail": {"code": "no_billing_customer"}})
    result = runner.invoke(cli, ["billing", "portal"])
    assert result.exit_code == 1
    assert "credits buy" in result.output


def test_billing_portal_prints_url(env, runner, api):
    api("POST", "/billing/portal", json={"portal_url": "https://portal.example.test/xyz"})
    result = runner.invoke(cli, ["billing", "portal"])
    assert result.exit_code == 0
    assert "https://portal.example.test/xyz" in result.output
