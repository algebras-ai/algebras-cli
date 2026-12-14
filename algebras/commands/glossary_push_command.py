"""
Glossary push command implementation
"""

import sys
import click
from colorama import Fore
from typing import List, Dict, Any, Optional, Set, Tuple
from pathlib import Path

from algebras.config import Config
from algebras.commands.glossary_approve_command import approve_command_hint, run_approval
from algebras.services.glossary_service import GlossaryApiError, GlossaryService, PayloadTooLargeError
from algebras.utils.csv_parser import GlossaryCSVParser, GlossaryXLSXParser
from algebras.utils.string_normalizer import normalize_for_glossary


def _upload_terms_adaptive(glossary_service: GlossaryService, glossary_id: str, terms: List[Dict[str, Any]], 
                          batch_num: int, total_batches: int, debug: bool = False) -> Dict[str, Any]:
    """
    Upload terms with adaptive batch sizing to handle payload size limits.
    
    Args:
        glossary_service: The glossary service instance
        glossary_id: ID of the glossary to add terms to
        terms: List of terms to upload
        batch_num: Current batch number for logging
        total_batches: Total number of batches for logging
        
    Returns:
        Dictionary containing upload results
    """
    try:
        result = glossary_service.add_terms_bulk(glossary_id, terms, debug=debug)
        return result
    except PayloadTooLargeError as e:
        # If batch is too large, split it in half
        if len(terms) <= 1:
            # Edge case: single term is too large, skip it
            click.echo(f"{Fore.RED}⚠ Skipping term that exceeds size limit: {str(e)}{Fore.RESET}")
            return {
                "status": "partial_success",
                "successful": [],
                "failed": [{"error": "Term too large", "details": str(e)}],
                "successCount": 0,
                "failedCount": 1
            }
        
        # Split batch in half
        mid_point = len(terms) // 2
        first_half = terms[:mid_point]
        second_half = terms[mid_point:]
        
        click.echo(f"{Fore.YELLOW}⚠ Batch {batch_num} too large ({len(terms)} terms), splitting into smaller batches...{Fore.RESET}")
        
        # Recursively process each half
        first_result = _upload_terms_adaptive(glossary_service, glossary_id, first_half, batch_num, total_batches, debug)
        second_result = _upload_terms_adaptive(glossary_service, glossary_id, second_half, batch_num, total_batches, debug)
        
        # Combine results
        combined_successful = first_result.get("successful", []) + second_result.get("successful", [])
        combined_failed = first_result.get("failed", []) + second_result.get("failed", [])
        combined_success_count = first_result.get("successCount", 0) + second_result.get("successCount", 0)
        combined_failed_count = first_result.get("failedCount", 0) + second_result.get("failedCount", 0)
        
        return {
            "status": "partial_success" if combined_failed_count > 0 else "ok",
            "successful": combined_successful,
            "failed": combined_failed,
            "successCount": combined_success_count,
            "failedCount": combined_failed_count
        }


def _definition_pairs(term: Dict[str, Any]) -> Set[Tuple[str, str]]:
    """(language, term text) of each definition, for matching file rows to terms."""
    pairs = set()
    for definition in term.get("definitions") or []:
        if not isinstance(definition, dict):
            continue
        language = str(definition.get("language") or "").strip().lower()
        text = str(definition.get("term") or "").strip()
        if language and text:
            pairs.add((language, text))
    return pairs


class ExistingTerms:
    """The terms a glossary already has, to find file rows that are already in it.

    A row matches a term when every (language, term text) of the row is one of
    the term's definitions, so re-pushing the same file adds nothing twice.
    """

    def __init__(self, terms: List[Dict[str, Any]]):
        self.status: Dict[str, str] = {}
        self._by_pair: Dict[Tuple[str, str], Set[str]] = {}
        for term in terms:
            term_id = term.get("id")
            if not term_id:
                continue
            self.status[term_id] = str(term.get("status") or "").lower()
            for pair in _definition_pairs(term):
                self._by_pair.setdefault(pair, set()).add(term_id)

    def match(self, term: Dict[str, Any]) -> Optional[str]:
        pairs = _definition_pairs(term)
        if not pairs:
            return None
        found: Optional[Set[str]] = None
        for pair in pairs:
            ids = self._by_pair.get(pair, set())
            found = set(ids) if found is None else found & ids
            if not found:
                return None
        return sorted(found)[0] if found else None


