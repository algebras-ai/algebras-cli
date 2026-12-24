"""
Update your translations
"""

import os
import click
import sys
from colorama import Fore
from typing import Optional, Dict, List, Tuple, Set
from tqdm import tqdm
import concurrent.futures

from algebras.config import Config
from algebras.services.file_scanner import FileScanner
from algebras.commands import translate_command
from algebras.services.batch_processor import BatchProcessor
from algebras.utils.run_stats import RunStats, EXIT_ERROR, EXIT_OK
from algebras.utils.lang_validator import validate_language_files, find_outdated_keys
from algebras.utils.path_utils import LOCALE_PLACEHOLDER, android_qualifier, check_target_is_not_source
from algebras.utils.source_guidance import report_no_source_files
from algebras.utils.git_utils import (
    is_git_available,
    is_git_repository,
    compare_key_modifications,
    get_key_commit_info
)


def _self_mapped_sources(config) -> Dict[str, Exception]:
    """Source files whose destination_path has no language placeholder and is the source itself."""
    found = {}
    source_files = config.get_source_files()
    if not isinstance(source_files, dict):
        return found
    for source_file, source_config in source_files.items():
        pattern = (source_config or {}).get("destination_path", "")
        if not pattern or LOCALE_PLACEHOLDER in pattern or not os.path.isfile(source_file):
            continue
        try:
            check_target_is_not_source(source_file, pattern)
        except ValueError as e:
            found[os.path.normpath(source_file)] = e
    return found


def _matching_android_source(lang_file: str, source_files: List[str], source_language: str) -> Optional[str]:
    """The source file for an Android values-<qualifier>/*.xml target, if there is one."""
    if not lang_file.endswith(".xml"):
        return None
    parts = os.path.normpath(lang_file).split(os.sep)
    folders = [i for i, part in enumerate(parts[:-1]) if part.startswith("values-") and len(part) > 7]
    if not folders:
        return None
    index = folders[-1]
    by_path = {os.path.normpath(f): f for f in source_files}
    for folder in ("values", f"values-{android_qualifier(source_language)}", f"values-{source_language}"):
        candidate = os.sep.join(parts[:index] + [folder] + parts[index + 1:])
        if candidate in by_path:
            return by_path[candidate]
    return None


def find_matching_source_file(lang_file: str, source_files: List[str], lang: str, source_language: str) -> Optional[str]:
    """
    Find the corresponding source file for a language file.
    
    Args:
        lang_file: Path to the language file
        source_files: List of source files
        lang: Language of the file
        source_language: Source language
        
    Returns:
        Optional[str]: Path to the matching source file, or None if not found
    """
    source_file = None
    lang_basename = os.path.basename(lang_file)
    lang_dirname = os.path.dirname(lang_file)

    # Android resources: res/values-ru/strings.xml, values-pt-rBR, values-b+uz+Cyrl -> the
    # source's res/values/strings.xml (or values-<source qualifier>).
    android_source = _matching_android_source(lang_file, source_files, source_language)
    if android_source:
        return android_source
    
    # iOS-style locale directories, e.g. "en.lproj/Localizable.stringsdict" /
    # "fr.lproj/Localizable.stringsdict" - the language marker is a directory
    # name suffixed with ".lproj", not an isolated path segment, so it isn't
    # caught by the "/{lang}/" check below.
    if f"{lang}.lproj/" in lang_file or f"{lang}.lproj\\" in lang_file:
        potential_source_file = lang_file.replace(f"{lang}.lproj/", f"{source_language}.lproj/").replace(f"{lang}.lproj\\", f"{source_language}.lproj\\")
        if potential_source_file in source_files:
            return potential_source_file

    # Check for language in path first
    if f"/{lang}/" in lang_file or f"\\{lang}\\" in lang_file:
        potential_source_file = lang_file.replace(f"/{lang}/", f"/{source_language}/").replace(f"\\{lang}\\", f"\\{source_language}\\")
        if potential_source_file in source_files:
            return potential_source_file

    # Handle simple case where filename is just "language.json"
    if lang_basename == f"{lang}.json" and f"{source_language}.json" in [os.path.basename(f) for f in source_files]:
        source_basename = f"{source_language}.json"
        
        # Find the exact source file path
        for src_file in source_files:
            if os.path.basename(src_file) == source_basename:
                return src_file
                
    # More complex cases with language suffixes
    elif "." in lang_basename:
        name_parts = lang_basename.split(".")
        ext = name_parts.pop()
        base = ".".join(name_parts)
        
        # Replace language marker with source language marker
        if f".{lang}" in base:
            base_source = base.replace(f".{lang}", f".{source_language}")
        elif f"-{lang}" in base:
            base_source = base.replace(f"-{lang}", f"-{source_language}")
        elif f"_{lang}" in base:
            base_source = base.replace(f"_{lang}", f"_{source_language}")
        else:
            # Remove language suffix
            base_source = base.replace(f".{lang}", "")
        
        source_basename = f"{base_source}.{ext}"
        potential_source_file = os.path.join(lang_dirname, source_basename)
        
        if potential_source_file in source_files:
            return potential_source_file
    else:
        source_basename = lang_basename.replace(f".{lang}", "")
        potential_source_file = os.path.join(lang_dirname, source_basename)
        
        if potential_source_file in source_files:
            return potential_source_file
    
    return None


