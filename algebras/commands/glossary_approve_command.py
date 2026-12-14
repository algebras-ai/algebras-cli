"""
Glossary approve and status commands.

Only approved glossary terms are used in translation. Terms created through
the API (``algebras glossary push``) start as candidates, so a glossary has to
be approved before it takes effect: by ``push --approve``, by
``algebras glossary approve``, or on the glossary page of the platform.
"""

from typing import Iterable, List, Optional

import click
from colorama import Fore

from algebras.config import Config
from algebras.services.glossary_service import GlossaryApiError, GlossaryService

# A progress line every this many terms.
PROGRESS_EVERY = 25


def approve_command_hint(glossary_id: str) -> str:
    return f"algebras glossary approve {glossary_id} --all"


def run_approval(service: GlossaryService, glossary_id: str, term_ids: Iterable[str]) -> int:
    """Approve the terms with progress output. Returns how many failed."""
    ids: List[str] = list(dict.fromkeys(term_ids))
    if not ids:
        click.echo(f"{Fore.GREEN}No terms to approve.{Fore.RESET}")
        return 0

    click.echo(f"{Fore.BLUE}Approving {len(ids)} terms...{Fore.RESET}")
    last_reported = 0

    def progress(done: int, total: int) -> None:
        nonlocal last_reported
        if done == total or done - last_reported >= PROGRESS_EVERY:
            last_reported = done
            click.echo(f"  approved {done}/{total}")

    approved, failed = service.approve_terms(glossary_id, ids, on_progress=progress)
    if failed:
        click.echo(f"{Fore.RED}✗ {len(failed)} terms could not be approved:{Fore.RESET}")
        for term_id, error in failed[:20]:
            click.echo(f"    - {term_id}: {error}")
        if len(failed) > 20:
            click.echo(f"    ... and {len(failed) - 20} more")
        click.echo(f"Run '{approve_command_hint(glossary_id)}' again to retry the remaining candidates.")
    click.echo(f"{Fore.GREEN}✓ Approved {approved} terms.{Fore.RESET}")
    return len(failed)


def _service(config_file: Optional[str], debug: bool) -> Optional[GlossaryService]:
    config = Config(config_file)
    if not config.exists():
        click.echo(f"{Fore.RED}Error: No configuration found. Run 'algebras init' first.{Fore.RESET}")
        return None
    config.load()
    return GlossaryService(config, debug=debug)


def execute_approve(
    glossary_id: str,
    approve_all: bool = False,
    term_ids: Iterable[str] = (),
    debug: bool = False,
    config_file: Optional[str] = None,
) -> int:
    """Approve all candidate terms of a glossary (``approve_all``) or the given
    term ids. Returns the exit code: 0 all approved, 1 otherwise."""
    term_ids = [term_id.strip() for term_id in term_ids if term_id and term_id.strip()]
    if approve_all == bool(term_ids):
        click.echo(f"{Fore.RED}Error: pass either --all or one or more --term-id.{Fore.RESET}")
        return 1

    service = _service(config_file, debug)
    if service is None:
        return 1

    try:
        if approve_all:
            click.echo(f"{Fore.BLUE}Listing candidate terms of glossary {glossary_id}...{Fore.RESET}")
            term_ids = [term["id"] for term in service.iter_terms(glossary_id, status="candidate")]
            if not term_ids:
                click.echo(f"{Fore.GREEN}Glossary {glossary_id} has no candidate terms; nothing to approve.{Fore.RESET}")
                return 0
        failed = run_approval(service, glossary_id, term_ids)
    except (GlossaryApiError, ValueError) as e:
        click.echo(f"{Fore.RED}Error: {e}{Fore.RESET}")
        return 1
    return 1 if failed else 0


def execute_status(glossary_id: str, debug: bool = False, config_file: Optional[str] = None) -> int:
    """Print the glossary's languages and its term counts per review status."""
    service = _service(config_file, debug)
    if service is None:
        return 1
    try:
        glossary = service.get_glossary(glossary_id)
        counts = service.status_counts(glossary_id)
    except Exception as e:
        click.echo(f"{Fore.RED}Error: {e}{Fore.RESET}")
        return 1

    languages = [item.get("language") if isinstance(item, dict) else item for item in glossary.get("languages") or []]
    click.echo(f"Glossary: {glossary.get('name', '')} ({glossary_id})")
    click.echo(f"Languages: {', '.join(language for language in languages if language)}")
    click.echo(f"{Fore.GREEN}Approved (used in translation): {counts['approved']}{Fore.RESET}")
    click.echo(f"Candidates (not used until approved): {counts['candidate']}")
    click.echo(f"Not a term (never used): {counts['not_a_term']}")
    if counts["candidate"]:
        click.echo(
            f"{Fore.YELLOW}Approve the candidates you have reviewed with '{approve_command_hint(glossary_id)}', "
            f"or one by one on the glossary page in the Algebras platform.{Fore.RESET}"
        )
    return 0
