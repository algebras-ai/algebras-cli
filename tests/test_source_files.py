"""
Source files from the user's side: what the commands say when there are none (DEV-650), which
files `init` detects and where it sends translations, and never overwriting the source.
Everything runs in real temporary projects with a fake API.
"""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from click.testing import CliRunner

from algebras.cli import cli
from algebras.config import Config
from algebras.utils.source_guidance import EXAMPLE_CONTENT, example_source_path

CODE = "%algebras_locale_code%"
EXAMPLE = example_source_path()
FIRST_LINE = "No source files found for language 'en'."
# command -> exit code when there are no source files
COMMANDS = {"translate": 1, "update": 1, "ci": -1, "status": 0, "review": 0, "healthcheck": 0}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGEBRAS_API_KEY", "test-key")
    return tmp_path


@pytest.fixture
def api(monkeypatch):
    """Fake API: prefixes the target language; records what is sent."""
    sent = []

    def translate_batch(self, texts, source_lang, target_lang, *args, **kwargs):
        sent.extend(texts)
        return [f"{target_lang}:{t}" for t in texts]

    monkeypatch.setattr("algebras.services.api_client.AlgebrasAIClient.translate_batch", translate_batch)
    monkeypatch.setattr(
        "algebras.services.api_client.AlgebrasAIClient.translate",
        lambda self, text, s, t, *a, **k: translate_batch(self, [text], s, t)[0],
    )
    monkeypatch.setattr(
        "algebras.commands.status_command.validate_languages_with_api", lambda languages, *a: (languages, [])
    )
    cache = MagicMock()
    cache.get.return_value = None
    monkeypatch.setattr("algebras.services.translator.TranslationCache", lambda: cache)
    return sent


def _run(*args):
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


def _write(path, content='{"hi": "Hello"}'):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _config(source_files, languages=("en", "fr"), **extra):
    data = {"languages": list(languages), "source_files": source_files, "api": {"provider": "algebras-ai"}, **extra}
    Path(".algebras.config").write_text(yaml.safe_dump(data), encoding="utf-8")


def _load():
    return yaml.safe_load(Path(".algebras.config").read_text(encoding="utf-8"))


def _mappings():
    return {src: cfg["destination_path"] for src, cfg in _load()["source_files"].items()}


def _advice(output):
    return output[output.index(FIRST_LINE):].strip()


# --- the message ---------------------------------------------------------------------------


def test_every_command_gives_the_same_advice_in_an_empty_project(project, api):
    result = _run("init")
    assert "No source files detected yet." in result.output
    assert EXAMPLE in result.output
    _run("add", "fr")

    advice = set()
    for command, code in COMMANDS.items():
        result = _run(command)
        assert result.exit_code == code, command
        advice.add(_advice(result.output))
    assert len(advice) == 1
    text = advice.pop()
    assert EXAMPLE in text and EXAMPLE_CONTENT in text and "source_files:" in text


def test_every_command_names_the_configured_files_that_are_missing(project, api):
    _config({"src/a/en.json": {"destination_path": f"src/a/{CODE}.json"}})
    for command, code in COMMANDS.items():
        result = _run(command)
        assert result.exit_code == code, command
        text = _advice(result.output)
        assert "  - src/a/en.json" in text
        assert os.getcwd() in text
        assert EXAMPLE not in text


def test_long_list_of_missing_files_is_cut(project, api):
    _config({f"f{i:02}.json": {"destination_path": f"f{i:02}.{CODE}.json"} for i in range(12)})
    text = _advice(_run("translate").output)
    assert "f09.json" in text and "f10.json" not in text and "... and 2 more" in text


def test_null_source_files_section(project, api):
    _config(None)
    assert EXAMPLE in _advice(_run("translate").output)


def test_one_existing_source_file_is_enough(project, api):
    _write(EXAMPLE)
    _config({
        EXAMPLE: {"destination_path": f"src/locales/{CODE}/common.json"},
        "gone.json": {"destination_path": f"gone.{CODE}.json"},
    })
    assert _run("translate").exit_code == 0


# --- the example really works ----------------------------------------------------------------


