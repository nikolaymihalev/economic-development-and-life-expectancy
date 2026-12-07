"""Computed cleaning audit, output validation and safe local publication."""

from __future__ import annotations

import io
import json
import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import clean_data as cleaning
    from .download_data import RAW, ROOT, atomic_write, sha256_bytes, utc_now
    from .inspect_data import inspect_all, markdown_table
else:
    import clean_data as cleaning
    from download_data import RAW, ROOT, atomic_write, sha256_bytes, utc_now
    from inspect_data import inspect_all, markdown_table

FILENAMES = {
    "gdp": "gdp_clean.csv",
    "life_expectancy": "life_expectancy_clean.csv",
    "income_groups": "income_groups_clean.csv",
    "country_metadata": "country_metadata_clean.csv",
}
MEASURES = {
    "gdp": "gdp_per_capita_ppp",
    "life_expectancy": "life_expectancy",
    "income_groups": "income_group",
    "country_metadata": "region",
}


def rate(numerator: int, denominator: int) -> float | None:
    return 100 * numerator / denominator if denominator else None


def summarize_missingness(frame: pd.DataFrame, value: str) -> dict:
    """Use explicit record denominators; absent keys are a separate diagnostic."""
    by_field = [
        {
            "field": column,
            "missing": int(frame[column].isna().sum()),
            "total": len(frame),
            "missing_percent": rate(
                int(frame[column].isna().sum()), len(frame)
            ),
        }
        for column in frame
    ]

    def grouped(columns: list[str]) -> list[dict]:
        summary = (
            frame.groupby(columns, dropna=False)[value]
            .agg(total="size", available="count")
            .reset_index()
        )
        summary["missing"] = summary.total - summary.available
        summary["missing_percent"] = summary.missing.div(summary.total).mul(
            100
        )
        return summary.to_dict("records")

    result = {
        "measure": value,
        "total_records": len(frame),
        "by_field": by_field,
        "by_economy": grouped(["country_code", "country"]),
    }
    if "year" in frame:
        expected = {
            (code, year)
            for code in frame.country_code.unique()
            for year in cleaning.YEARS
        }
        observed = set(
            frame[["country_code", "year"]].itertuples(index=False, name=None)
        )
        missing_keys = expected - observed
        result.update(
            {
                "by_year": grouped(["year"]),
                "eligible_source_grid": len(expected),
                "explicit_missing_measure": int(frame[value].isna().sum()),
                "absent_country_year_records": len(missing_keys),
                "absent_keys": [
                    {"country_code": code, "year": year}
                    for code, year in sorted(missing_keys)
                ],
                "valid_observation_coverage_percent": rate(
                    int(frame[value].notna().sum()), len(expected)
                ),
                "denominator": "Distinct retained source economy identifiers x 24 intended years; not a final cross-source/geopolitical sample",
            }
        )
    return result


def numeric_diagnostics(frame: pd.DataFrame, field: str, audit: dict) -> dict:
    valid = frame[field].dropna()
    quantiles = valid.quantile([0, 0.01, 0.25, 0.5, 0.75, 0.99, 1])
    return {
        "field": field,
        "nonmissing": len(valid),
        "missing": int(frame[field].isna().sum()),
        "quantiles": {
            str(q): float(v) if pd.notna(v) else None
            for q, v in quantiles.items()
        },
        "minimum_observations": frame.loc[
            frame[field].eq(valid.min()), ["country_code", "year", field]
        ].to_dict("records"),
        "maximum_observations": frame.loc[
            frame[field].eq(valid.max()), ["country_code", "year", field]
        ].to_dict("records"),
        "raw_invalid_numeric_counts": {
            reason: sum(
                issue["reason"] == reason for issue in audit["numeric_issues"]
            )
            for reason in [
                "numeric_conversion_failure",
                "non_finite",
                "nonpositive",
            ]
        },
        "cleaned_nonfinite": int((~np.isfinite(valid)).sum()),
        "cleaned_nonpositive": int(valid.le(0).sum()),
        "policy": "Legitimate extremes retained; no capping, winsorizing, scaling or statistical outlier deletion",
    }


