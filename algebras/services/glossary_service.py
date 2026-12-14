"""
Glossary service for managing glossaries via Algebras AI API
"""

import os
import time
import requests
import click
import json
from colorama import Fore
from typing import Callable, Dict, Iterable, Iterator, List, Any, Optional, Tuple
from algebras.services.project_header import project_headers

# Term review statuses, as the platform API spells them. Only approved terms
# are used in translation; terms created through the API start as candidates.
TERM_STATUSES = ("approved", "candidate", "not_a_term")

# The API pages term lists at most 100 items per request.
TERMS_PAGE_LIMIT = 100

# Waits (seconds) after a 429 before retrying a status change. The API allows
# a limited number of write requests per minute per organization, shared with
# translation requests, so status changes back off when told.
RATE_LIMIT_WAITS = (5, 10, 20, 30, 60, 60, 60, 60)

# Term ids per bulk status request (PUT .../terms/status accepts up to 500).
BULK_STATUS_LIMIT = 500

# A platform without the bulk status route answers PUT .../terms/status with
# one of these (the path reaches the single-term route), so the CLI falls back
# to one request per term.
BULK_UNSUPPORTED_STATUSES = (400, 404, 405)


class PayloadTooLargeError(Exception):
    """Raised when request payload exceeds size limit."""
    pass


