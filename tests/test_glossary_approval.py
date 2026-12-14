"""
Glossary term approval: push into a new or an existing glossary with or
without approval, `glossary approve`, `glossary status`, and the translate
pre-flight warning. Terms created through the API start as candidates and only
approved terms are used in translation.
"""

import re
from urllib.parse import urlparse

import pytest
import yaml
from click.testing import CliRunner

import algebras.services.glossary_service as glossary_service_module
from algebras.cli import cli
from algebras.config import Config
from algebras.services import glossary_check
from algebras.services.glossary_service import GlossaryApiError, GlossaryService

BASE = "https://platform.test"


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.ok = 200 <= status_code < 300
        self.reason = "error"
        self.text = str(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if not self.ok:
            import requests

            error = requests.exceptions.HTTPError(f"{self.status_code}")
            error.response = self
            raise error


class FakePlatform:
    """The glossary routes of the platform API, in memory."""

    def __init__(self):
        self.glossaries = {}
        self.terms = {}  # glossary id -> list of term dicts
        self.next_id = 0
        self.status_calls = []
        self.rate_limit_next = 0  # answer this many status PUTs with 429
        self.fail_status_for = set()
        self.bulk_supported = True  # False: a platform without PUT .../terms/status
        self.bulk_calls = []

    def _id(self, prefix):
        self.next_id += 1
        return f"{prefix}{self.next_id}"

    def add_glossary(self, name, languages, terms=()):
        gid = self._id("g")
        self.glossaries[gid] = {"id": gid, "name": name, "languages": [{"language": l} for l in languages]}
        self.terms[gid] = []
        for status, definitions in terms:
            self.terms[gid].append({"id": self._id("t"), "status": status, "definitions": definitions})
        return gid

    @staticmethod
    def ok(data, **extra):
        return FakeResponse(200, {"status": "ok", "data": data, **extra})

    @staticmethod
    def error(code, message):
        return FakeResponse(code, {"status": "error", "error": {"message": message}})

    def handle(self, method, url, params=None, json=None, **_):
        path = urlparse(url).path.replace("/api/v1/translation/glossaries", "", 1)
        params = params or {}
        if method == "POST" and path == "":
            gid = self.add_glossary(json["name"], json["languages"])
            return self.ok(self.glossaries[gid])
        m = re.fullmatch(r"/(\w+)", path)
        if m:
            gid = m.group(1)
            if gid not in self.glossaries:
                return self.error(404, "Glossary not found")
            if method == "GET":
                return self.ok(self.glossaries[gid])
            if method == "PUT":
                self.glossaries[gid]["languages"] = [{"language": l} for l in json["languages"]]
                return self.ok(self.glossaries[gid])
        m = re.fullmatch(r"/(\w+)/terms/bulk", path)
        if m and method == "POST":
            created = []
            for term in json["terms"]:
                new = {"id": self._id("t"), "status": "candidate", "definitions": term["definitions"]}
                self.terms[m.group(1)].append(new)
                created.append(new)
            return self.ok(created)
        m = re.fullmatch(r"/(\w+)/terms", path)
        if m and method == "GET":
            items = [t for t in self.terms[m.group(1)] if not params.get("status") or t["status"] == params["status"]]
            page, limit = int(params.get("page", 1)), int(params.get("limit", 50))
            total = len(items)
            # The real API nests the page: {"data": {"data": [...], "pagination": {...}}}.
            return self.ok(
                {
                    "data": items[(page - 1) * limit : page * limit],
                    "pagination": {"page": page, "limit": limit, "total": total, "totalPages": -(-total // limit)},
                }
            )
        m = re.fullmatch(r"/(\w+)/terms/status", path)
        if m and method == "PUT":
            if not self.bulk_supported:
                # The path reaches the single-term route, which refuses a status field.
                return self.error(400, "status can't be set here")
            self.bulk_calls.append(list(json["termIds"]))
            if self.rate_limit_next:
                self.rate_limit_next -= 1
                return self.error(429, "Too many requests")
            if not 1 <= len(json["termIds"]) <= 500:
                return self.error(400, "1-500 term ids")
            by_id = {t["id"]: t for t in self.terms[m.group(1)]}
            updated = unchanged = 0
            not_found = []
            for term_id in dict.fromkeys(json["termIds"]):
                term = by_id.get(term_id)
                if term is None or term_id in self.fail_status_for:
                    not_found.append(term_id)
                elif term["status"] == json["status"]:
                    unchanged += 1
                else:
                    term["status"] = json["status"]
                    updated += 1
            return self.ok({"updated": updated, "unchanged": unchanged, "notFound": not_found})
        m = re.fullmatch(r"/(\w+)/terms/(\w+)/status", path)
        if m and method == "PUT":
            self.status_calls.append(m.group(2))
            if self.rate_limit_next:
                self.rate_limit_next -= 1
                return self.error(429, "Too many requests")
            if m.group(2) in self.fail_status_for:
                return self.error(404, "Term not found")
            for term in self.terms[m.group(1)]:
                if term["id"] == m.group(2):
                    term["status"] = json["status"]
                    return self.ok(term)
            return self.error(404, "Term not found")
        raise AssertionError(f"unexpected request {method} {url}")


@pytest.fixture
def platform(monkeypatch):
    fake = FakePlatform()
    import requests

    monkeypatch.setattr(requests, "request", lambda method, url, **kw: fake.handle(method, url, **kw))
    monkeypatch.setattr(requests, "post", lambda url, **kw: fake.handle("POST", url, **kw))
    monkeypatch.setattr(requests, "get", lambda url, **kw: fake.handle("GET", url, **kw))
    monkeypatch.setattr(requests, "put", lambda url, **kw: fake.handle("PUT", url, **kw))
    monkeypatch.setattr(glossary_service_module.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("ALGEBRAS_API_KEY", "sk-test")
    monkeypatch.setenv("ALGEBRAS_BASE_URL", BASE)
    return fake


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".algebras.config").write_text(
        yaml.safe_dump({"languages": ["en", "ru"], "api": {"provider": "algebras-ai"}})
    )
    (tmp_path / "terms.csv").write_text(
        "Record ID,en,ru\n1,contractor,исполнитель\n2,Amount on hold,Заморожено\n3,Invoice,Счёт\n",
        encoding="utf-8",
    )
    return tmp_path


def defs(en, ru):
    return [{"language": "en", "term": en, "definition": en}, {"language": "ru", "term": ru, "definition": ru}]


def statuses(platform, gid):
    return {t["definitions"][0]["term"]: t["status"] for t in platform.terms[gid]}


def run(*args, input=None):
    return CliRunner().invoke(cli, list(args), input=input)


# --- push --------------------------------------------------------------------


def test_push_new_glossary_with_approve(platform, project):
    result = run("glossary", "push", "terms.csv", "--name", "Product", "--approve")
    assert result.exit_code == 0, result.output
    (gid,) = platform.glossaries
    assert set(statuses(platform, gid).values()) == {"approved"}
    assert "Approved 3 terms" in result.output


def test_push_new_glossary_no_approve_keeps_candidates_and_says_how_to_approve(platform, project):
    result = run("glossary", "push", "terms.csv", "--name", "Product", "--no-approve")
    assert result.exit_code == 0, result.output
    (gid,) = platform.glossaries
    assert set(statuses(platform, gid).values()) == {"candidate"}
    assert f"algebras glossary approve {gid} --all" in result.output
    assert platform.status_calls == []


def test_push_without_flag_and_without_terminal_keeps_candidates(platform, project):
    # CliRunner's stdin is not a terminal: no prompt, nothing approved.
    result = run("glossary", "push", "terms.csv", "--name", "Product")
    assert result.exit_code == 0, result.output
    (gid,) = platform.glossaries
    assert set(statuses(platform, gid).values()) == {"candidate"}
    assert "not used in translation until approved" in result.output


def test_push_asks_in_a_terminal(platform, project, monkeypatch):
    import algebras.commands.glossary_push_command as push_command

    monkeypatch.setattr(push_command, "_interactive", lambda: True)
    result = run("glossary", "push", "terms.csv", "--name", "Product", input="y\n")
    assert result.exit_code == 0, result.output
    (gid,) = platform.glossaries
    assert set(statuses(platform, gid).values()) == {"approved"}


def test_push_needs_exactly_one_of_name_and_glossary_id(platform, project):
    assert run("glossary", "push", "terms.csv").exit_code == 1
    gid = platform.add_glossary("Existing", ["en", "ru"])
    assert run("glossary", "push", "terms.csv", "--name", "X", "--glossary-id", gid).exit_code == 1
    assert platform.terms[gid] == []


def test_push_into_existing_glossary_skips_known_terms_and_approves_the_files_terms(platform, project):
    gid = platform.add_glossary(
        "Existing",
        ["en", "ru"],
        terms=[
            ("candidate", defs("contractor", "исполнитель")),  # in the file: approved, not duplicated
            ("approved", defs("Invoice", "Счёт")),  # in the file, already approved
            ("candidate", defs("Payout", "Выплата")),  # not in the file: left alone
            ("not_a_term", defs("Amount", "Сумма")),  # not in the file
        ],
    )
    result = run("glossary", "push", "terms.csv", "--glossary-id", gid, "--approve")
    assert result.exit_code == 0, result.output
    assert len(platform.glossaries) == 1
    assert statuses(platform, gid) == {
        "contractor": "approved",
        "Invoice": "approved",
        "Payout": "candidate",
        "Amount": "not_a_term",
        "Amount on hold": "approved",
    }
    assert "Skipping 2 terms the glossary already has" in result.output


def test_push_into_existing_glossary_without_approve(platform, project):
    gid = platform.add_glossary("Existing", ["en", "ru"], terms=[("candidate", defs("contractor", "исполнитель"))])
    result = run("glossary", "push", "terms.csv", "--glossary-id", gid, "--no-approve")
    assert result.exit_code == 0, result.output
    assert sorted(statuses(platform, gid)) == ["Amount on hold", "Invoice", "contractor"]
    assert set(statuses(platform, gid).values()) == {"candidate"}


def test_push_into_existing_glossary_adds_missing_languages(platform, project):
    gid = platform.add_glossary("Existing", ["en", "de"])
    result = run("glossary", "push", "terms.csv", "--glossary-id", gid, "--no-approve")
    assert result.exit_code == 0, result.output
    assert [l["language"] for l in platform.glossaries[gid]["languages"]] == ["en", "de", "ru"]


def test_push_into_unknown_glossary_fails(platform, project):
    result = run("glossary", "push", "terms.csv", "--glossary-id", "nope", "--approve")
    assert result.exit_code == 1
    assert "Glossary not found" in result.output


def test_repushing_the_same_file_with_approve_approves_the_earlier_candidates(platform, project):
    assert run("glossary", "push", "terms.csv", "--name", "Product", "--no-approve").exit_code == 0
    (gid,) = platform.glossaries
    result = run("glossary", "push", "terms.csv", "--glossary-id", gid, "--approve")
    assert result.exit_code == 0, result.output
    assert len(platform.terms[gid]) == 3
    assert set(statuses(platform, gid).values()) == {"approved"}


# --- approve / status --------------------------------------------------------


def test_approve_all_uses_bulk_requests(platform, project):
    gid = platform.add_glossary(
        "G", ["en", "ru"], terms=[("candidate", defs(f"term{i}", f"термин{i}")) for i in range(1100)]
    )
    result = run("glossary", "approve", gid, "--all")
    assert result.exit_code == 0, result.output
    assert set(statuses(platform, gid).values()) == {"approved"}
    assert [len(call) for call in platform.bulk_calls] == [500, 500, 100]
    assert platform.status_calls == []


def test_approve_falls_back_to_one_request_per_term_on_an_older_platform(platform, project):
    platform.bulk_supported = False
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("candidate", defs(f"t{i}", f"т{i}")) for i in range(30)])
    result = run("glossary", "approve", gid, "--all")
    assert result.exit_code == 0, result.output
    assert set(statuses(platform, gid).values()) == {"approved"}
    assert len(platform.status_calls) == 30
    assert "no bulk status endpoint" in result.output


def test_push_approve_uses_one_bulk_request(platform, project):
    result = run("glossary", "push", "terms.csv", "--name", "Product", "--approve")
    assert result.exit_code == 0, result.output
    assert [len(call) for call in platform.bulk_calls] == [3]


def test_approve_all_candidates(platform, project):
    gid = platform.add_glossary(
        "G",
        ["en", "ru"],
        terms=[("candidate", defs(f"term{i}", f"термин{i}")) for i in range(230)] + [("not_a_term", defs("x", "x"))],
    )
    result = run("glossary", "approve", gid, "--all")
    assert result.exit_code == 0, result.output
    values = list(statuses(platform, gid).values())
    assert values.count("approved") == 230 and values.count("not_a_term") == 1
    assert "Approved 230 terms" in result.output


def test_approve_specific_terms(platform, project):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("candidate", defs("a", "а")), ("candidate", defs("b", "б"))])
    first = platform.terms[gid][0]["id"]
    result = run("glossary", "approve", gid, "--term-id", first)
    assert result.exit_code == 0, result.output
    assert statuses(platform, gid) == {"a": "approved", "b": "candidate"}