def key_overlap(tables: dict[str, pd.DataFrame]) -> dict:
    """Set algebra only: do not join indicator values."""

    def keys(name: str, nonmissing: bool) -> set:
        frame = tables[name]
        if nonmissing:
            frame = frame.loc[frame[MEASURES[name]].notna()]
        return set(
            frame[["country_code", "year"]].itertuples(index=False, name=None)
        )

    gdp, life, income = (
        keys(name, False)
        for name in ["gdp", "life_expectancy", "income_groups"]
    )
    paired = keys("gdp", True) & keys("life_expectancy", True)
    complete = paired & keys("income_groups", True)
    gdp_codes = {code for code, _ in gdp}
    life_codes = {code for code, _ in life}
    return {
        "common_primary_keys": len(gdp & life),
        "common_nonmissing_primary_keys": len(paired),
        "common_nonmissing_primary_keys_2023": sum(
            year == 2023 for _, year in paired
        ),
        "common_keys_with_income_table": len(gdp & life & income),
        "common_nonmissing_three_source_keys": len(complete),
        "common_nonmissing_three_source_keys_2023": sum(
            year == 2023 for _, year in complete
        ),
        "gdp_only_codes": sorted(gdp_codes - life_codes),
        "life_only_codes": sorted(life_codes - gdp_codes),
        "income_only_codes": sorted(
            {code for code, _ in income} - gdp_codes - life_codes
        ),
        "universe_union_economies": len(gdp_codes | life_codes),
        "method": "Set intersections of validated keys only; not a final analytical sample or joined values",
    }


def output_bytes(frame: pd.DataFrame) -> bytes:
    """Stable UTF-8 CSV without rounding or synthetic missing-value strings."""
    return frame.to_csv(index=False, na_rep="", lineterminator="\n").encode(
        "utf-8"
    )


def parse_output(content: bytes, name: str) -> pd.DataFrame:
    strings = {
        column: "string"
        for column in cleaning.SCHEMAS[name]
        if column
        not in {
            "year",
            "gni_reference_year",
            "gdp_per_capita_ppp",
            "life_expectancy",
        }
    }
    dtype = {
        **strings,
        **({"year": "int64"} if name != "country_metadata" else {}),
    }
    if name == "income_groups":
        dtype["gni_reference_year"] = "int64"
    for field in ["gdp_per_capita_ppp", "life_expectancy"]:
        if field in cleaning.SCHEMAS[name]:
            dtype[field] = "float64"
    # "NA" is Namibia's actual WB two-character identifier, not a null token.
    return pd.read_csv(
        io.BytesIO(content),
        dtype=dtype,
        float_precision="round_trip",
        keep_default_na=False,
        na_values=[""],
    )


def source_baseline(raw: Path) -> dict:
    inspection = inspect_all(raw)
    initial = inspection["datasets"]
    return {
        "gdp_records": initial["gdp"]["rows"],
        "gdp_entities": initial["gdp"]["distinct_entities"],
        "gdp_missing_values": initial["gdp"]["missing"]["value"]["count"],
        "gdp_aggregate_rows": initial["gdp"]["aggregate_rows"],
        "gdp_aggregate_entities": len(initial["gdp"]["aggregate_entities"]),
        "life_records": initial["life_expectancy"]["rows"],
        "life_entities": initial["life_expectancy"]["distinct_entities"],
        "life_missing_codes": initial["life_expectancy"]["missing"]["Code"][
            "count"
        ],
        "life_intended_period_rows": initial["life_expectancy"][
            "intended_period"
        ]["rows"],
        "stage1_income_three_letter_rows": initial["income_history"][
            "history"
        ]["economy_rows"],
        "income_year_columns": initial["income_history"]["history"][
            "year_columns"
        ],
        "stage1_nonmissing_primary_keys": inspection["overlap"][
            "common_nonmissing_keys"
        ],
        "stage1_nonmissing_primary_keys_2023": inspection["overlap"][
            "common_nonmissing_2023"
        ],
    }


