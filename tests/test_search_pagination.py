"""Exercise Click through the HTTP transport without live credentials."""

import json

import pytest
import respx
from click.testing import CliRunner

from colacloud_cli.config import API_KEY_ENV_VAR
from colacloud_cli.main import cli

COMMANDS = [["colas", "list"], ["colas", "search", "Ceria"], ["permittees", "list"]]


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.setenv(API_KEY_ENV_VAR, "test")
    return CliRunner()


def response(next_cursor):
    return {
        "data": [{"ttb_id": "21066001000144", "brand_name": "Ceria"}],
        "pagination": {
            "mode": "cursor",
            "per_page": 1,
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
        },
    }


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("token", ["", "opaque+value/="])
def test_cursor_round_trip(runner, command, token):
    payload = response("opaque+value/=" if token == "" else None)
    with respx.mock:
        route = respx.get(f"https://app.colacloud.us/api/v1/{command[0]}").respond(
            200, json=payload
        )
        result = runner.invoke(
            cli, [*command, "--cursor", token, "--limit", "1", "--json"]
        )
        assert result.exit_code == 0, result.output
        assert json.loads(result.output) == payload
        params = route.calls.last.request.url.params
        assert params["cursor"] == token
        assert params["per_page"] == "1" and "page" not in params
        assert route.call_count == 1


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "args", [["--cursor", "  "], ["--page", "2", "--cursor", ""], ["--page", "101"]]
)
def test_invalid_page_is_rejected_locally(runner, command, args):
    with respx.mock:
        result = runner.invoke(cli, [*command, *args])
        assert result.exit_code in (1, 2)
        assert "cursor" in result.output.lower() or "--page" in result.output
        assert not respx.calls


@respx.mock
def test_cursor_token_is_copyable_and_dates_survive_shortcut(runner):
    long_token = "abcDEF" * 40
    route = respx.get("https://app.colacloud.us/api/v1/colas").respond(
        200, json=response(long_token)
    )
    result = runner.invoke(
        cli,
        [
            "colas",
            "search",
            "Ceria",
            "--cursor",
            "",
            "--date-from",
            "2021-03-01",
            "--date-to",
            "2021-03-31",
        ],
    )
    assert result.exit_code == 0, result.output
    params = route.calls.last.request.url.params
    assert params["q"] == "Ceria"
    assert params["approval_date_from"] == "2021-03-01"
    assert params["approval_date_to"] == "2021-03-31"
    assert long_token in result.output
    assert "No results" not in result.output and "page 1" not in result.output


@respx.mock
def test_cursor_end(runner):
    respx.get("https://app.colacloud.us/api/v1/colas").respond(200, json=response(None))
    result = runner.invoke(cli, ["colas", "list", "--cursor", "abc"])
    assert result.exit_code == 0
    assert "end of results" in result.output.lower()
    assert "--cursor" not in result.output


@respx.mock
def test_automatic_window_on_empty_page(runner):
    payload = {
        "data": [],
        "pagination": {"page": 1, "has_more": False, "total": None},
        "defaults_applied": {"date_range": True, "date_from": "2025-12-12"},
    }
    route = respx.get("https://app.colacloud.us/api/v1/colas").respond(
        200, json=payload
    )
    result = runner.invoke(cli, ["colas", "list", "--sort", "brand_name_asc"])
    assert result.exit_code == 0
    assert "2025-12-12" in result.output and "No COLAs" in result.output
    params = route.calls.last.request.url.params
    assert "cursor" not in params and params["page"] == "1"
    assert params["sort"] == "brand_name_asc"
