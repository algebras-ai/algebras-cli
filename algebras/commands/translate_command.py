"""
Translate your application
"""

import os
import queue
import threading
import click
import json
import yaml
from colorama import Fore
from typing import Dict, Any, Optional, List, Tuple, Set

from algebras.utils.ts_handler import (
    write_ts_translation_file_in_place,
    convert_numeric_dicts_to_lists,
    read_ts_translation_file,
    write_ts_translation_file,
)
from algebras.utils.po_handler import (
    read_po_file,
    write_po_file,
)
from algebras.utils import po_handler
from algebras.utils import android_plurals
from algebras.utils.android_xml_handler import (
    read_android_xml_file,
    write_android_xml_file,
    write_android_xml_file_in_place,
)
from algebras.utils.ios_strings_handler import (
    read_ios_strings_file,
    write_ios_strings_file,
)
from algebras.utils.ios_stringsdict_handler import (
    anchor_plural_contexts,
    build_plural_contexts,
    expand_plural_forms,
    plural_sources_for_translation,
    extract_translatable_strings,
    read_ios_stringsdict_file,
    split_plural_passes,
    update_translatable_strings,
    validate_plural_forms,
    write_ios_stringsdict_file,
)
from algebras.utils.html_handler import (
    read_html_file,
    write_html_file,
)
from algebras.utils.xliff_handler import (
    decode_flat,
    read_xliff_file,
    segment_contexts,
    write_xliff_file,
    extract_translatable_strings as extract_xliff_strings,
    update_xliff_targets,
)
from algebras.utils.csv_handler import (
    read_csv_file,
    write_csv_file,
    write_csv_file_in_place,
    rewrite_csv_file_in_place,
    extract_translatable_strings as extract_csv_strings,
)
from algebras.utils.nested_structure_handler import (
    get_nested_value,
    set_nested_value,
)
from algebras.utils.lang_validator import (
    validate_language_files,
    extract_all_keys,
    get_key_value,
)
from algebras.config import Config
from algebras.services.glossary_check import check_glossary
from algebras.services.file_scanner import FileScanner
from algebras.utils.path_utils import (
    LOCALE_PLACEHOLDER,
    check_target_is_not_source,
    determine_target_path,
    overwrites_source,
    resolve_destination_path,
)
from algebras.utils.source_guidance import report_no_source_files
from algebras.utils.git_utils import is_git_available
from algebras.utils.file_writer import IncrementalFileWriter
from algebras.utils.json_i18n import expand_i18next_source_file
from algebras.services.placeholders import profile_for_path
from algebras.services.translator import Translator
from algebras.services.batch_processor import BatchProcessor
from algebras.utils.run_stats import RunStats, EXIT_ERROR, EXIT_OK
from algebras.utils.file_format_handlers import get_handler
from algebras.utils.file_format_detector import (
    is_flat_format,
    detect_format,
    FileFormat,
)
from algebras.utils.file_format_handlers import get_handler
from algebras.utils.file_format_detector import is_flat_format, detect_format


def lookup_source_file_config(
    source_file: str, source_files_config: Optional[Dict[str, Dict[str, Any]]]
) -> Optional[Dict[str, Any]]:
    """
    Look up a source file's entry in the `source_files` config section.

    `source_files_config` keys are raw strings from the YAML file (almost
    always forward slashes, since configs are authored to be portable),
    while `source_file` typically comes from FileScanner, which normalizes
    paths via os.path.normpath() - backslashes on Windows. Comparing them
    directly only works on OSes where normpath is a no-op for forward
    slashes (Linux/macOS); on Windows it silently never matches, so
    destination_path aliases get ignored. Normalizing both sides here makes
    the lookup match regardless of OS or which separator the config uses.
    """
    if not source_files_config:
        return None

    normalized_source_files_config = {
        os.path.normpath(key): value for key, value in source_files_config.items()
    }
    return normalized_source_files_config.get(os.path.normpath(source_file))


# --- Run outcome and --force keys -------------------------------------------------------------


def _force_values(force: Any) -> Optional[List[str]]:
    """
    The values given to --force, None for no specific keys. `force` is a string (one --force, or
    a "k1,k2" list) or a sequence (--force given several times, or keys passed from Python).
    """
    if not force or force is True or force == "__all__":
        return None
    values = [force] if isinstance(force, str) else [str(v) for v in force]
    if "__all__" in values:
        return None
    return values


def _split_force_values(values: List[str]) -> Set[str]:
    # Backwards-compatible comma form: --force "key1,key2".
    return {k.strip() for value in values for k in value.split(",") if k.strip()}


def _resolve_force_keys(values: List[str], available_keys: Set[str]) -> Set[str]:
    """
    Keys to retranslate for one file. A value that is itself a key (PO msgids often contain
    commas) is taken as is; any other value is split on commas (the "k1,k2" form).
    """
    keys: Set[str] = set()
    for value in values:
        if value in available_keys or value.strip() in available_keys:
            keys.add(value if value in available_keys else value.strip())
        else:
            keys |= _split_force_values([value])
    return keys


def _available_keys(handler, content: Any) -> Set[str]:
    if not isinstance(content, dict):
        return set()
    keys = set(content)
    try:
        keys |= set(handler.extract_keys(content))
    except Exception:  # noqa: BLE001 - only used to recognise keys that contain commas
        pass
    return keys


def _in_lproj(source_file: str, source_language: str) -> bool:
    """True for an iOS source file: App/en.lproj/Localizable.strings"""
    folder = os.path.basename(os.path.dirname(source_file))
    return folder.lower() == f"{source_language.lower()}.lproj"


def _drop_ios_leftovers(source_files: List[str], source_language: str, languages: List[str]) -> List[str]:
    """
    Without en.lproj/Localizable.fr.strings, which older versions wrote next to
    Localizable.strings: it holds French, not source texts.
    """
    leftovers = {
        _ios_leftover(f, lang)
        for f in source_files
        if _in_lproj(f, source_language)
        for lang in languages
        if lang != source_language
    }
    return [f for f in source_files if f not in leftovers]


def _ios_leftover(source_file: str, target_lang: str) -> str:
    name, ext = os.path.splitext(source_file)
    return f"{name}.{target_lang}{ext}"


def _check_unmapped_target(
    source_file: str, target_file: str, source_language: str, target_lang: str, replaces: bool
) -> None:
    """
    For a source file that is not listed in the config and whose target path older versions did not
    use: raise ValueError instead of replacing translations that may be somebody's own work.
    """
    source = source_file.replace(os.sep, "/")
    target = target_file.replace(os.sep, "/")
    if _in_lproj(source_file, source_language):
        leftover = _ios_leftover(source_file, target_lang)
        if os.path.exists(leftover):
            raise ValueError(
                f"{leftover.replace(os.sep, '/')} was written by an older version and iOS ignores it. "
                f"Move it to {target}, or delete it, then run this command again"
            )
    if replaces:
        pattern = Config()._generate_destination_pattern(source, source_language)
        raise ValueError(
            f"{target} already exists and would be replaced, but {source} is not listed in the config. "
            f"To allow it, add under source_files: \"{source}\": {{destination_path: \"{pattern}\"}} "
            "(then only listed files are translated). To replace it once, use --force. "
            "To add only missing keys, use --only-missing"
        )


def _each_file(target_languages: List[str], source_files: List[str]):
    """(target language, source file) pairs, announcing each language."""
    for target_lang in target_languages:
        click.echo(f"\n{Fore.BLUE}Translating to {target_lang}...\x1b[0m")
        for source_file in source_files:
            yield target_lang, source_file


# ------------------------------------------------------------------------------------------------