def generate_cleaning_report(
    tables: dict, audits: dict, integrity: dict, raw: Path, registry_path: Path
) -> dict:
    registry = cleaning.read_registry(registry_path)
    baseline = source_baseline(raw)
    historical = tables["income_groups"]
    bulgaria = historical.loc[
        (historical.country_code == "BGR") & (historical.year == 2023)
    ]
    if (
        len(bulgaria) != 1
        or bulgaria.iloc[0].fiscal_year != "FY24"
        or bulgaria.iloc[0].gni_reference_year != 2022
        or bulgaria.iloc[0].income_group != "Upper-middle income"
    ):
        raise cleaning.CleaningError(
            "Bulgaria 2023 does not match the reviewed frozen FY24 cell"
        )
    report = {
        "generated_at_utc": utc_now(),
        "stage": 2,
        "raw_integrity": {**integrity, "verified_before_and_after": True},
        "configuration": cleaning.CONFIG,
        "raw_baseline_recomputed": baseline,
        "baseline_discrepancies": {
            "income_workbook": "The initial inspection counted only three-uppercase-letter codes. Full workbook parsing preserves every named source row, including YUGf, without changing raw data.",
            "stage1_count": baseline["stage1_income_three_letter_rows"],
            "stage2_named_rows": audits["income_groups"][
                "source_economy_rows"
            ],
            "additional_source_codes": audits["income_groups"][
                "non_three_letter_source_codes"
            ],
        },
        "datasets": {},
        "potential_key_overlap": key_overlap(tables),
        "mapping_decisions": registry.loc[
            registry.mapping_type != "identity"
        ].to_dict("records"),
        "geographic_review": registry.loc[
            registry.decision == "retain_geographic_review"
        ].to_dict("records"),
        "bulgaria": {},
        "validation": {},
    }
    report["baseline_discrepancies"]["harmonized_pair_increase"] = (
        report["potential_key_overlap"]["common_nonmissing_primary_keys"]
        - baseline["stage1_nonmissing_primary_keys"]
    )
    report["baseline_discrepancies"]["pair_increase_reason"] = (
        "OWID_KOS -> XKX resolves Kosovo's code mismatch. Only years with "
        "nonmissing GDP contribute to the increased nonmissing-pair count."
    )
    for name, frame in tables.items():
        cleaning.validate_output(frame, name)
        report["datasets"][name] = {
            "rows": len(frame),
            "columns": len(frame.columns),
            "schema": {
                column: str(dtype) for column, dtype in frame.dtypes.items()
            },
            "audit": audits[name],
            "missingness": summarize_missingness(frame, MEASURES[name]),
        }
        if name in {"gdp", "life_expectancy"}:
            report["datasets"][name]["numeric_validity"] = numeric_diagnostics(
                frame, MEASURES[name], audits[name]
            )
        if "year" in frame:
            subset = frame.loc[frame.country_code == "BGR"]
            report["bulgaria"][name] = {
                "rows": len(subset),
                "available_values": int(subset[MEASURES[name]].notna().sum()),
                "year_range": [int(subset.year.min()), int(subset.year.max())],
                "reference_2023": subset.loc[subset.year == 2023].to_dict(
                    "records"
                ),
            }
    report["fiscal_alignment"] = {
        "observed_pairs": historical[
            ["year", "fiscal_year", "gni_reference_year"]
        ]
        .drop_duplicates()
        .sort_values("year")
        .to_dict("records"),
        "bulgaria_2023_passed": True,
        "all_year_end_alignment_passed": True,
        "alternatives_not_applied": [
            "Beginning of observation year: FY(t)",
            "Retrospective GNI reference-year t: normally FY(t+2), published later",
        ],
    }
    report["validation"] = {
        "all_schemas_passed": True,
        "unique_keys_passed": True,
        "all_rows_within_period": True,
        "all_row_accounting_passed": all(
            a["row_accounting_passed"] for a in audits.values()
        ),
        "no_analytical_merge_created": True,
        "no_imputation": True,
        "raw_snapshot_unchanged": True,
    }
    return report


