"""Cleaning fixtures are synthetic test inputs, never analytical observations."""

from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests

from scripts import clean_data as cleaning
from scripts import cleaning_report as reporting
from scripts.inspect_data import load_api, load_life, source_paths


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        Mock(side_effect=AssertionError("Network forbidden in cleaning tests")),
    )


@pytest.fixture
def registry():
    return cleaning.read_registry()


@pytest.fixture
def countries():
    return pd.DataFrame(
        [
            {
                "iso2Code": "BG",
                "id": "BGR",
                "name": "Bulgaria",
                "region.id": "ECS",
                "region.value": "Europe & Central Asia",
            },
            {
                "iso2Code": "NA",
                "id": "NAM",
                "name": "Namibia",
                "region.id": "SSF",
                "region.value": "Sub-Saharan Africa",
            },
            {
                "iso2Code": "XK",
                "id": "XKX",
                "name": "Kosovo",
                "region.id": "ECS",
                "region.value": "Europe & Central Asia",
            },
            {
                "iso2Code": "XD",
                "id": "HIC",
                "name": "High income",
                "region.id": "NA",
                "region.value": "Aggregates",
            },
        ]
    )


def gdp_row(
    code="BGR", source_id="BG", name="Bulgaria", year="2023", value=1000
):
    return {
        "country.id": source_id,
        "country.value": name,
        "countryiso3code": code,
        "date": year,
        "value": value,
        "indicator.id": cleaning.INDICATOR,
    }


def life_frame(rows):
    return pd.DataFrame(
        rows, columns=["Entity", "Code", "Year", "Life expectancy at birth"]
    )


def test_gdp_excludes_blank_iso3_aggregates_and_keeps_nulls(
    countries, registry
):
    raw = pd.DataFrame(
        [gdp_row(value=None), gdp_row("", "XD", "High income", value=2000)]
    )
    cleaned, audit = cleaning.clean_gdp_data(raw, countries, registry)
    assert len(cleaned) == 1
    assert cleaned.gdp_per_capita_ppp.isna().all()
    assert audit["aggregate_rows"] == 1
    assert audit["row_accounting_passed"]
    assert audit["exclusions"][0]["source_country_code"] == ""


def test_wb_metadata_relationship_must_be_unique_and_complete(
    countries, registry
):
    with pytest.raises(cleaning.CleaningError, match="unique lookup"):
        cleaning.clean_gdp_data(
            pd.DataFrame([gdp_row()]),
            pd.concat([countries, countries.iloc[:1]]),
            registry,
        )
    with pytest.raises(cleaning.CleaningError, match="Unmatched WB"):
        cleaning.clean_gdp_data(
            pd.DataFrame([gdp_row(source_id="??")]), countries, registry
        )


@pytest.mark.parametrize("code", ["", None, "UNKNOWN"])
def test_blank_or_unreviewed_individual_identifiers_fail(code, registry):
    frame = pd.DataFrame(
        {
            "source_country_code": [code],
            "source_country_name": ["Unreviewed fixture"],
        }
    )
    with pytest.raises(cleaning.CleaningError, match="Unreviewed/blank"):
        cleaning.normalize_country_codes(frame, "un_owid", registry)


def test_kosovo_is_harmonized_but_original_identifier_is_retained(registry):
    raw = life_frame([["Kosovo", "OWID_KOS", 2023, 77]])
    result, audit = cleaning.clean_life_expectancy_data(raw, registry)
    assert result.iloc[0].country_code == "XKX"
    assert result.iloc[0].source_country_code == "OWID_KOS"
    assert audit["confirmed_mappings"][0]["observations"] == 1


def test_unsupported_channel_islands_mapping_is_forbidden(registry):
    bad = registry.copy()
    row = (bad.source == "world_bank") & (bad.source_code == "CHI")
    bad.loc[row, "country_code"] = "GGY"
    with pytest.raises(
        cleaning.CleaningError, match="Unsupported geographic mapping"
    ):
        cleaning.validate_registry(bad)