def execute(
    language: Optional[str] = None,
    force: Optional[str] = None,  # None=no force, "__all__"=force all, "key1,key2"=force specific keys
    only_missing: bool = False,
    outdated_files: List[Tuple[str, str]] = None,
    missing_keys_files: List[Tuple[str, Set[str], str]] = None,
    outdated_keys_files: List[Tuple[str, Set[str], str]] = None,
    ui_safe: bool = False,
    verbose: bool = False,
    batch_size: Optional[int] = None,
    max_parallel_batches: Optional[int] = None,
    glossary_id: Optional[str] = None,
    prompt_file: Optional[str] = None,
    regenerate_from_scratch: bool = False,
    sync_batch: bool = False,
    no_cache: bool = False,
    config_file: Optional[str] = None,
    run_stats: Optional[RunStats] = None,
) -> int:
    """
    Translate your application.

    Returns the exit code: 0 everything translated, 1 errors (a file failed, or the run could
    not proceed), 2 completed but some keys were left out (retried on the next run). Every file
    is translated even when another one fails. With `run_stats` (update), results are added to it
    and no summary line is printed; otherwise the summary line ends the run.

    Args:
        language: Language to translate (if None, translate all languages)
        force: Force translation even if files are up to date
        only_missing: Only translate keys that are missing in the target file
        outdated_files: List of tuples (target_file, source_file) that are outdated by modification time
        missing_keys_files: List of tuples (target_file, missing_keys, source_file)
        outdated_keys_files: List of tuples (target_file, outdated_keys, source_file)
        ui_safe: If True, ensure translations will not be longer than original text
        verbose: If True, show detailed logs of the translation process
        batch_size: Override the batch size for translation processing
        max_parallel_batches: Override the maximum number of parallel batches for translation processing
        glossary_id: ID of the glossary to use for translation
        prompt_file: Path to a file containing a custom prompt for translation
        regenerate_from_scratch: If True, regenerate files from scratch instead of updating in-place
        sync_batch: If True, use the legacy blocking batch translation endpoint instead of the default submit+poll async endpoint
        no_cache: If True, bypass both the API's translation cache and the local translation cache, forcing fresh translations
        config_file: Path to custom config file (optional)
    """
    config = Config(config_file)

    if not config.exists():
        click.echo(
            f"{Fore.RED}No Algebras configuration found. Run 'algebras init' first.\x1b[0m"
        )
        return EXIT_ERROR

    # Load configuration
    config.load()
    if verbose:
        click.echo(f"{Fore.BLUE}Loaded configuration: {config.config_path}\x1b[0m")

    owns_stats = run_stats is None
    stats = run_stats if run_stats is not None else RunStats(verbose)
    if owns_stats:
        BatchProcessor.reset_reported_languages()

    # Check for deprecated config format
    if config.check_deprecated_format():
        click.echo(
            f"{Fore.RED}🚨 ⚠️  WARNING: Your configuration uses the deprecated 'path_rules' format! ⚠️ 🚨{Fore.RESET}"
        )
        click.echo(
            f"{Fore.RED}🔴 Please update to the new 'source_files' format.{Fore.RESET}"
        )
        click.echo(
            f"{Fore.RED}📖 See documentation: https://github.com/algebras-ai/algebras-cli{Fore.RESET}"
        )

    # Get XLIFF target state from config (default: "translated")
    xlf_target_state = config.get_setting("xlf.default_target_state", "translated")
    if verbose:
        click.echo(f"{Fore.BLUE}XLIFF target state: {xlf_target_state}\x1b[0m")

    # Get XLIFF version from config (default: "1.2", supports "1.2" or "2.0")
    # Convert to string in case config returns a number
    xlf_version_raw = config.get_setting("xlf.version", "1.2")
    xlf_version = str(xlf_version_raw) if xlf_version_raw is not None else "1.2"

    # Validate version - must be "1.2" or "2.0"
    if xlf_version not in ["1.2", "2.0"]:
        if verbose:
            click.echo(
                f"{Fore.YELLOW}Invalid XLIFF version '{xlf_version}' in config, using default '1.2'\x1b[0m"
            )
        xlf_version = "1.2"
    if verbose:
        click.echo(
            f"{Fore.BLUE}XLIFF version from config: {xlf_version} (will be overridden by file version if detected)\x1b[0m"
        )

    # Get PO mark_fuzzy from config (default: false)
    po_mark_fuzzy = config.get_setting("po.mark_fuzzy", False)

    # Get languages
    languages = config.get_languages()
    if verbose:
        click.echo(f"{Fore.BLUE}Available languages: {', '.join(languages)}\x1b[0m")

    if len(languages) < 2:
        click.echo(
            f"{Fore.YELLOW}Only one language ({languages[0]}) is configured. Add more languages with 'algebras add <language>'.\x1b[0m"
        )
        return EXIT_OK

    # Filter languages if specified
    if language:
        if language not in languages:
            click.echo(
                f"{Fore.RED}Language '{language}' is not configured in your project.\x1b[0m"
            )
            return EXIT_ERROR
        target_languages = [language]
        if verbose:
            click.echo(f"{Fore.BLUE}Selected target language: {language}\x1b[0m")
    else:
        # Skip the source language
        source_lang = config.get_source_language()
        target_languages = [lang for lang in languages if lang != source_lang]

    # Warn when the glossary would be ignored (no approved terms).
    if config.get_setting("api.provider", "algebras-ai") == "algebras-ai":
        check_glossary(config, glossary_id or config.get_setting("api.glossary_id", ""), verbose=verbose)
        if verbose:
            click.echo(
                f"{Fore.BLUE}Selected target languages: {', '.join(target_languages)}\x1b[0m"
            )

    # Get source language
    source_language = config.get_source_language()
    if verbose:
        click.echo(f"{Fore.BLUE}Source language: {source_language}\x1b[0m")

    # Initialize translator
    translator = Translator(config=config)
    translator.set_verbose(verbose)
    if verbose:
        click.echo(f"{Fore.BLUE}Initialized translator with verbose mode\x1b[0m")

    translator.set_sync_batch(sync_batch)
    if verbose:
        mode = "legacy synchronous" if sync_batch else "async submit+poll (default)"
        click.echo(f"{Fore.BLUE}Using {mode} batch translation endpoint\x1b[0m")

    translator.set_ignore_cache(no_cache)
    if no_cache:
        click.echo(
            f"{Fore.BLUE}--no-cache: bypassing cached translations, forcing fresh results from the API\x1b[0m"
        )

    # Handle custom prompt from file or config
    custom_prompt = None
    if prompt_file:
        try:
            if not os.path.exists(prompt_file):
                click.echo(f"{Fore.RED}Prompt file not found: {prompt_file}\x1b[0m")
                return EXIT_ERROR

            with open(prompt_file, "r", encoding="utf-8") as f:
                custom_prompt = f.read().strip()

            if verbose:
                click.echo(
                    f"{Fore.BLUE}Loaded custom prompt from file: {prompt_file}\x1b[0m"
                )
                click.echo(
                    f"{Fore.BLUE}Prompt preview: {custom_prompt[:100]}{'...' if len(custom_prompt) > 100 else ''}\x1b[0m"
                )
        except Exception as e:
            click.echo(
                f"{Fore.RED}Error reading prompt file {prompt_file}: {str(e)}\x1b[0m"
            )
            return EXIT_ERROR
    else:
        # Check if prompt is configured in the config file
        custom_prompt = config.get_setting("api.prompt", "")
        if custom_prompt and verbose:
            click.echo(f"{Fore.BLUE}Using prompt from config file\x1b[0m")
            click.echo(
                f"{Fore.BLUE}Prompt preview: {custom_prompt[:100]}{'...' if len(custom_prompt) > 100 else ''}\x1b[0m"
            )

    # Set the custom prompt in the translator if provided
    if custom_prompt:
        translator.set_custom_prompt(custom_prompt)
        if verbose:
            click.echo(f"{Fore.BLUE}Custom prompt set for translation\x1b[0m")

    # Override batch size if specified
    if batch_size is not None:
        if batch_size < 1:
            click.echo(
                f"{Fore.RED}Batch size must be at least 1. Using default batch size.\x1b[0m"
            )
        else:
            translator.batch_size = batch_size
            if verbose:
                click.echo(f"{Fore.BLUE}Using batch size: {batch_size}\x1b[0m")
    elif verbose:
        click.echo(
            f"{Fore.BLUE}Using default batch size: {translator.batch_size} (20 strings per batch for Algebras AI)\x1b[0m"
        )

    # Override max parallel batches if specified
    if max_parallel_batches is not None:
        if max_parallel_batches < 1:
            click.echo(
                f"{Fore.RED}Max parallel batches must be at least 1. Using default max parallel batches.\x1b[0m"
            )
        else:
            translator.max_parallel_batches = max_parallel_batches
            if verbose:
                click.echo(
                    f"{Fore.BLUE}Using max parallel batches: {max_parallel_batches}\x1b[0m"
                )
    elif verbose:
        click.echo(
            f"{Fore.BLUE}Using default max parallel batches: {translator.max_parallel_batches}\x1b[0m"
        )

    # Initialize lists if they're None
    outdated_files = outdated_files or []
    missing_keys_files = missing_keys_files or []
    outdated_keys_files = outdated_keys_files or []

    if verbose:
        click.echo(
            f"{Fore.BLUE}Files to process: {len(outdated_files)} outdated, {len(missing_keys_files)} with missing keys, {len(outdated_keys_files)} with outdated keys\x1b[0m"
        )

    # If no specific files were provided, scan and process all files
    if not outdated_files and not missing_keys_files and not outdated_keys_files:
        force_values = _force_values(force)
        force_bool = bool(force) and force_values is None
        force_keys: Optional[Set[str]] = (
            _split_force_values(force_values) if force_values is not None else None
        )
        _process_all_files(
            config,
            source_language,
            target_languages,
            translator,
            force_bool,
            only_missing,
            ui_safe,
            glossary_id,
            regenerate_from_scratch,
            xlf_target_state,
            xlf_version,
            po_mark_fuzzy,
            verbose,
            force_keys=force_keys,
            force_values=force_values,
            stats=stats,
        )
        return stats.print_summary() if owns_stats else stats.exit_code()

    for target_lang in target_languages:
        # Process outdated files - find changed keys by comparing the content
        _process_outdated_files(
            outdated_files,
            target_lang,
            translator,
            config,
            source_language,
            ui_safe,
            glossary_id,
            only_missing,
            regenerate_from_scratch,
            xlf_target_state,
            xlf_version,
            po_mark_fuzzy,
            verbose,
            stats=stats,
        )

        # Process files with specific missing keys
        _process_missing_keys_files(
            missing_keys_files,
            target_lang,
            translator,
            config,
            source_language,
            ui_safe,
            glossary_id,
            regenerate_from_scratch,
            xlf_target_state,
            xlf_version,
            po_mark_fuzzy,
            verbose,
            stats=stats,
        )

        # Process files with outdated keys
        _process_outdated_keys_files(
            outdated_keys_files,
            target_lang,
            translator,
            config,
            source_language,
            ui_safe,
            glossary_id,
            only_missing,
            regenerate_from_scratch,
            xlf_target_state,
            xlf_version,
            po_mark_fuzzy,
            verbose,
            stats=stats,
        )

        return stats.print_summary() if owns_stats else stats.exit_code()
    return stats.print_summary() if owns_stats else stats.exit_code()


