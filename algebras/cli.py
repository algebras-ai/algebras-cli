"""
Command-line interface for Algebras
"""

import os
import sys
import click
from colorama import init, Fore

from algebras.config import Config
from algebras.commands import init_command, add_command
from algebras.commands import translate_command, update_command
from algebras.commands import review_command, status_command
from algebras.commands import configure_command, glossary_push_command, glossary_approve_command
from algebras.commands import healthcheck_command, placeholders_command

# Initialize colorama
init()

# Main CLI group
@click.group()
@click.option('-f', '--config-file', type=click.Path(exists=False), help='Path to custom config file (default: .algebras.config)')
@click.option('--project', 'project_id', envvar='ALGEBRAS_PROJECT_ID', help='Platform project id to record translations in (default: the organization\'s default project). Also read from ALGEBRAS_PROJECT_ID.')
@click.pass_context
@click.version_option(package_name="algebras-cli")
def cli(ctx, config_file, project_id):
    """Algebras CLI - Powerful AI-driven localization tool for your applications."""
    # Ensure ctx.obj exists and is a dict
    ctx.ensure_object(dict)
    # Store the config file path in context
    ctx.obj['config_file'] = config_file
    # API requests read the project from the environment (project_header.py).
    if project_id:
        os.environ['ALGEBRAS_PROJECT_ID'] = project_id


@cli.command("init")
@click.option("--force", is_flag=True, help="Check an existing config: add detected source files if it has none that exist, otherwise only list them.")
@click.option("--verbose", is_flag=True, help="Show detailed information about locale detection.")
@click.option("--provider", help="Set the default provider (e.g., 'algebras-ai').")
@click.pass_context
def init(ctx, force, verbose, provider):
    """Initialize a new Algebras project."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    init_command.execute(force, verbose, provider, config_file)


@cli.command("add")
@click.argument("languages", nargs=-1, required=True, metavar="LANGUAGE...")
@click.pass_context
def add(ctx, languages):
    """Add one or more languages to your application.

    Example: algebras add es fr de
    """
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    add_command.execute(list(languages), config_file)


_EXIT_CODES_HELP = """
    \b
    Exit codes:
      0  everything translated
      1  errors: a file failed, or the run could not proceed
      2  completed, but some keys were left out (placeholders rejected
         or API batches failed); they are retried on the next run
"""


def _force_arg(force):
    """--force values as translate_command.execute takes them."""
    if not force:
        return None
    if "__all__" in force:
        return "__all__"
    # One value keeps the original string form ("k1,k2" is split on commas unless it is a key).
    return force[0] if len(force) == 1 else list(force)


@cli.command("translate", epilog=_EXIT_CODES_HELP)
@click.option("--language", "-l", help="Translate only the specified language.")
@click.option(
    "--force",
    default=None,
    is_flag=False,
    flag_value="__all__",
    multiple=True,
    help='Force translation even if files are up to date. Pass a key to force only that key; repeat '
    'the option for several keys (--force key1 --force "key, with commas"). The comma form '
    '--force "key1,key2" still works; a value that is itself a key is never split.',
)
@click.option("--only-missing", is_flag=True, help="Only translate keys that are missing in the target files.")
@click.option("--ui-safe", is_flag=True, help="Ensure translations will not exceed the original text length.")
@click.option("--verbose", is_flag=True, help="Show detailed logs of the translation process.")
@click.option("--batch-size", type=int, help="Override the batch size for translation processing (default: 20).")
@click.option("--max-parallel-batches", type=int, help="Override the maximum number of parallel batches for translation processing (default: 5).")
@click.option("--glossary-id", help="Glossary ID to use for Algebras AI translations.")
@click.option("--prompt-file", help="Path to a file containing a custom prompt for translation.")
@click.option("--regenerate-from-scratch", is_flag=True, help="Regenerate files from scratch instead of updating in-place (default: update in-place when target file exists).")
@click.option("--sync-batch", is_flag=True, help="Use the legacy synchronous batch translation endpoint instead of the default async submit+poll endpoint.")
@click.option("--no-cache", is_flag=True, help="Bypass cached translations and force fresh results from the API (sets ignoreCache on API requests and skips the local translation cache).")
@click.pass_context
def translate(ctx, language, force, only_missing, ui_safe, verbose, batch_size, max_parallel_batches, glossary_id, prompt_file, regenerate_from_scratch, sync_batch, no_cache):
    """Translate your application."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = translate_command.execute(language, _force_arg(force), only_missing, ui_safe=ui_safe, verbose=verbose, batch_size=batch_size, max_parallel_batches=max_parallel_batches, glossary_id=glossary_id, prompt_file=prompt_file, regenerate_from_scratch=regenerate_from_scratch, sync_batch=sync_batch, no_cache=no_cache, config_file=config_file)
    sys.exit(exit_code if isinstance(exit_code, int) else 0)