def test_channel_islands_and_bailiwicks_remain_distinct(registry):
    assert (
        registry.loc[
            (registry.source == "world_bank")
            & (registry.source_code == "CHI"),
            "country_code",
        ].iloc[0]
        == "CHI"
    )
    result, _ = cleaning.clean_life_expectancy_data(
        life_frame(
            [["Guernsey", "GGY", 2023, 82], ["Jersey", "JEY", 2023, 83]]
        ),
        registry,
    )
    assert result.country_code.tolist() == ["GGY", "JEY"]


def test_un_aggregate_categories_and_missing_code_groups_are_explicit(
    registry,
):
    raw = life_frame(
        [
            ["World", "OWID_WRL", 2023, 70],
            ["Africa (UN)", "UN_AFR", 2023, 60],
            ["High-income countries", "OWID_HIC", 2023, 80],
            ["Least developed countries", None, 2023, 60],
            ["Bulgaria", "BGR", 2023, 75],
        ]
    )
    result, audit = cleaning.clean_life_expectancy_data(raw, registry)
    assert result.country_code.tolist() == ["BGR"]
    assert audit["aggregate_rows"] == 4
    assert {row["reason"] for row in audit["exclusions"]} == {
        "global_aggregate",
        "regional_aggregate",
        "income_aggregate",
        "development_aggregate",
    }


def test_unknown_missing_code_entity_is_not_assumed_to_be_an_aggregate(
    registry,
):
    with pytest.raises(cleaning.CleaningError, match="Unreviewed UN entities"):
        cleaning.clean_life_expectancy_data(
            life_frame([["Unreviewed territory", None, 2023, 75]]), registry
        )


def test_period_filter_numeric_conversion_and_sorting(countries, registry):
    raw = pd.DataFrame(
        [
            gdp_row("NAM", "NA", "Namibia", "2023", "2500.125"),
            gdp_row(year="1999"),
            gdp_row(year="2000", value="400.3"),
            gdp_row(year="2024"),
            gdp_row(year="2023"),
        ]
    )
    result, audit = cleaning.clean_gdp_data(raw, countries, registry)
    assert list(
        result[["country_code", "year"]].itertuples(index=False, name=None)
    ) == [("BGR", 2000), ("BGR", 2023), ("NAM", 2023)]
    assert result.gdp_per_capita_ppp.iloc[2] == 2500.125
    assert str(result.year.dtype) == "int64"
    assert audit["outside_period_rows"] == 2
    assert audit["row_accounting_passed"]


@pytest.mark.parametrize("values", [[2023.5], ["unknown"], [None], [np.inf]])
def test_invalid_years_stop_processing(values):
    with pytest.raises(cleaning.CleaningError, match="Invalid year"):
        cleaning.normalize_years(pd.Series(values))


def test_valid_extreme_values_are_preserved(countries, registry):
    result, audit = cleaning.clean_gdp_data(
        pd.DataFrame([gdp_row(value=1e12)]), countries, registry
    )
    assert result.gdp_per_capita_ppp.iloc[0] == 1e12
    assert audit["numeric_issues"] == []
    life, audit = cleaning.clean_life_expectancy_data(
        life_frame([["Bulgaria", "BGR", 2023, 130]]), registry
    )
    assert life.life_expectancy.iloc[0] == 130
    assert len(audit["suspicious_values"]) == 1
    low, _ = cleaning.clean_life_expectancy_data(
        life_frame([["Bulgaria", "BGR", 2023, 0.5]]), registry
    )
    assert low.life_expectancy.iloc[0] == 0.5


def test_suspicious_low_values_and_annual_jumps_are_flagged_without_removal(
    registry,
):
    result, audit = cleaning.clean_life_expectancy_data(
        life_frame(
            [
                ["Bulgaria", "BGR", 2021, 75],
                ["Bulgaria", "BGR", 2022, 15],
                ["Bulgaria", "BGR", 2023, 76],
            ]
        ),
        registry,
    )
    assert result.life_expectancy.tolist() == [75, 15, 76]
    assert len(audit["suspicious_values"]) == 2
    assert audit["suspicious_values"][0]["annual_change"] == -60
    assert len(audit["suspicious_values"][0]["review_reasons"]) == 2