def _plural_target(source_file: str, lang: str) -> Optional[str]:
    # Other formats use target_language to pick CSV columns, so only pass it where plurals need it.
    # JSON: i18next plural groups get the forms `lang` needs (json_i18n.expand_i18next_plurals).
    return lang if source_file.endswith((".stringsdict", ".json")) else None


def _yaml_pair_kwargs(source_file: str, source_language: str, lang: str, config) -> Dict:
    # Rails-style YAML (`en:` / `ru:` root key): the languages and locale mapping pair the roots.
    if not source_file.lower().endswith((".yaml", ".yml")):
        return {}
    return {"source_language": source_language, "target_language": lang, "config": config}


def identify_translation_issues(
    languages: List[str], 
    source_language: str, 
    files_by_language: Dict[str, List[str]], 
    check_modification_time: bool = True, 
    check_missing_keys: bool = True, 
    check_git_outdated_keys: bool = True,
    concurrent_processing: bool = False,
    verbose: bool = False,
    config=None,
) -> Tuple[Dict[str, List[Tuple[str, str]]], Dict[str, List[Tuple[str, Set[str], str]]], Dict[str, List[Tuple[str, Set[str], str]]]]:
    """
    Identify all translation issues across specified languages.
    
    Args:
        languages: List of languages to check
        source_language: The source language
        files_by_language: Dictionary mapping languages to lists of files
        check_modification_time: Whether to check file modification times
        check_missing_keys: Whether to check for missing keys
        check_git_outdated_keys: Whether to check for outdated keys using git
        concurrent_processing: Whether to use concurrent processing
        verbose: Whether to show detailed logs
        config: Config (locale mapping for Rails-style YAML root keys)
        
    Returns:
        Tuple containing dictionaries of:
        - outdated_by_language: Files outdated by modification time
        - missing_keys_by_language: Files with missing keys
        - outdated_keys_by_language: Files with outdated keys based on git
    """
    source_files = files_by_language.get(source_language, [])
    
    outdated_by_language = {lang: [] for lang in languages}
    missing_keys_by_language = {lang: [] for lang in languages}
    outdated_keys_by_language = {lang: [] for lang in languages}
    
    # Check if git is available
    git_available = check_git_outdated_keys and is_git_available()
    if check_git_outdated_keys and not git_available:
        click.echo(f"{Fore.YELLOW}Git is not available. Skipping detection of updated keys.\x1b[0m")
    
    if concurrent_processing:
        # Prepare batch processing of all file pairs
        all_file_pairs = []
        lang_file_map = {}  # Keep track of which language each file pair belongs to
        
        for lang in languages:
            if verbose:
                click.echo(f"\n{Fore.BLUE}Processing language: {lang}\x1b[0m")
                
            lang_files = files_by_language.get(lang, [])
            
            if verbose:
                click.echo(f"{Fore.BLUE}Found {len(lang_files)} files for language '{lang}':\x1b[0m")
                for lang_file in lang_files:
                    click.echo(f"  - {lang_file}")
            
            for lang_file in lang_files:
                source_file = find_matching_source_file(lang_file, source_files, lang, source_language)
                
                if verbose and source_file:
                    click.echo(f"{Fore.BLUE}Matched with source file: {source_file}\x1b[0m")
                
                if source_file and (not check_git_outdated_keys or not git_available or is_git_repository(os.path.dirname(source_file))):
                    all_file_pairs.append((source_file, lang_file))
                    lang_file_map[(source_file, lang_file)] = lang
        
        # Define check function
        def check_file_pair(pair):
            src_file, tgt_file = pair
            lang = lang_file_map[pair]
            
            results = {
                "outdated_time": False,
                "missing_keys": set(),
                "outdated_keys": set()
            }
            
            # Check if file is outdated based on modification time
            if check_modification_time:
                source_mtime = os.path.getmtime(src_file)
                lang_mtime = os.path.getmtime(tgt_file)
                results["outdated_time"] = lang_mtime < source_mtime
            
            # Check for missing keys
            if check_missing_keys:
                # #endregion
                is_valid, missing_keys = validate_language_files(
                    src_file,
                    tgt_file,
                    **{
                        "target_language": _plural_target(src_file, lang),
                        **_yaml_pair_kwargs(src_file, source_language, lang, config),
                    },
                )
                if not is_valid:
                    results["missing_keys"] = missing_keys
            
            # Check for outdated keys using git history
            if check_git_outdated_keys and git_available and is_git_repository(os.path.dirname(src_file)):
                has_outdated_keys, outdated_keys = find_outdated_keys(
                    src_file, tgt_file, **_yaml_pair_kwargs(src_file, source_language, lang, config)
                )
                if has_outdated_keys:
                    results["outdated_keys"] = outdated_keys
            
            return results
        
        # Process all file pairs with progress bar
        with tqdm(total=len(all_file_pairs), desc="Checking translations") as pbar:
            results = []
            
            # Use ThreadPoolExecutor for I/O bound operations
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future_to_pair = {executor.submit(check_file_pair, pair): pair for pair in all_file_pairs}
                
                for future in concurrent.futures.as_completed(future_to_pair):
                    pair = future_to_pair[future]
                    try:
                        result = future.result()
                        results.append((pair, result))
                    except Exception as e:
                        if verbose:
                            click.echo(f"{Fore.RED}Error checking file pair {pair}: {str(e)}\x1b[0m")
                    finally:
                        pbar.update(1)
        
        # Process the results and organize by language
        for (pair, result) in results:
            src_file, tgt_file = pair
            lang = lang_file_map[pair]
            
            # Add to outdated files if needed
            if check_modification_time and result["outdated_time"]:
                outdated_by_language[lang].append((tgt_file, src_file))
            
            # Add to missing keys if any
            if check_missing_keys and result["missing_keys"]:
                missing_keys_by_language[lang].append((tgt_file, result["missing_keys"], src_file))
            
            # Add to outdated keys if any
            if check_git_outdated_keys and result["outdated_keys"]:
                outdated_keys_by_language[lang].append((tgt_file, result["outdated_keys"], src_file))
    
    else:
        # Sequential processing
        for lang in languages:
            if verbose:
                click.echo(f"\n{Fore.BLUE}Processing language: {lang}\x1b[0m")
                
            lang_files = files_by_language.get(lang, [])
            
            if verbose:
                click.echo(f"{Fore.BLUE}Found {len(lang_files)} files for language '{lang}':\x1b[0m")
                for lang_file in lang_files:
                    click.echo(f"  - {lang_file}")
            
            outdated_files = []
            missing_keys_files = []
            outdated_keys_files = []
            
            for lang_file in lang_files:
                if verbose:
                    click.echo(f"\n{Fore.BLUE}Analyzing file: {lang_file}\x1b[0m")
                
                source_file = find_matching_source_file(lang_file, source_files, lang, source_language)
                
                if verbose:
                    if source_file:
                        click.echo(f"{Fore.BLUE}Matched with source file: {source_file}\x1b[0m")
                
                if source_file:
                    # Check if file is outdated based on modification time
                    if check_modification_time:
                        source_mtime = os.path.getmtime(source_file)
                        lang_mtime = os.path.getmtime(lang_file)
                        
                        if lang_mtime < source_mtime:
                            if verbose:
                                click.echo(f"{Fore.YELLOW}File is outdated based on modification time\x1b[0m")
                                click.echo(f"  Source modified: {source_mtime}")
                                click.echo(f"  Target modified: {lang_mtime}")
                            outdated_files.append((lang_file, source_file))
                        elif verbose:
                            click.echo(f"{Fore.GREEN}File is up to date based on modification time\x1b[0m")
                    
                    # Check for missing keys
                    if check_missing_keys:
                        if verbose:
                            click.echo(f"{Fore.BLUE}Validating language file for missing keys...\x1b[0m")
                        is_valid, missing_keys = validate_language_files(
                            source_file,
                            lang_file,
                            **{
                                "target_language": _plural_target(source_file, lang),
                                **_yaml_pair_kwargs(source_file, source_language, lang, config),
                            },
                        )
                        if not is_valid:
                            if verbose:
                                click.echo(f"{Fore.YELLOW}Found {len(missing_keys)} missing keys\x1b[0m")
                            missing_keys_files.append((lang_file, missing_keys, source_file))
                        elif verbose:
                            click.echo(f"{Fore.GREEN}All keys present\x1b[0m")
                    
                    # Check for outdated keys using git history
                    if check_git_outdated_keys and git_available and is_git_repository(os.path.dirname(source_file)):
                        if verbose:
                            click.echo(f"{Fore.BLUE}Checking for outdated keys using git history...\x1b[0m")
                        has_outdated_keys, outdated_keys = find_outdated_keys(
                            source_file, lang_file, **_yaml_pair_kwargs(source_file, source_language, lang, config)
                        )
                        if has_outdated_keys:
                            if verbose:
                                click.echo(f"{Fore.YELLOW}Found {len(outdated_keys)} outdated keys based on git history\x1b[0m")
                            outdated_keys_files.append((lang_file, outdated_keys, source_file))
                        elif verbose:
                            click.echo(f"{Fore.GREEN}No outdated keys found based on git history\x1b[0m")
            
            outdated_by_language[lang] = outdated_files
            missing_keys_by_language[lang] = missing_keys_files
            outdated_keys_by_language[lang] = outdated_keys_files
    
    return outdated_by_language, missing_keys_by_language, outdated_keys_by_language


