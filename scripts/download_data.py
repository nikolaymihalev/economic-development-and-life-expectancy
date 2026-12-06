"""Download immutable source responses and record verifiable provenance.

Run without arguments to reuse checksum-verified files, or with --force to
explicitly refresh them. A failed refresh never replaces the previous dataset.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from zipfile import BadZipFile

import requests
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INDICATOR = "NY.GDP.PCAP.PP.KD"
LIFE_COLUMN = "Life expectancy - Sex: all - Age: 0 - Variant: estimates"
LIFE_LABELS = (LIFE_COLUMN, "Life expectancy at birth")
CLASSIFICATION_URL = (
    "https://datahelpdesk.worldbank.org/knowledgebase/articles/"
    "906519-world-bank-country-and-lending-groups"
)
API_URLS = {
    "gdp": f"https://api.worldbank.org/v2/country/all/indicator/{INDICATOR}"
    "?date=2000:2023&format=json&per_page=20000&source=2",
    "countries": "https://api.worldbank.org/v2/country?format=json&per_page=400",
    "indicator": f"https://api.worldbank.org/v2/indicator/{INDICATOR}"
    "?format=json&source=2&per_page=100",
}
FILE_SOURCES = {
    "life_expectancy": (
        "https://ourworldindata.org/grapher/life-expectancy-unwpp.csv",
        "united_nations/life-expectancy-unwpp.csv",
        "csv",
    ),
    "life_metadata": (
        "https://ourworldindata.org/grapher/life-expectancy-unwpp.metadata.json",
        "united_nations/life-expectancy-unwpp.metadata.json",
        "metadata",
    ),
    "life_source_metadata": (
        "https://api.ourworldindata.org/v1/indicators/950927.metadata.json",
        "united_nations/life-expectancy-unwpp.source-metadata.json",
        "source_metadata",
    ),
}


class AcquisitionError(ValueError):
    """A response or cached dataset does not satisfy its source contract."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def create_session() -> requests.Session:
    """Retry at most twice for connection/read failures and transient HTTP codes."""
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        status=2,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "AcademicDataCollection/1.0 (requests)"
    return session


def fetch(session: requests.Session, url: str) -> tuple[bytes, dict]:
    response = session.get(url, timeout=(10, 60))
    response.raise_for_status()
    if not response.content:
        raise AcquisitionError(f"Empty response from {url}")
    return response.content, {
        "requested_url": url,
        "resolved_url": response.url,
        "retrieved_at_utc": utc_now(),
        "content_type": response.headers.get("Content-Type", ""),
        "etag": response.headers.get("ETag"),
        "last_modified": response.headers.get("Last-Modified"),
    }