def _process_all_files(
    config,
    source_language: str,
    target_languages: List[str],
    translator,
    force: bool,
    only_missing: bool,
    ui_safe: bool,
    glossary_id: Optional[str],
    regenerate_from_scratch: bool,
    xlf_target_state: str,
    xlf_version: str,
    po_mark_fuzzy: bool,
    verbose: bool,
    force_keys: Optional[Set[str]] = None,
    force_values: Optional[List[str]] = None,
    stats: Optional[RunStats] = None,
) -> None:
    """
    Scan and process all files for translation.

    Each (source file, target language) pair is guarded by `stats.file()`: a file that cannot be
    read or translated is reported and counted, and the other files are still translated.

    Args:
        config: Config instance
        source_language: Source language code
        target_languages: List of target language codes
        translator: Translator instance
        force: Force translation even if files are up to date
        only_missing: Only translate keys that are missing in the target file
        ui_safe: If True, ensure translations will not be longer than original text
        glossary_id: ID of the glossary to use for translation
        regenerate_from_scratch: If True, regenerate files from scratch instead of updating in-place
        xlf_target_state: XLIFF target state
        xlf_version: XLIFF version
        po_mark_fuzzy: Whether to mark PO entries as fuzzy
        verbose: Verbose mode flag
    """
    if stats is None:
        stats = RunStats(verbose)
    if force_keys is not None and force_values is None:
        force_values = sorted(force_keys)
    try:
        scanner = FileScanner(config=config)
        files_by_language = scanner.group_files_by_language()

        # Get source files
        source_files = files_by_language.get(source_language, [])
        mapped = bool(config.get_source_files())
        if not mapped:
            source_files = _drop_ios_leftovers(source_files, source_language, config.get_languages())
        if not source_files:
            report_no_source_files(config, source_language)
            stats.fatal = True  # nothing could be translated: exit code 1
            return

        click.echo(
            f"{Fore.GREEN}Found {len(source_files)} source files for language '{source_language}'.\x1b[0m"
        )
        # Print verbose information about source files
        click.echo("\nSource files:")
        for idx, file_path in enumerate(source_files, 1):
            file_size = os.path.getsize(file_path)
            file_size_str = (
                f"{file_size / 1024:.1f} KB"
                if file_size >= 1024
                else f"{file_size} bytes"
            )
            file_ext = os.path.splitext(file_path)[1]

            # Get relative path for cleaner display
            try:
                rel_path = os.path.relpath(file_path)
            except ValueError:
                rel_path = file_path

            click.echo(
                f"  {idx}. {Fore.CYAN}{rel_path}{Fore.RESET} ({file_size_str}, {file_ext})"
            )
            if verbose:
                try:
                    from algebras.services.placeholders import profile_for_path as _profile

                    profile = _profile(file_path, config)
                    click.echo(
                        f"     placeholders: {profile.name} ({', '.join(profile.syntax_names) or 'none'})"
                    )
                except ValueError as e:
                    click.echo(f"     {Fore.YELLOW}placeholders: {e}{Fore.RESET}")

        click.echo("")  # Empty line for better readability

        # Check if git is available for outdated key detection
        git_available = is_git_available()

        # Translate each target language, one guarded source file at a time
        for target_lang, source_file in _each_file(target_languages, source_files):
            # Get existing files for this language
            existing_files = files_by_language.get(target_lang, [])
            existing_file_basenames = [os.path.basename(f) for f in existing_files]
            existing_file_paths = {os.path.basename(f): f for f in existing_files}

            # Process each source file (an error fails this file only)
            with stats.file(f"{source_file} ({target_lang})", translator):
                source_basename = os.path.basename(source_file)
                source_dirname = os.path.dirname(source_file)
                source_ext = (
                    source_basename.split(".")[-1] if "." in source_basename else ""
                )

                # Use new path resolution system if source_files config is available
                # config_file is already in scope from function parameters
                # Re-use the existing config instance
                config.load()
                source_files_config = config.get_source_files()
                source_file_config = lookup_source_file_config(
                    source_file, source_files_config
                )

                if source_file_config is not None:
                    # Use the new destination pattern system
                    destination_pattern = source_file_config.get(
                        "destination_path", ""
                    )
                    if destination_pattern:
                        target_file = resolve_destination_path(
                            destination_pattern, target_lang, config
                        )
                        target_basename = os.path.basename(target_file)
                        target_dirname = os.path.dirname(target_file)
                    else:
                        # Fallback to old system if no destination pattern
                        target_dirname = os.path.dirname(
                            determine_target_path(
                                source_file, source_language, target_lang
                            )
                        )
                        target_basename = source_basename
                        target_file = os.path.join(target_dirname, target_basename)
                else:
                    # Fallback to old system for backward compatibility
                    # First, check if there's a direct corresponding file in the target language
                    # Example: src/locales/en.json -> src/locales/es.json
                    if (
                        source_basename == f"{source_language}.{source_ext}"
                        and f"{target_lang}.{source_ext}" in existing_file_basenames
                    ):
                        target_file = existing_file_paths[f"{target_lang}.{source_ext}"]
                        target_basename = os.path.basename(target_file)
                        target_dirname = os.path.dirname(target_file)
                    else:
                        # Determine target filename using the more complex logic
                        if "." in source_basename:
                            name_parts = source_basename.split(".")
                            ext = name_parts.pop()
                            base = ".".join(name_parts)

                            # Special case for common localization pattern like "en.json", "es.json" in same directory
                            if source_basename == f"{source_language}.{ext}" and len(
                                base
                            ) == len(source_language):
                                target_basename = f"{target_lang}.{ext}"
                            # Check if the base already contains language marker
                            elif (
                                f".{source_language}" in base
                                or f"-{source_language}" in base
                                or f"_{source_language}" in base
                            ):
                                base = base.replace(
                                    f".{source_language}", f".{target_lang}"
                                )
                                base = base.replace(
                                    f"-{source_language}", f"-{target_lang}"
                                )
                                base = base.replace(
                                    f"_{source_language}", f"_{target_lang}"
                                )
                                target_basename = f"{base}.{ext}"
                            else:
                                # Check if source file is in a language-specific directory structure
                                # If so, preserve the original filename instead of adding language markers
                                source_dir_parts = os.path.normpath(
                                    source_dirname
                                ).split(os.sep)
                                has_lang_directory = any(
                                    part == source_language
                                    or part.lower() == source_language.lower()
                                    or part.lower() == f"{source_language.lower()}.lproj"
                                    for part in source_dir_parts
                                )

                                # Special handling for Android values structure
                                # Files in .../values/*.xml should preserve filename (not add language suffix)
                                is_android_values = source_file.endswith(
                                    ".xml"
                                ) and any(part == "values" for part in source_dir_parts)

                                if has_lang_directory or is_android_values:
                                    # File is in language-specific directory or Android values, preserve original filename
                                    target_basename = source_basename
                                else:
                                    # File is not in language-specific directory, add language marker to filename
                                    base = f"{base}.{target_lang}"
                                    target_basename = f"{base}.{ext}"
                        else:
                            # Check if source file is in a language-specific directory structure
                            source_dir_parts = os.path.normpath(source_dirname).split(
                                os.sep
                            )
                            has_lang_directory = any(
                                part == source_language
                                or part.lower() == source_language.lower()
                                for part in source_dir_parts
                            )

                            # Special handling for Android values structure
                            # Files in .../values/*.xml should preserve filename (not add language suffix)
                            is_android_values = source_file.endswith(".xml") and any(
                                part == "values" for part in source_dir_parts
                            )

                            if has_lang_directory or is_android_values:
                                # File is in language-specific directory or Android values, preserve original filename
                                target_basename = source_basename
                            else:
                                # File is not in language-specific directory, add language marker to filename
                                target_basename = f"{source_basename}.{target_lang}"

                        # Check if target file exists in the list of already existing files for this language
                        if target_basename in existing_file_basenames:
                            target_file = existing_file_paths[target_basename]
                            target_dirname = os.path.dirname(target_file)
                        else:
                            # Determine the target directory path
                            target_dirname = os.path.dirname(
                                determine_target_path(
                                    source_file, source_language, target_lang
                                )
                            )
                            target_file = os.path.join(target_dirname, target_basename)

                # XLSX: an .xls workbook cannot be written; its translations go to the .xlsx next
                # to it, which is then the target (read back on the next run).
                if detect_format(target_file) == FileFormat.XLSX:
                    from algebras.utils.xlsx_handler import xlsx_output_path

                    target_file = xlsx_output_path(target_file)
                    target_basename = os.path.basename(target_file)

                if overwrites_source(source_file, target_file):
                    if source_file_config is not None and LOCALE_PLACEHOLDER in destination_pattern:
                        # The mapping is fine: this "source" is itself the target language's file
                        # (older versions of 'init' listed every language's files as sources).
                        click.echo(
                            f"  {Fore.YELLOW}Skipping {source_file}: it is the '{target_lang}' file itself\x1b[0m"
                        )
                        continue
                    check_target_is_not_source(source_file, target_file)

                # Unmapped files that older versions did not find, or translated to another path
                newly_handled = not mapped and (
                    source_file in scanner.last_resort_files or _in_lproj(source_file, source_language)
                )
                if newly_handled:
                    _check_unmapped_target(
                        source_file, target_file, source_language, target_lang, replaces=False
                    )

                os.makedirs(target_dirname, exist_ok=True)

                # Check if target file already exists and is up to date
                if not force and os.path.exists(target_file):
                    source_mtime = os.path.getmtime(source_file)
                    target_mtime = os.path.getmtime(target_file)

                    if target_mtime > source_mtime and not only_missing:
                        # Check for missing keys even in default mode to avoid skipping files with incomplete translations
                        is_valid, missing_keys_check = validate_language_files(
                            source_file,
                            target_file,
                            source_language=source_language,
                            target_language=target_lang,
                            config=config,
                        )
                        
                        if not missing_keys_check and force_keys is None:
                            click.echo(
                                f"  {Fore.YELLOW}Skipping {target_basename} (already up to date)\x1b[0m"
                            )
                            continue
                        # If there are missing keys (or force_keys is set), continue to translation below

                # Handle --force "key1,key2" — retranslate only specific keys
                if force_keys is not None and os.path.exists(target_file):
                    click.echo(
                        f"  {Fore.GREEN}Force-retranslating {len(force_values)} specific key(s) in {target_basename}...\x1b[0m"
                    )
                    try:
                        handler = get_handler(source_file, config)
                        (
                            source_content,
                            target_content,
                            source_raw_content,
                            target_raw_content,
                            plural_contexts,
                        ) = _load_file_contents(
                            source_file,
                            target_file,
                            handler,
                            source_language,
                            target_lang,
                            config,
                            verbose,
                            xlf_version,
                        )
                        use_in_place = _should_use_in_place(target_file, regenerate_from_scratch)
                        file_force_keys = _resolve_force_keys(
                            force_values, _available_keys(handler, source_content)
                        )
                        keys_to_update = set(file_force_keys)

                        if detect_format(source_file) == FileFormat.TS:
                            basename = os.path.basename(target_file)
                            export_name = basename.split(".")[0]
                            incremental_writer = IncrementalFileWriter(
                                target_file, "ts", export_name, source_file=source_file, regenerate=regenerate_from_scratch
                            )

                            def on_batch_complete(
                                batch_results: Dict[str, str], batch_index: int
                            ):
                                incremental_writer.write_batch(batch_results, batch_index)

                            _translate_plural_aware(
                                translator.translate_missing_keys_batch,
                                source_content,
                                target_content,
                                list(file_force_keys),
                                target_lang,
                                ui_safe,
                                glossary_id,
                                on_batch_complete=on_batch_complete,
                                source_file_path=source_file,
                                contexts=plural_contexts,
                            )
                            incremental_writer.finish()
                        else:
                            translated_content = _translate_plural_aware(
                                translator.translate_missing_keys_batch,
                                source_content,
                                target_content,
                                list(file_force_keys),
                                target_lang,
                                ui_safe,
                                glossary_id,
                                source_file_path=source_file,
                                contexts=plural_contexts,
                            )
                            _write_translated_content(
                                target_file,
                                translated_content,
                                handler,
                                keys_to_update,
                                use_in_place,
                                source_file=source_file,
                                source_language=source_language,
                                target_language=target_lang,
                                config=config,
                                xlf_target_state=xlf_target_state,
                                xlf_version=xlf_version,
                                po_mark_fuzzy=po_mark_fuzzy,
                                source_raw_content=source_raw_content,
                                target_raw_content=target_raw_content,
                                verbose=verbose,
                                regenerate_from_scratch=regenerate_from_scratch,
                            )

                        click.echo(
                            f"  {Fore.GREEN}✓ Force-updated {len(file_force_keys)} key(s) in {target_file}\x1b[0m"
                        )
                    except Exception as e:
                        raise RuntimeError(f"error force-translating keys: {e}") from e
                    continue

                # Handle the translation based on mode (full or missing keys only)
                if only_missing and os.path.exists(target_file):
                    # Check which keys are missing in the target file
                    # For CSV files, pass language parameters to compare the correct language columns
                    is_valid, missing_keys = validate_language_files(
                        source_file,
                        target_file,
                        source_language=source_language,
                        target_language=target_lang,
                        config=config,
                    )

                    # When --only-missing is specified, we skip outdated key detection to avoid git overhead
                    # The user explicitly wants only missing keys, not outdated ones
                    if not missing_keys:
                        click.echo(
                            f"  {Fore.GREEN}No missing keys in {target_basename}. Nothing to translate.\x1b[0m"
                        )
                        continue

                    click.echo(
                        f"  {Fore.GREEN}Translating {len(missing_keys)} missing keys in {target_basename}...\x1b[0m"
                    )

                    try:
                        # Get handler for file format
                        handler = get_handler(source_file, config)

                        # Load both source and target files using handler
                        (
                            source_content,
                            target_content,
                            source_raw_content,
                            target_raw_content,
                            plural_contexts,
                        ) = _load_file_contents(
                            source_file,
                            target_file,
                            handler,
                            source_language,
                            target_lang,
                            config,
                            verbose,
                            xlf_version,
                        )

                        # Save updated content
                        use_in_place = _should_use_in_place(
                            target_file, regenerate_from_scratch
                        )
                        keys_to_update = set(missing_keys)

                        # For TypeScript files, use incremental writer (special case)
                        if detect_format(source_file) == FileFormat.TS:
                            # Determine export name
                            basename = os.path.basename(target_file)
                            export_name = basename.split(".")[0]

                            # Create incremental writer
                            incremental_writer = IncrementalFileWriter(
                                target_file, "ts", export_name, source_file=source_file,
                                regenerate=regenerate_from_scratch,
                            )

                            # Define callback for batch completion
                            def on_batch_complete(
                                batch_results: Dict[str, str], batch_index: int
                            ):
                                incremental_writer.write_batch(
                                    batch_results, batch_index
                                )

                            # Translate only the missing keys with callback
                            translated_content = (
                                _translate_plural_aware(
                                    translator.translate_missing_keys_batch,
                                    source_content,
                                    target_content,
                                    list(missing_keys),
                                    target_lang,
                                    ui_safe,
                                    glossary_id,
                                    on_batch_complete=on_batch_complete,
                                    source_file_path=source_file,
                                    contexts=plural_contexts,
                                )
                            )

                            # Wait for all writes to complete
                            incremental_writer.finish()
                        else:
                            # Translate only the missing keys
                            translated_content = (
                                _translate_plural_aware(
                                    translator.translate_missing_keys_batch,
                                    source_content,
                                    target_content,
                                    list(missing_keys),
                                    target_lang,
                                    ui_safe,
                                    glossary_id,
                                    source_file_path=source_file,
                                    contexts=plural_contexts,
                                )
                            )

                            # Write using handler
                            _write_translated_content(
                                target_file,
                                translated_content,
                                handler,
                                keys_to_update,
                                use_in_place,
                                source_file=source_file,
                                source_language=source_language,
                                target_language=target_lang,
                                config=config,
                                xlf_target_state=xlf_target_state,
                                xlf_version=xlf_version,
                                po_mark_fuzzy=po_mark_fuzzy,
                                source_raw_content=source_raw_content,
                                target_raw_content=target_raw_content,
                                verbose=verbose,
                                regenerate_from_scratch=regenerate_from_scratch,
                            )

                        click.echo(
                            f"  {Fore.GREEN}✓ Updated {len(missing_keys)} keys in {target_file}\x1b[0m"
                        )
                    except Exception as e:
                        raise RuntimeError(f"error translating missing keys: {e}") from e
                else:
                    if newly_handled and not force and os.path.exists(target_file):
                        _check_unmapped_target(
                            source_file, target_file, source_language, target_lang, replaces=True
                        )
                    # Translate the full file
                    click.echo(
                        f"  {Fore.GREEN}Translating {source_basename} to {target_basename}...\x1b[0m"
                    )
                    # For .stringsdict files, we need to load the target file to get the structure
                    if source_file.endswith(".stringsdict"):
                        # Load the source structure as a template for any key
                        # missing from the target (new source keys, or the
                        # target not existing yet)
                        source_content_raw = read_ios_stringsdict_file(source_file)
                        if os.path.exists(target_file):
                            target_content_raw = read_ios_stringsdict_file(target_file)
                        else:
                            target_content_raw = {}

                        # Translate every source string plus the plural forms the
                        # target language needs but the source lacks
                        source_flat = plural_sources_for_translation(
                            source_content_raw,
                            extract_translatable_strings(source_content_raw),
                            target_lang,
                        )
                        translated_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_flat,
                            {},
                            list(source_flat),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=build_plural_contexts(
                                source_content_raw, source_language, target_lang
                            ),
                        )

                        # Update the target structure with translations,
                        # filling in any keys missing from the target using
                        # source_content_raw as a template
                        updated_content = update_translatable_strings(
                            target_content_raw, translated_content, source_content_raw
                        )
                        write_ios_stringsdict_file(target_file, updated_content)
                        _warn_plural_issues(
                            target_file,
                            validate_plural_forms(
                                updated_content, source_content_raw, target_lang
                            ),
                        )
                    elif detect_format(source_file) == FileFormat.XML:
                        # Android: strings plus every plural form the target language needs,
                        # with plural notes, 'other' translated first.
                        handler = get_handler(source_file, config)
                        source_content = handler.read_for_translation(
                            source_file, source_language, config
                        )
                        translated_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_content,
                            {},
                            list(source_content),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=android_plurals.build_plural_contexts(
                                source_content, source_language, target_lang
                            ),
                        )
                        _write_layout_preserving(
                            target_file,
                            translated_content,
                            handler,
                            source_file,
                            source_language,
                            target_lang,
                            config,
                            regenerate_from_scratch,
                        )
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    elif detect_format(source_file) == FileFormat.STRINGS:
                        # iOS .strings: translated key by key (failed keys are left out), then
                        # written keeping the target's layout, or the source's for a new file.
                        handler = get_handler(source_file, config)
                        source_content = handler.read_for_translation(
                            source_file, source_language, config
                        )
                        translated_content = translator.translate_missing_keys_batch(
                            source_content,
                            {},
                            list(source_content),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                        )
                        _write_layout_preserving(
                            target_file,
                            translated_content,
                            handler,
                            source_file,
                            source_language,
                            target_lang,
                            config,
                            regenerate_from_scratch,
                        )
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    elif detect_format(source_file) == FileFormat.PO:
                        # gettext: every msgstr / msgstr[N] the target needs, plural notes,
                        # placeholders masked; written through the per-entry placeholder gate.
                        handler = get_handler(source_file, config)
                        (
                            source_content,
                            _target_content,
                            _source_raw,
                            _target_raw,
                            plural_contexts,
                        ) = _load_file_contents(
                            source_file,
                            target_file,
                            handler,
                            source_language,
                            target_lang,
                            config,
                            verbose,
                            xlf_version,
                        )
                        translated_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_content,
                            {},
                            list(source_content),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=plural_contexts,
                        )
                        _write_translated_content(
                            target_file,
                            translated_content,
                            handler,
                            set(translated_content),
                            use_in_place=False,
                            source_file=source_file,
                            source_language=source_language,
                            target_language=target_lang,
                            config=config,
                            po_mark_fuzzy=po_mark_fuzzy,
                        )
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    elif source_file.endswith((".csv", ".tsv")):
                        # For CSV/TSV files, update the target language column in place. Only
                        # the translated cells are written: a cell whose placeholders did not
                        # survive translation keeps its previous value and is reported.
                        translated_content = translator.translate_file(
                            source_file, target_lang, ui_safe, glossary_id
                        )
                        # Map language code to actual column name using config
                        mapped_target_lang = config.get_destination_locale_code(
                            target_lang
                        )
                        target_column = translated_content.get(
                            "target_column", mapped_target_lang
                        )
                        translated_cells = {
                            key: translated_content["translations"][key][target_column]
                            for key in translated_content.get("translated_keys", [])
                            if target_column in translated_content["translations"][key]
                        }
                        if not os.path.exists(target_file):
                            import shutil

                            shutil.copyfile(source_file, target_file)
                        if regenerate_from_scratch:
                            rewrite_csv_file_in_place(
                                target_file, translated_cells, mapped_target_lang
                            )
                        else:
                            # Only changed cells are written: delimiter, quoting, line
                            # endings and other cells stay byte for byte; rows the target
                            # lacks go to their source position.
                            write_csv_file_in_place(
                                target_file,
                                translated_cells,
                                mapped_target_lang,
                                key_order=list(translated_content.get("translations", {})),
                            )
                    elif source_file.endswith((".xlf", ".xliff")):
                        # XLIFF: every translatable text (a 1.2 unit, or a 2.x segment with the
                        # other segments of its unit as context; translate="no" units are left
                        # out), placeholders masked. An existing target keeps everything but the
                        # changed <target>s; a new one (or --regenerate-from-scratch) is built
                        # from the source file, keeping its notes, context and attributes.
                        source_content_raw = read_xliff_file(source_file)
                        source_content = extract_xliff_strings(source_content_raw)
                        translated_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_content,
                            {},
                            list(source_content),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=_xliff_segment_contexts(source_content_raw),
                        )

                        in_place = _should_use_in_place(target_file, regenerate_from_scratch)
                        if in_place:
                            target_content_raw = read_xliff_file(target_file)
                        else:
                            target_content_raw = {
                                "version": source_content_raw.get("version", xlf_version),
                                "files": [],
                            }
                        if verbose:
                            click.echo(
                                f"  {Fore.CYAN}{'Updating' if in_place else 'Creating new'} XLIFF file "
                                f"(version {target_content_raw['version']}, state '{xlf_target_state}')\x1b[0m"
                            )
                            # Show sample translations
                            sample_count = min(3, len(translated_content))
                            if sample_count > 0:
                                click.echo(
                                    f"  {Fore.CYAN}Sample translations:{Fore.RESET}"
                                )
                                for i, (key, value) in enumerate(
                                    list(translated_content.items())[:sample_count]
                                ):
                                    source_value = decode_flat(source_content.get(key, ""))
                                    click.echo(
                                        f"    {key[:30]}... : '{source_value[:40]}...' → '{decode_flat(value)[:40]}...'"
                                    )

                        updated_content = update_xliff_targets(
                            target_content_raw,
                            translated_content,
                            source_content_raw,
                            xlf_target_state,
                        )
                        write_xliff_file(
                            target_file,
                            updated_content,
                            source_language,
                            target_lang,
                            xlf_target_state,
                        )
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    elif source_file.endswith(".ts"):
                        # For TypeScript files, use incremental writer
                        # Determine export name
                        basename = os.path.basename(target_file)
                        export_name = basename.split(".")[0]

                        # Read source content
                        source_content = read_ts_translation_file(source_file)

                        # Create incremental writer
                        incremental_writer = IncrementalFileWriter(
                            target_file, "ts", export_name, source_file=source_file,
                            regenerate=regenerate_from_scratch,
                        )

                        # Define callback for batch completion
                        def on_batch_complete(
                            batch_results: Dict[str, str], batch_index: int
                        ):
                            incremental_writer.write_batch(batch_results, batch_index)

                        # Translate with callback using strategy
                        from algebras.services.strategies.strategy_factory import (
                            TranslationStrategyFactory,
                        )

                        nested_strategy = (
                            TranslationStrategyFactory.get_nested_dict_strategy(
                                translator
                            )
                        )
                        provider = translator.api_config.get("provider", "algebras-ai")
                        translate_text_func = (
                            None
                            if provider == "algebras-ai"
                            else translator.translate_text
                        )
                        translated_content = nested_strategy.translate(
                            source_content,
                            source_language,
                            target_lang,
                            ui_safe,
                            glossary_id,
                            on_batch_complete,
                            translate_text_func,
                            placeholder_profile=profile_for_path(source_file, config),
                        )

                        # Wait for all writes to complete
                        incremental_writer.finish()
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    elif detect_format(source_file) == FileFormat.YAML:
                        # YAML: written over the existing target, or over the source as a template,
                        # keeping comments, key order and quoting (--regenerate-from-scratch: yaml.dump).
                        translated_content = translator.translate_file(
                            source_file, target_lang, ui_safe, glossary_id
                        )
                        handler = get_handler(source_file, config)
                        _write_translated_content(
                            target_file,
                            translated_content,
                            handler,
                            handler.extract_keys(translated_content),
                            use_in_place=not regenerate_from_scratch,
                            source_file=source_file,
                            source_language=source_language,
                            target_language=target_lang,
                            config=config,
                            verbose=verbose,
                        )
                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")
                    else:
                        # For other file types, use the normal translation flow
                        translated_content = translator.translate_file(
                            source_file, target_lang, ui_safe, glossary_id
                        )

                        # Save translated content
                        # Full file translation goes through handler.write(); JSON, ARB and
                        # .properties keep the target's layout (or the source's, for a new
                        # file) unless regenerate_from_scratch is set.
                        handler = get_handler(source_file, config)
                        # Get all keys for full file translation
                        all_keys = handler.extract_keys(translated_content)
                        _write_translated_content(
                            target_file,
                            translated_content,
                            handler,
                            all_keys,
                            use_in_place=False,  # Always from scratch for full translation
                            source_file=source_file,
                            source_language=source_language,
                            target_language=target_lang,
                            config=config,
                            xlf_target_state=xlf_target_state,
                            xlf_version=xlf_version,
                            po_mark_fuzzy=po_mark_fuzzy,
                            source_raw_content=None,
                            target_raw_content=None,
                            verbose=verbose,
                            regenerate_from_scratch=regenerate_from_scratch,
                        )

                        click.echo(f"  {Fore.GREEN}✓ Saved to {target_file}\x1b[0m")

        click.echo(f"\n{Fore.GREEN}Translation completed.\x1b[0m")
        click.echo(
            f"To check the status of your translations, run: {Fore.BLUE}algebras status\x1b[0m"
        )

    except Exception as e:
        # The run could not proceed (scanning, config): exit code 1.
        stats.fatal = True
        click.echo(f"{Fore.RED}Error: {str(e)}\x1b[0m")
        if verbose:
            import traceback

            traceback.print_exc()


