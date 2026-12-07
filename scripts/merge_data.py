"""Offline data integration and explicit analytical sample masks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import clean_data as cleaning
    from .cleaning_report import (
        FILENAMES,
        output_bytes,
        run_pipeline,
        verify_processed_snapshot,
    )
    from .download_data import RAW, ROOT, sha256_bytes
else:
    import clean_data as cleaning
    from cleaning_report import (
        FILENAMES,
        output_bytes,
        run_pipeline,
        verify_processed_snapshot,
    )
    from download_data import RAW, ROOT, sha256_bytes

KEYS = ["country_code", "year"]
PROCESSED = ROOT / "data/processed"
GEO_REVIEW = ROOT / "data/reference/geographic_review.csv"
LIFE_REVIEW = ROOT / "data/reference/life_expectancy_review.csv"
STATUSES = {
    "Compatible",
    "Compatible with documented limitations",
    "Incompatible",
    "Unresolved",
}
ELIGIBLE_STATUSES = {"Compatible", "Compatible with documented limitations"}
CONFIG = {
    "stage": 3,
    "years": [2000, 2023],
    "reference_year": 2023,
    "primary_join": "full outer, one_to_one on country_code/year",
    "income_join": "left, one_to_one from primary union",
    "metadata_join": "left, many_to_one on country_code; current region only",
    "geography": "Only compatible/documented-compatible intervals eligible; unresolved retained in audit",
    "reviewed_life_values": "Retain original values; source flags alone do not exclude",
    "primary_eligibility": "Geography eligible AND both primary source records/values available",
    "income_eligibility": "Primary eligibility AND nonmissing historical classification",
    "log_gdp": "Natural logarithm of positive nonmissing original PPP GDP; no imputation",
    "weights": "Future default: one eligible economy, one weight; no population weighting implied",
}
BOOL_COLUMNS = [
    "gdp_source_present",
    "life_source_present",
    "income_source_present",
    "metadata_source_present",
    "source_name_difference_flag",
    "geography_eligible",
    "life_expectancy_review_flag",
    "life_unusual_level_flag",
    "life_annual_change_flag",
    "life_adjacent_year_flag",
    "life_methodology_concern_flag",
    "primary_pair_complete",
    "income_group_complete",
    "analysis_eligible",
    "income_analysis_eligible",
]
NUMERIC_COLUMNS = ["gdp_per_capita_ppp", "life_expectancy", "log_gdp"]
SCHEMA = [
    "country_code",
    "country",
    "year",
    "gdp_per_capita_ppp",
    "life_expectancy",
    "log_gdp",
    "income_group",
    "fiscal_year",
    "gni_reference_year",
    "income_group_raw",
    "region_current",
    "metadata_vintage",
    "primary_merge_status",
    "gdp_source_country_code",
    "gdp_source_country_name",
    "gdp_source_country_id",
    "life_source_country_code",
    "life_source_country_name",
    "income_source_country_code",
    "income_source_country_name",
    "metadata_source_country_code",
    "metadata_source_country_name",
    "geography_review_status",
    "geography_review_issue",
    "life_review_status",
    "life_review_concern",
    *BOOL_COLUMNS,
    "analysis_exclusion_reason",
    "analysis_exclusion_reasons",
]


class MergeError(ValueError):
    """An input, review rule or analytical output violates the integration contract."""


def validate_merge_keys(
    frame: pd.DataFrame, keys: list[str] | None = None
) -> None:
    keys = keys or KEYS
    cleaning.require_columns(frame, keys)
    if (
        frame[keys].isna().any().any()
        or frame[keys]
        .astype("string")
        .apply(lambda c: c.str.strip().eq(""))
        .any()
        .any()
    ):
        raise MergeError(f"Null/blank merge key: {keys}")
    if frame.duplicated(keys).any():
        raise MergeError(
            f"Duplicate merge key: {keys}; many-to-many/ambiguous integration forbidden"
        )
    if "year" in keys and (
        not pd.api.types.is_integer_dtype(frame.year)
        or not frame.year.isin(cleaning.YEARS).all()
    ):
        raise MergeError("Merge years must be integers within 2000–2023")


def snapshot_fingerprint(processed: Path = PROCESSED, raw: Path = RAW) -> dict:
    """Validate every input before recording current source/manifest checksums."""
    verify_processed_snapshot(processed, raw)
    paths = [
        processed / "manifest.json",
        *[processed / file for file in FILENAMES.values()],
    ]
    return {
        "raw_snapshot": cleaning.verify_raw_snapshot(raw),
        "processed_files": {
            path.name: sha256_bytes(path.read_bytes()) for path in paths
        },
        "registry_sha256": sha256_bytes(cleaning.REGISTRY.read_bytes()),
    }


def load_verified_processed_data(
    processed: Path = PROCESSED, raw: Path = RAW
) -> dict:
    """Reproduce absent artifacts only; never repair a failed checksum silently."""
    cleaning.verify_raw_snapshot(raw)
    expected = [
        processed / "manifest.json",
        *[processed / file for file in FILENAMES.values()],
    ]
    if any(not path.exists() for path in expected):
        tables, _, _ = cleaning.build_cleaned_tables(raw)
        for name, file in FILENAMES.items():
            path = processed / file
            if path.exists() and path.read_bytes() != output_bytes(
                tables[name]
            ):
                raise MergeError(
                    f"Existing cleaned output differs from frozen reproduction: {file}; restore explicitly"
                )
        if (processed / "manifest.json").exists():
            manifest = json.loads((processed / "manifest.json").read_bytes())
            if manifest["raw_snapshot"] != cleaning.verify_raw_snapshot(raw):
                raise MergeError(
                    "Existing cleaned manifest refers to a different raw vintage"
                )
            for name, checksum in manifest["implementation_sha256"].items():
                if (
                    sha256_bytes((ROOT / "scripts" / name).read_bytes())
                    != checksum
                ):
                    raise MergeError(
                        "Existing cleaned manifest implementation mismatch; no automatic repair"
                    )
        reports = (
            ROOT / "reports"
            if processed.resolve() == PROCESSED.resolve()
            else processed.parent / "reports"
        )
        run_pipeline(raw=raw, processed=processed, reports=reports)
    tables = verify_processed_snapshot(processed, raw)
    for name, table in tables.items():
        validate_merge_keys(
            table, ["country_code"] if name == "country_metadata" else KEYS
        )
    return tables


def read_geographic_review(path: Path = GEO_REVIEW) -> pd.DataFrame:
    review = pd.read_csv(
        path, dtype={"country_code": "string"}, keep_default_na=False
    )
    cleaning.require_columns(
        review,
        [
            "country_code",
            "start_year",
            "end_year",
            "review_status",
            "analytical_decision",
            "issue",
            "evidence",
            "source_url",
            "rationale",
        ],
    )
    for column in ["start_year", "end_year"]:
        review[column] = cleaning.normalize_years(review[column])
    if not review.review_status.isin(STATUSES).all():
        raise MergeError("Unknown geographic review status")
    known_codes = set(cleaning.read_registry().country_code.dropna())
    if not review.country_code.isin(known_codes).all():
        raise MergeError("Unknown geographic review identifier; possible typo")
    if (
        not review.start_year.isin(cleaning.YEARS).all()
        or not review.end_year.isin(cleaning.YEARS).all()
    ):
        raise MergeError(
            "Geographic review interval lies outside the intended period"
        )
    if (
        review[["issue", "evidence", "source_url", "rationale"]]
        .eq("")
        .any()
        .any()
    ):
        raise MergeError("Geographic review evidence is incomplete")
    if (
        review.country_code.str.strip().eq("").any()
        or review.start_year.gt(review.end_year).any()
    ):
        raise MergeError("Invalid geographic review interval")
    for code, rows in review.groupby("country_code"):
        years = []
        for row in rows.itertuples():
            years.extend(range(row.start_year, row.end_year + 1))
            expected = (
                "include_primary"
                if row.review_status in ELIGIBLE_STATUSES
                else "exclude_primary"
            )
            if row.analytical_decision != expected:
                raise MergeError(
                    f"Geographic status/decision disagree for {code}"
                )
        if len(years) != len(set(years)):
            raise MergeError(
                f"Overlapping geographic review intervals for {code}"
            )
    return review


def read_life_review(
    life: pd.DataFrame, path: Path = LIFE_REVIEW
) -> pd.DataFrame:
    review = pd.read_csv(
        path, dtype={"country_code": "string"}, keep_default_na=False
    )
    cleaning.require_columns(
        review,
        [
            "country_code",
            "year",
            "observed_value",
            "published_comparison_value",
            "review_status",
            "concern_type",
            "analytical_decision",
            "evidence",
            "source_url",
            "context_url",
        ],
    )
    review["year"] = cleaning.normalize_years(review.year)
    validate_merge_keys(review)
    flags = cleaning.flag_life_expectancy(life)
    expected = {(row["country_code"], row["year"]) for row in flags}
    actual = set(review[KEYS].itertuples(index=False, name=None))
    if expected != actual:
        raise MergeError(
            f"Life review keys differ from actual cleaning review flags: missing={expected - actual}, extra={actual - expected}"
        )
    checked = review.merge(
        life[KEYS + ["life_expectancy"]],
        on=KEYS,
        how="left",
        validate="one_to_one",
    )
    if not np.allclose(
        checked.observed_value, checked.life_expectancy, rtol=0, atol=1e-12
    ):
        raise MergeError("Life review values differ from frozen source")
    if not np.allclose(
        checked.published_comparison_value,
        checked.life_expectancy,
        rtol=0,
        atol=1e-12,
    ):
        raise MergeError(
            "Recorded external source comparison does not match frozen value"
        )
    if not review.analytical_decision.eq("retain_if_geography_eligible").all():
        raise MergeError("Unimplemented life review analytical decision")
    if (
        review[["review_status", "evidence", "source_url", "context_url"]]
        .eq("")
        .any()
        .any()
    ):
        raise MergeError("Incomplete life review evidence/status")
    return review


def merge_primary_indicators(
    gdp: pd.DataFrame, life: pd.DataFrame
) -> pd.DataFrame:
    validate_merge_keys(gdp)
    validate_merge_keys(life)
    left = gdp.rename(
        columns={
            column: "gdp_" + column
            for column in gdp
            if column.startswith("source_")
        }
    )
    right = life.rename(
        columns={
            column: "life_" + column
            for column in life
            if column.startswith("source_")
        }
    )
    left = left.rename(columns={"country": "gdp_country"})
    right = right.rename(columns={"country": "life_country"})
    frame = left.merge(
        right,
        on=KEYS,
        how="outer",
        validate="one_to_one",
        indicator="primary_merge_status",
    )
    both = frame.primary_merge_status.eq("both")
    if (
        not frame.loc[both, "gdp_country"]
        .eq(frame.loc[both, "life_country"])
        .all()
    ):
        raise MergeError(
            "Canonical source names disagree; review registry rather than joining on names"
        )
    frame["country"] = frame.gdp_country.combine_first(frame.life_country)
    frame = frame.drop(columns=["gdp_country", "life_country"])
    frame["gdp_source_present"] = frame.primary_merge_status.ne("right_only")
    frame["life_source_present"] = frame.primary_merge_status.ne("left_only")
    frame["source_name_difference_flag"] = (
        both & frame.gdp_source_country_name.ne(frame.life_source_country_name)
    )
    gkeys = set(gdp[KEYS].itertuples(index=False, name=None))
    lkeys = set(life[KEYS].itertuples(index=False, name=None))
    if len(frame) != len(gkeys) + len(lkeys) - len(gkeys & lkeys):
        raise MergeError("Outer union row reconciliation failed")
    return frame


def add_income_classifications(
    frame: pd.DataFrame, income: pd.DataFrame
) -> pd.DataFrame:
    validate_merge_keys(frame)
    validate_merge_keys(income)
    renamed = income.rename(
        columns={
            column: "income_" + column
            for column in income
            if column.startswith("source_")
        }
    )
    renamed = renamed.rename(columns={"country": "income_canonical_country"})
    result = frame.merge(
        renamed,
        on=KEYS,
        how="left",
        validate="one_to_one",
        indicator="income_match",
    )
    result["income_source_present"] = result.income_match.eq("both")
    present = result.income_source_present
    if (
        not result.loc[present, "country"]
        .eq(result.loc[present, "income_canonical_country"])
        .all()
    ):
        raise MergeError(
            "Canonical income names disagree with primary registry"
        )
    aligned = result.loc[present]
    if (
        not aligned.fiscal_year.map(cleaning.parse_fiscal_year)
        .eq(aligned.year + 1)
        .all()
    ):
        raise MergeError("Historical income FY(t+1) alignment failed")
    if not aligned.gni_reference_year.eq(aligned.year - 1).all():
        raise MergeError("Underlying GNI reference year failed validation")
    if len(result) != len(frame):
        raise MergeError("Income join expanded primary union")
    return result.drop(columns=["income_match", "income_canonical_country"])


def add_country_metadata(
    frame: pd.DataFrame, metadata: pd.DataFrame
) -> pd.DataFrame:
    validate_merge_keys(frame)
    validate_merge_keys(metadata, ["country_code"])
    renamed = metadata.rename(
        columns={
            column: "metadata_" + column
            for column in metadata
            if column.startswith("source_")
        }
    )
    renamed = renamed.rename(
        columns={
            "country": "metadata_canonical_country",
            "region": "region_current",
        }
    )
    result = frame.merge(
        renamed,
        on="country_code",
        how="left",
        validate="many_to_one",
        indicator="metadata_match",
    )
    result["metadata_source_present"] = result.metadata_match.eq("both")
    present = result.metadata_source_present
    if (
        not result.loc[present, "country"]
        .eq(result.loc[present, "metadata_canonical_country"])
        .all()
    ):
        raise MergeError(
            "Canonical metadata names disagree with reviewed primary names"
        )
    if len(result) != len(frame):
        raise MergeError("Metadata join expanded primary union")
    return result.drop(
        columns=["metadata_match", "metadata_canonical_country"]
    )


def review_geographic_eligibility(
    frame: pd.DataFrame, review: pd.DataFrame
) -> pd.DataFrame:
    result = frame.copy()
    result["geography_review_status"] = (
        "Compatible with documented limitations"
    )
    result["geography_review_issue"] = (
        "Individually reported source economy; historical equivalence not certified by code alone"
    )
    for row in review.itertuples():
        mask = result.country_code.eq(row.country_code) & result.year.between(
            row.start_year, row.end_year
        )
        result.loc[mask, "geography_review_status"] = row.review_status
        result.loc[mask, "geography_review_issue"] = (
            row.issue + ": " + row.rationale
        )
    result["geography_eligible"] = result.geography_review_status.isin(
        ELIGIBLE_STATUSES
    )
    return result


def add_life_review_flags(
    frame: pd.DataFrame, life: pd.DataFrame, review: pd.DataFrame
) -> pd.DataFrame:
    result = frame.copy()
    keyed = review.set_index(KEYS)
    keys = pd.MultiIndex.from_frame(result[KEYS])
    result["life_expectancy_review_flag"] = keys.isin(keyed.index)
    result["life_review_status"] = keyed.review_status.reindex(keys).to_numpy()
    result["life_review_concern"] = keyed.concern_type.reindex(keys).to_numpy()
    result["life_unusual_level_flag"] = False
    result["life_annual_change_flag"] = False
    flags = cleaning.flag_life_expectancy(life)
    flag_keys = {(r["country_code"], r["year"]) for r in flags}
    levels = {
        (r["country_code"], r["year"])
        for r in flags
        if r["life_expectancy"] < 20 or r["life_expectancy"] > 120
    }
    changes = {
        (r["country_code"], r["year"])
        for r in flags
        if r["annual_change"] is not None
    }
    adjacent = {
        (code, year + offset) for code, year in flag_keys for offset in (-1, 1)
    } - flag_keys
    result["life_unusual_level_flag"] = [key in levels for key in keys]
    result["life_annual_change_flag"] = [key in changes for key in keys]
    result["life_adjacent_year_flag"] = [key in adjacent for key in keys]
    result["life_methodology_concern_flag"] = result.life_review_status.eq(
        "source_confirmed_methodology_concern"
    )
    return result


def completeness_masks(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["primary_pair_complete"] = (
        result.gdp_source_present
        & result.life_source_present
        & result.gdp_per_capita_ppp.notna()
        & result.life_expectancy.notna()
    )
    result["income_group_complete"] = (
        result.income_source_present & result.income_group.notna()
    )
    result["analysis_eligible"] = (
        result.primary_pair_complete & result.geography_eligible
    )
    result["income_analysis_eligible"] = (
        result.analysis_eligible & result.income_group_complete
    )
    reasons = {
        "gdp_record_absent": ~result.gdp_source_present,
        "life_record_absent": ~result.life_source_present,
        "gdp_value_missing": result.gdp_source_present
        & result.gdp_per_capita_ppp.isna(),
        "life_value_missing": result.life_source_present
        & result.life_expectancy.isna(),
        "geography_incompatible": result.geography_review_status.eq(
            "Incompatible"
        ),
        "geography_unresolved": result.geography_review_status.eq(
            "Unresolved"
        ),
    }
    result["analysis_exclusion_reason"] = ""
    result["analysis_exclusion_reasons"] = ""
    for reason, mask in reasons.items():
        first = mask & result.analysis_exclusion_reason.eq("")
        result.loc[first, "analysis_exclusion_reason"] = reason
        result.loc[mask, "analysis_exclusion_reasons"] += reason + ";"
    result["analysis_exclusion_reasons"] = (
        result.analysis_exclusion_reasons.str.rstrip(";")
    )
    result["log_gdp"] = np.nan
    positive = (
        result.gdp_per_capita_ppp.notna() & result.gdp_per_capita_ppp.gt(0)
    )
    result.loc[positive, "log_gdp"] = np.log(
        result.loc[positive, "gdp_per_capita_ppp"]
    )
    return result


def normalize_output(frame: pd.DataFrame) -> pd.DataFrame:
    result = (
        frame[SCHEMA]
        .sort_values(KEYS, kind="stable")
        .reset_index(drop=True)
        .copy()
    )
    for column in SCHEMA:
        if column in BOOL_COLUMNS:
            result[column] = result[column].fillna(False).astype(bool)
        elif column in NUMERIC_COLUMNS:
            result[column] = result[column].astype("float64")
        elif column == "year":
            result[column] = result[column].astype("int64")
        elif column == "gni_reference_year":
            result[column] = result[column].astype("Int64")
        else:
            result[column] = result[column].astype("string").replace("", pd.NA)
    return result


def build_analytical_panel(merged: pd.DataFrame) -> pd.DataFrame:
    return merged.loc[merged.analysis_eligible].reset_index(drop=True).copy()


def build_cross_section(panel: pd.DataFrame, year: int = 2023) -> pd.DataFrame:
    result = panel.loc[panel.year.eq(year)].reset_index(drop=True).copy()
    validate_merge_keys(result, ["country_code"])
    return result


def validate_merged_dataset(frame: pd.DataFrame, role: str = "audit") -> None:
    if list(frame) != SCHEMA:
        raise MergeError("Incorrect analytical output schema")
    validate_merge_keys(frame)
    if not frame[KEYS].equals(frame.sort_values(KEYS, kind="stable")[KEYS]):
        raise MergeError("Analytical output is not deterministically sorted")
    for column in BOOL_COLUMNS:
        if (
            not pd.api.types.is_bool_dtype(frame[column])
            or frame[column].isna().any()
        ):
            raise MergeError(f"Invalid boolean flag: {column}")
    for column in NUMERIC_COLUMNS:
        values = frame[column].dropna()
        if (
            not pd.api.types.is_float_dtype(frame[column])
            or not np.isfinite(values).all()
        ):
            raise MergeError(
                f"Invalid numeric type or finite values: {column}"
            )
        if column != "log_gdp" and not values.gt(0).all():
            raise MergeError(f"Nonpositive indicator: {column}")
    if str(frame.gni_reference_year.dtype) != "Int64":
        raise MergeError(
            "GNI reference year must retain nullable integer type"
        )
    for column in SCHEMA:
        if column not in BOOL_COLUMNS + NUMERIC_COLUMNS + [
            "year",
            "gni_reference_year",
        ]:
            if not isinstance(frame[column].dtype, pd.StringDtype):
                raise MergeError(f"Invalid string type: {column}")
    if (
        frame.country.isna().any()
        or not frame.geography_review_status.isin(STATUSES).all()
    ):
        raise MergeError(
            "Missing canonical label or invalid geographic status"
        )
    if not frame.geography_eligible.eq(
        frame.geography_review_status.isin(ELIGIBLE_STATUSES)
    ).all():
        raise MergeError("Geographic status/eligibility mismatch")
    for source, value, code in [
        ("gdp", "gdp_per_capita_ppp", "gdp_source_country_code"),
        ("life", "life_expectancy", "life_source_country_code"),
    ]:
        present = frame[source + "_source_present"]
        if (
            frame.loc[~present, value].notna().any()
            or frame.loc[present, code].isna().any()
        ):
            raise MergeError(
                f"Source absence/value consistency failed: {source}"
            )
    for source in ["gdp", "life", "income", "metadata"]:
        present = frame[source + "_source_present"]
        if not present.eq(
            frame[source + "_source_country_code"].notna()
        ).all():
            raise MergeError(
                f"Presence flag differs from source identifier: {source}"
            )
    expected_status = pd.Series(
        np.select(
            [
                frame.gdp_source_present & frame.life_source_present,
                frame.gdp_source_present,
            ],
            ["both", "left_only"],
            default="right_only",
        ),
        index=frame.index,
    )
    if not frame.primary_merge_status.eq(expected_status).all():
        raise MergeError(
            "Primary merge status disagrees with source-presence flags"
        )
    expected = completeness_masks(frame)
    for column in [
        "primary_pair_complete",
        "income_group_complete",
        "analysis_eligible",
        "income_analysis_eligible",
    ]:
        if not frame[column].eq(expected[column]).all():
            raise MergeError(
                f"Incorrect analytical completeness mask: {column}"
            )
    for column in ["analysis_exclusion_reason", "analysis_exclusion_reasons"]:
        if not frame[column].fillna("").eq(expected[column]).all():
            raise MergeError(f"Incorrect exclusion reasons: {column}")
    if not np.allclose(
        frame.log_gdp, expected.log_gdp, rtol=1e-13, atol=0, equal_nan=True
    ):
        raise MergeError("Natural log GDP mismatch")
    income = frame.loc[frame.income_source_present]
    if (
        not income.fiscal_year.map(cleaning.parse_fiscal_year)
        .eq(income.year + 1)
        .all()
        or not income.gni_reference_year.eq(income.year - 1).all()
    ):
        raise MergeError("Merged income timing failed")
    if (
        role in {"panel", "cross_section"}
        and not frame.analysis_eligible.all()
    ):
        raise MergeError("Ineligible observation in analytical sample")
    if role == "cross_section":
        validate_merge_keys(frame, ["country_code"])
        if not frame.year.eq(2023).all():
            raise MergeError("Cross-section contains a different year")


def build_datasets(
    tables: dict, geography: pd.DataFrame, life_review: pd.DataFrame
) -> dict:
    frame = merge_primary_indicators(tables["gdp"], tables["life_expectancy"])
    frame = add_income_classifications(frame, tables["income_groups"])
    frame = add_country_metadata(frame, tables["country_metadata"])
    frame = review_geographic_eligibility(frame, geography)
    frame = add_life_review_flags(
        frame, tables["life_expectancy"], life_review
    )
    frame = normalize_output(completeness_masks(frame))
    result = {"audit": frame, "panel": build_analytical_panel(frame)}
    result["cross_section"] = build_cross_section(result["panel"])
    for role, table in result.items():
        validate_merged_dataset(table, role)
    return result


def main() -> int:
    if __package__:
        from .merge_report import run_merge_pipeline
    else:
        from merge_report import run_merge_pipeline
    try:
        manifest = run_merge_pipeline()
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        print(
            f"MERGE FAILED: {error}. No invalid analytical generation accepted.",
            file=sys.stderr,
        )
        return 1
    for name, entry in manifest["outputs"].items():
        print(
            f"VALIDATED {name}: {entry['rows']:,} rows x {len(entry['columns'])} columns; SHA-256 {entry['sha256']}"
        )
    print(
        "Frozen raw and cleaned inputs preserved; analytical schemas, keys and selections verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