def test_approve_needs_all_or_term_ids(platform, project):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("candidate", defs("a", "а"))])
    assert run("glossary", "approve", gid).exit_code == 1
    assert run("glossary", "approve", gid, "--all", "--term-id", "t1").exit_code == 1
    assert platform.status_calls == []


def test_approve_reports_failures_with_exit_code(platform, project):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("candidate", defs("a", "а")), ("candidate", defs("b", "б"))])
    platform.fail_status_for.add(platform.terms[gid][0]["id"])
    result = run("glossary", "approve", gid, "--all")
    assert result.exit_code == 1
    assert "1 terms could not be approved" in result.output
    assert statuses(platform, gid)["b"] == "approved"


def test_status_counts(platform, project):
    gid = platform.add_glossary(
        "G",
        ["en", "ru"],
        terms=[("approved", defs("a", "а")), ("candidate", defs("b", "б")), ("candidate", defs("c", "в"))],
    )
    result = run("glossary", "status", gid)
    assert result.exit_code == 0, result.output
    assert "Approved (used in translation): 1" in result.output
    assert "Candidates (not used until approved): 2" in result.output
    assert f"algebras glossary approve {gid} --all" in result.output


# --- service -----------------------------------------------------------------


def _service():
    return GlossaryService(Config(), debug=False)