@pytest.mark.parametrize(
    "value,reason",
    [
        (0, "nonpositive"),
        (-1, "nonpositive"),
        (np.inf, "non_finite"),
        (-np.inf, "non_finite"),
        ("invalid", "numeric_conversion_failure"),
        (True, "numeric_conversion_failure"),
    ],
)
def test_invalid_numeric_values_become_missing_with_audit(value, reason):
    result, issues = cleaning.normalize_numeric(
        pd.Series([value], dtype="object")
    )
    assert result.isna().all()
    assert issues[0]["reason"] == reason
    assert issues[0]["original_value"] == str(value)


def test_blank_and_null_numeric_values_are_missing_without_imputation():
    result, issues = cleaning.normalize_numeric(
        pd.Series([None, "", "  ", 1.23456789012345], dtype="object")
    )
    assert result.iloc[:3].isna().all()
    assert result.iloc[3] == 1.23456789012345
    assert issues == []


def test_invalid_numeric_audit_keeps_key_and_row(countries, registry):
    result, audit = cleaning.clean_gdp_data(
        pd.DataFrame([gdp_row(value=-5)]), countries, registry
    )
    assert len(result) == 1 and result.gdp_per_capita_ppp.isna().all()
    assert audit["numeric_issues"][0]["year"] == 2023
    assert audit["numeric_issues"][0]["original_value"] == "-5"
    assert audit["row_accounting_passed"]


def test_exact_duplicates_are_audited_and_conflicting_keys_fail(
    countries, registry
):
    row = gdp_row()
    result, audit = cleaning.clean_gdp_data(
        pd.DataFrame([row, row]), countries, registry
    )
    assert len(result) == 1 and audit["exact_duplicates_removed"] == 1
    assert audit["row_accounting_passed"]
    with pytest.raises(cleaning.CleaningError, match="Conflicting duplicate"):
        cleaning.clean_gdp_data(
            pd.DataFrame([row, gdp_row(value=2000)]), countries, registry
        )


@pytest.mark.parametrize(
    "label,expected",
    [("FY89", 1989), ("FY00", 2000), ("FY24", 2024), ("FY2024", 2024)],
)
def test_fiscal_year_header_parsing(label, expected):
    assert cleaning.parse_fiscal_year(label) == expected


@pytest.mark.parametrize("label", ["2024", "FY2", "FYXX", None])
def test_invalid_fiscal_headers_are_rejected(label):
    with pytest.raises(cleaning.CleaningError):
        cleaning.parse_fiscal_year(label)


def income_fixture():
    wide = pd.DataFrame(
        {
            "source_country_code": ["BGR", "YEM"],
            "source_country_name": ["Bulgaria", "Yemen, Rep."],
            "FY89": ["L", "LM*"],
            "FY24": ["UM", ".."],
            "FY25": ["H", None],
        }
    )
    headers = pd.DataFrame(
        {
            "fiscal_year": ["FY89", "FY24", "FY25"],
            "fiscal_year_number": [1989, 2024, 2025],
            "gni_reference_year": [1987, 2022, 2023],
        }
    )
    return wide, headers, ["Yemen: combined they would have been LM"]


def test_income_reshaping_preserves_gni_year_raw_annotation_and_missing_cells():
    long = cleaning.reshape_income_history(*income_fixture())
    assert len(long) == 6
    yemen = long.loc[
        (long.source_country_code == "YEM") & (long.fiscal_year == "FY89")
    ].iloc[0]
    assert yemen.income_group == "Lower-middle income"
    assert yemen.income_group_raw == "LM*"
    assert yemen.gni_reference_year == 1987
    assert long.income_group.isna().sum() == 2


def test_unverified_annotations_and_unknown_classifications_fail():
    wide, headers, _ = income_fixture()
    with pytest.raises(cleaning.CleaningError, match="Unverified annotated"):
        cleaning.reshape_income_history(wide, headers, [])
    wide.loc[1, "FY89"] = "FIFTH"
    with pytest.raises(
        cleaning.CleaningError, match="Unknown income classification"
    ):
        cleaning.reshape_income_history(wide, headers, [])


