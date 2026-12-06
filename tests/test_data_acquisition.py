"""Network-independent tests for source integrity and failure behavior.

Small synthetic responses below are labeled test fixtures, never project data.
"""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from scripts import download_data as acquisition


def encoded(value):
    return json.dumps(value).encode()


def gdp_row(year="2023", value=1000):
    return {
        "country": {"id": "BG", "value": "Bulgaria"},
        "countryiso3code": "BGR",
        "date": year,
        "value": value,
        "indicator": {"id": acquisition.INDICATOR, "value": "Test fixture"},
        "unit": "",
        "obs_status": "",
        "decimal": 1,
    }


def api_page(page=1, pages=1, total=1, rows=None):
    return encoded(
        [
            {"page": page, "pages": pages, "per_page": 1, "total": total},
            rows if rows is not None else [gdp_row()],
        ]
    )


def response(content=b"example", status=200, url="https://example.test/data"):
    result = requests.Response()
    result.status_code = status
    result._content = content
    result.url = url
    result.headers["Content-Type"] = "application/json"
    return result


class FakeSession:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture(autouse=True)
def forbid_live_network(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "get",
        Mock(side_effect=AssertionError("Live network forbidden in tests")),
    )


def test_successful_response_records_resolved_url_and_timeout():
    session = FakeSession([response(b"{}")])
    content, metadata = acquisition.fetch(
        session, "https://example.test/original"
    )
    assert content == b"{}"
    assert metadata["resolved_url"] == "https://example.test/data"
    assert metadata["retrieved_at_utc"].endswith("+00:00")
    assert session.calls[0][1]["timeout"] == (10, 60)


@pytest.mark.parametrize("status", [404, 429, 500, 503])
def test_http_errors_are_not_successes(status):
    with pytest.raises(requests.HTTPError):
        acquisition.fetch(
            FakeSession([response(status=status)]), "https://example.test"
        )


def test_empty_response_is_rejected():
    with pytest.raises(acquisition.AcquisitionError, match="Empty response"):
        acquisition.fetch(FakeSession([response(b"")]), "https://example.test")


def test_retry_policy_is_limited_and_only_for_temporary_failures():
    policy = acquisition.create_session().get_adapter("https://").max_retries
    assert policy.total == 2
    assert 503 in policy.status_forcelist
    assert 404 not in policy.status_forcelist
    assert policy.allowed_methods == ("GET",)


@pytest.mark.parametrize(
    "content", [b"<html>Error</html>", b"{}", b"[{},null]", b"\xff"]
)
def test_invalid_api_response_detection(content):
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_api(content, "gdp")


def test_missing_values_are_preserved():
    _, rows = acquisition.validate_api(
        api_page(rows=[gdp_row(value=None)]), "gdp"
    )
    assert rows[0]["value"] is None


def test_wrong_indicator_rejected():
    row = gdp_row()
    row["indicator"]["id"] = "NY.GDP.PCAP.CD"
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_api(api_page(rows=[row]), "gdp")


def test_pagination_fetches_every_page_before_persistence():
    session = FakeSession(
        [
            response(api_page(1, 2, 2)),
            response(api_page(2, 2, 2, [gdp_row("2022")])),
        ]
    )
    files = acquisition.acquire_api(session, "gdp")
    assert len(files) == 2
    assert "page=2" in session.calls[1][0]
    assert files[0][0].endswith("page-001.json")


@pytest.mark.parametrize(
    "second", [api_page(1, 2, 2), api_page(2, 3, 3), api_page(2, 2, 2, [])]
)
def test_inconsistent_or_truncated_pagination_is_rejected(second):
    session = FakeSession([response(api_page(1, 2, 2)), response(second)])
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.acquire_api(session, "gdp")


def test_later_page_failure_does_not_write_files(tmp_path):
    session = FakeSession(
        [response(api_page(1, 2, 2)), requests.Timeout("fixture timeout")]
    )
    with pytest.raises(requests.Timeout):
        acquisition.acquire_api(session, "gdp")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("label", acquisition.LIFE_LABELS)
def test_expected_csv_schemas_and_historical_estimates(label):
    content = f"Entity,Code,Year,{label}\nBulgaria,BGR,2023,75.2\n".encode()
    acquisition.validate_csv(content)
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_csv(content.replace(b"2023", b"2024"))


@pytest.mark.parametrize(
    "content",
    [
        b"Entity,Code,Year,Wrong\nX,X,2023,1\n",
        b"Entity,Code,Year,Life expectancy at birth\n",
        b"<html>Not a CSV</html>",
    ],
)
def test_invalid_csv_rejected(content):
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_csv(content)


def test_metadata_requires_verified_un_version_and_units():
    metadata = {
        "columns": {
            acquisition.LIFE_COLUMN: {
                "citationShort": "UN, World Population Prospects (2024)",
                "unit": "years",
                "timespan": "1950-2023",
            }
        }
    }
    acquisition.validate_metadata(encoded(metadata))
    metadata["columns"][acquisition.LIFE_COLUMN]["unit"] = "months"
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_metadata(encoded(metadata))


def test_invalid_excel_rejected():
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_workbook(b"<html>download error</html>")


