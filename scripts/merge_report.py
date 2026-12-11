"""Computed integration audit and safely validated analytical output publication."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pandas as pd

if __package__:
    from . import merge_data as merging
    from .cleaning_report import output_bytes, publish_files, rate
    from .download_data import RAW, ROOT, atomic_write, sha256_bytes, utc_now
    from .inspect_data import markdown_table
else:
    import merge_data as merging
    from cleaning_report import output_bytes, publish_files, rate
    from download_data import RAW, ROOT, atomic_write, sha256_bytes, utc_now
    from inspect_data import markdown_table

OUTPUTS = {
    "audit": "merged_dataset.csv",
    "panel": "analysis_panel.csv",
    "cross_section": "analysis_2023.csv",
    "unmatched": "unmatched_keys.csv",
}
AUDIT_SCHEMA = ["audit_category", "country_code", "country", "year", "reason"]


def records(frame: pd.DataFrame) -> list[dict]:
    return frame.astype(object).where(pd.notna(frame), None).to_dict("records")


def build_unmatched_audit(
    tables: dict, merged: pd.DataFrame, geography: pd.DataFrame
) -> pd.DataFrame:
    pieces = []

    def add(frame: pd.DataFrame, category: str, reason: str) -> None:
        part = frame[["country_code", "country", "year"]].copy()
        part["audit_category"] = category
        part["reason"] = reason
        pieces.append(part[AUDIT_SCHEMA])

    add(
        merged.loc[merged.primary_merge_status.eq("left_only")],
        "gdp_only",
        "Life source record absent",
    )
    add(
        merged.loc[merged.primary_merge_status.eq("right_only")],
        "life_only",
        "GDP source record absent",
    )
    union = set(merged[merging.KEYS].itertuples(index=False, name=None))
    income = tables["income_groups"]
    income_only = ~pd.MultiIndex.from_frame(income[merging.KEYS]).isin(union)
    add(
        income.loc[income_only],
        "income_only",
        "Historical classification key outside primary-indicator union; not added",
    )
    add(
        merged.loc[~merged.income_source_present],
        "income_record_absent",
        "No historical classification record",
    )
    add(
        merged.loc[merged.income_source_present & merged.income_group.isna()],
        "income_value_missing",
        "Present historical record with missing class",
    )
    add(
        merged.loc[~merged.metadata_source_present],
        "metadata_absent",
        "Current metadata record absent; does not itself exclude",
    )
    for status in ["Incompatible", "Unresolved"]:
        add(
            merged.loc[merged.geography_review_status.eq(status)],
            "geography_" + status.lower(),
            "See evidence-linked geographic interval register",
        )
    excluded = merged.loc[
        ~merged.analysis_eligible,
        ["country_code", "country", "year", "analysis_exclusion_reasons"],
    ].copy()
    excluded = excluded.rename(
        columns={"analysis_exclusion_reasons": "reason"}
    )
    excluded["audit_category"] = "analysis_excluded"
    pieces.append(excluded[AUDIT_SCHEMA])
    result = (
        pd.concat(pieces, ignore_index=True)
        .sort_values(["audit_category", "country_code", "year"], kind="stable")
        .reset_index(drop=True)
    )
    for column in AUDIT_SCHEMA:
        result[column] = result[column].astype(
            "int64" if column == "year" else "string"
        )
    if result.duplicated(["audit_category", *merging.KEYS]).any():
        raise merging.MergeError("Duplicate unmatched-audit category/key")
    return result


def coverage(frame: pd.DataFrame, groups: list[str]) -> list[dict]:
    summary = (
        frame.groupby(groups, dropna=False)
        .agg(
            union_rows=("year", "size"),
            primary_pairs=("primary_pair_complete", "sum"),
            geography_eligible=("geography_eligible", "sum"),
            analytical_rows=("analysis_eligible", "sum"),
            income_analytical_rows=("income_analysis_eligible", "sum"),
            direct_life_review_flags=("life_expectancy_review_flag", "sum"),
        )
        .reset_index()
    )
    summary["analytical_coverage_percent_of_union"] = (
        summary.analytical_rows.div(summary.union_rows).mul(100)
    )
    return records(summary)


def generate_merge_report(
    tables: dict,
    outputs: dict,
    geography: pd.DataFrame,
    life_review: pd.DataFrame,
    fingerprint: dict,
) -> dict:
    audit, panel, cross = (
        outputs[name] for name in ["audit", "panel", "cross_section"]
    )
    gdp_keys = set(
        tables["gdp"][merging.KEYS].itertuples(index=False, name=None)
    )
    life_keys = set(
        tables["life_expectancy"][merging.KEYS].itertuples(
            index=False, name=None
        )
    )
    report = {
        "generated_at_utc": utc_now(),
        "stage": 3,
        "configuration": merging.CONFIG,
        "input_integrity": fingerprint,
        "frozen_inputs_unchanged": True,
        "inputs": {
            name: {
                "rows": len(table),
                "columns": len(table.columns),
                "economies": int(table.country_code.nunique()),
                "schema": {
                    column: str(dtype)
                    for column, dtype in table.dtypes.items()
                },
            }
            for name, table in tables.items()
        },
        "key_reconciliation": {
            "gdp_keys": len(gdp_keys),
            "life_keys": len(life_keys),
            "matched_keys": len(gdp_keys & life_keys),
            "gdp_only_keys": len(gdp_keys - life_keys),
            "life_only_keys": len(life_keys - gdp_keys),
            "union_keys": len(gdp_keys | life_keys),
            "outer_identity_passed": len(audit)
            == len(gdp_keys) + len(life_keys) - len(gdp_keys & life_keys),
            "gdp_match_rate_percent": rate(
                len(gdp_keys & life_keys), len(gdp_keys)
            ),
            "life_match_rate_percent": rate(
                len(gdp_keys & life_keys), len(life_keys)
            ),
        },
        "availability": {
            "complete_primary_pairs": int(audit.primary_pair_complete.sum()),
            "complete_primary_and_income": int(
                (
                    audit.primary_pair_complete & audit.income_group_complete
                ).sum()
            ),
            "gdp_record_absent": int((~audit.gdp_source_present).sum()),
            "gdp_explicit_value_missing": int(
                (
                    audit.gdp_source_present & audit.gdp_per_capita_ppp.isna()
                ).sum()
            ),
            "gdp_total_nulls_in_union": int(
                audit.gdp_per_capita_ppp.isna().sum()
            ),
            "life_record_absent": int((~audit.life_source_present).sum()),
            "life_explicit_value_missing": int(
                (
                    audit.life_source_present & audit.life_expectancy.isna()
                ).sum()
            ),
            "life_total_nulls_in_union": int(
                audit.life_expectancy.isna().sum()
            ),
            "income_record_absent": int((~audit.income_source_present).sum()),
            "income_explicit_classification_missing": int(
                (audit.income_source_present & audit.income_group.isna()).sum()
            ),
            "income_total_nulls_in_union": int(
                audit.income_group.isna().sum()
            ),
            "metadata_record_absent": int(
                (~audit.metadata_source_present).sum()
            ),
            "region_current_missing": int(audit.region_current.isna().sum()),
        },
        "outputs": {
            name: {
                "rows": len(table),
                "columns": len(table.columns),
                "economies": int(table.country_code.nunique()),
                "schema": {
                    column: str(dtype)
                    for column, dtype in table.dtypes.items()
                },
            }
            for name, table in outputs.items()
        },
        "geographic_review": records(geography),
        "life_expectancy_review": records(life_review),
        "geography_counts": {
            str(k): int(v)
            for k, v in audit.geography_review_status.value_counts().items()
        },
        "geography_excluded_complete_pairs": int(
            (~audit.geography_eligible & audit.primary_pair_complete).sum()
        ),
        "life_flags": {
            column: {
                "audit": int(audit[column].sum()),
                "panel": int(panel[column].sum()),
                "cross_section": int(cross[column].sum()),
            }
            for column in [
                "life_expectancy_review_flag",
                "life_unusual_level_flag",
                "life_annual_change_flag",
                "life_adjacent_year_flag",
                "life_methodology_concern_flag",
            ]
        },
        "disjoint_primary_exclusion_counts": {
            str(k): int(v)
            for k, v in audit.analysis_exclusion_reason.dropna()
            .value_counts()
            .items()
        },
        "overlapping_exclusion_counts": {},
        "coverage_by_year": coverage(audit, ["year"]),
        "coverage_by_economy": coverage(audit, ["country_code", "country"]),
        "coverage_by_historical_income": coverage(audit, ["income_group"]),
        "cross_section_2023": {
            "rows": len(cross),
            "economies": int(cross.country_code.nunique()),
            "income_available": int(cross.income_group_complete.sum()),
            "missing_income": int(cross.income_group.isna().sum()),
            "missing_current_metadata": int(
                (~cross.metadata_source_present).sum()
            ),
        },
        "raw_name_differences": {
            "matched_rows_with_different_source_labels": int(
                audit.source_name_difference_flag.sum()
            ),
            "examples": records(
                audit.loc[
                    audit.source_name_difference_flag,
                    [
                        "country_code",
                        "gdp_source_country_name",
                        "life_source_country_name",
                    ],
                ]
                .drop_duplicates()
                .head(12)
            ),
            "decision": "Expected source-label differences are preserved; canonical registry labels must agree",
        },
        "unmatched_audit_category_counts": {
            str(k): int(v)
            for k, v in outputs["unmatched"]
            .audit_category.value_counts()
            .items()
        },
        "bulgaria": {},
        "validation": {},
    }
    for reason in [
        "gdp_record_absent",
        "life_record_absent",
        "gdp_value_missing",
        "life_value_missing",
        "geography_incompatible",
        "geography_unresolved",
    ]:
        report["overlapping_exclusion_counts"][reason] = int(
            audit.analysis_exclusion_reasons.fillna("")
            .str.split(";")
            .map(lambda reasons: reason in reasons)
            .sum()
        )
    for name in ["audit", "panel", "cross_section"]:
        selected = outputs[name].loc[outputs[name].country_code.eq("BGR")]
        report["bulgaria"][name] = {
            "rows": len(selected),
            "eligible": int(selected.analysis_eligible.sum()),
            "reference_2023": records(selected.loc[selected.year.eq(2023)]),
        }
    bgr = panel.loc[panel.country_code.eq("BGR") & panel.year.eq(2023)]
    if (
        len(bgr) != 1
        or bgr.iloc[0].income_group != "Upper-middle income"
        or bgr.iloc[0].fiscal_year != "FY24"
        or bgr.iloc[0].gni_reference_year != 2022
    ):
        raise merging.MergeError(
            "Bulgaria 2023 frozen classification/eligibility validation failed"
        )
    reconciles = len(audit) == len(panel) + sum(
        report["disjoint_primary_exclusion_counts"].values()
    )
    if not reconciles:
        raise merging.MergeError("Analytical exclusion accounting failed")
    report["validation"] = {
        "input_snapshots_verified": True,
        "primary_one_to_one": True,
        "income_one_to_one": True,
        "metadata_many_to_one": True,
        "union_and_exclusions_reconcile": reconciles,
        "unique_output_keys": True,
        "all_years_in_period": True,
        "cross_section_unique_economies": True,
        "income_alignment_verified": True,
        "reviewed_values_unchanged": True,
        "missingness_preserved": True,
        "no_eda_or_inference": True,
    }
    return report


def report_markdown(report: dict) -> str:
    lines = [
        "# Integrated data quality report",
        "",
        f"Generated at {report['generated_at_utc']} from verified local inputs.",
        "",
        "Audit integration and sample preparation only: no substantive EDA, statistical visualization, hypothesis test or fitted model.",
        "",
    ]
    for title, key in [
        ("Frozen input integrity", "input_integrity"),
        ("Configuration", "configuration"),
        ("Key cardinality and match rates", "key_reconciliation"),
        ("Availability versus explicit missing values", "availability"),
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
        "## Input and output dimensions",
        "",
        markdown_table(
            ["Role", "Table", "Rows", "Columns", "Economies"],
            [
                [
                    role,
                    name,
                    entry["rows"],
                    entry["columns"],
                    entry["economies"],
                ]
                for role in ["inputs", "outputs"]
                for name, entry in report[role].items()
            ],
        ),
        "",
    ]
    for title, key in [
        ("Geographic decisions", "geographic_review"),
        ("All flagged life expectancy observations", "life_expectancy_review"),
    ]:
        data = report[key]
        lines += [
            f"## {title}",
            "",
            markdown_table(
                list(data[0]), [list(row.values()) for row in data]
            ),
            "",
        ]
    for title, key in [
        ("Geography counts", "geography_counts"),
        (
            "Sensitivity flags (no sensitivity analysis performed)",
            "life_flags",
        ),
        (
            "Disjoint first-reason exclusion accounting",
            "disjoint_primary_exclusion_counts",
        ),
        (
            "Overlapping exclusion reasons (do not sum)",
            "overlapping_exclusion_counts",
        ),
        ("2023 cross-section", "cross_section_2023"),
        ("Bulgaria", "bulgaria"),
        ("Original source-label differences", "raw_name_differences"),
        ("Unmatched-key audit counts", "unmatched_audit_category_counts"),
        ("Validation", "validation"),
    ]:
        lines += [
            f"## {title}",
            "",
            "```json",
            json.dumps(report[key], indent=2, ensure_ascii=False),
            "```",
            "",
        ]
    for title, key in [
        ("Coverage by year", "coverage_by_year"),
        ("Coverage by economy", "coverage_by_economy"),
        (
            "Coverage by historical income category",
            "coverage_by_historical_income",
        ),
    ]:
        data = report[key]
        lines += [
            f"## {title}",
            "",
            markdown_table(
                list(data[0]), [list(row.values()) for row in data]
            ),
            "",
        ]
    lines += [
        "## Observed analytical schema",
        "",
        markdown_table(
            ["Field", "Dtype"],
            list(report["outputs"]["audit"]["schema"].items()),
        ),
        "",
        "## Interpretation and limitations",
        "",
        "Match rates use the GDP and life source key counts as different denominators. They describe key presence, not complete values or analytical eligibility. Coverage percentages use the primary union within each stated subgroup.",
        "",
        "The panel is geography-eligible with both primary values. Income completeness is analysis-specific; missing income or current metadata does not independently remove a pair. It may be unbalanced; no missing observations were fabricated.",
        "",
        "Unresolved FRA/PSE and historical transition intervals are retained in the audit and conservatively excluded from the primary panel. Decisions can alter sample composition; registry evidence and temporal boundaries are explicit.",
        "",
        "All reviewed life values remain unchanged. Published FRED/WB agreement can share UN origins and is not independent confirmation. Context does not verify exact annual mortality allocation. Review flags and adjacent-year markers support the notebook's separate sensitivity comparisons.",
        "",
        "Current region metadata is not historical geography. Country-year observations are dependent within economies, and cross-sectional dependence remains possible. Unweighted country summaries do not estimate population-weighted global or individual life expectancy.",
        "",
        "Full data artifacts remain local under the source-specific licensing policy. This report documents preparation; the notebook presents the substantive analysis. See docs/data_merging_methodology.md for evidence and analytical scope.",
        "",
    ]
    return "\n".join(lines)


def parse_analytical_output(content: bytes, role: str) -> pd.DataFrame:
    columns = AUDIT_SCHEMA if role == "unmatched" else merging.SCHEMA
    dtypes = {column: "string" for column in columns}
    dtypes["year"] = "int64"
    if role != "unmatched":
        dtypes.update({column: "bool" for column in merging.BOOL_COLUMNS})
        dtypes.update(
            {column: "float64" for column in merging.NUMERIC_COLUMNS}
        )
        dtypes["gni_reference_year"] = "Int64"
    return pd.read_csv(
        io.BytesIO(content),
        dtype=dtypes,
        float_precision="round_trip",
        keep_default_na=False,
        na_values=[""],
    )


def analytical_dictionary(outputs: dict, base: str) -> str:
    marker = "\n## Integrated analytical schemas\n"
    # Accept dictionaries generated with the legacy heading.
    base = base.replace("\n## Stage 3 merged analytical schemas\n", marker)
    lines = [
        base.partition(marker)[0].rstrip(),
        "",
        "## Integrated analytical schemas",
        "",
        "Generated from validated integrated outputs. The audit retains the primary key union; "
        "the panel requires geography and both primary values; the 2023 table is a panel slice. "
        "No imputation or statistical analysis is implied. See data_merging_methodology.md.",
        "",
        markdown_table(
            ["Local output", "Rows", "Columns", "Key"],
            [
                [
                    OUTPUTS[role],
                    len(frame),
                    len(frame.columns),
                    "(audit_category, country_code, year)"
                    if role == "unmatched"
                    else "country_code (2023)"
                    if role == "cross_section"
                    else "(country_code, year)",
                ]
                for role, frame in outputs.items()
            ],
        ),
        "",
    ]
    descriptions = {
        "country_code": "Reviewed project identifier, not a universal ISO guarantee",
        "country": "Canonical label checked across cleaned sources; names are not join keys",
        "year": "Calendar observation label, 2000–2023; source timing limitations documented",
        "gdp_per_capita_ppp": "Original GDP PPP, constant 2021 international dollars/person",
        "life_expectancy": "Original both-sexes period life expectancy at birth, historical estimates, years",
        "log_gdp": "Natural logarithm ln(GDP PPP), only for positive nonmissing original GDP",
        "income_group": "Historical Atlas-GNI income group; null does not exclude primary pairs",
        "fiscal_year": "Original FY(t+1) label for the December 31 classification",
        "gni_reference_year": "Actual workbook GNI reference year, normally t−1; nullable integer",
        "income_group_raw": "Original income code; '..' and annotations preserved, blank cells null",
        "region_current": "Current WB source region, not verified historical geography",
        "metadata_vintage": "Actual UTC retrieval of current WB country metadata",
        "primary_merge_status": "left_only / right_only / both, based on key presence, not value completeness",
        "source_name_difference_flag": "Original GDP and life source labels differ; canonical names validated",
        "geography_review_status": "Compatible / compatible with limitations / incompatible / unresolved",
        "geography_review_issue": "Evidence-linked geographic interval issue/rationale or declared default",
        "geography_eligible": "Geographic status is compatible or compatible with documented limitations",
        "life_review_status": "Saved review classification for a directly flagged key, otherwise null",
        "life_review_concern": "Survey allocation, shock-context or recovery event description",
        "life_expectancy_review_flag": "Direct key flagged by the preserved cleaning screen",
        "life_unusual_level_flag": "Review-only level below 20 or above 120 years; no replacement",
        "life_annual_change_flag": "Review-only consecutive-year absolute change above 10 years",
        "life_adjacent_year_flag": "Previous/next year of a direct flag, excluding directly flagged keys",
        "life_methodology_concern_flag": "Direct reviewed key retains an annual estimation/timing concern",
        "primary_pair_complete": "Both primary records present and both values nonmissing",
        "income_group_complete": "Income record present and historical classification nonmissing",
        "analysis_eligible": "Primary pair complete AND geography eligible; review flags do not independently exclude",
        "income_analysis_eligible": "Analysis eligible AND historical income group complete",
        "analysis_exclusion_reason": "Disjoint first exclusion reason; null for an eligible row",
        "analysis_exclusion_reasons": "All overlapping exclusion reasons; do not sum across reasons",
    }
    frame = outputs["audit"]
    rows = []
    for column, dtype in frame.dtypes.items():
        description = descriptions.get(column)
        if description is None:
            description = (
                "Boolean source-record presence; separate from nonmissing value"
                if column.endswith("_source_present")
                else "Original source identifier/name retained with an unambiguous source prefix; GDP source id NA is Namibia"
            )
        rows.append(
            [column, str(dtype), description, int(frame[column].isna().sum())]
        )
    lines += [
        markdown_table(
            ["Field", "Dtype", "Meaning / unit", "Audit null count"], rows
        ),
        "",
        "unmatched_keys.csv contains audit_category, country_code, country, year and reason. "
        "A key may have several distinct audit categories; those overlapping categories are not disjoint removals. "
        "CSV readers use keep_default_na=False and na_values=[''] to preserve literal identifiers.",
        "",
    ]
    return "\n".join(lines)


def run_merge_pipeline(
    processed: Path = merging.PROCESSED,
    reports: Path | None = None,
    raw: Path = RAW,
    geographic_path: Path = merging.GEO_REVIEW,
    life_review_path: Path = merging.LIFE_REVIEW,
) -> dict:
    reports = reports or ROOT / "reports"
    try:
        tables = merging.load_verified_processed_data(processed, raw)
        before = merging.snapshot_fingerprint(processed, raw)
        geography = merging.read_geographic_review(geographic_path)
        life_review = merging.read_life_review(
            tables["life_expectancy"], life_review_path
        )
        outputs = merging.build_datasets(tables, geography, life_review)
        outputs["unmatched"] = build_unmatched_audit(
            tables, outputs["audit"], geography
        )
        report = generate_merge_report(
            tables, outputs, geography, life_review, before
        )
        manifest = {
            "schema_version": 1,
            "stage": 3,
            "generated_at_utc": utc_now(),
            "input_snapshot": before,
            "configuration": merging.CONFIG,
            "review_sha256": {
                "geography": sha256_bytes(geographic_path.read_bytes()),
                "life": sha256_bytes(life_review_path.read_bytes()),
            },
            "implementation_sha256": {
                name: sha256_bytes((ROOT / "scripts" / name).read_bytes())
                for name in ["merge_data.py", "merge_report.py"]
            },
            "outputs": {},
        }
        payloads = {}
        for role, frame in outputs.items():
            content = output_bytes(frame)
            loaded = parse_analytical_output(content, role)
            pd.testing.assert_frame_equal(frame, loaded)
            if role != "unmatched":
                merging.validate_merged_dataset(loaded, role)
            manifest["outputs"][role] = {
                "file": OUTPUTS[role],
                "sha256": sha256_bytes(content),
                "size_bytes": len(content),
                "rows": len(frame),
                "columns": list(frame),
                "dtypes": {
                    column: str(dtype)
                    for column, dtype in frame.dtypes.items()
                },
            }
            payloads[processed / OUTPUTS[role]] = content
        if merging.snapshot_fingerprint(processed, raw) != before:
            raise merging.MergeError(
                "Frozen input changed during integration; no analytical generation published"
            )
        report["output_checksums"] = manifest["outputs"]
        payloads[reports / "data_quality_merged.json"] = (
            json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
            + "\n"
        ).encode()
        payloads[reports / "data_quality_merged.md"] = report_markdown(
            report
        ).encode()
        if processed.resolve() == merging.PROCESSED.resolve():
            dictionary = ROOT / "docs/data_dictionary.md"
            payloads[dictionary] = analytical_dictionary(
                outputs, dictionary.read_text(encoding="utf-8")
            ).encode()
        payloads[processed / "analytical_manifest.json"] = (
            json.dumps(manifest, indent=2) + "\n"
        ).encode()
        publish_files(payloads)
        verify_analytical_snapshot(
            processed, raw, geographic_path, life_review_path
        )
        return manifest
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        atomic_write(
            reports / "execution/merge_failure.json",
            (
                json.dumps(
                    {
                        "failed_at_utc": utc_now(),
                        "error": f"{type(error).__name__}: {error}",
                        "recovery": "Restore frozen inputs or explicitly review schema/keys/configuration. No live refresh, value substitution or silent duplicate resolution.",
                    },
                    indent=2,
                )
                + "\n"
            ).encode(),
        )
        raise


def verify_analytical_snapshot(
    processed: Path = merging.PROCESSED,
    raw: Path = RAW,
    geographic_path: Path = merging.GEO_REVIEW,
    life_review_path: Path = merging.LIFE_REVIEW,
) -> dict:
    manifest = json.loads(
        (processed / "analytical_manifest.json").read_bytes()
    )
    if (
        set(manifest["outputs"]) != set(OUTPUTS)
        or manifest["configuration"] != merging.CONFIG
    ):
        raise merging.MergeError("Incomplete/stale analytical manifest")
    if (
        merging.snapshot_fingerprint(processed, raw)
        != manifest["input_snapshot"]
    ):
        raise merging.MergeError(
            "Analytical manifest refers to changed inputs"
        )
    expected = {
        "geography": sha256_bytes(geographic_path.read_bytes()),
        "life": sha256_bytes(life_review_path.read_bytes()),
    }
    if expected != manifest["review_sha256"]:
        raise merging.MergeError(
            "Analytical manifest refers to changed review decisions"
        )
    for name, checksum in manifest["implementation_sha256"].items():
        if sha256_bytes((ROOT / "scripts" / name).read_bytes()) != checksum:
            raise merging.MergeError(
                "Analytical implementation changed; rerun merging"
            )
    outputs = {}
    for role, entry in manifest["outputs"].items():
        if entry["file"] != OUTPUTS[role]:
            raise merging.MergeError("Unexpected analytical filename")
        content = (processed / entry["file"]).read_bytes()
        if (
            sha256_bytes(content) != entry["sha256"]
            or len(content) != entry["size_bytes"]
        ):
            raise merging.MergeError(f"Analytical checksum failed: {role}")
        frame = parse_analytical_output(content, role)
        if (
            len(frame) != entry["rows"]
            or list(frame) != entry["columns"]
            or {c: str(t) for c, t in frame.dtypes.items()} != entry["dtypes"]
        ):
            raise merging.MergeError(
                f"Analytical manifest dimensions/schema mismatch: {role}"
            )
        if role != "unmatched":
            merging.validate_merged_dataset(frame, role)
        outputs[role] = frame
    pd.testing.assert_frame_equal(
        merging.build_analytical_panel(outputs["audit"]), outputs["panel"]
    )
    pd.testing.assert_frame_equal(
        merging.build_cross_section(outputs["panel"]), outputs["cross_section"]
    )
    return outputs
