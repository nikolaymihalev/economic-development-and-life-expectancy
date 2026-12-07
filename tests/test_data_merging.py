"""Synthetic unit fixtures stay in tests; integration uses the frozen snapshot."""

from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests

from scripts import merge_data as merging
from scripts import merge_report as reporting
from scripts.cleaning_report import output_bytes


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        Mock(
            side_effect=AssertionError(
                "Network forbidden in integration tests"
            )
        ),
    )


@pytest.fixture
def tables():
    def frame(rows, columns):
        result = pd.DataFrame(rows, columns=columns)
        for column in result:
            if column == "year" or column == "gni_reference_year":
                result[column] = result[column].astype("int64")
            elif column in {"gdp_per_capita_ppp", "life_expectancy"}:
                result[column] = result[column].astype("float64")
            else:
                result[column] = result[column].astype("string")
        return result

    gdp = frame(
        [
            ["BGR", "Bulgaria", 2023, 100, "BGR", "Bulgaria", "BG"],
            ["NAM", "Namibia", 2023, None, "NAM", "Namibia", "NA"],
            [
                "CHI",
                "Channel Islands",
                2023,
                200,
                "CHI",
                "Channel Islands",
                "JG",
            ],
        ],
        [
            "country_code",
            "country",
            "year",
            "gdp_per_capita_ppp",
            "source_country_code",
            "source_country_name",
            "source_country_id",
        ],
    )
    life = frame(
        [
            ["BGR", "Bulgaria", 2023, 70, "BGR", "Bulgaria"],
            ["NAM", "Namibia", 2023, 65, "NAM", "Namibia"],
            ["JEY", "Jersey", 2023, 80, "JEY", "Jersey"],
        ],
        [
            "country_code",
            "country",
            "year",
            "life_expectancy",
            "source_country_code",
            "source_country_name",
        ],
    )
    income = frame(
        [
            [
                "BGR",
                "Bulgaria",
                2023,
                None,
                "FY24",
                2022,
                "..",
                "BGR",
                "Bulgaria",
            ],
            [
                "NAM",
                "Namibia",
                2023,
                "Upper-middle income",
                "FY24",
                2022,
                "UM",
                "NAM",
                "Namibia",
            ],
            [
                "ANT",
                "Netherlands Antilles (former)",
                2023,
                "High income",
                "FY24",
                2022,
                "H",
                "ANT",
                "Netherlands Antilles (former)",
            ],
        ],
        [
            "country_code",
            "country",
            "year",
            "income_group",
            "fiscal_year",
            "gni_reference_year",
            "income_group_raw",
            "source_country_code",
            "source_country_name",
        ],
    )
    metadata = frame(
        [
            [
                "BGR",
                "Bulgaria",
                "Europe",
                "BGR",
                "Bulgaria",
                "fixture-vintage",
            ],
            ["NAM", "Namibia", "Africa", "NAM", "Namibia", "fixture-vintage"],
        ],
        [
            "country_code",
            "country",
            "region",
            "source_country_code",
            "source_country_name",
            "metadata_vintage",
        ],
    )
    return {
        "gdp": gdp,
        "life_expectancy": life,
        "income_groups": income,
        "country_metadata": metadata,
    }


def empty_life_review():
    return pd.DataFrame(
        columns=["country_code", "year", "review_status", "concern_type"]
    )


@pytest.fixture
def outputs(tables):
    return merging.build_datasets(
        tables, merging.read_geographic_review(), empty_life_review()
    )


@pytest.mark.parametrize("value", [None, "", "  "])
def test_null_blank_primary_keys_are_rejected(value):
    frame = pd.DataFrame({"country_code": [value], "year": [2023]})
    with pytest.raises(merging.MergeError, match="Null/blank"):
        merging.validate_merge_keys(frame)


def test_duplicate_and_many_to_many_keys_are_rejected(tables):
    repeated = pd.concat([tables["gdp"], tables["gdp"].iloc[:1]])
    with pytest.raises(merging.MergeError, match="Duplicate merge key"):
        merging.merge_primary_indicators(
            repeated, pd.concat([tables["life_expectancy"]] * 2)
        )


def test_outer_join_reconciles_source_union_and_presence(tables):
    result = merging.merge_primary_indicators(
        tables["gdp"], tables["life_expectancy"]
    )
    assert len(result) == 3 + 3 - 2
    assert result.primary_merge_status.value_counts().to_dict() == {
        "both": 2,
        "left_only": 1,
        "right_only": 1,
    }
    nam = result.loc[result.country_code.eq("NAM")].iloc[0]
    assert nam.gdp_source_present and pd.isna(nam.gdp_per_capita_ppp)
    jersey = result.loc[result.country_code.eq("JEY")].iloc[0]
    assert not jersey.gdp_source_present and pd.isna(jersey.gdp_per_capita_ppp)
    assert not any(
        c.endswith("_x") or c.endswith("_y") for c in result.columns
    )