@pytest.mark.parametrize("file_first", [True, False])
@pytest.mark.parametrize("path", [EXAMPLE, "locales/en/common.json"])
def test_example_file_is_translated(project, api, file_first, path):
    if file_first:
        _write(path, EXAMPLE_CONTENT)
    result = _run("init")
    assert ("No source files detected yet." in result.output) is not file_first
    if not file_first:
        _write(path, EXAMPLE_CONTENT)
    _run("add", "fr", "de")

    assert _run("translate").exit_code == 0
    for lang in ("fr", "de"):
        target = json.loads(Path(path.replace("/en/", f"/{lang}/")).read_text(encoding="utf-8"))
        assert target == {"greeting": f"{lang}:Hello", "farewell": f"{lang}:Goodbye"}
    assert Path(path).read_text(encoding="utf-8") == EXAMPLE_CONTENT
    for command in ("status", "update", "healthcheck"):
        result = _run(command)
        assert result.exit_code == 0, result.output
        assert FIRST_LINE not in result.output


def test_readme_uses_the_same_example():
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    quick_start = readme[readme.index("## Quick Start"):readme.index("## Usage")]
    assert EXAMPLE in quick_start and EXAMPLE_CONTENT in quick_start
    assert quick_start.index(EXAMPLE_CONTENT) < quick_start.index("algebras init\n")
    assert EXAMPLE in readme[readme.index('**"No source files found"**'):]


# --- detection and mapping -------------------------------------------------------------------


@pytest.mark.parametrize("path, destination", [
    ("src/locales/en/common.json", f"src/locales/{CODE}/common.json"),
    ("locales/en/common.json", f"locales/{CODE}/common.json"),
    ("public/locales/en/common.json", f"public/locales/{CODE}/common.json"),
    ("src/locales/en.json", f"src/locales/{CODE}.json"),
    ("locales/en.json", f"locales/{CODE}.json"),
    ("i18n/en.json", f"i18n/{CODE}.json"),
    ("src/locales/common.json", f"src/locales/common.{CODE}.json"),
    ("locales/ui.json", f"locales/ui.{CODE}.json"),
    ("locale/en/django.po", f"locale/{CODE}/django.po"),
    ("src/locale/en/django.po", f"src/locale/{CODE}/django.po"),
    ("locale/en/LC_MESSAGES/django.po", f"locale/{CODE}/LC_MESSAGES/django.po"),
    ("App/en.lproj/Localizable.strings", f"App/{CODE}.lproj/Localizable.strings"),
    ("en.lproj/Localizable.stringsdict", f"{CODE}.lproj/Localizable.stringsdict"),
    ("App/Base.lproj/Main.strings", f"App/{CODE}.lproj/Main.strings"),
])
def test_init_maps_layout(project, path, destination):
    _write(path)
    _run("init")
    assert _mappings() == {path: destination}


def test_windows_separators_give_the_same_mapping():
    pattern = Config()._generate_destination_pattern("src/locales/en\\common.json")
    assert pattern == f"src/locales/{CODE}/common.json"


@pytest.mark.parametrize("source, others", [
    ("public/locales/en/common.json", ["public/locales/fr/common.json", "public/locales/pt-BR/common.json"]),
    ("src/locales/en.json", ["src/locales/de.json", "src/locales/zh-Hans.json"]),
    ("locale/en/LC_MESSAGES/django.po", ["locale/fr/LC_MESSAGES/django.po"]),
    ("App/en.lproj/L.strings", ["App/fr.lproj/L.strings", "App/Base.lproj/L.strings"]),
    ("App/Base.lproj/L.strings", ["App/fr.lproj/L.strings"]),
])
def test_translations_are_not_sources(project, source, others):
    for path in [source, *others]:
        _write(path)
    _run("init")
    assert list(_mappings()) == [source]


def test_ui_json_next_to_a_language_folder_is_still_a_source(project):
    _write("locales/ui.json")
    _write("locales/en/common.json")
    _run("init")
    assert set(_mappings()) == {"locales/ui.json", "locales/en/common.json"}


def test_english_is_the_source_next_to_other_languages(project):
    _write("src/locales/de.json")
    _write("src/locales/en.json")
    result = _run("init")
    assert _load()["languages"] == ["en", "de"]
    assert "Using English (en) as the source language." in result.output


def test_project_without_english_files_keeps_its_own_source_language(project):
    _write("src/locales/de.json")
    result = _run("init")
    assert Config().get_source_language() == "de"
    assert "Using de as the source language." in result.output
    assert _mappings() == {"src/locales/de.json": f"src/locales/{CODE}.json"}