def execute(language: Optional[str] = None, only_missing: bool = True, skip_git_validation: bool = False, ui_safe: bool = False, verbose: bool = False, glossary_id: Optional[str] = None, config_file: Optional[str] = None) -> int:
    """
    Update your translations.

    Returns the exit code, as `translate` does: 0 everything translated, 1 errors (a file
    failed, or the run could not proceed), 2 completed but some keys were left out.

    Args:
        language: Language to update (if None, update all languages)
        config_file: Path to custom config file (optional)
        only_missing: If True, only missing keys will be translated (default: True)
        skip_git_validation: If True, git validation will be skipped even if git is available (default: False)
        ui_safe: If True, ensure translations will not be longer than original text (default: False)
        verbose: If True, show detailed logs of the update process (default: False)
        glossary_id: ID of the glossary to use for translation (if None, will check config for api.glossary_id)
    """
    config = Config(config_file)
    
    if not config.exists():
        click.echo(f"{Fore.RED}No Algebras configuration found. Run 'algebras init' first.\x1b[0m")
        return EXIT_ERROR
    
    # Load configuration
    config.load()
    if verbose:
        click.echo(f"{Fore.BLUE}Loaded configuration: {config.config_path}\x1b[0m")
    
    # Check for deprecated config format
    if config.check_deprecated_format():
        click.echo(f"{Fore.RED}🚨 ⚠️  WARNING: Your configuration uses the deprecated 'path_rules' format! ⚠️ 🚨{Fore.RESET}")
        click.echo(f"{Fore.RED}🔴 Please update to the new 'source_files' format.{Fore.RESET}")
        click.echo(f"{Fore.RED}📖 See documentation: https://github.com/algebras-ai/algebras-cli{Fore.RESET}")

    # One outcome for the whole update: every translate pass below adds to it.
    stats = RunStats(verbose)
    BatchProcessor.reset_reported_languages()
    
    # Get languages
    all_languages = config.get_languages()
    if verbose:
        click.echo(f"{Fore.BLUE}Available languages: {', '.join(all_languages)}\x1b[0m")
    
    # Filter languages if specified
    if language:
        if language not in all_languages:
            click.echo(f"{Fore.RED}Language '{language}' is not configured in your project.\x1b[0m")
            return EXIT_ERROR
        languages = [language]
        if verbose:
            click.echo(f"{Fore.BLUE}Selected language: {language}\x1b[0m")
    else:
        # Skip the source language
        source_lang = config.get_source_language()
        languages = [lang for lang in all_languages if lang != source_lang]
        if verbose:
            click.echo(f"{Fore.BLUE}Selected languages: {', '.join(languages)}\x1b[0m")
    
    if not languages:
        click.echo(f"{Fore.YELLOW}No target languages configured. Add languages with 'algebras add <language>'.\x1b[0m")
        return EXIT_OK
    
    # Get source language
    source_language = config.get_source_language()
    if verbose:
        click.echo(f"{Fore.BLUE}Source language: {source_language}\x1b[0m")
    
    # Check if git is available for outdated key detection
    git_validation = not skip_git_validation
    
    # Scan for files
    try:
        if verbose:
            click.echo(f"{Fore.BLUE}Scanning for translation files...\x1b[0m")
        
        scanner = FileScanner(config=config)
        files_by_language = scanner.group_files_by_language()
        
        if verbose:
            click.echo(f"{Fore.BLUE}Found files by language: {files_by_language}\x1b[0m")
        else:
            print(f"files_by_language: {files_by_language}")
            
        # Get source files
        source_files = files_by_language.get(source_language, [])
        
        if verbose:
            click.echo(f"{Fore.BLUE}Source files ({len(source_files)}):\x1b[0m")
            for src_file in source_files:
                click.echo(f"  - {src_file}")
        else:
            print(f"source_files: {source_files}")
            
        if not source_files:
            report_no_source_files(config, source_language)
            return EXIT_ERROR

        # A mapping without the language placeholder makes the source file its own translation:
        # report it as failed instead of comparing the file with itself and calling it up to date.
        self_mapped = _self_mapped_sources(config)
        for source_file, error in self_mapped.items():
            stats.fail(source_file, error)
        if self_mapped:
            for lang in languages:
                files_by_language[lang] = [f for f in files_by_language.get(lang, []) if f not in self_mapped]
        
        # Use the shared function to identify translation issues
        outdated_by_language, missing_keys_by_language, outdated_keys_by_language = identify_translation_issues(
            languages=languages,
            source_language=source_language,
            files_by_language=files_by_language,
            check_modification_time=True,
            check_missing_keys=True,
            check_git_outdated_keys=git_validation,
            concurrent_processing=False,  # Keep sequential for backward compatibility
            verbose=verbose,
            config=config,
        )
        
        # Count outdated and missing keys files
        total_outdated = sum(len(files) for files in outdated_by_language.values())
        total_missing_keys = sum(len(files) for files in missing_keys_by_language.values())
        total_outdated_keys = sum(len(files) for files in outdated_keys_by_language.values())
        
        if total_outdated == 0 and total_missing_keys == 0 and total_outdated_keys == 0:
            if self_mapped:
                return stats.print_summary()
            click.echo(f"{Fore.GREEN}All translations are up to date and complete.\x1b[0m")
            return EXIT_OK
        
        # Print summary
        if total_outdated > 0:
            click.echo(f"{Fore.YELLOW}Found {total_outdated} outdated translations (file modification time).\x1b[0m")
        
        if total_missing_keys > 0:
            click.echo(f"{Fore.YELLOW}Found {total_missing_keys} translations with missing keys.\x1b[0m")
            
        if total_outdated_keys > 0:
            click.echo(f"{Fore.YELLOW}Found {total_outdated_keys} translations with outdated keys (based on git history).\x1b[0m")
        
        # Update outdated files and files with missing keys
        for lang in languages:
            outdated_files = outdated_by_language[lang]
            missing_keys_files = missing_keys_by_language[lang]
            outdated_keys_files = outdated_keys_by_language[lang]
            
            # Get unique files that need updating (either outdated, missing keys, or outdated keys)
            files_to_update = set()
            for file_path, _ in outdated_files:
                files_to_update.add(file_path)
            for file_path, _, _ in missing_keys_files:
                files_to_update.add(file_path)
            for file_path, _, _ in outdated_keys_files:
                files_to_update.add(file_path)
            
            if not files_to_update:
                click.echo(f"\n{Fore.GREEN}Language '{lang}' is up to date and complete.\x1b[0m")
                continue
            
            click.echo(f"\n{Fore.BLUE}Updating {len(files_to_update)} files for language '{lang}'...{Fore.RESET}")
            
            if verbose:
                click.echo(f"{Fore.BLUE}Files that need updating:\x1b[0m")
                for file_path in files_to_update:
                    click.echo(f"  - {file_path}")
            
            # For outdated files based on modification time, call translate_command for each file
            # only_missing is forwarded so that --full (only_missing=False) actually causes
            # _process_outdated_files to retranslate changed values, not just fill in missing keys.
            for file_path, source_file in outdated_files:
                click.echo(f"  {Fore.YELLOW}File {os.path.basename(file_path)} is outdated (modification time):{Fore.RESET}")
                translate_command.execute(
                    lang,
                    force=True,
                    only_missing=only_missing,
                    outdated_files=[(file_path, source_file)],
                    ui_safe=ui_safe,
                    verbose=verbose,
                    glossary_id=glossary_id,
                    config_file=config_file,
                    run_stats=stats,
                )

            # Files already handled above (outdated by modification time) have
            # their missing keys translated as part of that pass already, via
            # _process_outdated_files' own missing-key detection - so skip
            # them here to avoid translating the same keys a second time.
            already_processed = {file_path for file_path, _ in outdated_files}

            # For files with missing keys, call translate_command for each file
            for file_path, missing_keys, source_file in missing_keys_files:
                if file_path in already_processed:
                    continue
                if missing_keys:
                    click.echo(f"  {Fore.YELLOW}File {os.path.basename(file_path)} is missing {len(missing_keys)} keys:{Fore.RESET}")
                    for key in list(missing_keys)[:5]:
                        click.echo(f"    - {key}")
                    if len(missing_keys) > 5:
                        click.echo(f"    - ... and {len(missing_keys) - 5} more")
                    translate_command.execute(
                        lang,
                        force=True,
                        only_missing=True,
                        missing_keys_files=[(file_path, missing_keys, source_file)],
                        ui_safe=ui_safe,
                        verbose=verbose,
                        glossary_id=glossary_id,
                        config_file=config_file,
                        run_stats=stats,
                    )

            # For files with outdated keys detected via git history (source value
            # changed but the file's own mtime didn't independently trip the
            # modification-time check above, e.g. both files touched in the same
            # commit/checkout), call translate_command for each file. Skip files
            # already handled by the modification-time pass above, since that
            # pass already diffs and retranslates changed values for those files.
            # _process_outdated_keys_files only retranslates when only_missing is
            # False (i.e. `algebras update --full`), matching only_missing's
            # documented meaning of "only missing keys, don't touch existing ones".
            for file_path, outdated_keys, source_file in outdated_keys_files:
                if file_path in already_processed:
                    continue
                if outdated_keys:
                    click.echo(f"  {Fore.YELLOW}File {os.path.basename(file_path)} has {len(outdated_keys)} outdated keys (git history):{Fore.RESET}")
                    for key in sorted(outdated_keys)[:5]:
                        click.echo(f"    - {key}")
                    if len(outdated_keys) > 5:
                        click.echo(f"    - ... and {len(outdated_keys) - 5} more")
                    translate_command.execute(
                        lang,
                        force=True,
                        only_missing=only_missing,
                        outdated_keys_files=[(file_path, outdated_keys, source_file)],
                        ui_safe=ui_safe,
                        verbose=verbose,
                        glossary_id=glossary_id,
                        config_file=config_file,
                        run_stats=stats,
                    )

        click.echo(f"\n{Fore.GREEN}Update completed.\x1b[0m")
        click.echo(f"To check the status of your translations, run: {Fore.BLUE}algebras status\x1b[0m")
    
    except Exception as e:
        # The update could not proceed: exit code 1.
        stats.fatal = True
        click.echo(f"{Fore.RED}Error: {str(e)}\x1b[0m")
        if verbose:
            import traceback
            click.echo(f"{Fore.RED}Traceback:\x1b[0m")
            click.echo(traceback.format_exc())

    return stats.print_summary()