def _process_outdated_files(
    outdated_files: List[Tuple[str, str]],
    target_lang: str,
    translator,
    config,
    source_language: str,
    ui_safe: bool,
    glossary_id: Optional[str],
    only_missing: bool,
    regenerate_from_scratch: bool,
    xlf_target_state: str,
    xlf_version: str,
    po_mark_fuzzy: bool,
    verbose: bool,
    stats: Optional[RunStats] = None,
) -> None:
    """
    Process outdated files by finding changed keys and translating them.

    Args:
        outdated_files: List of tuples (target_file, source_file) that are outdated
        target_lang: Target language code
        translator: Translator instance
        config: Config instance
        source_language: Source language code
        ui_safe: If True, ensure translations will not be longer than original text
        glossary_id: ID of the glossary to use for translation
        only_missing: Only translate keys that are missing in the target file
        regenerate_from_scratch: If True, regenerate files from scratch instead of updating in-place
        xlf_target_state: XLIFF target state
        xlf_version: XLIFF version
        po_mark_fuzzy: Whether to mark PO entries as fuzzy
        verbose: Verbose mode flag
    """
    for target_file, source_file in outdated_files:
        click.echo(
            f"\n{Fore.BLUE}Processing outdated file {os.path.basename(target_file)} for language '{target_lang}'...{Fore.RESET}"
        )

        if stats is None:
            stats = RunStats(verbose)
        # An error fails this file only; the other files are still translated.
        with stats.file(f"{target_file} ({target_lang})", translator):
            check_target_is_not_source(source_file, target_file)

            # Get handler for file format
            handler = get_handler(source_file, config)

            # Load both source and target files using handler
            (
                source_content,
                target_content,
                source_raw_content,
                target_raw_content,
                plural_contexts,
            ) = _load_file_contents(
                source_file,
                target_file,
                handler,
                source_language,
                target_lang,
                config,
                verbose,
                xlf_version,
            )

            # Extract all keys from both files
            if is_flat_format(detect_format(source_file)):
                source_keys = set(source_content.keys())
                target_keys = set(target_content.keys())
            else:
                # i18next JSON: plus the plural forms the target language needs (ru item_few),
                # so a target lacking them gets them as missing keys (never as outdated ones).
                source_keys = handler.extract_keys(
                    expand_i18next_source_file(source_file, source_content, target_lang, config)
                )
                target_keys = handler.extract_keys(target_content)

            # Find keys that exist in both files - these are potentially outdated
            common_keys = source_keys.intersection(target_keys)

            # Compare values to find potentially modified keys
            modified_keys = []
            for key in common_keys:
                if (
                    isinstance(source_content, dict)
                    and key in source_content
                    and not isinstance(source_content[key], (dict, list))
                ):
                    # Direct top-level match: content is a flat dict (HTML, XLIFF,
                    # CSV/TSV, or .stringsdict's dot-joined plural-form keys) where
                    # dots, if any, are part of the literal key name rather than a
                    # nested path - compare values directly instead of treating the
                    # key as a dotted path into a structure that isn't actually nested.
                    source_value = source_content.get(key)
                    target_value = target_content.get(key)
                else:
                    key_parts = key.split(".")
                    source_value = get_nested_value(source_content, key_parts)
                    target_value = get_nested_value(target_content, key_parts)

                # If values are different, consider this key outdated
                if source_value != target_value and isinstance(source_value, str):
                    modified_keys.append(key)

            # Find keys only in source (missing keys)
            missing_keys = source_keys - target_keys

            # Also check for keys that exist in target but have empty values (all formats)
            common_keys_for_empty_check = source_keys & target_keys
            for key in common_keys_for_empty_check:
                if is_flat_format(detect_format(source_file)):
                    target_value = target_content.get(key)
                else:
                    target_value = get_key_value(target_content, key)
                if target_value == "" or target_value is None:
                    missing_keys.add(key)

            # Report what we found
            if missing_keys:
                click.echo(
                    f"  {Fore.YELLOW}Found {len(missing_keys)} missing keys in {os.path.basename(target_file)}{Fore.RESET}"
                )

            if modified_keys:
                click.echo(
                    f"  {Fore.YELLOW}Found {len(modified_keys)} potentially outdated keys in {os.path.basename(target_file)}{Fore.RESET}"
                )
                # Print up to 5 modified keys as examples
                for key in modified_keys[:5]:
                    click.echo(f"    - {key}")
                if len(modified_keys) > 5:
                    click.echo(f"    - ... and {len(modified_keys) - 5} more")

            if missing_keys:
                click.echo(
                    f"  {Fore.GREEN}Translating {len(missing_keys)} missing keys...{Fore.RESET}"
                )

            # Save updated content if there were changes
            if missing_keys or modified_keys:
                use_in_place = _should_use_in_place(
                    target_file, regenerate_from_scratch
                )
                keys_to_update = set(missing_keys) | set(modified_keys)

                # For TypeScript files, use incremental writer
                if target_file.endswith(".ts"):
                    # Determine export name
                    basename = os.path.basename(target_file)
                    export_name = basename.split(".")[0]

                    # Create incremental writer
                    incremental_writer = IncrementalFileWriter(
                        target_file, "ts", export_name, source_file=source_file,
                        regenerate=regenerate_from_scratch,
                    )

                    # Define callback for batch completion
                    def on_batch_complete(
                        batch_results: Dict[str, str], batch_index: int
                    ):
                        incremental_writer.write_batch(batch_results, batch_index)

                    # Translate missing keys with callback
                    if missing_keys:
                        target_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_content,
                            target_content,
                            list(missing_keys),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            on_batch_complete=on_batch_complete,
                            source_file_path=source_file,
                            contexts=plural_contexts,
                        )

                    # Translate modified keys with callback
                    if modified_keys and not only_missing:
                        click.echo(
                            f"  {Fore.GREEN}Translating {len(modified_keys)} outdated keys...{Fore.RESET}"
                        )
                        target_content = _translate_plural_aware(
                            translator.translate_outdated_keys_batch,
                            source_content,
                            target_content,
                            modified_keys,
                            target_lang,
                            ui_safe,
                            glossary_id,
                            on_batch_complete=on_batch_complete,
                            source_file_path=source_file,
                            contexts=plural_contexts,
                        )

                    # Wait for all writes to complete
                    incremental_writer.finish()
                else:
                    # Translate missing keys if needed
                    if missing_keys:
                        target_content = _translate_plural_aware(
                            translator.translate_missing_keys_batch,
                            source_content,
                            target_content,
                            list(missing_keys),
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=plural_contexts,
                        )

                    # Translate modified keys if needed
                    if modified_keys and not only_missing:
                        click.echo(
                            f"  {Fore.GREEN}Translating {len(modified_keys)} outdated keys...{Fore.RESET}"
                        )
                        target_content = _translate_plural_aware(
                            translator.translate_outdated_keys_batch,
                            source_content,
                            target_content,
                            modified_keys,
                            target_lang,
                            ui_safe,
                            glossary_id,
                            source_file_path=source_file,
                            contexts=plural_contexts,
                        )

                    # Write using handler
                    _write_translated_content(
                        target_file,
                        target_content,
                        handler,
                        keys_to_update,
                        use_in_place,
                        source_file=source_file,
                        source_language=source_language,
                        target_language=target_lang,
                        config=config,
                        xlf_target_state=xlf_target_state,
                        xlf_version=xlf_version,
                        po_mark_fuzzy=po_mark_fuzzy,
                        source_raw_content=source_raw_content,
                        target_raw_content=target_raw_content,
                        verbose=verbose,
                        regenerate_from_scratch=regenerate_from_scratch,
                    )

                updated_count = len(missing_keys) + len(modified_keys)
                click.echo(
                    f"  {Fore.GREEN}✓ Updated {updated_count} keys in {target_file}\x1b[0m"
                )
            else:
                click.echo(
                    f"  {Fore.GREEN}No keys need to be updated in {os.path.basename(target_file)}\x1b[0m"
                )


