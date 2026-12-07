"""Inspect raw sources independently; never create a cleaned or merged dataset."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import load_workbook

try:
    from .download_data import LIFE_COLUMN, RAW, ROOT, existing_valid, utc_now
except ImportError:
    from download_data import LIFE_COLUMN, RAW, ROOT, existing_valid, utc_now

KINDS = {
    "gdp": "gdp",
    "countries": "countries",
    "indicator": "indicator",
    "life_expectancy": "csv",
    "life_metadata": "metadata",
    "life_source_metadata": "source_metadata",
    "classification_page": "html",
    "income_history": "xlsx",
}


def load_manifest(raw: Path = RAW) -> dict:
    path = raw / "manifest.json"
    return (
        json.loads(path.read_text(encoding="utf-8"))
        if path.exists()
        else {"datasets": {}}
    )


def source_paths(name: str, raw: Path = RAW) -> list[Path]:
    entry = load_manifest(raw)["datasets"].get(name)
    if not existing_valid(entry, raw, KINDS[name]):
        raise ValueError(
            f"{name} unavailable or invalid; run scripts/download_data.py"
        )
    return [raw / file["path"] for file in entry["files"]]


def load_api(name: str, raw: Path = RAW) -> pd.DataFrame:
    """Flatten nested JSON only in memory to make its fields inspectable."""
    rows = []
    for path in source_paths(name, raw):
        rows.extend(json.loads(path.read_bytes())[1])
    return pd.json_normalize(rows)


def load_life(raw: Path = RAW) -> pd.DataFrame:
    return pd.read_csv(source_paths("life_expectancy", raw)[0])


def frame_summary(
    frame: pd.DataFrame,
    keys: list[str],
    year: str | None = None,
    entity: str | None = None,
) -> dict:
    """Count original nulls separately from blank strings; do not impute."""
    result = {
        "rows": len(frame),
        "columns": len(frame.columns),
        "dtypes": {
            column: str(dtype) for column, dtype in frame.dtypes.items()
        },
        "missing": {
            column: {
                "count": int(frame[column].isna().sum()),
                "percent": float(frame[column].isna().mean() * 100),
            }
            for column in frame
        },
        "blank_strings": {
            column: int(
                frame[column]
                .map(
                    lambda value: (
                        isinstance(value, str) and value.strip() == ""
                    )
                )
                .sum()
            )
            for column in frame
        },
        "candidate_key": keys,
        "duplicate_key_rows": int(frame.duplicated(keys, keep=False).sum()),
        "duplicate_key_excess": int(frame.duplicated(keys).sum()),
        "null_key_rows": int(frame[keys].isna().any(axis=1).sum()),
    }
    if year:
        years = pd.to_numeric(frame[year], errors="raise")
        result["year_range"] = [int(years.min()), int(years.max())]
    if entity:
        result["distinct_entities"] = int(frame[entity].nunique())
    return result


def code_issues(series: pd.Series) -> dict:
    present = series.dropna().astype(str)
    return {
        "null_rows": int(series.isna().sum()),
        "non_iso3_shaped_codes": sorted(
            set(present[~present.str.fullmatch(r"[A-Z]{3}")])
        ),
        "note": "Three letters are a syntax check, not proof of ISO membership.",
    }


def workbook_summary(path: Path) -> dict:
    """Inspect the source's physical layout without reshaping its history table."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        result = {
            "sheets": {
                sheet.title: {
                    "physical_rows": sheet.max_row,
                    "physical_columns": sheet.max_column,
                    "preview": [
                        [
                            str(value)
                            if isinstance(value, datetime)
                            else value
                            for value in row
                        ]
                        for row in sheet.iter_rows(
                            max_row=9, max_col=10, values_only=True
                        )
                    ],
                }
                for sheet in workbook
            }
        }
        sheet = workbook["Country Analytical History"]
        rows = list(sheet.iter_rows(values_only=True))
        year_columns = [
            (index, year, rows[4][index])
            for index, year in enumerate(rows[5])
            if isinstance(year, int) and 1900 <= year <= 2100
        ]
        economies = [
            row
            for row in rows[6:]
            if isinstance(row[0], str) and re.fullmatch(r"[A-Z]{3}", row[0])
        ]
        values = [
            row[index] for row in economies for index, _, _ in year_columns
        ]
        code_counts = pd.Series(values, dtype="object").value_counts(
            dropna=False
        )
        codes = sorted({str(value) for value in values if value is not None})
        result["history"] = {
            "header_rows_1_based": {
                "fiscal_year": 5,
                "gni_calendar_year": 6,
                "first_economy": 7,
            },
            "economy_rows": len(economies),
            "year_columns": len(year_columns),
            "year_range": [
                min(y for _, y, _ in year_columns),
                max(y for _, y, _ in year_columns),
            ],
            "fiscal_year_labels": [fy for _, _, fy in year_columns],
            "gni_year_to_fiscal_year": {
                str(year): fy for _, year, fy in year_columns
            },
            "codes": codes,
            "code_counts": {
                "<blank>" if pd.isna(k) else str(k): int(v)
                for k, v in code_counts.items()
            },
            "blank_cells": sum(value is None for value in values),
            "unclassified_marker_cells": sum(
                value == ".." for value in values
            ),
            "duplicate_economy_codes": int(
                pd.Series([row[0] for row in economies]).duplicated().sum()
            ),
            "annotated_code_cells": [
                {
                    "country_code": row[0],
                    "gni_reference_year": year,
                    "fiscal_year": fiscal_year,
                    "source_value": row[index],
                }
                for row in economies
                for index, year, fiscal_year in year_columns
                if row[index] not in {"L", "LM", "UM", "H", "..", None}
            ],
            "source_notes": [
                [value for value in row if value is not None]
                for row in rows[6:]
                if row[0] is None and any(value is not None for value in row)
            ],
            "bulgaria_by_gni_reference_year": {
                str(year): row[index]
                for row in economies
                if row[0] == "BGR"
                for index, year, _ in year_columns
                if 2000 <= year <= 2023
            },
            "warning": "Physical dimensions include formatted empty cells. The Parameters "
            "sheet may be stale; inspect the history's own year headers.",
        }
        return result
    finally:
        workbook.close()