def test_set_term_status_retries_when_rate_limited(platform, project):
    gid = platform.add_glossary("G", ["en"], terms=[("candidate", defs("a", "а"))])
    term_id = platform.terms[gid][0]["id"]
    platform.rate_limit_next = 3
    waits = []
    _service().set_term_status(gid, term_id, "approved", sleep=waits.append)
    assert waits == [5, 10, 20]
    assert platform.terms[gid][0]["status"] == "approved"


def test_bulk_status_retries_when_rate_limited(platform, project):
    gid = platform.add_glossary("G", ["en"], terms=[("candidate", defs("a", "а")), ("candidate", defs("b", "б"))])
    platform.rate_limit_next = 2
    waits = []
    approved, failed = _service().approve_terms(gid, [t["id"] for t in platform.terms[gid]], sleep=waits.append)
    assert (approved, failed, waits) == (2, [], [5, 10])


def test_set_term_status_gives_up_after_the_last_wait(platform, project):
    gid = platform.add_glossary("G", ["en"], terms=[("candidate", defs("a", "а"))])
    platform.rate_limit_next = 100
    with pytest.raises(GlossaryApiError) as error:
        _service().set_term_status(gid, platform.terms[gid][0]["id"], "approved", sleep=lambda s: None)
    assert error.value.status_code == 429