def report_markdown(report: dict) -> str:
    lines = [
        "# Cleaned data quality report",
        "",
        f"Generated at {report['generated_at_utc']} by the offline cleaning pipeline.",
        "",
        "Counts and examples below are computed from the preserved snapshot. No analytical merge, EDA, statistical inference or regression was performed.",
        "",
        "## Raw snapshot and configuration",
        "",
        "```json",
        json.dumps(
            {
                "raw_integrity": report["raw_integrity"],
                "configuration": report["configuration"],
                "baseline": report["raw_baseline_recomputed"],
                "discrepancies": report["baseline_discrepancies"],
            },
            indent=2,
        ),
        "```",
        "",
        "## Before and after / disjoint row accounting",
        "",
        markdown_table(
            [
                "Table",
                "Input rows",
                "Outside period",
                "Aggregates",
                "Exact duplicates",
                "Retained",
                "Economies",
                "Reconciles",
            ],
            [
                [
                    name,
                    s["audit"]["input_rows"],
                    s["audit"]["outside_period_rows"],
                    s["audit"]["aggregate_rows"],
                    s["audit"]["exact_duplicates_removed"],
                    s["rows"],
                    s["audit"]["distinct_economies"],
                    s["audit"]["row_accounting_passed"],
                ]
                for name, s in report["datasets"].items()
            ],
        ),
        "",
        "Income input observations are meaningful economy × fiscal-year cells from the original wide table. Exclusions are sequential and never counted twice.",
        "",
    ]
    for name, summary in report["datasets"].items():
        lines += [
            f"## {name}",
            "",
            f"Validated dimensions: {summary['rows']} × {summary['columns']}.",
            "",
            markdown_table(
                ["Field", "Dtype", "Missing", "Total", "Missing %"],
                [
                    [
                        entry["field"],
                        summary["schema"][entry["field"]],
                        entry["missing"],
                        entry["total"],
                        entry["missing_percent"],
                    ]
                    for entry in summary["missingness"]["by_field"]
                ],
            ),
            "",
            "### Audit and validity",
            "",
            "```json",
            json.dumps(
                {
                    "audit": summary["audit"],
                    "numeric_validity": summary.get("numeric_validity"),
                    "coverage": {
                        key: value
                        for key, value in summary["missingness"].items()
                        if key not in {"by_field", "by_year", "by_economy"}
                    },
                },
                indent=2,
            ),
            "```",
            "",
        ]
        for label, key, columns in [
            ("Missingness by year", "by_year", ["year"]),
            (
                "Missingness by economy",
                "by_economy",
                ["country_code", "country"],
            ),
        ]:
            if key in summary["missingness"]:
                lines += [
                    f"### {label}",
                    "",
                    markdown_table(
                        columns
                        + ["Total", "Available", "Missing", "Missing %"],
                        [
                            [row[column] for column in columns]
                            + [
                                row["total"],
                                row["available"],
                                row["missing"],
                                row["missing_percent"],
                            ]
                            for row in summary["missingness"][key]
                        ],
                    ),
                    "",
                ]
    for title, key in [
        ("Mapping decisions", "mapping_decisions"),
        ("Retained geographic incompatibilities", "geographic_review"),
    ]:
        lines += [
            f"## {title}",
            "",
            markdown_table(
                [
                    "Source",
                    "Original code",
                    "Entity",
                    "Project code",
                    "Decision",
                    "Reason",
                ],
                [
                    [
                        row["source"],
                        row["source_code"],
                        row["source_entity_name"],
                        row["country_code"],
                        row["decision"],
                        row["reason"],
                    ]
                    for row in report[key]
                ],
            ),
            "",
        ]
    for title, key in [
        ("Historical alignment", "fiscal_alignment"),
        ("Bulgaria coverage", "bulgaria"),
        ("Potential cleaned key overlap", "potential_key_overlap"),
        ("Output validation", "validation"),
    ]:
        lines += [
            f"## {title}",
            "",
            "```json",
            json.dumps(report[key], indent=2),
            "```",
            "",
        ]
    lines += [
        "## Interpretation and limitations",
        "",
        "Eligibility is source-specific: individually reported economies, territories and distinct historic source rows. It is not a sovereign-state restriction. A shared code is not proof of historical territorial equivalence.",
        "",
        "CHI is not GGY or JEY. Former states are not mapped to successors. France/overseas coverage, PSE definitions and independence-era back-casting require period-specific geographic review. Unmatched UN economies retain their independent observations.",
        "",
        "Missing indicators, classifications, identifiers and absent source records are separate diagnostics. No absent rows were inserted. Selective missingness may bias future comparisons and is not assumed random.",
        "",
        "Extreme values remain intact. Quantiles and broad demographic review flags are validity checks, not EDA or model-based outlier decisions.",
        "",
        "Current metadata region labels are a snapshot, not historical geography. Current income labels were not exported. FY(t+1) is the implemented year-end convention; other conventions are future sensitivity work.",
        "",
        "This full data-rich report and all processed exports remain local pending source-specific redistribution review. See docs/data_cleaning_methodology.md and docs/data_sources.md. No statistical conclusions are implied.",
        "",
    ]
    return "\n".join(lines)