def _interactive() -> bool:
    return sys.stdin.isatty()


def _decide_approve(approve: Optional[bool], count: int) -> bool:
    """--approve / --no-approve, or ask when interactive. Without a terminal
    and without a flag the terms stay candidates."""
    if approve is not None:
        return approve
    if not _interactive():
        return False
    click.echo(
        f"{Fore.YELLOW}Only approved glossary terms are used in translation; uploaded terms start as candidates.{Fore.RESET}"
    )
    return click.confirm(
        f"Approve the {count} terms from this file after upload (they have been reviewed, e.g. your own glossary)?",
        default=True,
    )


def execute(csv_file: str, name: Optional[str] = None, batch_size: int = 100, debug: bool = False, rows_ids: str = None, max_length: int = None, config_file: str = None, glossary_id: Optional[str] = None, approve: Optional[bool] = None) -> int:
    """
    Execute the glossary push command. Returns the exit code (0 ok, 1 errors).
    
    Args:
        csv_file: Path to the CSV or XLSX file containing glossary terms
        name: Name of the glossary to create (or glossary_id to add to an existing one)
        glossary_id: ID of an existing glossary to add the terms to; rows it already has are skipped
        approve: Approve the file's terms after upload (None: ask when interactive, else no)
        batch_size: Number of terms to upload per batch (default: 100)
        debug: Enable debug mode to log all requests before sending (default: False)
        config_file: Path to custom config file (optional)
    """
    if bool(name) == bool(glossary_id):
        click.echo(f"{Fore.RED}Error: pass either --name (create a new glossary) or --glossary-id (add to an existing one).{Fore.RESET}")
        return 1

    try:
        # Load configuration
        config = Config(config_file)
        if not config.exists():
            click.echo(f"{Fore.RED}Error: No configuration found. Run 'algebras init' first.{Fore.RESET}")
            return 1
        
        config.load()
        
        # Initialize services
        glossary_service = GlossaryService(config, debug=debug)
        
        # Detect file type and create appropriate parser
        file_path = Path(csv_file)
        file_extension = file_path.suffix.lower()
        
        if file_extension == '.xlsx':
            click.echo(f"{Fore.BLUE}Parsing XLSX file: {csv_file}{Fore.RESET}")
            parser = GlossaryXLSXParser(csv_file)
        elif file_extension in ('.csv', '.tsv'):
            file_type = 'TSV' if file_extension == '.tsv' else 'CSV'
            click.echo(f"{Fore.BLUE}Parsing {file_type} file: {csv_file}{Fore.RESET}")
            parser = GlossaryCSVParser(csv_file)
        else:
            click.echo(f"{Fore.RED}Error: Unsupported file type '{file_extension}'. Only .csv, .tsv, and .xlsx files are supported.{Fore.RESET}")
            return 1
        
        # Get file summary first
        summary = parser.get_summary()
        if "error" in summary:
            click.echo(f"{Fore.RED}Error parsing file: {summary['error']}{Fore.RESET}")
            return 1
        
        click.echo(f"Found {summary['total_rows'] - 1} terms in {summary['total_languages']} languages")
        click.echo(f"Languages: {', '.join(summary['language_codes'])}")

        # Apply default max-length if not provided and inform the user once
        if max_length is None:
            max_length = 255
            click.echo(f"{Fore.BLUE}Using default --max-length=255. Terms longer than 255 will be skipped.{Fore.RESET}")
        
        # Parse the actual data
        language_codes, terms = parser.parse()

        # Optionally filter by record IDs if provided
        if rows_ids:
            try:
                desired_tokens = {rid.strip() for rid in rows_ids.split(',') if rid.strip()}
                desired_row_numbers = set()
                desired_record_ids = set()
                for token in desired_tokens:
                    # Accept either integer row numbers or string record IDs
                    try:
                        desired_row_numbers.add(int(token))
                    except ValueError:
                        desired_record_ids.add(token)

                if desired_tokens:
                    original_count = len(terms)
                    filtered = []
                    for t in terms:
                        rec_id = str(t.get("record_id", "")).strip()
                        row_no = t.get("row_number")
                        if rec_id in desired_record_ids or (isinstance(row_no, int) and row_no in desired_row_numbers):
                            filtered.append(t)
                    terms = filtered
                    filtered_out = original_count - len(terms)
                    if filtered_out > 0:
                        click.echo(f"{Fore.BLUE}Filtered out {filtered_out} rows not in --rows-ids selection{Fore.RESET}")
            except Exception as e:
                click.echo(f"{Fore.RED}Error parsing --rows-ids: {str(e)}{Fore.RESET}")
                return 1

        # Normalize problematic Unicode in parsed terms (ellipsis, NBSP)
        def _normalize_term_object(term_obj: Dict[str, Any]) -> Dict[str, Any]:
            # Expected structure: { "definitions": [ { "language": str, "term": str, "definition": str }, ... ] }
            if not isinstance(term_obj, dict):
                return term_obj
            definitions = term_obj.get("definitions")
            if isinstance(definitions, list):
                for defn in definitions:
                    if not isinstance(defn, dict):
                        continue
                    term_text = defn.get("term")
                    def_text = defn.get("definition")
                    if isinstance(term_text, str):
                        defn["term"] = normalize_for_glossary(term_text)
                    if isinstance(def_text, str):
                        defn["definition"] = normalize_for_glossary(def_text)
            return term_obj

        terms = [_normalize_term_object(t) for t in terms]

        # Optionally drop definitions exceeding max_length
        if isinstance(max_length, int) and max_length > 0:
            pruned_terms = []
            skipped_defs = 0
            for t in terms:
                defs = t.get("definitions", [])
                if isinstance(defs, list):
                    kept = []
                    for d in defs:
                        term_text = d.get("term")
                        if isinstance(term_text, str) and len(term_text) > max_length:
                            skipped_defs += 1
                            continue
                        kept.append(d)
                    if kept:
                        t["definitions"] = kept
                        pruned_terms.append(t)
                else:
                    pruned_terms.append(t)
            if skipped_defs > 0:
                click.echo(f"{Fore.BLUE}Skipped {skipped_defs} definitions longer than --max-length={max_length}{Fore.RESET}")
            terms = pruned_terms
        
        if not terms:
            if rows_ids:
                click.echo(f"{Fore.RED}Error: No terms matched --rows-ids selection{Fore.RESET}")
            else:
                click.echo(f"{Fore.RED}Error: No valid terms found in file{Fore.RESET}")
            return 1
        
        click.echo(f"{Fore.GREEN}Successfully parsed {len(terms)} terms{Fore.RESET}")
        
        existing_ids: List[str] = []  # file rows the glossary already has, to approve
        skipped_existing = 0
        if glossary_id:
            try:
                glossary_data = glossary_service.get_glossary(glossary_id)
            except Exception as e:
                click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
                return 1
            name = glossary_data.get("name") or glossary_id
            current_languages = [
                item.get("language") if isinstance(item, dict) else item
                for item in glossary_data.get("languages") or []
            ]
            current_languages = [language for language in current_languages if language]
            missing_languages = [language for language in language_codes if language not in current_languages]

            click.echo(f"{Fore.BLUE}Checking which terms glossary '{name}' already has...{Fore.RESET}")
            try:
                existing = ExistingTerms(list(glossary_service.iter_terms(glossary_id)))
            except GlossaryApiError as e:
                click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
                return 1
            new_terms = []
            for t in terms:
                term_id = existing.match(t)
                if term_id is None:
                    new_terms.append(t)
                    continue
                skipped_existing += 1
                if existing.status.get(term_id) == "candidate":
                    existing_ids.append(term_id)
            terms = new_terms
            if skipped_existing:
                click.echo(f"{Fore.BLUE}Skipping {skipped_existing} terms the glossary already has{Fore.RESET}")

        approve = _decide_approve(approve, len(terms) + len(existing_ids))

        if glossary_id and missing_languages and terms:
            click.echo(f"{Fore.BLUE}Adding languages to glossary '{name}': {', '.join(missing_languages)}{Fore.RESET}")
            try:
                glossary_service.update_glossary_languages(glossary_id, current_languages + missing_languages)
            except GlossaryApiError as e:
                click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
                return 1

        if not glossary_id:
            # Create glossary
            click.echo(f"{Fore.BLUE}Creating glossary '{name}' with languages: {', '.join(language_codes)}{Fore.RESET}")
            try:
                glossary_data = glossary_service.create_glossary(name, language_codes)
                glossary_id = glossary_data.get("id")
                click.echo(f"{Fore.GREEN}✓ Glossary created successfully with ID: {glossary_id}{Fore.RESET}")
            except Exception as e:
                click.echo(f"{Fore.RED}Error creating glossary: {str(e)}{Fore.RESET}")
                return 1

        # Upload terms in batches
        total_batches = (len(terms) + batch_size - 1) // batch_size
        
        click.echo(f"{Fore.BLUE}Uploading {len(terms)} terms in {total_batches} batches of {batch_size}...{Fore.RESET}")
        
        total_successful = 0
        total_failed = 0
        batch_results = []
        created_ids: List[str] = []
        
        for batch_num in range(total_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(terms))
            batch_terms = terms[start_idx:end_idx]
            
            click.echo(f"Uploading batch {batch_num + 1}/{total_batches} ({len(batch_terms)} terms)...")
            
            try:
                result = _upload_terms_adaptive(glossary_service, glossary_id, batch_terms, batch_num + 1, total_batches, debug)
                batch_results.append(result)
                created_ids.extend(
                    created["id"] for created in result.get("successful") or [] if isinstance(created, dict) and created.get("id")
                )
                
                # Update counters based on result status
                if result["status"] == "ok":
                    total_successful += result["successCount"]
                    click.echo(f"{Fore.GREEN}✓ Batch {batch_num + 1} uploaded successfully ({result['successCount']} terms){Fore.RESET}")
                elif result["status"] == "partial_success":
                    total_successful += result["successCount"]
                    total_failed += result["failedCount"]
                    click.echo(f"{Fore.YELLOW}⚠ Batch {batch_num + 1} partially successful ({result['successCount']} successful, {result['failedCount']} failed){Fore.RESET}")
                    
                    # Show details of failed terms in this batch
                    if result["failed"]:
                        click.echo(f"{Fore.RED}  Failed terms:{Fore.RESET}")
                        for failed_term in result["failed"]:
                            error_msg = failed_term.get("error", "Unknown error")
                            details = failed_term.get("details", "")
                            click.echo(f"    - Index {failed_term.get('index', '?')}: {error_msg}")
                            if details:
                                click.echo(f"      Details: {details}")
                
            except Exception as e:
                total_failed += len(batch_terms)
                click.echo(f"{Fore.RED}✗ Batch {batch_num + 1} failed completely: {str(e)}{Fore.RESET}")
                # Continue with next batch instead of stopping completely
                continue
        
        # Summary
        click.echo(f"\n{Fore.BLUE}=== Upload Summary ==={Fore.RESET}")
        click.echo(f"Glossary ID: {glossary_id}")
        click.echo(f"Glossary Name: {name}")
        click.echo(f"Languages: {', '.join(language_codes)}")
        click.echo(f"Total terms: {len(terms)}")
        if skipped_existing:
            click.echo(f"Already in glossary (skipped): {skipped_existing}")
        click.echo(f"{Fore.GREEN}Successful uploads: {total_successful}{Fore.RESET}")
        if total_failed > 0:
            click.echo(f"{Fore.RED}Failed uploads: {total_failed}{Fore.RESET}")
        
        # Overall status
        if total_failed == 0:
            click.echo(f"{Fore.GREEN}✓ Glossary push completed successfully! All terms uploaded.{Fore.RESET}")
        elif total_successful > 0:
            click.echo(f"{Fore.YELLOW}⚠ Glossary push completed with partial success. {total_successful} terms uploaded, {total_failed} failed.{Fore.RESET}")
        else:
            click.echo(f"{Fore.RED}✗ No terms were uploaded successfully{Fore.RESET}")

        to_approve = created_ids + existing_ids
        approval_failed = 0
        if approve:
            click.echo("")
            approval_failed = run_approval(glossary_service, glossary_id, to_approve)
        elif to_approve:
            click.echo(
                f"\n{Fore.YELLOW}⚠ {len(to_approve)} terms are candidates: they are not used in translation until approved.{Fore.RESET}"
            )
            click.echo(
                f"{Fore.YELLOW}  Approve the ones you have reviewed with '{approve_command_hint(glossary_id)}', "
                f"or on the glossary page in the Algebras platform.{Fore.RESET}"
            )
        return 1 if total_failed or approval_failed else 0

    except FileNotFoundError as e:
        click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
    except ValueError as e:
        click.echo(f"{Fore.RED}Error: {str(e)}{Fore.RESET}")
    except Exception as e:
        click.echo(f"{Fore.RED}Unexpected error: {str(e)}{Fore.RESET}")
    return 1