def _process_missing_keys_files(
    missing_keys_files: List[Tuple[str, Set[str], str]],
    target_lang: str,
    translator,
    config,
    source_language: str,
    ui_safe: bool,
    glossary_id: Optional[str],
    regenerate_from_scratch: bool,
    xlf_target_state: str,
    xlf_version: str,
    po_mark_fuzzy: bool,
    verbose: bool,
    stats: Optional[RunStats] = None,
) -> None:
    """
    Process files with specific missing keys.

    Args:
        missing_keys_files: List of tuples (target_file, missing_keys, source_file)
        target_lang: Target language code
        translator: Translator instance
        config: Config instance
        source_language: Source language code
        ui_safe: If True, ensure translations will not be longer than original text
        glossary_id: ID of the glossary to use for translation
        regenerate_from_scratch: If True, regenerate files from scratch instead of updating in-place
        xlf_target_state: XLIFF target state
        xlf_version: XLIFF version
        po_mark_fuzzy: Whether to mark PO entries as fuzzy
        verbose: Verbose mode flag
    """
    for target_file, missing_keys, source_file in missing_keys_files:
        click.echo(
            f"\n{Fore.BLUE}Processing file with missing keys {os.path.basename(target_file)}...{Fore.RESET}"
        )

        if stats is None:
            stats = RunStats(verbose)
        # An error fails this file only; the other files are still translated.
        with stats.file(f"{target_file} ({target_lang})", translator):
            check_target_is_not_source(source_file, target_file)

            # Get handler for file format
            handler = get_handler(source_file, config)

            # Load both source and target files using handler
            (
                source_content,
                target_content,
                source_raw_content,
                target_raw_content,
                plural_contexts,
            ) = _load_file_contents(
                source_file,
                target_file,
                handler,
                source_language,
                target_lang,
                config,
                verbose,
                xlf_version,
            )

            # Translate missing keys
            if missing_keys:
                click.echo(
                    f"  {Fore.GREEN}Translating {len(missing_keys)} missing keys...{Fore.RESET}"
                )

                # Save updated content
                use_in_place = _should_use_in_place(
                    target_file, regenerate_from_scratch
                )
                keys_to_update = set(missing_keys)

                # For TypeScript files, use incremental writer (special case)
                if detect_format(target_file) == FileFormat.TS:
                    # Determine export name
                    basename = os.path.basename(target_file)
                    export_name = basename.split(".")[0]

                    # Create incremental writer
                    incremental_writer = IncrementalFileWriter(
                        target_file, "ts", export_name, source_file=source_file,
                        regenerate=regenerate_from_scratch,
                    )

                    # Define callback for batch completion
                    def on_batch_complete(
                        batch_results: Dict[str, str], batch_index: int
                    ):
                        incremental_writer.write_batch(batch_results, batch_index)

                    # Translate only the missing keys with callback
                    target_content = _translate_plural_aware(
                        translator.translate_missing_keys_batch,
                        source_content,
                        target_content,
                        list(missing_keys),
                        target_lang,
                        ui_safe,
                        glossary_id,
                        on_batch_complete=on_batch_complete,
                        source_file_path=source_file,
                        contexts=plural_contexts,
                    )

                    # Wait for all writes to complete
                    incremental_writer.finish()
                else:
                    # Translate missing keys
                    target_content = _translate_plural_aware(
                        translator.translate_missing_keys_batch,
                        source_content,
                        target_content,
                        list(missing_keys),
                        target_lang,
                        ui_safe,
                        glossary_id,
                        source_file_path=source_file,
                        contexts=plural_contexts,
                    )

                    # Write using handler
                    _write_translated_content(
                        target_file,
                        target_content,
                        handler,
                        keys_to_update,
                        use_in_place,
                        source_file=source_file,
                        source_language=source_language,
                        target_language=target_lang,
                        config=config,
                        xlf_target_state=xlf_target_state,
                        xlf_version=xlf_version,
                        po_mark_fuzzy=po_mark_fuzzy,
                        source_raw_content=source_raw_content,
                        target_raw_content=target_raw_content,
                        verbose=verbose,
                        regenerate_from_scratch=regenerate_from_scratch,
                    )

                click.echo(
                    f"  {Fore.GREEN}✓ Updated {len(missing_keys)} keys in {target_file}\x1b[0m"
                )