def test_bulgaria_2023_uses_fy24_not_fy25(registry):
    result, audit = cleaning.clean_income_classifications(
        *income_fixture(), registry
    )
    bulgaria = result.loc[result.country_code == "BGR"].iloc[0]
    assert bulgaria.year == 2023 and bulgaria.fiscal_year == "FY24"
    assert bulgaria.gni_reference_year == 2022
    assert bulgaria.income_group == "Upper-middle income"
    assert audit["outside_period_rows"] == 4
    assert audit["row_accounting_passed"]


def test_metadata_drops_aggregates_and_current_income_labels(
    countries, registry
):
    countries["incomeLevel.value"] = "Fixture current income group"
    result, audit = cleaning.clean_country_metadata(
        countries, registry, "fixture-vintage"
    )
    assert len(result) == 3
    assert not any("income" in c.lower() for c in result.columns)
    assert result.metadata_vintage.eq("fixture-vintage").all()
    assert audit["aggregate_rows"] == 1


def test_csv_round_trip_preserves_namibia_na_and_full_numeric_precision(
    countries, registry
):
    result, _ = cleaning.clean_gdp_data(
        pd.DataFrame(
            [gdp_row("NAM", "NA", "Namibia", value=1234.567890123456)]
        ),
        countries,
        registry,
    )
    reloaded = reporting.parse_output(reporting.output_bytes(result), "gdp")
    pd.testing.assert_frame_equal(result, reloaded)
    assert reloaded.source_country_id.iloc[0] == "NA"


def test_missingness_distinguishes_null_value_from_absent_record():
    frame = pd.DataFrame(
        {
            "country_code": ["BGR", "BGR"],
            "country": ["Bulgaria"] * 2,
            "year": [2000, 2023],
            "value": [1, np.nan],
        }
    )
    summary = reporting.summarize_missingness(frame, "value")
    assert summary["explicit_missing_measure"] == 1
    assert summary["absent_country_year_records"] == 22
    assert summary["eligible_source_grid"] == 24
    assert summary["by_economy"][0]["missing_percent"] == 50


def test_output_schema_and_key_validation(countries, registry):
    frame, _ = cleaning.clean_gdp_data(
        pd.DataFrame([gdp_row()]), countries, registry
    )
    with pytest.raises(cleaning.CleaningError, match="schema"):
        cleaning.validate_output(frame.drop(columns="country"), "gdp")
    with pytest.raises(cleaning.CleaningError, match="Conflicting duplicate"):
        cleaning.validate_unique_keys(pd.concat([frame, frame]))
    frame["year"] = 2023.5
    with pytest.raises(cleaning.CleaningError, match="analytical years"):
        cleaning.validate_output(frame, "gdp")


def test_output_registry_disagreement_is_rejected(countries, registry):
    frame, _ = cleaning.clean_gdp_data(
        pd.DataFrame([gdp_row()]), countries, registry
    )
    frame["country_code"] = "GGY"
    with pytest.raises(cleaning.CleaningError, match="incorrectly mapped"):
        cleaning.validate_output(frame, "gdp")


def test_cleaning_rejects_substituted_gdp_indicator(countries, registry):
    frame = pd.DataFrame([gdp_row()])
    frame["indicator.id"] = "NY.GDP.PCAP.CD"
    with pytest.raises(cleaning.CleaningError, match="Wrong GDP indicator"):
        cleaning.clean_gdp_data(frame, countries, registry)


def test_transaction_rolls_back_replaced_outputs_on_failure(
    tmp_path, monkeypatch
):
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"
    first.write_bytes(b"old first")
    second.write_bytes(b"old second")
    real_replace = Path.replace
    calls = 0

    def fail_second(path, target):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("fixture write failure")
        return real_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_second)
    with pytest.raises(OSError):
        reporting.publish_files({first: b"new first", second: b"new second"})
    assert first.read_bytes() == b"old first"
    assert second.read_bytes() == b"old second"
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "first.csv",
        "second.csv",
    ]