def execute_ci(language: Optional[str] = None, verbose: bool = False, only_missing: bool = False, config_file: Optional[str] = None) -> int:
    """
    Run CI checks for translations without performing translation.
    Always uses git validation for key changes unless only_missing is set.
    
    Args:
        config_file: Path to custom config file (optional)
        language: Language to check (if None, check all languages)
        verbose: If True, show detailed logs of the check process
        only_missing: If True, only check for missing keys, skip git validation for outdated keys
        
    Returns:
        int: 0 if all checks pass, -1 if any errors are found
    """
    config = Config(config_file)
    errors_found = False
    
    if not config.exists():
        click.echo(f"{Fore.RED}No Algebras configuration found. Run 'algebras init' first.\x1b[0m")
        return -1
    
    # Load configuration
    config.load()
    if verbose:
        click.echo(f"{Fore.BLUE}Loaded configuration: {config.config_path}\x1b[0m")
    
    # Check for deprecated config format
    if config.check_deprecated_format():
        click.echo(f"{Fore.RED}🚨 ⚠️  WARNING: Your configuration uses the deprecated 'path_rules' format! ⚠️ 🚨{Fore.RESET}")
        click.echo(f"{Fore.RED}🔴 Please update to the new 'source_files' format.{Fore.RESET}")
        click.echo(f"{Fore.RED}📖 See documentation: https://github.com/algebras-ai/algebras-cli{Fore.RESET}")
    
    # Get languages
    all_languages = config.get_languages()
    if verbose:
        click.echo(f"{Fore.BLUE}Available languages: {', '.join(all_languages)}\x1b[0m")
    
    # Filter languages if specified
    if language:
        if language not in all_languages:
            click.echo(f"{Fore.RED}Language '{language}' is not configured in your project.\x1b[0m")
            return -1
        languages = [language]
        if verbose:
            click.echo(f"{Fore.BLUE}Selected language: {language}\x1b[0m")
    else:
        # Skip the source language
        source_lang = config.get_source_language()
        languages = [lang for lang in all_languages if lang != source_lang]
        if verbose:
            click.echo(f"{Fore.BLUE}Selected languages: {', '.join(languages)}\x1b[0m")
    
    if not languages:
        click.echo(f"{Fore.YELLOW}No target languages configured. Add languages with 'algebras add <language>'.\x1b[0m")
        return -1
    
    # Get source language
    source_language = config.get_source_language()
    if verbose:
        click.echo(f"{Fore.BLUE}Source language: {source_language}\x1b[0m")
    
    # Scan for files
    try:
        if verbose:
            click.echo(f"{Fore.BLUE}Scanning for translation files...\x1b[0m")
            
        scanner = FileScanner(config=config)
        files_by_language = scanner.group_files_by_language()
        
        if verbose:
            click.echo(f"{Fore.BLUE}Found files by language: {files_by_language}\x1b[0m")
        
        # Get source files
        source_files = files_by_language.get(source_language, [])
        
        if verbose:
            click.echo(f"{Fore.BLUE}Source files ({len(source_files)}):\x1b[0m")
            for src_file in source_files:
                click.echo(f"  - {src_file}")
        
        if not source_files:
            report_no_source_files(config, source_language, fg="red")
            return -1
        
        # Use the shared function to identify translation issues
        _, missing_keys_by_language, outdated_keys_by_language = identify_translation_issues(
            languages=languages,
            source_language=source_language,
            files_by_language=files_by_language,
            check_modification_time=False,  # CI doesn't care about modification time
            check_missing_keys=True,
            check_git_outdated_keys=not only_missing,
            concurrent_processing=True,  # Use concurrent processing for CI
            verbose=verbose,
            config=config,
        )
        
        # Count missing and outdated keys files
        total_missing_keys = sum(len(files) for files in missing_keys_by_language.values())
        total_outdated_keys = sum(len(files) for files in outdated_keys_by_language.values())
        
        if total_missing_keys == 0 and total_outdated_keys == 0:
            click.echo(f"{Fore.GREEN}CI Check: All translations are up to date and complete.\x1b[0m")
            return 0
        
        # Print detailed errors for CI
        errors_found = False
        click.echo(f"{Fore.RED}CI Check: Found issues with translations:\x1b[0m")
        
        for lang in languages:
            missing_keys_files = missing_keys_by_language[lang]
            outdated_keys_files = outdated_keys_by_language[lang]
            
            if not missing_keys_files and not outdated_keys_files:
                click.echo(f"{Fore.GREEN}Language '{lang}': No issues found.\x1b[0m")
                continue
            
            if missing_keys_files or outdated_keys_files:
                errors_found = True
                
            if missing_keys_files:
                click.echo(f"\n{Fore.RED}Language '{lang}': Found {len(missing_keys_files)} files with missing keys:\x1b[0m")
                for file_path, missing_keys, source_file in missing_keys_files:
                    click.echo(f"  {Fore.RED}File: {file_path}\x1b[0m")
                    click.echo(f"  {Fore.RED}Missing {len(missing_keys)} keys from source: {source_file}\x1b[0m")
                    # Print all missing keys
                    for key in sorted(missing_keys):
                        click.echo(f"    - {key}")
            
            if outdated_keys_files:
                click.echo(f"\n{Fore.RED}Language '{lang}': Found {len(outdated_keys_files)} files with outdated keys (based on git history):\x1b[0m")
                for file_path, outdated_keys, source_file in outdated_keys_files:
                    click.echo(f"  {Fore.RED}File: {file_path}\x1b[0m")
                    click.echo(f"  {Fore.RED}Outdated {len(outdated_keys)} keys from source: {source_file}\x1b[0m")
                    
                    # Add a separator for better readability
                    click.echo(f"  {Fore.YELLOW}{'-' * 40}\x1b[0m")
                    
                    # Print all outdated keys with their details in a more organized format
                    for key in sorted(outdated_keys):
                        is_outdated, source_date, target_date = compare_key_modifications(source_file, file_path, key)
                        if is_outdated:
                            source_commit, source_author = get_key_commit_info(source_file, key)
                            target_commit, target_author = get_key_commit_info(file_path, key)
                            
                            click.echo(f"  {Fore.BLUE}Key: {key}\x1b[0m")
                            click.echo(f"    {Fore.GREEN}Source:{Fore.RESET}")
                            click.echo(f"      Last modified: {source_date}")
                            if source_commit and source_author:
                                click.echo(f"      Commit: {source_commit[:8]} by {source_author}")
                            click.echo(f"    {Fore.GREEN}Target:{Fore.RESET}")
                            click.echo(f"      Last modified: {target_date}")
                            if target_commit and target_author:
                                click.echo(f"      Commit: {target_commit[:8]} by {target_author}")
                            click.echo(f"  {Fore.YELLOW}{'-' * 40}\x1b[0m")
        
        return -1 if errors_found else 0
    
    except Exception as e:
        click.echo(f"{Fore.RED}CI Check Error: {str(e)}\x1b[0m")
        if verbose:
            import traceback
            click.echo(f"{Fore.RED}Traceback:\x1b[0m")
            click.echo(traceback.format_exc())
        return -1 