def _process_outdated_keys_files(
    outdated_keys_files: List[Tuple[str, Set[str], str]],
    target_lang: str,
    translator,
    config,
    source_language: str,
    ui_safe: bool,
    glossary_id: Optional[str],
    only_missing: bool,
    regenerate_from_scratch: bool,
    xlf_target_state: str,
    xlf_version: str,
    po_mark_fuzzy: bool,
    verbose: bool,
    stats: Optional[RunStats] = None,
) -> None:
    """
    Process files with specific outdated keys.

    Args:
        outdated_keys_files: List of tuples (target_file, outdated_keys, source_file)
        target_lang: Target language code
        translator: Translator instance
        config: Config instance
        source_language: Source language code
        ui_safe: If True, ensure translations will not be longer than original text
        glossary_id: ID of the glossary to use for translation
        only_missing: Only translate keys that are missing in the target file
        regenerate_from_scratch: If True, regenerate files from scratch instead of updating in-place
        xlf_target_state: XLIFF target state
        xlf_version: XLIFF version
        po_mark_fuzzy: Whether to mark PO entries as fuzzy
        verbose: Verbose mode flag
    """
    for target_file, outdated_keys, source_file in outdated_keys_files:
        click.echo(
            f"\n{Fore.BLUE}Processing file with outdated keys {os.path.basename(target_file)}...{Fore.RESET}"
        )

        if stats is None:
            stats = RunStats(verbose)
        # An error fails this file only; the other files are still translated.
        with stats.file(f"{target_file} ({target_lang})", translator):
            check_target_is_not_source(source_file, target_file)

            # Get handler for file format
            handler = get_handler(source_file, config)

            # Load both source and target files using handler
            (
                source_content,
                target_content,
                source_raw_content,
                target_raw_content,
                plural_contexts,
            ) = _load_file_contents(
                source_file,
                target_file,
                handler,
                source_language,
                target_lang,
                config,
                verbose,
                xlf_version,
            )

            # Translate outdated keys
            if outdated_keys and not only_missing:
                click.echo(
                    f"  {Fore.GREEN}Translating {len(outdated_keys)} outdated keys...{Fore.RESET}"
                )

                # Save updated content
                use_in_place = _should_use_in_place(
                    target_file, regenerate_from_scratch
                )
                keys_to_update = set(outdated_keys)

                # For TypeScript files, use incremental writer (special case)
                if detect_format(target_file) == FileFormat.TS:
                    # Determine export name
                    basename = os.path.basename(target_file)
                    export_name = basename.split(".")[0]

                    # Create incremental writer
                    incremental_writer = IncrementalFileWriter(
                        target_file, "ts", export_name, source_file=source_file,
                        regenerate=regenerate_from_scratch,
                    )

                    # Define callback for batch completion
                    def on_batch_complete(
                        batch_results: Dict[str, str], batch_index: int
                    ):
                        incremental_writer.write_batch(batch_results, batch_index)

                    # Translate with callback
                    target_content = _translate_plural_aware(
                        translator.translate_outdated_keys_batch,
                        source_content,
                        target_content,
                        list(outdated_keys),
                        target_lang,
                        ui_safe,
                        glossary_id,
                        on_batch_complete=on_batch_complete,
                        source_file_path=source_file,
                        contexts=plural_contexts,
                    )

                    # Wait for all writes to complete
                    incremental_writer.finish()
                else:
                    # Translate outdated keys
                    target_content = _translate_plural_aware(
                        translator.translate_outdated_keys_batch,
                        source_content,
                        target_content,
                        list(outdated_keys),
                        target_lang,
                        ui_safe,
                        glossary_id,
                        source_file_path=source_file,
                        contexts=plural_contexts,
                    )

                    # Write using handler
                    _write_translated_content(
                        target_file,
                        target_content,
                        handler,
                        keys_to_update,
                        use_in_place,
                        source_file=source_file,
                        source_language=source_language,
                        target_language=target_lang,
                        config=config,
                        xlf_target_state=xlf_target_state,
                        xlf_version=xlf_version,
                        po_mark_fuzzy=po_mark_fuzzy,
                        source_raw_content=source_raw_content,
                        target_raw_content=target_raw_content,
                        verbose=verbose,
                        regenerate_from_scratch=regenerate_from_scratch,
                    )

                click.echo(
                    f"  {Fore.GREEN}✓ Updated {len(outdated_keys)} keys in {target_file}\x1b[0m"
                )


