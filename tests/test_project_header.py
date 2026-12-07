"""
Tests for the X-Project-Id header (--project / ALGEBRAS_PROJECT_ID)
"""

import os
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from algebras.cli import cli
from algebras.services.project_header import PROJECT_ENV, project_headers

PROJECT = "cmabcdefghijklmnopqrstuvw"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv(PROJECT_ENV, raising=False)


def test_no_header_without_a_project():
    assert project_headers() == {}


def test_blank_env_sends_no_header(monkeypatch):
    monkeypatch.setenv(PROJECT_ENV, "  ")
    assert project_headers() == {}


def test_header_from_env(monkeypatch):
    monkeypatch.setenv(PROJECT_ENV, f" {PROJECT} ")
    assert project_headers() == {"X-Project-Id": PROJECT}


def test_project_option_sets_env():
    runner = CliRunner()
    with patch.dict(os.environ, {}, clear=False):
        result = runner.invoke(cli, ["--project", PROJECT, "status", "--help"])
        assert result.exit_code == 0, result.output
        assert os.environ.get(PROJECT_ENV) == PROJECT


def test_help_lists_project_option():
    result = CliRunner().invoke(cli, ["--help"])
    assert "--project" in result.output


def test_glossary_requests_carry_the_header(monkeypatch):
    from algebras.services.glossary_service import GlossaryService

    monkeypatch.setenv(PROJECT_ENV, PROJECT)
    service = GlossaryService.__new__(GlossaryService)
    service._get_api_key = lambda: "sk-test"
    headers = service._get_headers()
    assert headers["X-Project-Id"] == PROJECT
    assert headers["X-Api-Key"] == "sk-test"


def test_translate_request_carries_the_header(monkeypatch):
    from algebras.services.api_client import AlgebrasAIClient

    monkeypatch.setenv(PROJECT_ENV, PROJECT)
    monkeypatch.setenv("ALGEBRAS_API_KEY", "sk-test")
    client = AlgebrasAIClient.__new__(AlgebrasAIClient)
    client.config = MagicMock()
    client.config.get_base_url.return_value = "https://example.test"
    client.custom_prompt = ""
    client.ignore_cache = False
    client._retry_handler = MagicMock()
    client._retry_handler.execute_with_retry.side_effect = lambda call: call()
    response = MagicMock(status_code=200)
    response.json.return_value = {"data": "Hallo"}
    with patch("algebras.services.api_client.requests") as requests_mock:
        requests_mock.post.return_value = response
        assert client.translate("Hello", "en", "de") == "Hallo"
        headers = requests_mock.post.call_args.kwargs["headers"]
        assert headers["X-Project-Id"] == PROJECT