def test_source_name_differences_are_preserved_without_name_join(tables):
    tables["life_expectancy"].loc[0, "source_country_name"] = (
        "Fixture alternative source label"
    )
    result = merging.merge_primary_indicators(
        tables["gdp"], tables["life_expectancy"]
    )
    row = result.loc[result.country_code.eq("BGR")].iloc[0]
    assert row.source_name_difference_flag
    assert row.country == "Bulgaria"
    assert row.life_source_country_name == "Fixture alternative source label"


def test_unreviewed_canonical_name_disagreement_fails(tables):
    tables["life_expectancy"].loc[0, "country"] = "Unreviewed canonical name"
    with pytest.raises(merging.MergeError, match="Canonical source names"):
        merging.merge_primary_indicators(
            tables["gdp"], tables["life_expectancy"]
        )


def test_income_left_join_does_not_add_income_only_keys_or_drop_nulls(tables):
    primary = merging.merge_primary_indicators(
        tables["gdp"], tables["life_expectancy"]
    )
    result = merging.add_income_classifications(
        primary, tables["income_groups"]
    )
    assert len(result) == len(primary)
    assert "ANT" not in set(result.country_code)
    row = result.loc[result.country_code.eq("BGR")].iloc[0]
    assert row.income_source_present and pd.isna(row.income_group)
    assert row.fiscal_year == "FY24" and row.gni_reference_year == 2022


def test_duplicate_income_keys_and_wrong_fiscal_timing_fail(tables):
    primary = merging.merge_primary_indicators(
        tables["gdp"], tables["life_expectancy"]
    )
    with pytest.raises(merging.MergeError, match="Duplicate merge key"):
        merging.add_income_classifications(
            primary, pd.concat([tables["income_groups"]] * 2)
        )
    tables["income_groups"].loc[0, "fiscal_year"] = "FY25"
    with pytest.raises(merging.MergeError, match=r"FY\(t\+1\)"):
        merging.add_income_classifications(primary, tables["income_groups"])


def test_metadata_many_to_one_join_rejects_duplicate_country_keys(tables):
    primary = merging.merge_primary_indicators(
        tables["gdp"], tables["life_expectancy"]
    )
    result = merging.add_country_metadata(primary, tables["country_metadata"])
    assert len(result) == len(primary)
    assert "region_current" in result and "region" not in result
    assert not result.loc[
        result.country_code.eq("JEY"), "metadata_source_present"
    ].iloc[0]
    with pytest.raises(merging.MergeError, match="Duplicate merge key"):
        merging.add_country_metadata(
            primary, pd.concat([tables["country_metadata"]] * 2)
        )


def test_period_specific_geographic_decisions_preserve_later_years():
    frame = pd.DataFrame(
        {
            "country_code": [
                "SRB",
                "SRB",
                "SDN",
                "SDN",
                "CUW",
                "CUW",
                "FRA",
                "BGR",
            ],
            "year": [2006, 2007, 2011, 2012, 2010, 2011, 2023, 2023],
        }
    )
    result = merging.review_geographic_eligibility(
        frame, merging.read_geographic_review()
    )
    assert result.geography_eligible.tolist() == [
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        True,
    ]


def test_overlapping_geographic_intervals_are_rejected(tmp_path):
    review = merging.read_geographic_review()
    review = pd.concat([review, review.iloc[:1]])
    path = tmp_path / "geography.csv"
    review.to_csv(path, index=False)
    with pytest.raises(merging.MergeError, match="Overlapping"):
        merging.read_geographic_review(path)


def test_analysis_masks_do_not_require_income_or_metadata(tables):
    tables["country_metadata"] = tables["country_metadata"].iloc[1:].copy()
    result = merging.build_datasets(
        tables, merging.read_geographic_review(), empty_life_review()
    )
    bgr = result["audit"].loc[result["audit"].country_code.eq("BGR")].iloc[0]
    assert bgr.analysis_eligible and not bgr.income_analysis_eligible
    assert not bgr.metadata_source_present
    assert result["panel"].country_code.tolist() == ["BGR"]
    assert result["cross_section"].country_code.tolist() == ["BGR"]