def _write_layout_preserving(
    target_file: str,
    content: Dict[str, Any],
    handler,
    source_file: str,
    source_language: str,
    target_language: str,
    config,
    regenerate_from_scratch: bool,
) -> None:
    """
    Full translation of a .strings / Android strings.xml file. An existing target keeps its
    layout (changed values replaced, new keys at their source position); a new one is built from
    the source as a template. --regenerate-from-scratch writes the file sorted by key.
    """
    if regenerate_from_scratch:
        handler.write(target_file, content, source_file=source_file)
        return
    _write_translated_content(
        target_file,
        content,
        handler,
        set(content),
        use_in_place=os.path.exists(target_file),
        source_file=source_file,
        source_language=source_language,
        target_language=target_language,
        config=config,
    )


def _should_use_in_place(target_file: str, regenerate_from_scratch: bool) -> bool:
    """
    Determine if we should use in-place updates or regenerate from scratch.

    Args:
        target_file: Path to the target file
        regenerate_from_scratch: Flag indicating to regenerate from scratch

    Returns:
        True if in-place updates should be used, False otherwise
    """
    if regenerate_from_scratch:
        return False
    return os.path.exists(target_file)


def _load_file_contents(
    source_file: str,
    target_file: str,
    handler,
    source_language: str,
    target_language: str,
    config,
    verbose: bool = False,
    xlf_version: str = "1.2",
):
    """
    Load source and target file contents using handler.

    Args:
        source_file: Path to source file
        target_file: Path to target file
        handler: FileFormatHandler instance
        source_language: Source language code
        target_language: Target language code
        config: Config instance
        verbose: Verbose mode flag
        xlf_version: XLIFF version (for XLIFF files)

    Returns:
        Tuple of (source_content, target_content, source_raw_content, target_raw_content,
        plural_contexts). raw_content may be None for formats that don't need it;
        plural_contexts maps plural-form keys to translator notes (.stringsdict only).
    """
    source_raw_content = None
    target_raw_content = None
    plural_contexts = None

    # For formats that need raw content (XLIFF, StringsDict)
    format_type = detect_format(source_file)

    if format_type == FileFormat.XLIFF:
        # XLIFF needs raw content for version detection and structure preservation
        source_raw_content = handler.read(source_file)
        if verbose and source_raw_content and "version" in source_raw_content:
            detected_source_version = source_raw_content["version"]
            if detected_source_version != xlf_version:
                click.echo(
                    f"  {Fore.CYAN}Source file has XLIFF version {detected_source_version}, overriding config version {xlf_version}\x1b[0m"
                )

        if os.path.exists(target_file):
            target_raw_content = handler.read(target_file)
        else:
            # Create empty target with version from source file (if available) or config
            target_version = (
                source_raw_content.get("version", xlf_version)
                if source_raw_content
                else xlf_version
            )
            target_raw_content = {
                "version": target_version,
                "files": [],
            }
            if verbose:
                click.echo(
                    f"  {Fore.CYAN}Created new target file with XLIFF version {target_version}\x1b[0m"
                )

        source_content = handler.read_for_translation(
            source_file, source_language, config
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )
        plural_contexts = _xliff_segment_contexts(source_raw_content)
    elif format_type == FileFormat.STRINGSDICT:
        # StringsDict needs raw content for structure preservation
        source_raw_content = handler.read(source_file)
        target_raw_content = (
            handler.read(target_file) if os.path.exists(target_file) else None
        )
        source_content = plural_sources_for_translation(
            source_raw_content,
            handler.read_for_translation(source_file, source_language, config),
            target_language,
        )
        plural_contexts = build_plural_contexts(
            source_raw_content, source_language, target_language
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )
    elif format_type == FileFormat.XML:
        source_content = handler.read_for_translation(source_file, source_language, config)
        plural_contexts = android_plurals.build_plural_contexts(
            source_content, source_language, target_language
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )
    elif format_type == FileFormat.PO:
        # Plural entries: one key per msgstr[N] the target needs (its Plural-Forms), each with
        # the source text it is translated from and a note on which counts it covers.
        source_content = po_handler.expand_plural_source(
            source_file,
            handler.read_for_translation(source_file, source_language, config),
            target_language,
            target_file,
        )
        plural_contexts = po_handler.build_plural_contexts(
            source_file, source_language, target_language, target_file
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )
    elif format_type == FileFormat.YAML:
        # Rails plural hashes: the forms the target language needs, each holding the text it is
        # translated from, plus a note per form (keys are dotted paths, e.g. "en.inbox.messages.few").
        from algebras.services.placeholders.formats import yaml_format

        source_content, plural_contexts = yaml_format.prepare_for_translation(
            handler.read_for_translation(source_file, source_language, config),
            source_language,
            target_language,
            profile_for_path(source_file, config),
        )
        plural_contexts = plural_contexts or None
        # Rails-style files (`en:` / `ru:` root key): the target is keyed under the source root, so
        # keys compare and are named in source terms; _write_translated_content re-roots it.
        from algebras.utils.yaml_locale_root import align_target

        target_content = align_target(
            source_content,
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {},
            source_language,
            target_language,
            config,
        )
    elif format_type in (FileFormat.CSV, FileFormat.TSV):
        # CSV needs language-specific reading
        source_content = handler.read_for_translation(
            source_file, source_language, config
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )
    else:
        # Standard reading for other formats
        source_content = handler.read_for_translation(
            source_file, source_language, config
        )
        target_content = (
            handler.read_for_translation(target_file, target_language, config)
            if os.path.exists(target_file)
            else {}
        )

    return (
        source_content,
        target_content,
        source_raw_content,
        target_raw_content,
        plural_contexts,
    )


