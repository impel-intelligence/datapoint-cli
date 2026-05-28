"""Tests for the central API-error handler."""

import pytest

from datapoint import errors
from datapoint.client import DatapointAPIError
from datapoint.errors import handle_api_error


def _run(error):
    with pytest.raises(SystemExit) as exc:
        handle_api_error(error)
    return exc.value.code


def test_401_exits_not_authenticated(capsys):
    code = _run(DatapointAPIError(401, "bad key"))
    assert code == errors.EXIT_NOT_AUTHENTICATED
    assert "datapoint login" in capsys.readouterr().err


def test_402_renders_credits(capsys):
    code = _run(DatapointAPIError(402, {"needed_credits": 100, "available_credits": 5}))
    assert code == errors.EXIT_INSUFFICIENT_CREDITS
    err = capsys.readouterr().err
    assert "100 credits" in err and "5 credits" in err
    assert "$" not in err


def test_403_subscription_required(capsys):
    code = _run(
        DatapointAPIError(
            403,
            {
                "code": "subscription_required",
                "message": "Credit packs require an active subscription.",
                "eligible_tiers": ["basic", "pro"],
            },
        )
    )
    assert code == errors.EXIT_GENERIC
    err = capsys.readouterr().err
    assert "active subscription" in err
    assert "Basic, Pro" in err


def test_403_credit_packs_disabled(capsys):
    code = _run(DatapointAPIError(403, {"code": "credit_packs_disabled", "message": "Credit packs are off."}))
    assert code == errors.EXIT_GENERIC
    assert "Credit packs are off." in capsys.readouterr().err


def test_404_no_billing_customer(capsys):
    code = _run(DatapointAPIError(404, {"code": "no_billing_customer"}))
    assert code == errors.EXIT_GENERIC
    assert "credits buy" in capsys.readouterr().err


def test_422_content_blocked(capsys):
    code = _run(DatapointAPIError(422, {"code": "content_blocked", "reason": "nudity", "field": "media"}))
    assert code == errors.EXIT_GENERIC
    err = capsys.readouterr().err
    assert "nudity" in err and "media" in err


def test_422_warnings(capsys):
    code = _run(DatapointAPIError(422, {"message": "bad plan", "warnings": ["no media ref"]}))
    assert code == errors.EXIT_GENERIC
    err = capsys.readouterr().err
    assert "bad plan" in err and "no media ref" in err


def test_429_uses_retry_after(capsys):
    code = _run(DatapointAPIError(429, "slow down", headers={"retry-after": "30"}))
    assert code == errors.EXIT_RATE_LIMITED
    assert "30s" in capsys.readouterr().err


def test_503(capsys):
    code = _run(DatapointAPIError(503, "down"))
    assert code == errors.EXIT_GENERIC
    assert "unavailable" in capsys.readouterr().err.lower()


def test_default_passthrough(capsys):
    code = _run(DatapointAPIError(418, "teapot"))
    assert code == errors.EXIT_GENERIC
    assert "teapot" in capsys.readouterr().err
