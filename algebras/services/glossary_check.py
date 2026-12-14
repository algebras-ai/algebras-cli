"""
Pre-flight check of the glossary a translation run uses.

Only approved glossary terms are used in translation, and terms pushed through
the API start as candidates. Without this check a glossary of candidates is
silently ignored, so warn before translating.
"""

from typing import Optional, Set

import click
from colorama import Fore

from algebras.services.glossary_service import GlossaryService

# Glossaries already checked in this process (update runs translate per file).
_checked: Set[str] = set()


def reset_checked() -> None:
    _checked.clear()


def check_glossary(config, glossary_id: Optional[str], verbose: bool = False) -> None:
    """Warn when the glossary has no approved terms, and say how many candidates
    are left out. Never fails the run: an error is only reported."""
    glossary_id = (glossary_id or "").strip()
    if not glossary_id or glossary_id in _checked:
        return
    _checked.add(glossary_id)

    approve_hint = f"algebras glossary approve {glossary_id} --all"
    try:
        service = GlossaryService(config)
        approved = service.count_terms(glossary_id, "approved")
        candidates = service.count_terms(glossary_id, "candidate")
    except Exception as e:
        click.echo(f"{Fore.YELLOW}⚠ Could not check glossary {glossary_id}: {e}{Fore.RESET}")
        return

    if approved == 0 and candidates:
        click.echo(
            f"{Fore.YELLOW}⚠ Glossary {glossary_id} has no approved terms, so it is not applied: "
            f"its {candidates} candidate terms are used only after approval.{Fore.RESET}"
        )
        click.echo(f"{Fore.YELLOW}  Approve them with '{approve_hint}' (or on the glossary page in the platform).{Fore.RESET}")
    elif approved == 0:
        click.echo(f"{Fore.YELLOW}⚠ Glossary {glossary_id} has no approved terms; translating without it.{Fore.RESET}")
    elif candidates:
        click.echo(
            f"{Fore.BLUE}Glossary {glossary_id}: {approved} approved terms are used; "
            f"{candidates} candidate terms are not ('{approve_hint}' approves them).{Fore.RESET}"
        )
    elif verbose:
        click.echo(f"{Fore.BLUE}Glossary {glossary_id}: {approved} approved terms are used.{Fore.RESET}")