def processed_dictionary(tables: dict, base: str) -> str:
    """Append observed independent output schemas to the existing raw dictionary."""
    marker = "\n## Cleaned source schemas\n"
    # Read dictionaries generated with the legacy heading as well.
    base = base.replace("\n## Stage 2 processed source schemas\n", marker)
    raw_section = base.partition(marker)[0].rstrip()
    units = {
        "country_code": "Project identifier, not a universal ISO guarantee",
        "country": "Canonical English display label selected by reviewed source identifiers",
        "year": "Analytical calendar year, 2000–2023",
        "gdp_per_capita_ppp": "Constant 2021 international dollars/person; source precision preserved",
        "life_expectancy": "Period years at birth, both sexes, historical estimates",
        "income_group": "Historical Atlas-GNI income category; null remains unclassified",
        "fiscal_year": "Original WB FY label; FY(t+1) for observation year t",
        "gni_reference_year": "Actual workbook GNI calendar-year header, normally t−1",
        "income_group_raw": "Original source code/annotation; '..' retained; blank cells null",
        "region": "Current WB region label, trimmed; not a historical geography panel",
        "metadata_vintage": "Actual UTC retrieval time of current WB country metadata",
        "source_country_code": "Original WB/OWID/workbook source identifier, preserved",
        "source_country_name": "Original source economy label, preserved",
        "source_country_id": "Original WB two-character API identifier; literal NA is Namibia",
    }
    lines = [
        raw_section,
        "",
        "## Cleaned source schemas",
        "",
        "Generated from validated output tables by scripts/clean_data.py. These independent "
        "source tables supply the integration pipeline. Full CSVs and manifests "
        "are generated locally and ignored by Git. Re-run cleaning after changing inputs or code.",
        "",
    ]
    for name, frame in tables.items():
        lines += [
            f"### {FILENAMES[name]}",
            "",
            f"Observed shape: {frame.shape[0]} rows × {frame.shape[1]} columns. "
            + (
                "Key: country_code."
                if name == "country_metadata"
                else "Key: (country_code, year)."
            ),
            "",
            markdown_table(
                ["Field", "Dtype", "Meaning / unit", "Missing behavior"],
                [
                    [
                        column,
                        str(frame[column].dtype),
                        units[column],
                        f"{int(frame[column].isna().sum())} nulls observed; no imputation",
                    ]
                    for column in frame
                ],
            ),
            "",
        ]
    lines += [
        "Source identifiers and names are audit fields, not alternative join keys. Nullable "
        "strings are preserved during CSV reading with keep_default_na=False and na_values=['']; "
        "the literal WB identifier NA must not become missing. Former-source codes (including "
        "YUGf) remain distinct and require historical eligibility review during integration.",
        "",
    ]
    return "\n".join(lines)


def publish_files(payloads: dict[Path, bytes]) -> None:
    """Replace complete temporary files and roll back ordinary IO failures."""
    previous = {
        path: path.read_bytes() if path.exists() else None for path in payloads
    }
    staged = {}
    replaced = []
    try:
        for path, content in payloads.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=path.parent, delete=False
            ) as handle:
                staged[path] = Path(handle.name)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
        for path, temporary in staged.items():
            temporary.replace(path)
            replaced.append(path)
    except OSError:
        for path in reversed(replaced):
            if previous[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, previous[path])
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)