def _xliff_segment_contexts(source_raw_content) -> Optional[Dict[str, str]]:
    """
    Notes for the segments of multi-segment XLIFF 2.x units (the whole message as context), as
    PluralContexts anchored to themselves so _translate_plural_aware sends them in one pass.
    """
    notes = segment_contexts(source_raw_content or {})
    if not notes:
        return None
    from algebras.utils.ios_stringsdict_handler import PluralContexts

    return PluralContexts(notes, anchors={key: key for key in notes})


def _translate_plural_aware(
    translate_fn,
    source_content: Dict[str, Any],
    target_content: Dict[str, Any],
    keys,
    *args,
    contexts: Optional[Dict[str, str]] = None,
    **kwargs,
) -> Dict[str, Any]:
    """
    Call a Translator batch method; with plural contexts, translate in two passes.

    Pass 1 translates each plural entry's 'other' form (plus non-plural keys). Pass 2 translates
    the remaining forms with that 'other' translation (or the one already in the target) added to
    their context, so every form of an entry uses the same wording.
    """
    if android_plurals.has_android_plurals(source_content) and args:
        # Android <plurals>: translate each form as its own flat key (adding the forms the
        # target language needs), then fold the result back into the nested structure.
        return android_plurals.translate_plurals(
            lambda s, t, k, c: _translate_plural_aware(translate_fn, s, t, k, *args, contexts=c, **kwargs),
            source_content,
            target_content,
            keys,
            target_lang=args[0],
            contexts=contexts,
        )
    if not contexts:
        return translate_fn(source_content, target_content, list(keys), *args, contexts=contexts, **kwargs)

    first, second = split_plural_passes(list(keys), contexts)
    content = target_content
    if first:
        content = translate_fn(source_content, content, first, *args, contexts=contexts, **kwargs)
    if second:
        content = translate_fn(
            source_content,
            content,
            second,
            *args,
            contexts=anchor_plural_contexts(
                contexts, second, content, source_content if isinstance(source_content, dict) else None
            ),
            **kwargs,
        )
    return content


def _warn_plural_issues(target_file: str, warnings: List[str]) -> None:
    if not warnings:
        return
    click.echo(
        f"  {Fore.YELLOW}⚠ Plural form issues in {os.path.basename(target_file)}:\x1b[0m"
    )
    for warning in warnings:
        click.echo(f"    - {warning}")


def _reroot_yaml_target(
    target_file: str,
    content: Dict[str, Any],
    source_file: str,
    source_language: Optional[str],
    target_language: str,
    config,
) -> Dict[str, Any]:
    """
    Rails-style YAML: content keyed under the source root (`en:`) gets the target's locale root
    (`ru:`, the destination locale code). A target still rooted at the source locale, as older
    versions wrote it, is rewritten that way, with a notice.
    """
    from algebras.utils import yaml_locale_root

    try:
        with open(source_file, "r", encoding="utf-8") as f:
            source_data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError):
        return content
    s_root = yaml_locale_root.source_root(source_data, source_language, config)
    if s_root is None:
        return content
    if os.path.exists(target_file):
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                existing = yaml.safe_load(f)
        except (OSError, yaml.YAMLError):
            existing = None
        if yaml_locale_root.misrooted(existing, s_root, target_language, config):
            click.echo(
                f"  {Fore.YELLOW}"
                f"{yaml_locale_root.migration_notice(target_file, s_root, target_language, config)}"
                f"{Fore.RESET}"
            )
    return yaml_locale_root.reroot_for_target(content, source_data, source_language, target_language, config)


def _write_translated_content(
    target_file: str,
    content: Dict[str, Any],
    handler,
    keys_to_update: Set[str],
    use_in_place: bool,
    source_file: Optional[str] = None,
    source_language: Optional[str] = None,
    target_language: Optional[str] = None,
    xlf_target_state: str = "translated",
    xlf_version: str = "1.2",
    po_mark_fuzzy: bool = False,
    source_raw_content: Optional[Dict[str, Any]] = None,
    target_raw_content: Optional[Dict[str, Any]] = None,
    verbose: bool = False,
    config=None,
    regenerate_from_scratch: bool = False,
):
    """
    Write translated content to file using handler.

    Args:
        target_file: Path to target file
        content: Translated content dictionary
        handler: FileFormatHandler instance
        keys_to_update: Set of keys that were updated
        use_in_place: Whether to use in-place update
        source_file: Path to source file (required for HTML)
        source_language: Source language code (required for XLIFF)
        target_language: Target language code (required for XLIFF, CSV)
        xlf_target_state: XLIFF target state (for XLIFF files)
        xlf_version: XLIFF version (for XLIFF files)
        po_mark_fuzzy: Whether to mark PO entries as fuzzy
        source_raw_content: Raw source content (for XLIFF, StringsDict)
        target_raw_content: Raw target content (for XLIFF, StringsDict)
        verbose: Verbose mode flag
        config: Config instance (locale mapping for the root key of Rails-style YAML)
        regenerate_from_scratch: CSV/TSV, JSON, ARB, .properties: write the file from the content
            alone instead of keeping its layout (or, for a new file, the source's)
    """
    format_type = detect_format(target_file)

    if format_type == FileFormat.YAML and source_file and target_language:
        content = _reroot_yaml_target(target_file, content, source_file, source_language, target_language, config)

    # Prepare kwargs for handler.write()
    kwargs = {}

    if format_type == FileFormat.XLIFF:
        if source_language is None or target_language is None:
            raise ValueError("XLIFF write requires source_language and target_language")
        kwargs.update(
            {
                "source_language": source_language,
                "target_language": target_language,
                "xlf_target_state": xlf_target_state,
                "xlf_version": xlf_version,
                "raw_content": target_raw_content,
                "source_raw_content": source_raw_content,
            }
        )
    elif format_type == FileFormat.STRINGSDICT:
        kwargs["raw_content"] = target_raw_content
        kwargs["source_raw_content"] = source_raw_content
    elif format_type == FileFormat.HTML:
        if source_file is None:
            raise ValueError("HTML write requires source_file")
        kwargs["source_file"] = source_file
    elif format_type in (FileFormat.XML, FileFormat.STRINGS):
        # XML: markup and formatted="false" come from the source. Both: the source is the layout
        # template of a new file and gives new keys their position. Writing an existing file
        # without in-place is --regenerate-from-scratch: sorted, as before.
        kwargs["source_file"] = source_file
        kwargs["preserve_layout"] = not regenerate_from_scratch and not os.path.exists(target_file)
        if format_type == FileFormat.XML:
            kwargs["target_language"] = target_language  # tools:locale of a new file
    elif format_type == FileFormat.TS:
        kwargs["source_file"] = source_file  # quote style of each value ('…', "…" or `…`)
    elif format_type == FileFormat.YAML:
        kwargs["source_file"] = source_file  # key order of new keys; the template of a new target
    elif format_type in (FileFormat.CSV, FileFormat.TSV):
        if target_language is None:
            raise ValueError("CSV/TSV write requires target_language")
        kwargs.update(
            {
                "target_language": target_language,
                "source_file": source_file,
                "regenerate_from_scratch": regenerate_from_scratch,
            }
        )
    elif format_type in (FileFormat.JSON, FileFormat.ARB, FileFormat.PROPERTIES):
        # Layout preserved: an existing target changes only its changed values, a new one is built
        # from the source file as a template (ARB: with its metadata and the target's @@locale).
        kwargs.update(
            {
                "source_file": source_file,
                "target_language": target_language,
                "regenerate_from_scratch": regenerate_from_scratch,
            }
        )
        if format_type == FileFormat.JSON:
            kwargs["config"] = config  # a pinned i18next profile places new plural forms
    elif format_type == FileFormat.XLSX:
        # Multi-language workbook: the target column; a new target file starts as a copy of the source.
        # regenerate_from_scratch: write even when only an openpyxl save is possible and it drops
        # images/charts (see update_xlsx_cells).
        kwargs.update(
            {
                "target_language": target_language,
                "source_file": source_file,
                "regenerate_from_scratch": regenerate_from_scratch,
            }
        )
    elif format_type == FileFormat.PO:
        kwargs["po_mark_fuzzy"] = po_mark_fuzzy
        # New entries take flags/msgid_plural from the source; a new file gets the target's Plural-Forms.
        kwargs["source_file"] = source_file
        kwargs["target_language"] = target_language

    # Write using handler
    if use_in_place and handler.supports_in_place():
        handler.write_in_place(target_file, content, keys_to_update, **kwargs)
    else:
        if use_in_place and not handler.supports_in_place():
            # Format doesn't support in-place, show warning
            click.echo(
                f"  {Fore.YELLOW}{format_type.value.upper()} format does not support in-place updates yet, regenerating from scratch{Fore.RESET}"
            )
        handler.write(target_file, content, **kwargs)

    if format_type == FileFormat.STRINGSDICT and source_raw_content and target_language:
        _warn_plural_issues(
            target_file,
            validate_plural_forms(
                read_ios_stringsdict_file(target_file), source_raw_content, target_language
            ),
        )