def test_log_gdp_is_natural_and_missing_is_not_imputed(outputs):
    table = outputs["audit"]
    bgr = table.loc[table.country_code.eq("BGR")].iloc[0]
    nam = table.loc[table.country_code.eq("NAM")].iloc[0]
    assert bgr.log_gdp == np.log(100)
    assert pd.isna(nam.log_gdp)


def test_unmatched_audit_distinguishes_absence_and_missing_values(
    tables, outputs
):
    audit = reporting.build_unmatched_audit(
        tables, outputs["audit"], merging.read_geographic_review()
    )
    assert audit.loc[
        audit.audit_category.eq("gdp_only"), "country_code"
    ].tolist() == ["CHI"]
    assert audit.loc[
        audit.audit_category.eq("life_only"), "country_code"
    ].tolist() == ["JEY"]
    assert audit.loc[
        audit.audit_category.eq("income_only"), "country_code"
    ].tolist() == ["ANT"]
    assert audit.loc[
        audit.audit_category.eq("income_value_missing"), "country_code"
    ].tolist() == ["BGR"]
    nam = outputs["audit"].loc[outputs["audit"].country_code.eq("NAM")].iloc[0]
    assert nam.analysis_exclusion_reason == "gdp_value_missing"


def test_round_trip_preserves_namibia_na_and_all_nullable_types(outputs):
    frame = outputs["audit"]
    loaded = reporting.parse_analytical_output(output_bytes(frame), "audit")
    pd.testing.assert_frame_equal(frame, loaded)
    assert (
        loaded.loc[
            loaded.country_code.eq("NAM"), "gdp_source_country_id"
        ].iloc[0]
        == "NA"
    )


def test_schema_masks_and_cross_section_are_validated(outputs):
    frame = outputs["audit"].copy()
    with pytest.raises(merging.MergeError, match="schema"):
        merging.validate_merged_dataset(frame.drop(columns="log_gdp"))
    frame.loc[0, "analysis_eligible"] = ~frame.loc[0, "analysis_eligible"]
    with pytest.raises(merging.MergeError, match="completeness mask"):
        merging.validate_merged_dataset(frame)
    cross = outputs["cross_section"].copy()
    cross["year"] = 2022
    with pytest.raises(merging.MergeError):
        merging.validate_merged_dataset(cross, "cross_section")


def test_flagged_values_are_unchanged_and_sensitivity_context_is_separate():
    life = pd.DataFrame(
        {
            "country_code": ["CAF"] * 4,
            "year": [2008, 2009, 2010, 2011],
            "life_expectancy": [49.873, 14.665, 46.871, 50.107],
        }
    )
    frame = life.copy()
    review = pd.DataFrame(
        {
            "country_code": ["CAF", "CAF"],
            "year": [2009, 2010],
            "review_status": ["source_confirmed_methodology_concern"] * 2,
            "concern_type": ["survey_allocation", "recovery_adjacent_event"],
        }
    )
    result = merging.add_life_review_flags(frame, life, review)
    pd.testing.assert_series_equal(
        result.life_expectancy, life.life_expectancy
    )
    assert result.life_unusual_level_flag.tolist() == [
        False,
        True,
        False,
        False,
    ]
    assert result.life_annual_change_flag.tolist() == [
        False,
        True,
        True,
        False,
    ]
    assert result.life_adjacent_year_flag.tolist() == [
        True,
        False,
        False,
        True,
    ]


def test_failed_input_validation_preserves_existing_analytical_files(
    tmp_path, monkeypatch
):
    processed = tmp_path / "processed"
    processed.mkdir()
    existing = processed / "merged_dataset.csv"
    existing.write_bytes(b"previous validated fixture")
    monkeypatch.setattr(
        merging,
        "load_verified_processed_data",
        Mock(side_effect=merging.MergeError("fixture failure")),
    )
    with pytest.raises(merging.MergeError):
        reporting.run_merge_pipeline(processed, reports=tmp_path / "reports")
    assert existing.read_bytes() == b"previous validated fixture"
    assert (tmp_path / "reports/execution/merge_failure.json").exists()


@pytest.fixture(scope="module")
def real_inputs():
    return merging.load_verified_processed_data()


def test_real_review_covers_exact_flags_and_values(real_inputs):
    review = merging.read_life_review(real_inputs["life_expectancy"])
    flags = merging.cleaning.flag_life_expectancy(
        real_inputs["life_expectancy"]
    )
    assert len(review) == len(flags)
    assert review.observed_value.eq(review.published_comparison_value).all()