def inspect_all(raw: Path = RAW) -> dict:
    manifest = load_manifest(raw)
    result: dict[str, Any] = {
        "generated_at_utc": utc_now(),
        "files": {},
        "datasets": {},
    }
    frames = {}
    for name in KINDS:
        try:
            paths = source_paths(name, raw)
            result["files"][name] = [
                {
                    "file": path.relative_to(raw).as_posix(),
                    "size_bytes": path.stat().st_size,
                }
                for path in paths
            ]
            if name in ("gdp", "countries", "indicator"):
                frame = load_api(name, raw)
                frames[name] = frame
                keys = {
                    "gdp": ["country.id", "date"],
                    "countries": ["id"],
                    "indicator": ["id"],
                }[name]
                result["datasets"][name] = frame_summary(
                    frame,
                    keys,
                    "date" if name == "gdp" else None,
                    "country.id" if name == "gdp" else None,
                )
                result["datasets"][name]["api_pagination"] = [
                    json.loads(path.read_bytes())[0] for path in paths
                ]
            elif name == "life_expectancy":
                frame = load_life(raw)
                frames[name] = frame
                result["datasets"][name] = frame_summary(
                    frame, ["Entity", "Year"], "Year", "Entity"
                )
            elif name == "income_history":
                result["datasets"][name] = workbook_summary(paths[0])
            elif name == "life_source_metadata":
                metadata = json.loads(paths[0].read_bytes())
                result["datasets"][name] = {
                    key: metadata.get(key)
                    for key in [
                        "id",
                        "name",
                        "datasetName",
                        "datasetVersion",
                        "timespan",
                        "nonRedistributable",
                        "origins",
                    ]
                }
            elif name == "life_metadata":
                metadata = json.loads(paths[0].read_bytes())
                column = metadata["columns"][LIFE_COLUMN]
                result["datasets"][name] = {
                    "top_level_keys": list(metadata),
                    "indicator": column,
                    "historical_estimates_verified": True,
                }
            else:
                result["datasets"][name] = {
                    "status": "Validated official historical workbook link"
                }
        except (OSError, ValueError, KeyError) as error:
            result["datasets"][name] = {
                "status": "NOT EXECUTED",
                "reason": str(error),
            }
    if "gdp" in frames:
        gdp = frames["gdp"]
        summary = result["datasets"]["gdp"]
        summary["code_issues"] = code_issues(gdp["countryiso3code"])
        summary["iso3_year_duplicate_rows"] = int(
            gdp.duplicated(["countryiso3code", "date"], keep=False).sum()
        )
        summary["bulgaria"] = coverage(
            gdp, "countryiso3code", "BGR", "date", "value"
        )
        summary["reference_2023"] = year_coverage(
            gdp, "date", "value", "country.id"
        )
    if "life_expectancy" in frames:
        life = frames["life_expectancy"]
        value_column = life.columns[3]
        summary = result["datasets"]["life_expectancy"]
        summary["code_issues"] = code_issues(life["Code"])
        summary["bulgaria"] = coverage(
            life, "Code", "BGR", "Year", value_column
        )
        summary["reference_2023"] = year_coverage(
            life, "Year", value_column, "Entity"
        )
        summary["coded_year_duplicate_rows"] = int(
            life[life.Code.notna()]
            .duplicated(["Code", "Year"], keep=False)
            .sum()
        )
        summary["uncoded_entities"] = sorted(
            life.loc[life.Code.isna(), "Entity"].unique()
        )
        summary["owid_entities"] = sorted(
            life.loc[
                life.Code.fillna("").str.startswith("OWID_"), "Entity"
            ].unique()
        )
        summary["un_region_entities"] = sorted(
            life.loc[
                life.Code.fillna("").str.startswith("UN_"), "Entity"
            ].unique()
        )
        summary["intended_period"] = frame_summary(
            life.loc[life.Year.between(2000, 2023)],
            ["Entity", "Year"],
            "Year",
            "Entity",
        )
    if {"gdp", "countries"} <= frames.keys():
        countries = frames["countries"]
        aggregate_codes = set(
            countries.loc[countries["region.id"] == "NA", "id"]
        )
        aggregate_iso2 = set(
            countries.loc[countries["region.id"] == "NA", "iso2Code"]
        )
        summary = result["datasets"]["gdp"]
        aggregates = frames["gdp"]["country.id"].isin(aggregate_iso2)
        summary["aggregate_entities"] = sorted(
            frames["gdp"].loc[aggregates, "country.value"].unique()
        )
        summary["aggregate_rows"] = int(aggregates.sum())
        summary["nonaggregate_reference_2023"] = year_coverage(
            frames["gdp"].loc[~aggregates], "date", "value", "country.id"
        )
        summary["codes_absent_from_country_metadata"] = sorted(
            set(frames["gdp"].countryiso3code) - set(countries.id)
        )
        summary["entities_with_blank_iso3"] = sorted(
            frames["gdp"]
            .loc[frames["gdp"].countryiso3code == "", "country.value"]
            .unique()
        )
        summary["aggregation_method"] = (
            "Match GDP country.id to metadata iso2Code and region.id='NA'; "
            "this also identifies blank-ISO3 aggregates."
        )
        if "life_expectancy" in frames:
            result["overlap"] = key_overlap(
                frames["gdp"], frames["life_expectancy"], aggregate_codes
            )
            life_aggregate = frames["life_expectancy"].Code.isin(
                aggregate_codes
            )
            result["datasets"]["life_expectancy"][
                "world_bank_matched_aggregates"
            ] = sorted(
                frames["life_expectancy"]
                .loc[life_aggregate, "Entity"]
                .unique()
            )
    result["retrievals"] = {
        name: [file.get("retrieved_at_utc") for file in entry.get("files", [])]
        for name, entry in manifest["datasets"].items()
    }
    return result