def atomic_write(path: Path, content: bytes) -> None:
    """Replace a file only after the complete payload is written and flushed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def decode_json(content: bytes) -> Any:
    try:
        return json.loads(content.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as error:
        raise AcquisitionError("Response is not valid UTF-8 JSON") from error


def validate_api(content: bytes, kind: str) -> tuple[dict, list]:
    payload = decode_json(content)
    if (
        not isinstance(payload, list)
        or len(payload) != 2
        or not isinstance(payload[0], dict)
        or not isinstance(payload[1], list)
    ):
        raise AcquisitionError(
            "Expected World Bank [pagination, records] response"
        )
    metadata, rows = payload
    try:
        page, pages, total, size = (
            int(metadata[key])
            for key in ("page", "pages", "total", "per_page")
        )
        if min(page, pages, total, size) < 1 or pages != math.ceil(
            total / size
        ):
            raise ValueError("Invalid pagination")
        if page > pages or len(rows) != min(size, total - (page - 1) * size):
            raise ValueError("Truncated page")
    except (KeyError, TypeError, ValueError) as error:
        raise AcquisitionError(
            "Invalid or incomplete API pagination"
        ) from error
    required = {
        "gdp": {
            "indicator",
            "country",
            "countryiso3code",
            "date",
            "value",
            "unit",
            "obs_status",
            "decimal",
        },
        "countries": {"id", "iso2Code", "name", "region", "incomeLevel"},
        "indicator": {
            "id",
            "name",
            "source",
            "sourceNote",
            "sourceOrganization",
        },
    }[kind]
    for row in rows:
        if not isinstance(row, dict) or not required <= row.keys():
            raise AcquisitionError(f"Unexpected {kind} record schema")
        if kind == "gdp":
            if (
                not isinstance(row["indicator"], dict)
                or not isinstance(row["country"], dict)
                or row["indicator"].get("id") != INDICATOR
                or not 2000 <= int(row["date"]) <= 2023
                or (
                    row["value"] is not None
                    and not isinstance(row["value"], (int, float))
                )
            ):
                raise AcquisitionError(
                    "Unexpected GDP indicator, year or value"
                )
        if kind == "indicator":
            if (
                row["id"] != INDICATOR
                or "constant 2021" not in row["name"]
                or "PPP" not in row["name"]
            ):
                raise AcquisitionError("GDP indicator definition changed")
    return metadata, rows


def validate_csv(content: bytes) -> None:
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        if (
            reader.fieldnames is None
            or reader.fieldnames[:3] != ["Entity", "Code", "Year"]
            or len(reader.fieldnames) != 4
            or reader.fieldnames[3] not in LIFE_LABELS
        ):
            raise AcquisitionError(
                f"Unexpected life expectancy columns: {reader.fieldnames}"
            )
        value_column = reader.fieldnames[3]
        count = 0
        for row in reader:
            if None in row or None in row.values() or not row["Entity"]:
                raise AcquisitionError("Malformed life expectancy row")
            year = int(row["Year"])
            if not 1950 <= year <= 2023:
                raise AcquisitionError(
                    "Unexpected estimate coverage; review source version"
                )
            if row[value_column]:
                value = float(row[value_column])
                if not math.isfinite(value) or value <= 0:
                    raise AcquisitionError("Invalid life expectancy value")
            count += 1
        if count == 0:
            raise AcquisitionError("Empty life expectancy CSV")
    except (UnicodeError, ValueError) as error:
        raise AcquisitionError(
            f"Invalid life expectancy CSV: {error}"
        ) from error


def validate_metadata(content: bytes) -> None:
    metadata = decode_json(content)
    if not isinstance(metadata, dict) or LIFE_COLUMN not in metadata.get(
        "columns", {}
    ):
        raise AcquisitionError(
            "Missing both-sexes birth estimates indicator metadata"
        )
    column = metadata["columns"][LIFE_COLUMN]
    if (
        "World Population Prospects (2024)"
        not in column.get("citationShort", "")
        or column.get("unit") != "years"
        or column.get("timespan") != "1950-2023"
    ):
        raise AcquisitionError(
            "UN WPP version, units or historical period changed"
        )


def validate_source_metadata(content: bytes) -> None:
    """Verify the linked indicator metadata and original publishing sources."""
    metadata = decode_json(content)
    if not isinstance(metadata, dict) or metadata.get("id") != 950927:
        raise AcquisitionError("Unexpected OWID indicator identity")
    origins = metadata.get("origins", [])
    if not origins or any(
        origin.get("producer") != "United Nations"
        or "World Population Prospects" not in origin.get("title", "")
        or "2024" not in origin.get("citationFull", "")
        for origin in origins
    ):
        raise AcquisitionError("UN WPP 2024 origins not verified")


def validate_workbook(content: bytes) -> None:
    try:
        workbook = load_workbook(
            io.BytesIO(content), read_only=True, data_only=True
        )
        try:
            if "Country Analytical History" not in workbook.sheetnames:
                raise AcquisitionError(
                    "Historical classification sheet missing"
                )
            text = " ".join(
                str(value)
                for row in workbook["Country Analytical History"].iter_rows(
                    max_row=12, values_only=True
                )
                for value in row
                if value is not None
            )
            if "1987" not in text or "2023" not in text:
                raise AcquisitionError(
                    "Historical workbook year headers changed"
                )
        finally:
            workbook.close()
    except (
        OSError,
        KeyError,
        ValueError,
        BadZipFile,
        InvalidFileException,
    ) as error:
        raise AcquisitionError(
            f"Invalid historical Excel workbook: {error}"
        ) from error


class HistoricalLinkParser(HTMLParser):
    """Find the historical workbook by its link label on the official page."""

    def __init__(self) -> None:
        super().__init__()
        self.href = None
        self.label = ""
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = ""

    def handle_data(self, data: str) -> None:
        if self.href:
            self.label += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.href:
            if "historical classification" in self.label.lower():
                self.links.append(urljoin(CLASSIFICATION_URL, self.href))
            self.href = None


def historical_url(content: bytes) -> str:
    parser = HistoricalLinkParser()
    parser.feed(content.decode("utf-8"))
    links = set(parser.links)
    if len(links) != 1:
        raise AcquisitionError(
            "Cannot uniquely locate official historical workbook link"
        )
    url = links.pop()
    parts = urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(
        ".worldbank.org"
    ):
        raise AcquisitionError(
            "Historical workbook link is outside World Bank HTTPS"
        )
    return url


def page_url(url: str, page: int) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query["page"] = str(page)
    return urlunsplit(parts._replace(query=urlencode(query)))


def acquire_api(
    session: requests.Session, kind: str
) -> list[tuple[str, bytes, dict]]:
    """Fetch and validate every page before committing any source response."""
    files = []
    expected = None
    count = 0
    page = 1
    while True:
        content, provenance = fetch(session, page_url(API_URLS[kind], page))
        metadata, rows = validate_api(content, kind)
        identity = (
            int(metadata["pages"]),
            int(metadata["total"]),
            int(metadata["per_page"]),
            metadata.get("lastupdated"),
        )
        if int(metadata["page"]) != page or (
            expected and identity != expected
        ):
            raise AcquisitionError("API pagination changed during download")
        expected = identity
        count += len(rows)
        files.append(
            (f"world_bank/{kind}.page-{page:03d}.json", content, provenance)
        )
        if page == expected[0]:
            break
        page += 1
    if count != expected[1]:
        raise AcquisitionError(
            "API total does not equal downloaded record count"
        )
    return files


def validator(kind: str) -> Callable[[bytes], Any]:
    if kind in API_URLS:
        return lambda content: validate_api(content, kind)
    return {
        "csv": validate_csv,
        "metadata": validate_metadata,
        "source_metadata": validate_source_metadata,
        "xlsx": validate_workbook,
        "html": historical_url,
    }[kind]


def existing_valid(entry: dict | None, raw: Path, kind: str) -> bool:
    """Untracked local files are never silently assigned a retrieval date."""
    if not entry or not entry.get("files"):
        return False
    count = 0
    expected = None
    try:
        for page, file in enumerate(entry["files"], 1):
            content = (raw / file["path"]).read_bytes()
            if (
                len(content) != file["size_bytes"]
                or sha256_bytes(content) != file["sha256"]
            ):
                return False
            validator(kind)(content)
            if kind in API_URLS:
                metadata, rows = validate_api(content, kind)
                identity = (
                    int(metadata["pages"]),
                    int(metadata["total"]),
                    int(metadata["per_page"]),
                    metadata.get("lastupdated"),
                )
                if int(metadata["page"]) != page or (
                    expected and identity != expected
                ):
                    return False
                expected = identity
                count += len(rows)
        if expected and (
            len(entry["files"]) != expected[0] or count != expected[1]
        ):
            return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def acquire_file(
    session: requests.Session, url: str, path: str, kind: str
) -> list:
    content, provenance = fetch(session, url)
    validator(kind)(content)
    return [(path, content, provenance)]


def persist_files(raw: Path, files: list) -> list[dict]:
    entries = []
    for name, content, provenance in files:
        atomic_write(raw / name, content)
        entries.append(
            {
                "path": name,
                "filename": Path(name).name,
                "size_bytes": len(content),
                "sha256": sha256_bytes(content),
                **provenance,
            }
        )
    return entries


def run_download(
    raw: Path = RAW,
    force: bool = False,
    session: requests.Session | None = None,
) -> dict:
    """Record each source outcome and keep working when another source fails."""
    manifest_path = raw / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {"schema_version": 1, "datasets": {}}
    )
    session = session or create_session()
    kinds = {
        **{key: key for key in API_URLS},
        "life_expectancy": "csv",
        "life_metadata": "metadata",
        "life_source_metadata": "source_metadata",
        "classification_page": "html",
        "income_history": "xlsx",
    }
    failures = []
    for name, kind in kinds.items():
        old = manifest["datasets"].get(name)
        valid = existing_valid(old, raw, kind)
        if valid and not force:
            print(f"REUSED {name}: validated schema and checksums")
            continue
        try:
            if name in API_URLS:
                files = acquire_api(session, name)
            elif name in FILE_SOURCES:
                files = acquire_file(session, *FILE_SOURCES[name])
            elif name == "classification_page":
                files = acquire_file(
                    session,
                    CLASSIFICATION_URL,
                    "world_bank/income_classification_source.html",
                    "html",
                )
            else:
                page_entry = manifest["datasets"].get("classification_page")
                if not existing_valid(page_entry, raw, "html"):
                    raise AcquisitionError(
                        "Official classification page unavailable"
                    )
                page = (raw / page_entry["files"][0]["path"]).read_bytes()
                files = acquire_file(
                    session,
                    historical_url(page),
                    "world_bank/historical_income_classification.xlsx",
                    "xlsx",
                )
            if not force:
                for filename, _, _ in files:
                    local = raw / filename
                    if local.exists():
                        try:
                            validator(kind)(local.read_bytes())
                        except (ValueError, OSError):
                            continue
                        raise AcquisitionError(
                            f"Preserving schema-valid file without matching manifest: {filename}; "
                            "review provenance and use --force to replace explicitly"
                        )
            entries = persist_files(raw, files)
            manifest["datasets"][name] = {
                "status": "downloaded",
                "files": entries,
            }
            print(
                f"DOWNLOADED {name}: {sum(f['size_bytes'] for f in entries):,} bytes"
            )
        except (
            requests.RequestException,
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ) as error:
            failures.append(name)
            manifest["datasets"][name] = {
                **(old or {}),
                "status": "refresh_failed_using_cache" if valid else "blocked",
                "last_error": f"{type(error).__name__}: {error}",
                "last_attempt_at_utc": utc_now(),
            }
            print(f"BLOCKED {name}: {error}", file=sys.stderr)
        manifest["last_run_at_utc"] = utc_now()
        atomic_write(
            manifest_path, (json.dumps(manifest, indent=2) + "\n").encode()
        )
    manifest["last_run_at_utc"] = utc_now()
    manifest["last_run_failures"] = failures
    atomic_write(
        manifest_path, (json.dumps(manifest, indent=2) + "\n").encode()
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true", help="Explicitly refresh source files"
    )
    args = parser.parse_args()
    try:
        manifest = run_download(force=args.force)
    except (OSError, ValueError) as error:
        print(f"Cannot read/write data manifest: {error}", file=sys.stderr)
        return 1
    if manifest["last_run_failures"]:
        print(
            "See docs/data_sources.md for verified manual acquisition instructions.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