@cli.command("update", epilog=_EXIT_CODES_HELP)
@click.option("--language", "-l", help="Update only the specified language.")
@click.option("--full", is_flag=True, help="Translate the entire file, not just missing keys.")
@click.option("--only-missing", is_flag=True, help="Only translate keys that are missing in the target files.")
@click.option("--ui-safe", is_flag=True, help="Ensure translations will not exceed the original text length.")
@click.option("--verbose", is_flag=True, help="Show detailed logs of the update process.")
@click.option("--glossary-id", help="Glossary ID to use for Algebras AI translations.")
@click.pass_context
def update(ctx, language, full, only_missing, ui_safe, verbose, glossary_id):
    """Update your translations."""
    # If both flags are provided, --only-missing takes precedence
    # If neither flag is provided, only_missing defaults to True (current behavior)
    only_missing_value = only_missing if only_missing else not full
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = update_command.execute(language, only_missing_value, skip_git_validation=only_missing, ui_safe=ui_safe, verbose=verbose, glossary_id=glossary_id, config_file=config_file)
    sys.exit(exit_code if isinstance(exit_code, int) else 0)


@cli.command("ci")
@click.option("--language", "-l", help="Check only the specified language.")
@click.option("--verbose", is_flag=True, help="Show detailed logs of the check process.")
@click.option("--only-missing", is_flag=True, help="Only check for missing keys, ignore git validation for outdated keys.")
@click.pass_context
def ci(ctx, language, verbose, only_missing):
    """Run CI checks for translations (no translation, always uses git validation)."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = update_command.execute_ci(language, verbose=verbose, only_missing=only_missing, config_file=config_file)
    sys.exit(exit_code)


@cli.command("review")
@click.option("--language", "-l", help="Review only the specified language.")
@click.pass_context
def review(ctx, language):
    """Review your translations."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    review_command.execute(language, config_file)


@cli.command("status")
@click.option("--language", "-l", help="Show status only for the specified language.")
@click.pass_context
def status(ctx, language):
    """Check the status of your translations."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    status_command.execute(language, config_file)


@cli.command("healthcheck")
@click.option("--language", "-l", help="Check only the specified language.")
@click.option("--format", type=click.Choice(['console', 'json'], case_sensitive=False), default='console', help="Output format (console or json).")
@click.option("--verbose", is_flag=True, help="Show detailed information.")
@click.pass_context
def healthcheck(ctx, language, format, verbose):
    """Check translation quality and validate formatting, placeholders, and tags."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = healthcheck_command.execute(language=language, output_format=format, verbose=verbose, config_file=config_file)
    sys.exit(exit_code)


