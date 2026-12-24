"""
What to tell a user whose project has no source files.

Every command that needs source files reports it through report_no_source_files, so they all give
the same advice. The example path and content are also used in the README; tests keep them in step.
"""

import os
from typing import List

import click

from algebras.utils.path_utils import LOCALE_PLACEHOLDER

EXAMPLE_CONTENT = '{"greeting": "Hello", "farewell": "Goodbye"}'
_MAX_LISTED = 10


def example_source_path(source_language: str = "en") -> str:
    """A source file path that `init` detects and that works without any configuration."""
    return f"src/locales/{source_language}/common.json"


def create_source_file_advice(config, source_language: str) -> List[str]:
    """Advice for a project whose config lists no source files."""
    config_name = os.path.basename(str(config.config_path))
    return [
        "A source file holds your app's original texts. Algebras translates it; 'algebras init' does not create it.",
        f"Create one, for example {example_source_path(source_language)}:",
        f"  {EXAMPLE_CONTENT}",
        "Then run 'algebras translate'.",
        f"If your files are somewhere else, map them in {config_name}:",
        "  source_files:",
        f'    "path/to/{source_language}/file.json":',
        f'      destination_path: "path/to/{LOCALE_PLACEHOLDER}/file.json"',
    ]


def _missing_files_advice(config, missing: List[str]) -> List[str]:
    """Advice for a project whose configured source files do not exist."""
    config_name = os.path.basename(str(config.config_path))
    lines = [f"These files are listed under source_files in {config_name} but do not exist:"]
    lines += [f"  - {path}" for path in missing[:_MAX_LISTED]]
    if len(missing) > _MAX_LISTED:
        lines.append(f"  ... and {len(missing) - _MAX_LISTED} more")
    lines += [
        f"Paths are relative to the current folder: {os.getcwd()}",
        f"Create the files, correct the paths in {config_name}, or run the command from your project folder.",
    ]
    return lines


def report_no_source_files(config, source_language: str, fg: str = "yellow") -> None:
    """Say that no source files were found for `source_language`, and what to do next."""
    click.echo(click.style(f"No source files found for language '{source_language}'.", fg=fg))
    missing = [path for path in (config.get_source_files() or {}) if not os.path.isfile(path)]
    if missing:
        advice = _missing_files_advice(config, missing)
    else:
        advice = create_source_file_advice(config, source_language)
    for line in advice:
        click.echo(line)