class GlossaryApiError(Exception):
    """A glossary API request failed; ``status_code`` is the HTTP status, if any."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class GlossaryService:
    """Service for managing glossaries through the Algebras AI API."""
    
    def __init__(self, config, debug: bool = False):
        """Initialize the glossary service with configuration."""
        self.config = config
        self.debug = debug
    
    def _get_api_key(self) -> str:
        """Get the API key from environment variables."""
        api_key = os.environ.get("ALGEBRAS_API_KEY")
        if not api_key:
            raise ValueError("Algebras API key not found. Set the ALGEBRAS_API_KEY environment variable.")
        return api_key
    
    def _get_headers(self) -> Dict[str, str]:
        """Get headers for API requests."""
        return {
            "accept": "application/json",
            "Content-Type": "application/json",
            "X-Api-Key": self._get_api_key(),
            **project_headers(),
        }
    
    def create_glossary(self, name: str, languages: List[str]) -> Dict[str, Any]:
        """
        Create a new glossary with the specified name and languages.
        
        Args:
            name: Name of the glossary
            languages: List of language codes
            
        Returns:
            Dictionary containing the created glossary data
            
        Raises:
            ValueError: If API key is not set
            requests.RequestException: If API request fails
        """
        base_url = self.config.get_base_url()
        url = f"{base_url}/api/v1/translation/glossaries"
        
        data = {
            "name": name,
            "languages": languages
        }
        
        if self.debug:
            click.echo(f"{Fore.CYAN}[DEBUG] POST {url}{Fore.RESET}")
            click.echo(f"{Fore.CYAN}[DEBUG] Request body: {json.dumps(data, indent=2)}{Fore.RESET}")
        
        try:
            response = requests.post(url, headers=self._get_headers(), json=data)
            if self.debug:
                try:
                    click.echo(f"{Fore.CYAN}[DEBUG] Response {response.status_code}: {response.text[:2000]}{Fore.RESET}")
                except Exception:
                    pass
            response.raise_for_status()
            
            result = response.json()
            if result.get("status") == "ok" and "data" in result:
                return result["data"]
            else:
                raise requests.RequestException(f"API returned error: {result.get('error', 'Unknown error')}")
                
        except requests.exceptions.RequestException as e:
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_data = e.response.json()
                    error_msg = error_data.get('error', {}).get('message', str(e))
                except:
                    error_msg = str(e)
                finally:
                    if self.debug:
                        try:
                            click.echo(f"{Fore.CYAN}[DEBUG] Error response {e.response.status_code}: {e.response.text[:2000]}{Fore.RESET}")
                        except Exception:
                            pass
            else:
                error_msg = str(e)
            raise requests.RequestException(f"Failed to create glossary: {error_msg}")
    
    def add_terms_bulk(self, glossary_id: str, terms: List[Dict[str, Any]], debug: bool = False) -> Dict[str, Any]:
        """
        Add multiple terms to a glossary in bulk.
        
        Args:
            glossary_id: ID of the glossary to add terms to
            terms: List of term dictionaries with definitions
            
        Returns:
            Dictionary containing the result with status, successful terms, and failed terms:
            {
                "status": "ok" | "partial_success",
                "successful": List of created term data,
                "failed": List of failed term data with error details,
                "successCount": int,
                "failedCount": int
            }
            
        Raises:
            ValueError: If API key is not set
            requests.RequestException: If API request fails
            PayloadTooLargeError: If request payload exceeds 500KB limit
        """
        base_url = self.config.get_base_url()
        url = f"{base_url}/api/v1/translation/glossaries/{glossary_id}/terms/bulk"
        
        data = {
            "terms": terms
        }
        
        # Calculate request size
        payload_size = len(json.dumps(data).encode('utf-8'))
        
        # Check if payload exceeds 500KB
        if payload_size > 512000:  # 500KB in bytes
            raise PayloadTooLargeError(f"Request size ({payload_size} bytes) exceeds 500KB limit")
        
        # Use debug flag from parameter or instance variable
        should_debug = debug or self.debug
        
        if should_debug:
            click.echo(f"{Fore.CYAN}[DEBUG] POST {url}{Fore.RESET}")
            click.echo(f"{Fore.CYAN}[DEBUG] Payload size: {payload_size} bytes ({payload_size / 1024:.2f} KB){Fore.RESET}")
            click.echo(f"{Fore.CYAN}[DEBUG] Number of terms: {len(terms)}{Fore.RESET}")
            # Log first few terms as a sample (don't log all terms as it can be too verbose)
            if len(terms) > 0:
                sample_terms = terms[:3] if len(terms) > 3 else terms
                click.echo(f"{Fore.CYAN}[DEBUG] Sample terms (first {len(sample_terms)}): {json.dumps(sample_terms, indent=2)}{Fore.RESET}")
        
        try:
            response = requests.post(url, headers=self._get_headers(), json=data)
            if should_debug:
                try:
                    click.echo(f"{Fore.CYAN}[DEBUG] Response {response.status_code}: {response.text[:2000]}{Fore.RESET}")
                except Exception:
                    pass
            response.raise_for_status()
            
            result = response.json()
            status = result.get("status")
            
            if status == "ok":
                # All terms created successfully
                return {
                    "status": "ok",
                    "successful": result.get("data", []),
                    "failed": [],
                    "successCount": len(result.get("data", [])),
                    "failedCount": 0
                }
            elif status == "partial_success":
                # Some terms created, some failed
                data = result.get("data", {})
                return {
                    "status": "partial_success",
                    "successful": data.get("successful", []),
                    "failed": data.get("failed", []),
                    "successCount": data.get("successCount", 0),
                    "failedCount": data.get("failedCount", 0)
                }
            else:
                raise requests.RequestException(f"API returned error: {result.get('error', 'Unknown error')}")
                
        except requests.exceptions.RequestException as e:
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_data = e.response.json()
                    error_msg = error_data.get('error', {}).get('message', str(e))
                    # Try to get more detailed error information
                    if 'details' in error_data.get('error', {}):
                        error_msg += f" Details: {error_data['error']['details']}"
                    if 'validation_errors' in error_data:
                        error_msg += f" Validation errors: {error_data['validation_errors']}"
                except:
                    error_msg = str(e)
                    # Try to get response text for more details
                    try:
                        if hasattr(e, 'response') and e.response is not None:
                            error_msg += f" Response: {e.response.text[:500]}"
                    except:
                        pass
                finally:
                    if should_debug:
                        try:
                            click.echo(f"{Fore.CYAN}[DEBUG] Error response {e.response.status_code}: {e.response.text[:2000]}{Fore.RESET}")
                        except Exception:
                            pass
            else:
                error_msg = str(e)
            raise requests.RequestException(f"Failed to add terms to glossary: {error_msg}")
    
    def get_glossary(self, glossary_id: str) -> Dict[str, Any]:
        """
        Get a glossary by ID.
        
        Args:
            glossary_id: ID of the glossary to retrieve
            
        Returns:
            Dictionary containing the glossary data
            
        Raises:
            ValueError: If API key is not set
            requests.RequestException: If API request fails
        """
        base_url = self.config.get_base_url()
        url = f"{base_url}/api/v1/translation/glossaries/{glossary_id}"
        
        if self.debug:
            click.echo(f"{Fore.CYAN}[DEBUG] GET {url}{Fore.RESET}")
        
        try:
            response = requests.get(url, headers=self._get_headers())
            response.raise_for_status()
            
            result = response.json()
            if result.get("status") == "ok" and "data" in result:
                return result["data"]
            else:
                raise requests.RequestException(f"API returned error: {result.get('error', 'Unknown error')}")
                
        except requests.exceptions.RequestException as e:
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_data = e.response.json()
                    error_msg = error_data.get('error', {}).get('message', str(e))
                except:
                    error_msg = str(e)
            else:
                error_msg = str(e)
            raise requests.RequestException(f"Failed to get glossary: {error_msg}")

    # --- terms and their review status --------------------------------------

    def _request(self, method: str, path: str, *, params=None, json_body=None, what: str) -> Dict[str, Any]:
        """One API call to ``/api/v1/translation/glossaries{path}``. Returns the
        parsed JSON body; raises GlossaryApiError with the API's message."""
        url = f"{self.config.get_base_url()}/api/v1/translation/glossaries{path}"
        if self.debug:
            click.echo(f"{Fore.CYAN}[DEBUG] {method} {url} {params or ''}{Fore.RESET}")
        try:
            response = requests.request(
                method, url, headers=self._get_headers(), params=params, json=json_body, timeout=60
            )
        except requests.exceptions.RequestException as e:
            raise GlossaryApiError(f"Failed to {what}: {e}") from e
        if self.debug:
            click.echo(f"{Fore.CYAN}[DEBUG] Response {response.status_code}: {response.text[:2000]}{Fore.RESET}")
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not response.ok or body.get("status") != "ok":
            error = body.get("error") if isinstance(body, dict) else None
            message = error.get("message") if isinstance(error, dict) else None
            raise GlossaryApiError(
                f"Failed to {what}: {message or response.reason or response.status_code}",
                status_code=response.status_code,
            )
        return body

    def list_terms(
        self, glossary_id: str, status: Optional[str] = None, page: int = 1, limit: int = TERMS_PAGE_LIMIT
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """One page of a glossary's terms, optionally only those with ``status``.
        Returns (terms, pagination) where pagination has page, limit, total, totalPages."""
        params = {"page": page, "limit": limit}
        if status:
            params["status"] = status
        body = self._request("GET", f"/{glossary_id}/terms", params=params, what="list glossary terms")
        # The API answers {"data": {"data": [...terms], "pagination": {...}}}.
        data = body.get("data")
        if isinstance(data, dict):
            return data.get("data") or [], data.get("pagination") or body.get("pagination") or {}
        return data or [], body.get("pagination") or {}

    def iter_terms(self, glossary_id: str, status: Optional[str] = None) -> Iterator[Dict[str, Any]]:
        """Every term of the glossary (with ``status``: only those), page by page."""
        page = 1
        while True:
            terms, pagination = self.list_terms(glossary_id, status=status, page=page)
            yield from terms
            if not terms or page >= int(pagination.get("totalPages") or 0):
                return
            page += 1

    def count_terms(self, glossary_id: str, status: Optional[str] = None) -> int:
        """How many terms the glossary has (with ``status``: only those)."""
        _, pagination = self.list_terms(glossary_id, status=status, page=1, limit=1)
        return int(pagination.get("total") or 0)

    def status_counts(self, glossary_id: str) -> Dict[str, int]:
        """Term counts per review status: {"approved": n, "candidate": n, "not_a_term": n}."""
        return {status: self.count_terms(glossary_id, status) for status in TERM_STATUSES}

    def _retry_rate_limited(self, call: Callable[[], Dict[str, Any]], sleep: Callable[[float], None]) -> Dict[str, Any]:
        """Run ``call``, waiting and retrying while the API answers 429."""
        for wait in RATE_LIMIT_WAITS + (None,):
            try:
                return call()
            except GlossaryApiError as e:
                if e.status_code != 429 or wait is None:
                    raise
                if self.debug:
                    click.echo(f"{Fore.CYAN}[DEBUG] Rate limited; retrying in {wait}s{Fore.RESET}")
                sleep(wait)
        raise AssertionError("unreachable")

    def set_term_status(
        self, glossary_id: str, term_id: str, status: str, sleep: Callable[[float], None] = time.sleep
    ) -> Dict[str, Any]:
        """Set one term's review status. Waits and retries when rate limited (429)."""
        body = self._retry_rate_limited(
            lambda: self._request(
                "PUT",
                f"/{glossary_id}/terms/{term_id}/status",
                json_body={"status": status},
                what=f"set term {term_id} to {status}",
            ),
            sleep,
        )
        return body.get("data") or {}

    def set_terms_status(
        self, glossary_id: str, term_ids: List[str], status: str, sleep: Callable[[float], None] = time.sleep
    ) -> Dict[str, Any]:
        """Set the review status of up to BULK_STATUS_LIMIT terms in one request.
        Returns {"updated", "unchanged", "notFound"}. Retries when rate limited."""
        body = self._retry_rate_limited(
            lambda: self._request(
                "PUT",
                f"/{glossary_id}/terms/status",
                json_body={"status": status, "termIds": term_ids},
                what=f"set {len(term_ids)} terms to {status}",
            ),
            sleep,
        )
        return body.get("data") or {}

    def approve_terms(
        self,
        glossary_id: str,
        term_ids: Iterable[str],
        on_progress: Optional[Callable[[int, int], None]] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> Tuple[int, List[Tuple[str, str]]]:
        """Approve the terms, BULK_STATUS_LIMIT per request. Returns (approved
        count, including terms that already were, [(term_id, error)] for the
        ones that failed). ``on_progress(done, total)`` is called as terms are
        done. Falls back to one request per term when the platform has no bulk
        status route."""
        ids = list(dict.fromkeys(term_ids))
        approved = 0
        failed: List[Tuple[str, str]] = []
        done = 0
        bulk = True

        def advance(count: int) -> None:
            nonlocal done
            done += count
            if on_progress:
                on_progress(done, len(ids))

        for start in range(0, len(ids), BULK_STATUS_LIMIT):
            chunk = ids[start : start + BULK_STATUS_LIMIT]
            if bulk:
                try:
                    result = self.set_terms_status(glossary_id, chunk, "approved", sleep=sleep)
                    not_found = list(result.get("notFound") or [])
                    approved += len(chunk) - len(not_found)
                    failed.extend((term_id, "not a term of this glossary") for term_id in not_found)
                    advance(len(chunk))
                    continue
                except GlossaryApiError as e:
                    if start == 0 and e.status_code in BULK_UNSUPPORTED_STATUSES:
                        bulk = False
                        click.echo(
                            f"{Fore.YELLOW}The platform has no bulk status endpoint; approving one term per "
                            f"request within the API rate limit (this may take a few minutes).{Fore.RESET}"
                        )
                    else:
                        failed.extend((term_id, str(e)) for term_id in chunk)
                        advance(len(chunk))
                        continue
            for term_id in chunk:
                try:
                    self.set_term_status(glossary_id, term_id, "approved", sleep=sleep)
                    approved += 1
                except (GlossaryApiError, ValueError) as e:
                    failed.append((term_id, str(e)))
                advance(1)
        return approved, failed

    def update_glossary_languages(self, glossary_id: str, languages: List[str]) -> Dict[str, Any]:
        """Set the glossary's language list (languages left out are removed, so
        pass the full list)."""
        body = self._request(
            "PUT", f"/{glossary_id}", json_body={"languages": languages}, what="update glossary languages"
        )
        return body.get("data") or {}
