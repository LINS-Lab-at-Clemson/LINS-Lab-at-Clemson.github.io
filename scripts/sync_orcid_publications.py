#!/usr/bin/env python3
"""Create Hugo publication entries from the public works on an ORCID record."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import tomllib
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

if __name__ == "__main__" and not __package__:
    import publication_map
else:
    from scripts import publication_map


ORCID_API = "https://pub.orcid.org/v3.0"
ORCID_TOKEN_URL = "https://orcid.org/oauth/token"
CROSSREF_API = "https://api.crossref.org/works"
USER_AGENT = "LINS-Lab-publication-sync/1.0 (mailto:chungyl@clemson.edu)"
JOURNALS = tomllib.loads((Path(__file__).parents[1] / "data/reviewed_journals.toml").read_text())
REVIEWED_ISSNS = {issn for values in JOURNALS.values() for issn in values}


class TextExtractor(HTMLParser):
    BLOCK_TAGS = {"p", "div", "br", "abstract", "sec"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def request_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
) -> dict[str, Any]:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(
        url, data=data, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Request failed ({error.code}) for {url}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach {url}: {error.reason}") from error


def get_orcid_token() -> str:
    token = os.environ.get("ORCID_ACCESS_TOKEN", "").strip()
    if token:
        return token

    client_id = os.environ.get("ORCID_CLIENT_ID", "").strip()
    client_secret = os.environ.get("ORCID_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise RuntimeError(
            "Set ORCID_CLIENT_ID and ORCID_CLIENT_SECRET, or ORCID_ACCESS_TOKEN."
        )

    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
            "scope": "/read-public",
        }
    ).encode()
    payload = request_json(
        ORCID_TOKEN_URL,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=body,
    )
    token = str(payload.get("access_token", "")).strip()
    if not token:
        raise RuntimeError("ORCID did not return an access token.")
    return token


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    parser = TextExtractor()
    parser.feed(html.unescape(str(value)))
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def normalize_doi(value: str) -> str:
    value = urllib.parse.unquote(value).strip().lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    value = re.sub(r"^doi:\s*", "", value)
    return value.rstrip(" .")


def normalized_title(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def nested_value(data: dict[str, Any], *keys: str) -> str:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return ""
        current = current.get(key)
    return clean_text(current)


def external_id_value(data: dict[str, Any], kind: str) -> str:
    ids = data.get("external-ids") or {}
    for item in ids.get("external-id") or []:
        # A related DOI may refer to another version, not this work.
        if item.get("external-id-relationship") not in (None, "self"):
            continue
        if str(item.get("external-id-type", "")).lower() == kind.lower():
            return clean_text(item.get("external-id-value"))
    return ""


def select_work_summary(group: dict[str, Any]) -> dict[str, Any]:
    # An ORCID group may include a preprint and its version of record.
    summaries = [s for s in group.get("work-summary") or [] if s.get("type") == "journal-article"]
    if not summaries:
        return {}

    def display_index(item: dict[str, Any]) -> int:
        try:
            return int(item.get("display-index") or 0)
        except (TypeError, ValueError):
            return 0

    return max(summaries, key=lambda s: (bool(external_id_value(s, "doi")), display_index(s)))


def fetch_orcid_works(orcid_id: str, token: str) -> list[dict[str, Any]]:
    url = f"{ORCID_API}/{urllib.parse.quote(orcid_id)}/works"
    payload = request_json(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.orcid+json",
        },
    )
    works: list[dict[str, Any]] = []
    for group in payload.get("group") or []:
        summary = select_work_summary(group)
        if not summary:
            continue
        doi = external_id_value(summary, "doi")
        works.append(
            {
                "put_code": str(summary.get("put-code", "")),
                "type": summary["type"],
                "doi": normalize_doi(doi) if doi else "",
                "title": nested_value(summary, "title", "title", "value"),
                "journal": nested_value(summary, "journal-title", "value"),
                "year": nested_value(summary, "publication-date", "year", "value"),
            }
        )
    return works


def fetch_orcid_work_detail(
    orcid_id: str, put_code: str, token: str
) -> dict[str, Any]:
    url = f"{ORCID_API}/{urllib.parse.quote(orcid_id)}/work/{put_code}"
    return request_json(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.orcid+json",
        },
    )


def fetch_crossref(doi: str) -> dict[str, Any]:
    url = f"{CROSSREF_API}/{urllib.parse.quote(doi, safe='')}?mailto=chungyl@clemson.edu"
    try:
        return request_json(url).get("message") or {}
    except RuntimeError as error:
        print(f"Warning: Crossref lookup failed for {doi}: {error}", file=sys.stderr)
        return {}


def journal_issns(doi: str, record: dict[str, Any]) -> set[str]:
    """Require a journal version of record, not just a DOI or an ORCID label."""
    if record.get("type") != "journal-article" or normalize_doi(record.get("DOI") or "") != doi:
        return set()
    # A journal article may *have* an earlier preprint; never import the reverse.
    if (record.get("relation") or {}).get("is-preprint-of") or record.get("update-to"):
        return set()
    if record.get("subtype") in publication_map.NON_ARTICLES:
        return set()
    venue = clean_text((record.get("container-title") or [""])[0])
    title = clean_text((record.get("title") or [""])[0])
    if not venue or re.search(r"\b(?:preprints?|archive|repository|arxiv|ssrn|thesis|theses|dissertations?)\b", venue, re.I):
        return set()
    if not title or re.match(
        r"^(?:guest editorial|editorial|erratum|corrigendum|correction|retraction|retracted|withdrawn|"
        r"book review|letter to the editor|(?:publisher|author)(?:['’]s)? (?:note|correction)|expression of concern|"
        r"obituary|preface|meeting report|conference abstract|call for papers|preprint)\b", title, re.I
    ):
        return set()
    return {s.upper() for s in record.get("ISSN") or [] if re.fullmatch(r"\d{4}-\d{3}[\dxX]", s)}


def format_authors(authors: list[dict[str, Any]]) -> str:
    names: list[str] = []
    for author in authors:
        given = clean_text(author.get("given"))
        family = clean_text(author.get("family"))
        name = " ".join(part for part in (given, family) if part)
        if name:
            names.append(name)
    if len(names) > 1:
        return f"{', '.join(names[:-1])}, and {names[-1]}"
    return names[0] if names else ""


def orcid_authors(detail: dict[str, Any]) -> str:
    names: list[str] = []
    contributors = (detail.get("contributors") or {}).get("contributor") or []
    for contributor in contributors:
        name = nested_value(contributor, "credit-name", "value")
        if name:
            names.append(name)
    if len(names) > 1:
        return f"{', '.join(names[:-1])}, and {names[-1]}"
    return names[0] if names else ""


def crossref_year(record: dict[str, Any]) -> str:
    for field in ("published-print", "published-online", "published", "issued"):
        parts = (record.get(field) or {}).get("date-parts") or []
        if parts and parts[0]:
            return str(parts[0][0])
    return ""


def format_venue(record: dict[str, Any], fallback: str) -> str:
    container = clean_text((record.get("container-title") or [""])[0])
    volume = clean_text(record.get("volume"))
    issue = clean_text(record.get("issue"))
    locator = clean_text(record.get("page") or record.get("article-number"))
    volume_issue = volume + (f"({issue})" if issue else "")
    return ", ".join(part for part in (container or fallback, volume_issue, locator) if part)


def publication_metadata(
    work: dict[str, Any], detail: dict[str, Any], crossref: dict[str, Any]
) -> dict[str, Any]:
    title = clean_text((crossref.get("title") or [""])[0]) or work["title"]
    year_text = crossref_year(crossref) or work["year"]
    try:
        year = int(year_text)
    except (TypeError, ValueError):
        raise RuntimeError(f"Work has no usable year: {title or work['put_code']}")

    abstract = clean_text(crossref.get("abstract"))
    if not abstract:
        abstract = clean_text(detail.get("short-description"))

    return {
        "title": title or "Untitled publication",
        "year": year,
        "authors": format_authors(crossref.get("author") or []) or orcid_authors(detail),
        "venue": format_venue(crossref, work["journal"]),
        "doi": work["doi"],
        "abstract": abstract,
        "orcid_put_code": work["put_code"],
    }


def scan_existing(publications_dir: Path) -> tuple[set[str], set[str], set[str]]:
    dois: set[str] = set()
    put_codes: set[str] = set()
    titles: set[str] = set()
    for path in publications_dir.glob("*.md"):
        if path.name == "_index.md":
            continue
        text = path.read_text(encoding="utf-8")
        # An excluded preprint can share both title and ORCID put-code with
        # a later journal article. Deduplicate such records by DOI only.
        excluded = re.search(r"^peer_reviewed_journal\s*=\s*false\b", text, re.MULTILINE)
        doi_match = re.search(r'^doi\s*=\s*"([^"]+)"', text, re.MULTILINE)
        code_match = re.search(r'^orcid_put_code\s*=\s*"([^"]+)"', text, re.MULTILINE)
        title_match = re.search(r'^title\s*=\s*"((?:[^"\\]|\\.)*)"', text, re.MULTILINE)
        if doi_match:
            dois.add(normalize_doi(doi_match.group(1)))
        if excluded:
            continue
        if code_match:
            put_codes.add(code_match.group(1))
        if title_match:
            try:
                title = json.loads(f'"{title_match.group(1)}"')
            except json.JSONDecodeError:
                title = title_match.group(1)
            titles.add(normalized_title(title))
    return dois, put_codes, titles


def next_weight(publications_dir: Path, year: int) -> int:
    weights: list[int] = []
    for path in publications_dir.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        if re.search(rf"^year\s*=\s*{year}\s*$", text, re.MULTILINE):
            match = re.search(r"^weight\s*=\s*(\d+)\s*$", text, re.MULTILINE)
            if match:
                weights.append(int(match.group(1)))
    return (max(weights) if weights else 0) + 10


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return value[:72].rstrip("-") or "publication"


def output_path(publications_dir: Path, metadata: dict[str, Any]) -> Path:
    base = f"{metadata['year']}-{slugify(metadata['title'])}"
    candidate = publications_dir / f"{base}.md"
    if not candidate.exists():
        return candidate
    suffix_source = metadata["doi"] or metadata["orcid_put_code"]
    suffix = hashlib.sha1(suffix_source.encode()).hexdigest()[:8]
    return publications_dir / f"{base}-{suffix}.md"


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_publication(metadata: dict[str, Any], weight: int) -> str:
    lines = [
        "+++",
        f"title = {toml_string(metadata['title'])}",
        f"year = {metadata['year']}",
        f"weight = {weight}",
    ]
    lines.append("peer_reviewed_journal = " + ("true" if metadata.get("peer_reviewed_journal") else "false"))
    if not metadata.get("peer_reviewed_journal"):
        lines.append("draft = true")
    for field in ("authors", "venue", "doi", "abstract", "orcid_put_code"):
        if metadata[field]:
            lines.append(f"{field} = {toml_string(metadata[field])}")
    if metadata.get("studies"):
        lines.append(f"studies = {json.dumps(metadata['studies'])}")
    if metadata.get("locations"):
        lines.append("locations = [")
        for place in metadata["locations"]:
            lines.append("  { name = %s, latitude = %s, longitude = %s }," % (
                toml_string(place["name"]), place["latitude"], place["longitude"]))
        lines.append("]")
        lines.append('geocoded_by = "Open-Meteo / GeoNames"')
    for field in ("figure", "figure_caption", "figure_credit", "figure_source", "figure_license"):
        if metadata.get(field):
            lines.append(f"{field} = {toml_string(metadata[field])}")
    lines.extend(["generated_by = \"orcid-sync\"", "+++", ""])
    return "\n".join(lines)


def report_review(path: Path, metadata: dict[str, Any]) -> None:
    report = os.environ.get("PUBLICATION_REVIEW_FILE")
    if not report:
        return
    locations = [publication_map.AREAS[key]["name"] for key in metadata.get("studies", [])]
    locations.extend(place["name"] for place in metadata.get("locations", []))
    with Path(report).open("a", encoding="utf-8") as out:
        if not out.tell():
            out.write("ORCID import. Before merging, confirm journal peer review, authors, year, "
                      "abstract, study locations, figure and reuse rights. See developer_Readme.md.\n")
        out.write(f"\n### `{path.name}`\n\n")
        status = "known journal" if metadata["peer_reviewed_journal"] else "**DRAFT: verify this journal before listing**"
        out.write(f"- Journal: {status} (ISSN {', '.join(metadata['issns'])})\n")
        out.write(f"- Study area: {', '.join(locations) or '**Check location** (Other studies)'}\n")
        out.write(f"- Figure: {metadata.get('figure') or '**Add an approved figure** (year card)'}\n")
        out.write("- Abstract: " + ("included" if metadata["abstract"] else "**missing**") + "\n")


def sync(orcid_id: str, publications_dir: Path, dry_run: bool) -> int:
    token = get_orcid_token()
    works = fetch_orcid_works(orcid_id, token)
    existing_dois, existing_codes, existing_titles = scan_existing(publications_dir)
    created = 0

    for work in works:
        if work.get("type") != "journal-article" or not work["doi"]:
            continue
        if work["doi"] and work["doi"] in existing_dois:
            continue
        if work["put_code"] and work["put_code"] in existing_codes:
            continue
        if work["title"] and normalized_title(work["title"]) in existing_titles:
            continue

        crossref = fetch_crossref(work["doi"])
        issns = journal_issns(work["doi"], crossref)
        if not issns:
            print(f"Skip {work['doi']}: no confirmed journal article in Crossref.")
            continue
        detail = fetch_orcid_work_detail(orcid_id, work["put_code"], token)
        if detail.get("type", "journal-article") != "journal-article":
            print(f"Skip {work['doi']}: conflicting ORCID work type.")
            continue
        metadata = publication_metadata(work, detail, crossref)
        metadata["issns"] = sorted(issns)
        metadata["peer_reviewed_journal"] = bool(issns & REVIEWED_ISSNS)
        path = output_path(publications_dir, metadata)
        assets = publications_dir.parent.parent / "assets" / "publications"
        excluded_type = publication_map.enrich(metadata, path.stem, assets, dry_run)
        if excluded_type:
            print(f"Skip {work['doi']}: publisher classified it as {excluded_type}.")
            continue
        content = render_publication(
            metadata, next_weight(publications_dir, metadata["year"])
        )
        print(f"Create {path}: {metadata['title']}")
        if not dry_run:
            path.write_text(content, encoding="utf-8")
            report_review(path, metadata)
        created += 1
        existing_dois.add(metadata["doi"])
        existing_codes.add(metadata["orcid_put_code"])
        existing_titles.add(normalized_title(metadata["title"]))

    print(f"ORCID works checked: {len(works)}; entries created: {created}")
    return created


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--orcid",
        default=os.environ.get("ORCID_ID", "0000-0002-9464-4696"),
        help="ORCID iD to synchronize",
    )
    parser.add_argument(
        "--publications-dir",
        type=Path,
        default=Path("content/publications"),
    )
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        sync(args.orcid, args.publications_dir, args.dry_run)
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