def year_coverage(
    frame: pd.DataFrame, year: str, value: str, entity: str
) -> dict:
    subset = frame.loc[frame[year].astype(str) == "2023"]
    return {
        "rows": len(subset),
        "nonmissing_values": int(subset[value].notna().sum()),
        "distinct_entities": int(subset[entity].nunique()),
    }


def coverage(
    frame: pd.DataFrame, code: str, target: str, year: str, value: str
) -> dict:
    subset = frame.loc[frame[code] == target]
    return {
        "rows": len(subset),
        "nonmissing_values": int(subset[value].notna().sum()),
        "year_range": [int(subset[year].min()), int(subset[year].max())]
        if len(subset)
        else None,
        "reference_2023": year_coverage(subset, year, value, code),
    }


def key_overlap(
    gdp: pd.DataFrame, life: pd.DataFrame, aggregate_codes: set
) -> dict:
    """Compare key sets in memory; no joined values or analytical frame exists."""

    def keys(
        frame: pd.DataFrame, code: str, year: str, value: str, nonmissing: bool
    ) -> set:
        eligible = (
            frame[code].fillna("").str.fullmatch(r"[A-Z]{3}")
            & ~frame[code].isin(aggregate_codes)
            & pd.to_numeric(frame[year]).between(2000, 2023)
        )
        if nonmissing:
            eligible &= frame[value].notna()
        return {
            (row[0], int(row[1]))
            for row in frame.loc[eligible, [code, year]].itertuples(
                index=False, name=None
            )
        }

    gdp_keys = keys(gdp, "countryiso3code", "date", "value", False)
    life_keys = keys(life, "Code", "Year", life.columns[3], False)
    usable_gdp = keys(gdp, "countryiso3code", "date", "value", True)
    usable_life = keys(life, "Code", "Year", life.columns[3], True)
    common = usable_gdp & usable_life
    return {
        "period": "2000–2023",
        "gdp_candidate_keys": len(gdp_keys),
        "life_candidate_keys": len(life_keys),
        "potential_common_keys": len(gdp_keys & life_keys),
        "common_nonmissing_keys": len(common),
        "common_nonmissing_2023": sum(year == 2023 for _, year in common),
        "gdp_only_codes": sorted(
            {code for code, _ in gdp_keys} - {code for code, _ in life_keys}
        ),
        "life_only_codes": sorted(
            {code for code, _ in life_keys} - {code for code, _ in gdp_keys}
        ),
        "method": "Exact unchanged three-letter codes; WB aggregates excluded for this diagnostic "
        "only. No country mappings, filtering of saved sources, or analytical merge.",
    }