@pytest.mark.parametrize("mapped", [True, False])
def test_ios_translation_goes_to_its_own_lproj(project, api, mapped):
    source = "App/en.lproj/Localizable.strings"
    if mapped:
        _write(source, '"hi" = "Hello";\n')
        _run("init")
    else:
        _config({})
        _write(source, '"hi" = "Hello";\n')
    _run("add", "fr")
    assert _run("translate").exit_code == 0
    assert "fr:Hello" in Path("App/fr.lproj/Localizable.strings").read_text(encoding="utf-8")
    assert os.listdir("App/en.lproj") == ["Localizable.strings"]


# --- init --force ----------------------------------------------------------------------------


def test_force_adds_new_files_and_keeps_everything_else(project):
    _write("custom/en.json")
    custom = {"custom/en.json": {"destination_path": f"out/{CODE}.json"}}
    _config(custom, languages=["en", {"pt": "pt-BR"}, "fr"], batch_size=17)
    before = Path(".algebras.config").read_text(encoding="utf-8")
    _write(EXAMPLE)

    result = _run("init", "--force")
    assert EXAMPLE in result.output and ".algebras.config.bak" in result.output
    data = _load()
    assert data["languages"] == ["en", {"pt": "pt-BR"}, "fr"]
    assert data["batch_size"] == 17
    assert data["source_files"] == {**custom, EXAMPLE: {"destination_path": f"src/locales/{CODE}/common.json"}}
    assert Path(".algebras.config.bak").read_text(encoding="utf-8") == before

    _write("locales/en/more.json")
    _run("init", "--force")
    assert Path(".algebras.config.bak").read_text(encoding="utf-8") == before
    assert Path(".algebras.config.bak.1").exists()


def test_force_leaves_the_file_alone_when_nothing_is_new(project):
    # locales/fr.json has no English sibling, but it is the destination of an existing mapping
    _write("texts/en.json")
    _write("locales/fr.json")
    text = (
        "# my comment\nlanguages: [en, fr]\nsource_files:\n  texts/en.json:\n"
        f"    destination_path: locales/{CODE}.json\n"
    )
    Path(".algebras.config").write_text(text, encoding="utf-8")
    assert "unchanged" in _run("init", "--force").output
    assert Path(".algebras.config").read_text(encoding="utf-8") == text
    assert not Path(".algebras.config.bak").exists()


# --- never overwrite the source ----------------------------------------------------------------


@pytest.mark.parametrize("args", [("translate",), ("translate", "--force"), ("translate", "--only-missing"), ("update",)])
def test_self_mapped_source_is_refused(project, api, args):
    _write("src/locales/en.json")
    _write("ok/en.json")
    _config({
        "src/locales/en.json": {"destination_path": "./src/locales/en.json"},
        "ok/en.json": {"destination_path": f"ok/{CODE}.json"},
    })
    _write("ok/fr.json", '{"hi": "Salut"}')
    result = _run(*args)
    assert result.exit_code == 1
    assert "would overwrite the source file src/locales/en.json" in result.output
    assert "1 files failed" in result.output
    assert Path("src/locales/en.json").read_text(encoding="utf-8") == '{"hi": "Hello"}'
    assert Path("ok/en.json").read_text(encoding="utf-8") == '{"hi": "Hello"}'


def test_old_config_listing_every_language_as_source_still_passes(project, api):
    """Older versions of `init` wrote such configs; their pipelines must not start failing."""
    destination = {"destination_path": f"public/locales/{CODE}/common.json"}
    _write("public/locales/en/common.json")
    _write("public/locales/fr/common.json", '{"hi": "Salut"}')
    _config({"public/locales/en/common.json": destination, "public/locales/fr/common.json": destination})
    assert _run("update").exit_code == 0
    result = _run("translate")
    assert result.exit_code == 0, result.output
    assert "Skipping public" in result.output
    assert "Salut" not in api


def test_multi_language_csv_may_be_its_own_target(project, api):
    _write("loc/strings.csv", "key,en\nhi,Hello\n")
    _config({"loc/strings.csv": {"destination_path": "loc/strings.csv"}})
    assert _run("translate").exit_code == 0
    text = Path("loc/strings.csv").read_text(encoding="utf-8")
    assert "Hello" in text and "fr:Hello" in text