def run_pipeline(
    raw: Path = RAW,
    processed: Path | None = None,
    reports: Path | None = None,
    registry_path: Path = cleaning.REGISTRY,
) -> dict:
    processed = processed or ROOT / "data/processed"
    reports = reports or ROOT / "reports"
    try:
        tables, audits, integrity = cleaning.build_cleaned_tables(
            raw, registry_path
        )
        report = generate_cleaning_report(
            tables, audits, integrity, raw, registry_path
        )
        manifest = {
            "schema_version": 1,
            "stage": 2,
            "processed_at_utc": utc_now(),
            "raw_snapshot": integrity,
            "configuration": cleaning.CONFIG,
            "registry_sha256": sha256_bytes(registry_path.read_bytes()),
            "implementation_sha256": {
                name: sha256_bytes((ROOT / "scripts" / name).read_bytes())
                for name in [
                    "clean_data.py",
                    "cleaning_report.py",
                    "inspect_data.py",
                    "download_data.py",
                ]
            },
            "outputs": {},
        }
        payloads = {}
        for name, frame in tables.items():
            content = output_bytes(frame)
            reloaded = parse_output(content, name)
            cleaning.validate_output(reloaded, name)
            pd.testing.assert_frame_equal(frame, reloaded)
            path = processed / FILENAMES[name]
            payloads[path] = content
            manifest["outputs"][name] = {
                "file": FILENAMES[name],
                "sha256": sha256_bytes(content),
                "size_bytes": len(content),
                "rows": len(frame),
                "columns": list(frame),
                "dtypes": {
                    column: str(dtype)
                    for column, dtype in frame.dtypes.items()
                },
            }
        if cleaning.verify_raw_snapshot(raw) != integrity:
            raise cleaning.CleaningError(
                "Raw snapshot changed before publication"
            )
        report["output_checksums"] = manifest["outputs"]
        payloads[reports / "data_quality_cleaned.json"] = (
            json.dumps(report, indent=2, allow_nan=False, ensure_ascii=False)
            + "\n"
        ).encode()
        payloads[reports / "data_quality_cleaned.md"] = report_markdown(
            report
        ).encode()
        if processed.resolve() == (ROOT / "data/processed").resolve():
            dictionary = ROOT / "docs/data_dictionary.md"
            payloads[dictionary] = processed_dictionary(
                tables, dictionary.read_text(encoding="utf-8")
            ).encode()
        payloads[processed / "manifest.json"] = (
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        ).encode()
        publish_files(payloads)
        verify_processed_snapshot(processed, raw, registry_path)
        return manifest
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        atomic_write(
            reports / "execution/cleaning_failure.json",
            (
                json.dumps(
                    {
                        "failed_at_utc": utc_now(),
                        "error": f"{type(error).__name__}: {error}",
                        "recovery": "Restore frozen inputs or review registry/validation error; no automatic download, provenance editing or averaging of conflicting rows.",
                    },
                    indent=2,
                )
                + "\n"
            ).encode(),
        )
        raise


def verify_processed_snapshot(
    processed: Path | None = None,
    raw: Path = RAW,
    registry_path: Path = cleaning.REGISTRY,
) -> dict:
    processed = processed or ROOT / "data/processed"
    manifest = json.loads((processed / "manifest.json").read_bytes())
    if set(manifest["outputs"]) != set(FILENAMES):
        raise cleaning.CleaningError("Incomplete processed manifest")
    current = cleaning.verify_raw_snapshot(raw)
    if current != manifest["raw_snapshot"]:
        raise cleaning.CleaningError(
            "Processed files refer to a different raw snapshot"
        )
    if manifest["registry_sha256"] != sha256_bytes(registry_path.read_bytes()):
        raise cleaning.CleaningError(
            "Processed files refer to a different registry"
        )
    for name, checksum in manifest["implementation_sha256"].items():
        if checksum != sha256_bytes((ROOT / "scripts" / name).read_bytes()):
            raise cleaning.CleaningError(
                "Processed files refer to changed implementation; rerun cleaning"
            )
    tables = {}
    for name, entry in manifest["outputs"].items():
        if entry["file"] != FILENAMES[name]:
            raise cleaning.CleaningError("Unexpected processed filename")
        content = (processed / entry["file"]).read_bytes()
        if (
            sha256_bytes(content) != entry["sha256"]
            or len(content) != entry["size_bytes"]
        ):
            raise cleaning.CleaningError(f"Invalid output checksum: {name}")
        frame = parse_output(content, name)
        cleaning.validate_output(frame, name)
        if len(frame) != entry["rows"] or list(frame) != entry["columns"]:
            raise cleaning.CleaningError(
                f"Invalid output manifest schema: {name}"
            )
        tables[name] = frame
    return tables