# --- translate pre-flight ----------------------------------------------------


@pytest.fixture
def fresh_check():
    glossary_check.reset_checked()
    yield
    glossary_check.reset_checked()


def _check_output(capsys, gid):
    glossary_check.check_glossary(Config(), gid)
    return capsys.readouterr().out


def test_check_warns_when_only_candidates(platform, project, fresh_check, capsys):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("candidate", defs("a", "а"))])
    out = _check_output(capsys, gid)
    assert "has no approved terms, so it is not applied" in out
    assert f"algebras glossary approve {gid} --all" in out


def test_check_mentions_left_out_candidates(platform, project, fresh_check, capsys):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("approved", defs("a", "а")), ("candidate", defs("b", "б"))])
    out = _check_output(capsys, gid)
    assert "1 approved terms are used; 1 candidate terms are not" in out


def test_check_is_quiet_when_all_approved_and_runs_once(platform, project, fresh_check, capsys):
    gid = platform.add_glossary("G", ["en", "ru"], terms=[("approved", defs("a", "а"))])
    assert _check_output(capsys, gid) == ""
    platform.terms[gid][0]["status"] = "candidate"
    assert _check_output(capsys, gid) == ""  # checked once per run


def test_check_reports_errors_without_failing(platform, project, fresh_check, capsys):
    out = _check_output(capsys, "missing")
    assert "Could not check glossary missing" in out


def test_check_skips_without_glossary(platform, project, fresh_check, capsys):
    assert _check_output(capsys, "") == ""