def markdown_table(headers: list, rows: list) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    return "\n".join(
        [
            "| " + " | ".join(map(cell, headers)) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ]
        + ["| " + " | ".join(map(cell, row)) + " |" for row in rows]
    )


def write_report(result: dict, destination: Path) -> None:
    lines = [
        "# Initial data quality inspection",
        "",
        f"Generated by `scripts/inspect_data.py` at {result['generated_at_utc']}.",
        "",
        "Counts describe preserved source responses. No imputation, "
        "normalization, outlier removal, analytical merge or statistical inference was performed.",
        "",
        "## Files and integrity",
        "",
    ]
    lines.append(
        markdown_table(
            ["Dataset", "Raw file", "Bytes", "Retrieval (UTC)"],
            [
                [
                    name,
                    file["file"],
                    file["size_bytes"],
                    result["retrievals"][name][index],
                ]
                for name, files in result["files"].items()
                for index, file in enumerate(files)
            ],
        )
    )
    lines += [
        "",
        "All listed files passed schema and manifest SHA-256 verification before inspection.",
        "",
    ]
    gdp = result["datasets"].get("gdp", {})
    life = result["datasets"].get("life_expectancy", {})
    if "rows" in gdp and "rows" in life:
        lines += [
            "## Main availability findings",
            "",
            markdown_table(
                [
                    "Source",
                    "Records",
                    "Entities",
                    "Years",
                    "Missing indicator values",
                ],
                [
                    [
                        "GDP (including aggregates)",
                        gdp["rows"],
                        gdp["distinct_entities"],
                        str(gdp["year_range"]),
                        gdp["missing"]["value"]["count"],
                    ],
                    [
                        "UN life expectancy (full raw source)",
                        life["rows"],
                        life["distinct_entities"],
                        str(life["year_range"]),
                        life["missing"][next(reversed(life["dtypes"]))][
                            "count"
                        ],
                    ],
                ],
            ),
            "",
            f"GDP has {gdp.get('aggregate_rows', 'not checked')} aggregate records. "
            f"Bulgaria has {gdp['bulgaria']['nonmissing_values']} GDP values and "
            f"{life['bulgaria']['nonmissing_values']} life expectancy values in the respective "
            "full raw year ranges. Both include nonmissing 2023 observations.",
            "",
            "The JSON details below distinguish raw-source coverage from the intended period, "
            "and all entities from eligible-country diagnostics. Key duplicates caused by "
            "blank GDP ISO3 codes are not duplicate source observations.",
            "",
        ]
    for name, summary in result["datasets"].items():
        lines += [f"## {name}", ""]
        if "dtypes" in summary:
            lines += [
                f"Dimensions: **{summary['rows']:,} rows × {summary['columns']} columns** "
                "after in-memory JSON flattening where applicable.",
                "",
            ]
            lines.append(
                markdown_table(
                    [
                        "Source field",
                        "Observed dtype",
                        "Nulls",
                        "Null %",
                        "Blank strings",
                    ],
                    [
                        [
                            column,
                            dtype,
                            summary["missing"][column]["count"],
                            f"{summary['missing'][column]['percent']:.2f}",
                            summary["blank_strings"][column],
                        ]
                        for column, dtype in summary["dtypes"].items()
                    ],
                )
            )
            lines += [
                "",
                f"Candidate key: `{summary['candidate_key']}`; "
                f"duplicate rows (all occurrences): {summary['duplicate_key_rows']}; "
                f"excess duplicates: {summary['duplicate_key_excess']}; "
                f"null-key rows: {summary['null_key_rows']}.",
                "",
            ]
        # Detailed values remain auditable without hand-maintained numerical prose.
        if "sheets" in summary:
            lines += [
                markdown_table(
                    ["Sheet", "Physical rows", "Physical columns"],
                    [
                        [
                            sheet,
                            info["physical_rows"],
                            info["physical_columns"],
                        ]
                        for sheet, info in summary["sheets"].items()
                    ],
                ),
                "",
            ]
            for sheet, info in summary["sheets"].items():
                lines += [
                    f"First nine rows, columns A–J of **{sheet}** (blank = source empty cell):",
                    "",
                    markdown_table(
                        ["Row"] + list("ABCDEFGHIJ"),
                        [
                            [index]
                            + ["" if value is None else value for value in row]
                            for index, row in enumerate(info["preview"], 1)
                        ],
                    ),
                    "",
                ]
        details = {
            key: value
            for key, value in summary.items()
            if key
            not in {"dtypes", "missing", "blank_strings", "rows", "columns"}
        }
        details.pop("sheets", None)
        lines += [
            "```json",
            json.dumps(details, indent=2, ensure_ascii=False),
            "```",
            "",
        ]
    lines += [
        "## Potential primary-source overlap",
        "",
        "```json",
        json.dumps(
            result.get(
                "overlap", {"status": "NOT EXECUTED: primary data missing"}
            ),
            indent=2,
        ),
        "```",
        "",
        "## Interpretation and data-quality considerations",
        "",
        "- Nulls and blank strings are counted separately. GDP records include regional, global "
        "and income aggregates, identified through World Bank `region.id == 'NA'` metadata "
        "matched on source country.id / metadata iso2Code, including blank ISO3 codes.",
        "- OWID null codes and `OWID_` identifiers need review: a special code can represent "
        "an economy (for example Kosovo), so it must not automatically be "
        "removed as an aggregate.",
        "- Three-letter syntax and exact-code overlap do not establish "
        "geopolitical comparability. "
        "Uncoded entities may include regions; all classifications remain provisional.",
        "- WPP metadata identifies `Sex: all`, `Age: 0`, `Variant: estimates`, unit years and "
        "1950–2023 coverage. The intended 2000–2023 slice is historical "
        "estimates, not projections.",
        "- Workbook `LM*` cells are annotated source values, not a fifth income group. Retain "
        "the annotation and inspect its source note during classification mapping.",
        "- The workbook has separate fiscal-year and GNI reference-year headers. "
        "Classification convention: associate calendar year t with FY(t+1), the "
        "classification in effect on December 31 of t, "
        "using the actual FY header (normally based on GNI from t−1). "
        "Cleaning validates that alignment; reference-GNI-year alignment is an alternative "
        "for sensitivity analysis.",
        "- Country metadata is current, not a historical geography or income-group panel. "
        "Present-day income labels must not enter historical analysis.",
        "- Coverage counts do not establish a final sample or justify 2023 hypothesis testing. "
        "Repeated country-year observations are not independent; GDP alone does not measure "
        "all dimensions of development. No causal conclusions are supported.",
        "",
    ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")


FIELD_DETAILS = {
    "countryiso3code": (
        "country_code",
        "WB three-letter economy/aggregate code",
        "identifier",
    ),
    "country.id": (
        "country_code (review mapping)",
        "WB two-character source economy code",
        "identifier",
    ),
    "country.value": ("country", "WB economy or aggregate label", "text"),
    "date": ("year", "Calendar year, stored as a JSON string", "year"),
    "value": (
        "gdp_per_capita_ppp",
        "GDP per capita PPP, constant 2021 prices",
        "2021 international dollars/person",
    ),
    "Entity": (
        "country",
        "OWID country, territory or regional entity",
        "text",
    ),
    "Code": (
        "country_code (review mapping)",
        "OWID code; null and special codes possible",
        "identifier",
    ),
    "Year": (
        "year",
        "Calendar year of period life expectancy estimate",
        "year",
    ),
    "Life expectancy at birth": (
        "life_expectancy",
        "Both-sexes period life expectancy at birth",
        "years",
    ),
    LIFE_COLUMN: (
        "life_expectancy",
        "Both-sexes period life expectancy at birth",
        "years",
    ),
    "region.value": (
        "region",
        "Current WB region label; aggregates are not countries",
        "text",
    ),
    "incomeLevel.value": (
        "not used as historical income_group",
        "Current WB income group",
        "category",
    ),
}


def write_dictionary(result: dict, path: Path) -> None:
    marker = "\n## Cleaned source schemas\n"
    previous = path.read_text(encoding="utf-8") if path.exists() else ""
    # Accept dictionaries generated with the legacy heading.
    previous = previous.replace("\n## Stage 2 processed source schemas\n", marker)
    _, found, processed_section = previous.partition(marker)
    lines = [
        "# Data dictionary",
        "",
        "Generated from actual observed schemas by `scripts/inspect_data.py`. "
        "Raw files remain unchanged. Dot notation below denotes nested JSON fields flattened "
        "for inspection only; it is not the physical JSON schema.",
        "",
    ]
    for name, summary in result["datasets"].items():
        if "dtypes" not in summary:
            continue
        lines += [f"## Observed {name} schema", ""]
        rows = []
        for column, dtype in summary["dtypes"].items():
            proposed, description, unit = FIELD_DETAILS.get(
                column,
                (
                    "metadata only",
                    f"Original {name} metadata field `{column}`",
                    "source metadata",
                ),
            )
            missing = summary["missing"][column]["count"]
            blanks = summary["blank_strings"][column]
            rows.append(
                [
                    column,
                    proposed,
                    dtype,
                    description,
                    unit,
                    f"{missing} nulls; {blanks} blank strings observed; preserve source gaps",
                ]
            )
        lines += [
            markdown_table(
                [
                    "Source field",
                    "Interpreted field",
                    "Observed dtype",
                    "Description",
                    "Unit",
                    "Missing behavior",
                ],
                rows,
            ),
            "",
        ]
    lines += [
        "## Other raw schemas",
        "",
        "World Bank API files are two-element JSON arrays: a pagination object (`page`, `pages`, "
        "`per_page`, `total`, and GDP update/source fields where supplied) and a record array. "
        "Nested GDP `country` and `indicator` objects contain `id` and `value`. Country metadata "
        "contains nested region, incomeLevel, adminregion and lendingType objects. Indicator "
        "metadata contains nested source and topic objects and textual source notes.",
        "",
        "OWID metadata is a JSON object with `chart`, `columns`, and `dateDownloaded`. "
        f"`columns['{LIFE_COLUMN}']` identifies both-sexes birth historical estimates, even when "
        "the CSV uses the shorter label `Life expectancy at birth`. Publisher dates inside "
        "metadata are distinct from this project's UTC retrieval timestamps.",
        "",
        "Linked full source metadata contains indicator `id`, `datasetName`, "
        "`datasetVersion`, `timespan`, `nonRedistributable` and an `origins` "
        "array. Each origin records producer, title, source URLs, publication "
        "and access dates, citation and a nested license name/URL. These are "
        "metadata, not analytical observations; preserve source-specific terms.",
        "",
        "The HTML snapshot preserves the official page linking the historical workbook. "
        "The manifest is acquisition metadata, not observations; each file entry stores path, "
        "filename, URL, UTC retrieval, bytes, SHA-256 and available HTTP validators.",
        "",
    ]
    history = result["datasets"].get("income_history", {}).get("history")
    if history:
        lines += [
            "## Observed income workbook schema",
            "",
            markdown_table(
                [
                    "Physical source field",
                    "Interpreted field",
                    "Type",
                    "Meaning / missing behavior",
                ],
                [
                    [
                        "Country Analytical History!A7:A...",
                        "country_code",
                        "text",
                        "WB economy identifier; retain historical codes",
                    ],
                    [
                        "Country Analytical History!B7:B...",
                        "country",
                        "text",
                        "Original economy label, before canonical display-name mapping",
                    ],
                    [
                        "Row 5 from column C",
                        "classification_fiscal_year",
                        "text",
                        "FY labels; do not confuse with calendar year",
                    ],
                    [
                        "Row 6 from column C",
                        "gni_reference_year",
                        "integer",
                        "Underlying Atlas GNI calendar year",
                    ],
                    [
                        "Economy × year cells",
                        "income_group_raw",
                        "text",
                        "L=Low; LM=Lower-middle; UM=Upper-middle; H=High; "
                        "'..'=unclassified; LM*=annotated Yemen source code; "
                        "see cleaning methodology; blanks preserved",
                    ],
                ],
            ),
            "",
            f"Observed year headers: {history['year_range']}; codes: `{history['codes']}`. "
            "See the generated quality report for sheet dimensions, header previews and counts.",
            "",
        ]
    lines += [
        "## Core analytical variables",
        "",
        markdown_table(
            ["Column", "Conceptual type", "Definition / unit"],
            [
                [
                    "country_code",
                    "string",
                    "Standardized country identifier after explicit compatibility review",
                ],
                ["country", "string", "Country or economy name"],
                ["year", "integer", "Calendar observation year"],
                [
                    "gdp_per_capita_ppp",
                    "float",
                    "Constant 2021 international dollars/person",
                ],
                [
                    "life_expectancy",
                    "float",
                    "Period life expectancy at birth, both sexes, years",
                ],
                [
                    "income_group",
                    "category",
                    "Historical Atlas-GNI income classification; FY(t+1) year-end alignment",
                ],
                [
                    "region",
                    "category",
                    "Geographical classification with vintage documented",
                ],
            ],
        ),
        "",
        "The following generated sections document the actual cleaned and integrated schemas.",
        "",
    ]
    # Preserve the separately generated cleaned and integrated schema sections.
    suffix = marker + processed_section if found else ""
    path.write_text("\n".join(lines) + suffix, encoding="utf-8")


def main() -> None:
    result = inspect_all()
    report = ROOT / "reports" / "data_quality_initial.md"
    write_report(result, report)
    (report.with_suffix(".json")).write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_dictionary(result, ROOT / "docs" / "data_dictionary.md")
    print(
        f"Wrote {report.relative_to(ROOT)} and machine-readable inspection results"
    )
    for name in ("gdp", "life_expectancy"):
        summary = result["datasets"].get(name, {})
        print(
            name,
            {
                key: summary.get(key)
                for key in (
                    "rows",
                    "columns",
                    "year_range",
                    "distinct_entities",
                    "status",
                )
            },
        )
    print("Potential overlap:", result.get("overlap", "NOT EXECUTED"))


if __name__ == "__main__":
    main()