@cli.command("placeholders")
@click.option("--language", "-l", "languages", multiple=True, help="Check only this language (repeatable).")
@click.option("--fix", is_flag=True, help="Repair damaged placeholders (e.g. %1$с → %1$s) without calling the API.")
@click.option("--retranslate", is_flag=True, help="With --fix: retranslate values that could not be repaired.")
@click.option("--dry-run", is_flag=True, help="With --fix: show the changes without writing them.")
@click.option("--format", "output_format", type=click.Choice(['console', 'json'], case_sensitive=False), default='console', help="Output format (console or json).")
@click.pass_context
def placeholders(ctx, languages, fix, retranslate, dry_run, output_format):
    """Check that translations keep every placeholder (%s, %1$d, {name}, <b> …) and fix them."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = placeholders_command.execute(
        languages=list(languages) or None,
        fix=fix,
        retranslate=retranslate,
        dry_run=dry_run,
        output_format=output_format,
        config_file=config_file,
    )
    sys.exit(exit_code)


@cli.command("configure")
@click.option("--provider", help="Set the API provider (e.g., 'algebras-ai').")
@click.option("--model", help="Set the model for the provider (only applicable for some providers).")
@click.option("--path-rules", help="Set the path rules for file patterns to process (comma separated list or glob patterns).")
@click.option("--batch-size", type=int, help="Set the batch size for translation processing (default: 20).")
@click.option("--max-parallel-batches", type=int, help="Set the maximum number of parallel batches for translation processing (default: 5).")
@click.option("--glossary-id", help="Set the glossary ID for Algebras AI translations.")
@click.option("--prompt", help="Set a default prompt for translations.")
@click.option("--normalize-strings", type=bool, help="Enable/disable string normalization (removes escaped characters like \\').")
@click.pass_context
def configure(ctx, provider, model, path_rules, batch_size, max_parallel_batches, glossary_id, prompt, normalize_strings):
    """Configure your Algebras project settings."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    configure_command.execute(provider, model, path_rules, batch_size, max_parallel_batches, glossary_id, prompt, normalize_strings, config_file)


@cli.group("glossary")
def glossary():
    """Manage glossaries for translation."""
    pass


@glossary.command("push")
@click.argument("file", type=click.Path(exists=True))
@click.option("--name", help="Name of a new glossary to create from the file")
@click.option("--glossary-id", help="ID of an existing glossary to add the file's terms to (terms it already has are skipped)")
@click.option("--approve/--no-approve", default=True, show_default=True,
              help="Approve the file's terms after upload, so translation uses them; --no-approve keeps them as candidates to review first")
@click.option("--batch-size", default=100, type=int, help="Number of terms to upload per batch (default: 100)")
@click.option("--debug", is_flag=True, help="Enable debug mode to log all requests before sending")
@click.option("--rows-ids", help="Comma-separated list of row IDs (Record ID column) to include")
@click.option("--max-length", type=int, help="Maximum allowed length for a term; longer terms are skipped")
@click.pass_context
def glossary_push(ctx, file, name, glossary_id, approve, batch_size, debug, rows_ids, max_length):
    """Upload glossary terms from a CSV, TSV or XLSX file.

    Creates a new glossary (--name) or adds to an existing one (--glossary-id).
    The file's terms are approved, so translation uses them; pass --no-approve
    to keep them as candidates and review them first.
    """
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    exit_code = glossary_push_command.execute(file, name, batch_size=batch_size, debug=debug, rows_ids=rows_ids, max_length=max_length, config_file=config_file, glossary_id=glossary_id, approve=approve)
    ctx.exit(exit_code or 0)


@glossary.command("approve")
@click.argument("glossary_id")
@click.option("--all", "approve_all", is_flag=True, help="Approve every candidate term of the glossary")
@click.option("--term-id", "term_ids", multiple=True, help="Approve this term (repeatable)")
@click.option("--debug", is_flag=True, help="Log API requests")
@click.pass_context
def glossary_approve(ctx, glossary_id, approve_all, term_ids, debug):
    """Approve glossary terms so translation uses them.

    Approve only terms you have reviewed, e.g. a glossary imported from your own file.
    """
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    ctx.exit(glossary_approve_command.execute_approve(glossary_id, approve_all=approve_all, term_ids=term_ids, debug=debug, config_file=config_file))


@glossary.command("status")
@click.argument("glossary_id")
@click.option("--debug", is_flag=True, help="Log API requests")
@click.pass_context
def glossary_status(ctx, glossary_id, debug):
    """Show a glossary's languages and how many terms are approved, candidates or not terms."""
    config_file = ctx.obj.get('config_file') if ctx.obj else None
    ctx.exit(glossary_approve_command.execute_status(glossary_id, debug=debug, config_file=config_file))


def main():
    """Main entry point for the CLI."""
    try:
        cli()
    except Exception as e:
        click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
        sys.exit(1)


if __name__ == "__main__":
    main() 