def test_linked_source_metadata_preserves_original_license():
    metadata = {
        "id": 950927,
        "origins": [
            {
                "producer": "United Nations",
                "title": "World Population Prospects",
                "citationFull": "United Nations WPP (2024)",
                "license": {"name": "CC BY 3.0 IGO"},
            }
        ],
    }
    acquisition.validate_source_metadata(encoded(metadata))
    metadata["origins"][0]["producer"] = "Unverified fixture source"
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.validate_source_metadata(encoded(metadata))


def test_historical_link_discovered_by_label():
    html = (
        b'<a href="https://ddh-openapi.worldbank.org/resources/TEST/download">'
        b"historical classification by income in XLSX format</a>"
    )
    assert acquisition.historical_url(html).endswith("/TEST/download")
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.historical_url(
            html.replace(b"ddh-openapi.worldbank.org", b"example.test")
        )


def test_checksum_matches_known_vector():
    assert (
        acquisition.sha256_bytes(b"abc")
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_atomic_write_leaves_complete_content_and_no_temp_files(tmp_path):
    path = tmp_path / "source.json"
    acquisition.atomic_write(path, b"complete")
    assert path.read_bytes() == b"complete"
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_replace_failure_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "source.json"
    path.write_bytes(b"previous")
    monkeypatch.setattr(
        Path, "replace", Mock(side_effect=OSError("fixture disk failure"))
    )
    with pytest.raises(OSError):
        acquisition.atomic_write(path, b"new")
    assert path.read_bytes() == b"previous"
    assert list(tmp_path.iterdir()) == [path]


def test_cached_files_require_schema_checksum_and_all_pages(tmp_path):
    entries = acquisition.persist_files(
        tmp_path,
        [
            ("world_bank/gdp.page-001.json", api_page(1, 2, 2), {}),
            ("world_bank/gdp.page-002.json", api_page(2, 2, 2), {}),
        ],
    )
    assert acquisition.existing_valid({"files": entries}, tmp_path, "gdp")
    assert not acquisition.existing_valid(
        {"files": entries[:1]}, tmp_path, "gdp"
    )
    (tmp_path / entries[0]["path"]).write_bytes(b"modified")
    assert not acquisition.existing_valid({"files": entries}, tmp_path, "gdp")


def test_default_reuses_valid_files_without_network(tmp_path, monkeypatch):
    content = api_page()
    records = acquisition.persist_files(
        tmp_path,
        [
            (
                "world_bank/gdp.page-001.json",
                content,
                {"retrieved_at_utc": "fixture original time"},
            )
        ],
    )
    manifest = {"schema_version": 1, "datasets": {"gdp": {"files": records}}}
    (tmp_path / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    # Other sources are intentionally unavailable fixtures; GDP itself must reuse.
    session = FakeSession([requests.ConnectionError("offline fixture")] * 7)
    monkeypatch.setattr(
        acquisition,
        "acquire_api",
        Mock(side_effect=requests.ConnectionError("offline fixture")),
    )
    output = acquisition.run_download(tmp_path, session=session)
    assert output["datasets"]["gdp"]["files"] == records
    assert "gdp" not in output["last_run_failures"]
    assert (tmp_path / records[0]["path"]).read_bytes() == content


def test_failed_force_keeps_old_valid_data_and_retrieval_time(
    tmp_path, monkeypatch
):
    records = acquisition.persist_files(
        tmp_path,
        [
            (
                "world_bank/gdp.page-001.json",
                api_page(),
                {"retrieved_at_utc": "fixture original time"},
            )
        ],
    )
    (tmp_path / "manifest.json").write_text(
        json.dumps({"datasets": {"gdp": {"files": records}}}), encoding="utf-8"
    )
    monkeypatch.setattr(
        acquisition,
        "acquire_api",
        Mock(side_effect=requests.Timeout("fixture timeout")),
    )
    output = acquisition.run_download(
        tmp_path,
        force=True,
        session=FakeSession([requests.Timeout("fixture timeout")] * 7),
    )
    assert output["datasets"]["gdp"]["status"] == "refresh_failed_using_cache"
    assert output["datasets"]["gdp"]["files"] == records
    assert acquisition.existing_valid(
        output["datasets"]["gdp"], tmp_path, "gdp"
    )


def test_untracked_valid_file_is_preserved(tmp_path, monkeypatch):
    path = tmp_path / "world_bank/gdp.page-001.json"
    path.parent.mkdir()
    path.write_bytes(api_page())

    def fake_acquire(session, kind):
        if kind != "gdp":
            raise requests.Timeout("fixture")
        return [
            (
                "world_bank/gdp.page-001.json",
                api_page(rows=[gdp_row(value=2000)]),
                {},
            )
        ]

    monkeypatch.setattr(acquisition, "acquire_api", fake_acquire)
    result = acquisition.run_download(
        tmp_path, session=FakeSession([requests.Timeout("fixture")] * 7)
    )
    assert path.read_bytes() == api_page()
    assert result["datasets"]["gdp"]["status"] == "blocked"


def test_actual_local_snapshot_schemas_when_available():
    """Optional local integration check; never downloads or substitutes fixtures."""
    path = acquisition.RAW / "manifest.json"
    if not path.exists():
        pytest.skip("Raw snapshot absent; acquire data first")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for name, kind in {
        "gdp": "gdp",
        "countries": "countries",
        "indicator": "indicator",
        "life_expectancy": "csv",
        "life_metadata": "metadata",
        "life_source_metadata": "source_metadata",
        "income_history": "xlsx",
    }.items():
        assert acquisition.existing_valid(
            manifest["datasets"].get(name), acquisition.RAW, kind
        )