def test_real_bulgaria_alignment_and_full_cardinality(real_inputs):
    review = merging.read_life_review(real_inputs["life_expectancy"])
    outputs = merging.build_datasets(
        real_inputs, merging.read_geographic_review(), review
    )
    audit = outputs["audit"]
    gdp_keys = set(
        real_inputs["gdp"][merging.KEYS].itertuples(index=False, name=None)
    )
    life_keys = set(
        real_inputs["life_expectancy"][merging.KEYS].itertuples(
            index=False, name=None
        )
    )
    assert len(audit) == len(gdp_keys | life_keys)
    assert audit.primary_merge_status.eq("both").sum() == len(
        gdp_keys & life_keys
    )
    for role, frame in outputs.items():
        merging.validate_merged_dataset(frame, role)
    bgr = outputs["cross_section"].query("country_code == 'BGR'").iloc[0]
    assert (
        bgr.income_group == "Upper-middle income"
        and bgr.fiscal_year == "FY24"
        and bgr.gni_reference_year == 2022
    )
    assert outputs["panel"].country_code.eq("BGR").sum() == len(
        merging.cleaning.YEARS
    )


def test_real_pipeline_is_deterministic_and_preserves_input_snapshot(
    tmp_path, real_inputs
):
    # Copy only cleaned inputs into a disposable output directory.
    processed = tmp_path / "processed"
    processed.mkdir()
    for file in ["manifest.json", *merging.FILENAMES.values()]:
        (processed / file).write_bytes((merging.PROCESSED / file).read_bytes())
    before = merging.snapshot_fingerprint(processed)
    first = reporting.run_merge_pipeline(
        processed, reports=tmp_path / "reports"
    )
    second = reporting.run_merge_pipeline(
        processed, reports=tmp_path / "reports"
    )
    assert first["outputs"] == second["outputs"]
    assert merging.snapshot_fingerprint(processed) == before
    outputs = reporting.verify_analytical_snapshot(processed)
    assert len(outputs["audit"]) == first["outputs"]["audit"]["rows"]
    corrupted = processed / "analysis_panel.csv"
    corrupted.write_bytes(corrupted.read_bytes() + b"\n")
    with pytest.raises(merging.MergeError, match="checksum"):
        reporting.verify_analytical_snapshot(processed)


def test_corrupt_cleaned_input_is_not_silently_regenerated(
    tmp_path, real_inputs
):
    processed = tmp_path / "processed"
    processed.mkdir()
    for file in ["manifest.json", *merging.FILENAMES.values()]:
        (processed / file).write_bytes((merging.PROCESSED / file).read_bytes())
    (processed / "gdp_clean.csv").write_bytes(b"corrupt fixture")
    with pytest.raises(ValueError, match="checksum"):
        merging.load_verified_processed_data(processed)


def test_missing_stage2_artifacts_are_reproduced_offline(
    tmp_path, real_inputs
):
    before = merging.cleaning.verify_raw_snapshot()
    processed = tmp_path / "processed"
    loaded = merging.load_verified_processed_data(processed)
    for name in real_inputs:
        pd.testing.assert_frame_equal(loaded[name], real_inputs[name])
    assert merging.cleaning.verify_raw_snapshot() == before
    assert (processed / "manifest.json").exists()


def test_presence_flags_cannot_hide_a_present_but_missing_value(outputs):
    frame = outputs["audit"].copy()
    frame.loc[frame.country_code.eq("NAM"), "gdp_source_present"] = False
    with pytest.raises(merging.MergeError, match="Presence flag"):
        merging.validate_merged_dataset(frame)


def test_geographic_register_typo_is_rejected(tmp_path):
    review = merging.read_geographic_review()
    review.loc[0, "country_code"] = "TYPO"
    path = tmp_path / "review.csv"
    review.to_csv(path, index=False)
    with pytest.raises(
        merging.MergeError, match="Unknown geographic review identifier"
    ):
        merging.read_geographic_review(path)


def test_public_file_allowlist_and_readme_links_exclude_local_handoffs():
    import re

    public = set(
        (merging.ROOT / "docs/public_repository_files.txt")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert all((merging.ROOT / path).is_file() for path in public)
    assert (
        not {
            "AGENTS.md",
            "docs/development_log.md",
            "reports/stage2_implementation.md",
        }
        & public
    )
    readme = (merging.ROOT / "README.md").read_text(encoding="utf-8")
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme):
        if target.startswith(("https:", "http:", "#", "mailto:")):
            continue
        filename = target.split("#", 1)[0].strip("<>")
        assert filename in public, f"README links to excluded file: {filename}"
        assert (merging.ROOT / filename).is_file()