def test_failed_validation_does_not_replace_existing_outputs(
    tmp_path, monkeypatch
):
    processed = tmp_path / "processed"
    processed.mkdir()
    previous = processed / "gdp_clean.csv"
    previous.write_bytes(b"previous valid fixture")
    monkeypatch.setattr(
        cleaning,
        "build_cleaned_tables",
        Mock(side_effect=cleaning.CleaningError("fixture validation failure")),
    )
    with pytest.raises(cleaning.CleaningError):
        reporting.run_pipeline(
            processed=processed, reports=tmp_path / "reports"
        )
    assert previous.read_bytes() == b"previous valid fixture"
    assert (tmp_path / "reports/execution/cleaning_failure.json").exists()


@pytest.fixture(scope="module")
def real_snapshot():
    if not (cleaning.RAW / "manifest.json").exists():
        pytest.skip("Frozen local raw snapshot unavailable")
    return cleaning.build_cleaned_tables()


def test_real_snapshot_transformations_preserve_raw_checksums(real_snapshot):
    tables, audits, before = real_snapshot
    assert cleaning.verify_raw_snapshot() == before
    for name, frame in tables.items():
        cleaning.validate_output(frame, name)
        assert audits[name]["row_accounting_passed"]
    original = load_api("gdp")
    metadata = load_api("countries")
    aggregate_ids = set(
        metadata.loc[metadata["region.id"] == "NA", "iso2Code"]
    )
    expected = original.loc[~original["country.id"].isin(aggregate_ids)]
    assert len(tables["gdp"]) == len(expected)
    assert (
        tables["gdp"].gdp_per_capita_ppp.isna().sum()
        == expected.value.isna().sum()
    )
    life = load_life()
    assert (
        tables["life_expectancy"].source_country_code.eq("OWID_KOS").sum()
        == life.loc[
            life.Code.eq("OWID_KOS") & life.Year.between(2000, 2023)
        ].shape[0]
    )
    bgr = (
        tables["income_groups"]
        .query("country_code == 'BGR' and year == 2023")
        .iloc[0]
    )
    assert (bgr.fiscal_year, bgr.gni_reference_year, bgr.income_group) == (
        "FY24",
        2022,
        "Upper-middle income",
    )


def test_real_workbook_parser_retains_nonstandard_historic_row():
    wide, headers, notes = cleaning.parse_income_workbook(
        source_paths("income_history")[0]
    )
    assert "YUGf" in set(wide.source_country_code)
    assert (
        headers.loc[headers.fiscal_year == "FY24", "gni_reference_year"].iloc[
            0
        ]
        == 2022
    )
    assert any("Yemen" in note for note in notes)


def test_raw_checksum_mismatch_is_detected_before_processing(tmp_path):
    (tmp_path / "manifest.json").write_bytes(
        (cleaning.RAW / "manifest.json").read_bytes()
    )
    file = tmp_path / "world_bank/gdp.page-001.json"
    file.parent.mkdir()
    file.write_bytes(b"tampered fixture")
    with pytest.raises(
        cleaning.CleaningError, match="Raw source gdp unavailable/invalid"
    ):
        cleaning.verify_raw_snapshot(tmp_path)


def test_real_pipeline_outputs_are_deterministic_and_unmerged(tmp_path):
    before = cleaning.verify_raw_snapshot()
    first = reporting.run_pipeline(
        processed=tmp_path / "processed", reports=tmp_path / "reports"
    )
    first_bytes = {
        name: (tmp_path / "processed" / file["file"]).read_bytes()
        for name, file in first["outputs"].items()
    }
    second = reporting.run_pipeline(
        processed=tmp_path / "processed", reports=tmp_path / "reports"
    )
    assert {k: v["sha256"] for k, v in first["outputs"].items()} == {
        k: v["sha256"] for k, v in second["outputs"].items()
    }
    for name, file in second["outputs"].items():
        assert (
            first_bytes[name]
            == (tmp_path / "processed" / file["file"]).read_bytes()
        )
    assert set(p.name for p in (tmp_path / "processed").iterdir()) == set(
        reporting.FILENAMES.values()
    ) | {"manifest.json"}
    assert cleaning.verify_raw_snapshot() == before
    result = reporting.verify_processed_snapshot(tmp_path / "processed")
    assert not any(
        {"gdp_per_capita_ppp", "life_expectancy"} <= set(frame)
        for frame in result.values()
    )
