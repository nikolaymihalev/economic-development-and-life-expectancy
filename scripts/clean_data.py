"""Offline data transformations; independently clean sources, never merge indicators."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook

if __package__:
    from .download_data import INDICATOR, RAW, ROOT, sha256_bytes
    from .inspect_data import KINDS, load_api, load_life, source_paths
else:
    from download_data import INDICATOR, RAW, ROOT, sha256_bytes
    from inspect_data import KINDS, load_api, load_life, source_paths

YEARS = tuple(range(2000, 2024))
REGISTRY = ROOT / "data/reference/country_code_mapping.csv"
INCOME_GROUPS = {
    "L": "Low income",
    "LM": "Lower-middle income",
    "UM": "Upper-middle income",
    "H": "High income",
}
INDICATOR_SCHEMA = [
    "country_code",
    "country",
    "year",
    "VALUE",
    "source_country_code",
    "source_country_name",
]
SCHEMAS = {
    "gdp": [c.replace("VALUE", "gdp_per_capita_ppp") for c in INDICATOR_SCHEMA]
    + ["source_country_id"],
    "life_expectancy": [
        c.replace("VALUE", "life_expectancy") for c in INDICATOR_SCHEMA
    ],
    "income_groups": [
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
    "country_metadata": [
        "country_code",
        "country",
        "region",
        "source_country_code",
        "source_country_name",
        "metadata_vintage",
    ],
}
CONFIG = {
    "stage": 2,
    "start_year": min(YEARS),
    "end_year": max(YEARS),
    "income_alignment": "FY(t+1): classification in effect on December 31 of t",
    "missingness": "Preserve nulls; no imputation or added observations",
    "invalid_numeric": "Replace with null; preserve original in numeric-issues audit",
    "extremes": "Preserve; life expectancy <20 or >120 years and consecutive-year changes >10 years are review-only",
    "duplicates": "Remove exact rows with audit; conflicting keys stop publication",
    "geography": "Reviewed source economies, territories and distinct historic entities",
    "coverage_denominator": "Retained source economy identifiers x 24 intended years",
}


class CleaningError(ValueError):
    """An input or processed table fails the declared transformation contract."""


def require_columns(frame: pd.DataFrame, columns: list[str]) -> None:
    missing = set(columns) - set(frame.columns)
    if missing:
        raise CleaningError(f"Missing required columns: {sorted(missing)}")


def verify_raw_snapshot(raw: Path = RAW) -> dict:
    """Reuse acquisition validators without writing provenance or requesting network."""
    manifest_path = raw / "manifest.json"
    if not manifest_path.is_file():
        raise CleaningError(
            f"Missing {manifest_path}; restore the original snapshot."
        )
    manifest = json.loads(manifest_path.read_bytes())
    files = {}
    for source in KINDS:
        try:
            paths = source_paths(source, raw)
        except (OSError, ValueError, KeyError) as error:
            raise CleaningError(
                f"Raw source {source} unavailable/invalid: {error}. Restore the "
                "original file matching data/raw/manifest.json. Do not refresh "
                "or edit provenance to conceal a mismatch."
            ) from error
        for path in paths:
            relative = path.relative_to(raw).as_posix()
            files[relative] = {
                "sha256": sha256_bytes(path.read_bytes()),
                "size_bytes": path.stat().st_size,
            }
    return {
        "manifest_sha256": sha256_bytes(manifest_path.read_bytes()),
        "files": files,
        "retrievals": {
            name: [f["retrieved_at_utc"] for f in entry["files"]]
            for name, entry in manifest["datasets"].items()
        },
    }


def read_registry(path: Path = REGISTRY) -> pd.DataFrame:
    registry = pd.read_csv(path, dtype="string", keep_default_na=False)
    validate_registry(registry)
    return registry


def validate_registry(registry: pd.DataFrame) -> None:
    """Forbid unsupported identity changes, ambiguous lookup keys and name drift."""
    require_columns(
        registry,
        [
            "source",
            "source_code",
            "source_entity_name",
            "country_code",
            "canonical_country_name",
            "mapping_type",
            "decision",
            "entity_type",
            "reason",
            "evidence",
        ],
    )
    if registry.duplicated(
        ["source", "source_code", "source_entity_name"]
    ).any():
        raise CleaningError("Duplicate reviewed source-entity registry entry")
    retained = registry.loc[registry.decision.str.startswith("retain")]
    if retained.duplicated(["source", "source_code"]).any():
        raise CleaningError("Ambiguous source identifier in reviewed registry")
    if (
        retained[["country_code", "canonical_country_name", "source_code"]]
        .eq("")
        .any()
        .any()
    ):
        raise CleaningError(
            "Blank retained identifier or canonical name in registry"
        )
    changed = retained.loc[retained.source_code != retained.country_code]
    supported = (
        (changed.source == "un_owid")
        & (changed.source_code == "OWID_KOS")
        & (changed.country_code == "XKX")
        & (changed.mapping_type == "kosovo")
    )
    if not supported.all():
        raise CleaningError(
            "Unsupported geographic mapping; only reviewed Kosovo alias is allowed"
        )
    if (
        retained.groupby("country_code")
        .canonical_country_name.nunique()
        .gt(1)
        .any()
    ):
        raise CleaningError("Conflicting canonical display names in registry")
    if not registry.decision.isin(
        ["retain", "retain_geographic_review", "exclude_aggregate"]
    ).all():
        raise CleaningError("Unreviewed registry decision")


def normalize_country_codes(
    frame: pd.DataFrame, source: str, registry: pd.DataFrame
) -> pd.DataFrame:
    """Assign canonical labels using reviewed identifiers, never name matching."""
    validate_registry(registry)
    require_columns(frame, ["source_country_code", "source_country_name"])
    result = frame.copy()
    codes = (
        result.source_country_code.astype("string")
        .str.strip()
        .replace("", pd.NA)
    )
    lookup = registry.loc[
        (registry.source == source)
        & registry.decision.str.startswith("retain")
    ].set_index("source_code")
    invalid = codes.isna() | ~codes.isin(lookup.index)
    if invalid.any():
        entities = result.loc[
            invalid, ["source_country_code", "source_country_name"]
        ].drop_duplicates()
        raise CleaningError(
            f"Unreviewed/blank {source} identifiers: {entities.to_dict('records')}"
        )
    result["country_code"] = codes.map(lookup.country_code).astype("string")
    result["country"] = codes.map(lookup.canonical_country_name).astype(
        "string"
    )
    return result


def normalize_years(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(
        values.astype("string").str.strip(), errors="coerce"
    )
    valid = (
        numeric.notna()
        & np.isfinite(numeric.astype(float))
        & numeric.mod(1).eq(0)
    )
    if not valid.all():
        raise CleaningError(
            f"Invalid year values: {values.loc[~valid].tolist()}"
        )
    return numeric.astype("int64")


def normalize_numeric(values: pd.Series) -> tuple[pd.Series, list[dict]]:
    """Retain every row; quarantine invalid original values in audit records."""
    text = values.astype("string").str.strip()
    missing = values.isna() | text.eq("").fillna(False)
    numeric = pd.to_numeric(values.where(~missing), errors="coerce").astype(
        "float64"
    )
    issues = []
    for index in values.index:
        if missing.loc[index]:
            continue
        value = numeric.loc[index]
        reason = (
            "numeric_conversion_failure"
            if pd.isna(value)
            or isinstance(values.loc[index], (bool, np.bool_))
            else "non_finite"
            if not np.isfinite(value)
            else "nonpositive"
            if value <= 0
            else None
        )
        if reason:
            issues.append(
                {
                    "row_index": int(index),
                    "original_value": str(values.loc[index]),
                    "reason": reason,
                }
            )
            numeric.loc[index] = np.nan
    return numeric, issues


def validate_unique_keys(
    frame: pd.DataFrame, keys: list[str] | None = None
) -> None:
    keys = keys or ["country_code", "year"]
    if (
        frame[keys].isna().any().any()
        or frame[keys].astype("string").eq("").any().any()
    ):
        raise CleaningError(f"Missing primary key: {keys}")
    duplicated = frame.duplicated(keys, keep=False)
    if duplicated.any():
        raise CleaningError(
            f"Conflicting duplicate keys {keys}: "
            f"{frame.loc[duplicated, keys].head().to_dict('records')}"
        )


def finalize_table(
    frame: pd.DataFrame, name: str, audit: dict
) -> pd.DataFrame:
    exact = frame.duplicated(keep="first")
    audit["exact_duplicates_removed"] = int(exact.sum())
    if exact.any():
        audit["exclusions"] += [
            {
                "reason": "exact_duplicate",
                "observations": 1,
                "source_country_code": str(row.source_country_code),
                "source_country_name": str(row.source_country_name),
                "year": int(row.year) if "year" in frame else None,
            }
            for row in frame.loc[exact].itertuples()
        ]
    result = frame.loc[~exact, SCHEMAS[name]].copy()
    keys = (
        ["country_code"]
        if name == "country_metadata"
        else ["country_code", "year"]
    )
    validate_unique_keys(result, keys)
    result = result.sort_values(keys, kind="stable").reset_index(drop=True)
    for column in result:
        if column not in {
            "year",
            "gni_reference_year",
            "gdp_per_capita_ppp",
            "life_expectancy",
        }:
            result[column] = result[column].astype("string")
            if (
                not column.startswith("source_")
                and column != "income_group_raw"
            ):
                result[column] = result[column].str.strip().replace("", pd.NA)
    validate_output(result, name)
    audit.update(
        {
            "final_rows": len(result),
            "distinct_economies": int(result.country_code.nunique()),
            "year_range": [int(result.year.min()), int(result.year.max())]
            if "year" in result and len(result)
            else None,
            "conflicting_duplicate_keys": 0,
            "unresolved_identifiers": [],
        }
    )
    excluded = sum(row["observations"] for row in audit["exclusions"])
    audit["excluded_rows"] = excluded
    audit["row_accounting_passed"] = (
        audit["input_rows"] == len(result) + excluded
    )
    if not audit["row_accounting_passed"]:
        raise CleaningError(f"Row accounting failed for {name}")
    return result


def validate_output(frame: pd.DataFrame, name: str) -> None:
    if list(frame.columns) != SCHEMAS[name] or frame.empty:
        raise CleaningError(f"Invalid or empty {name} output schema")
    keys = (
        ["country_code"]
        if name == "country_metadata"
        else ["country_code", "year"]
    )
    validate_unique_keys(frame, keys)
    registry = read_registry()
    source = {
        "gdp": "world_bank",
        "country_metadata": "world_bank",
        "life_expectancy": "un_owid",
        "income_groups": "income_workbook",
    }[name]
    retained = registry.loc[
        (registry.source == source)
        & registry.decision.str.startswith("retain")
    ].set_index("source_code")
    expected_codes = (
        frame.source_country_code.astype("string")
        .str.strip()
        .map(retained.country_code)
    )
    expected_names = (
        frame.source_country_code.astype("string")
        .str.strip()
        .map(retained.canonical_country_name)
    )
    if (
        expected_codes.isna().any()
        or not frame.country_code.eq(expected_codes).all()
    ):
        raise CleaningError(
            f"Excluded, unknown or incorrectly mapped identifier in {name}"
        )
    if not frame.country.eq(expected_names).all():
        raise CleaningError(
            f"Canonical names disagree with reviewed registry in {name}"
        )
    if not frame[keys].equals(frame.sort_values(keys, kind="stable")[keys]):
        raise CleaningError(f"Unsorted output: {name}")
    if frame.country.isna().any():
        raise CleaningError(f"Missing canonical name: {name}")
    for column in frame:
        if column not in {
            "year",
            "gni_reference_year",
            "gdp_per_capita_ppp",
            "life_expectancy",
        }:
            if not isinstance(frame[column].dtype, pd.StringDtype):
                raise CleaningError(
                    f"Expected nullable string type: {name}.{column}"
                )
    if (
        frame.source_country_code.isna().any()
        or frame.source_country_name.isna().any()
    ):
        raise CleaningError(f"Missing original source identifier/name: {name}")
    if "year" in frame:
        if (
            not pd.api.types.is_integer_dtype(frame.year)
            or not frame.year.isin(YEARS).all()
        ):
            raise CleaningError(f"Invalid analytical years in {name}")
    for column in ["gdp_per_capita_ppp", "life_expectancy"]:
        if column in frame:
            values = frame[column].dropna()
            if (
                not pd.api.types.is_float_dtype(frame[column])
                or not (np.isfinite(values) & values.gt(0)).all()
            ):
                raise CleaningError(f"Invalid numeric output: {name}.{column}")
    if name == "income_groups":
        if not frame.income_group.dropna().isin(INCOME_GROUPS.values()).all():
            raise CleaningError("Invalid income category")
        if (
            not frame.fiscal_year.map(parse_fiscal_year)
            .eq(frame.year + 1)
            .all()
        ):
            raise CleaningError("Income fiscal-year alignment violated")
        if not pd.api.types.is_integer_dtype(frame.gni_reference_year):
            raise CleaningError("Noninteger underlying GNI reference year")
        if not frame.gni_reference_year.eq(frame.year - 1).all():
            raise CleaningError(
                "Unexpected source FY/GNI reference-year relation"
            )
    if "incomeLevel" in " ".join(frame.columns):
        raise CleaningError(
            "Present-day income metadata must not enter processed outputs"
        )


def new_audit(count: int) -> dict:
    return {
        "input_rows": count,
        "outside_period_rows": 0,
        "aggregate_rows": 0,
        "exclusions": [],
        "numeric_issues": [],
        "confirmed_mappings": [],
    }


def filter_period(frame: pd.DataFrame, audit: dict) -> pd.DataFrame:
    outside = ~frame.year.isin(YEARS)
    audit["outside_period_rows"] = int(outside.sum())
    audit["exclusions"] += exclusion_counts(
        frame.loc[outside], "outside_period"
    )
    return frame.loc[~outside].copy()


def exclusion_counts(frame: pd.DataFrame, reason: str) -> list[dict]:
    if frame.empty:
        return []
    counts = frame.groupby(
        ["source_country_code", "source_country_name"], dropna=False
    ).size()
    return [
        {
            "reason": reason,
            "source_country_code": "" if pd.isna(code) else str(code),
            "source_country_name": str(name),
            "observations": int(count),
        }
        for (code, name), count in counts.items()
    ]


def record_numeric_issues(
    frame: pd.DataFrame, issues: list[dict], audit: dict
) -> None:
    for issue in issues:
        row = frame.loc[issue["row_index"]]
        audit["numeric_issues"].append(
            {
                **issue,
                "source_country_code": str(row.source_country_code),
                "source_country_name": str(row.source_country_name),
                "year": int(row.year),
            }
        )


def clean_gdp_data(
    gdp: pd.DataFrame, countries: pd.DataFrame, registry: pd.DataFrame
) -> tuple[pd.DataFrame, dict]:
    require_columns(
        gdp,
        [
            "country.id",
            "country.value",
            "countryiso3code",
            "date",
            "value",
            "indicator.id",
        ],
    )
    if not gdp["indicator.id"].eq(INDICATOR).all():
        raise CleaningError("Wrong GDP indicator identity")
    metadata = countries[["iso2Code", "id", "name", "region.id"]].copy()
    if metadata.iso2Code.isna().any() or metadata.iso2Code.duplicated().any():
        raise CleaningError("WB metadata iso2Code is not a unique lookup key")
    frame = gdp.reset_index(drop=True).copy()
    frame["source_country_code"] = frame.countryiso3code.astype("string")
    frame["source_country_id"] = frame["country.id"].astype("string")
    frame["source_country_name"] = frame["country.value"].astype("string")
    frame["year"] = normalize_years(frame.date)
    audit = new_audit(len(frame))
    frame = filter_period(frame, audit)
    frame = frame.merge(
        metadata,
        left_on="source_country_id",
        right_on="iso2Code",
        how="left",
        validate="many_to_one",
        indicator="metadata_match",
    )
    if not frame.metadata_match.eq("both").all():
        unknown = (
            frame.loc[frame.metadata_match != "both", "source_country_id"]
            .unique()
            .tolist()
        )
        raise CleaningError(f"Unmatched WB country identifiers: {unknown}")
    aggregates = frame["region.id"].eq("NA")
    audit["aggregate_rows"] = int(aggregates.sum())
    audit["exclusions"] += exclusion_counts(
        frame.loc[aggregates], "wb_aggregate"
    )
    frame = frame.loc[~aggregates].reset_index(drop=True)
    if not frame.source_country_code.eq(frame.id).all():
        raise CleaningError(
            "Nonaggregate GDP ISO3/source metadata disagreement"
        )
    frame = normalize_country_codes(frame, "world_bank", registry)
    frame["gdp_per_capita_ppp"], issues = normalize_numeric(frame.value)
    record_numeric_issues(frame, issues, audit)
    return finalize_table(frame, "gdp", audit), audit


def clean_life_expectancy_data(
    life: pd.DataFrame, registry: pd.DataFrame
) -> tuple[pd.DataFrame, dict]:
    if (
        list(life.columns[:3]) != ["Entity", "Code", "Year"]
        or len(life.columns) != 4
    ):
        raise CleaningError("Unexpected life expectancy schema")
    if life.columns[3] not in {
        "Life expectancy at birth",
        "Life expectancy - Sex: all - Age: 0 - Variant: estimates",
    }:
        raise CleaningError("Unexpected life expectancy indicator")
    frame = life.rename(
        columns={
            "Entity": "source_country_name",
            "Code": "source_country_code",
            "Year": "year",
            life.columns[3]: "life_expectancy",
        }
    ).copy()
    frame["year"] = normalize_years(frame.year)
    audit = new_audit(len(frame))
    frame = filter_period(frame, audit)
    lookup = registry.loc[
        registry.source == "un_owid",
        ["source_code", "source_entity_name", "decision", "entity_type"],
    ]
    frame["source_country_code"] = frame.source_country_code.astype(
        "string"
    ).fillna("")
    frame = frame.merge(
        lookup,
        left_on=["source_country_code", "source_country_name"],
        right_on=["source_code", "source_entity_name"],
        how="left",
        validate="many_to_one",
    )
    if frame.decision.isna().any():
        unknown = frame.loc[
            frame.decision.isna(),
            ["source_country_code", "source_country_name"],
        ].drop_duplicates()
        raise CleaningError(
            f"Unreviewed UN entities: {unknown.to_dict('records')}"
        )
    aggregates = frame.decision.eq("exclude_aggregate")
    audit["aggregate_rows"] = int(aggregates.sum())
    for category, group in frame.loc[aggregates].groupby("entity_type"):
        audit["exclusions"] += exclusion_counts(group, str(category))
    frame = frame.loc[~aggregates].reset_index(drop=True)
    frame = normalize_country_codes(frame, "un_owid", registry)
    changed = frame.source_country_code.ne(frame.country_code)
    audit["confirmed_mappings"] = exclusion_counts(
        frame.loc[changed], "OWID_KOS -> XKX"
    )
    frame["life_expectancy"], issues = normalize_numeric(frame.life_expectancy)
    record_numeric_issues(frame, issues, audit)
    audit["suspicious_values"] = flag_life_expectancy(frame)
    return finalize_table(frame, "life_expectancy", audit), audit


def flag_life_expectancy(frame: pd.DataFrame) -> list[dict]:
    """Flag broad extremes/jumps for source review; never alter or exclude them."""
    ordered = frame.sort_values(["country_code", "year"], kind="stable").copy()
    previous = ordered.groupby("country_code")["life_expectancy"].shift()
    consecutive = ordered.groupby("country_code")["year"].diff().eq(1)
    change = ordered.life_expectancy - previous
    extreme = ordered.life_expectancy.lt(20) | ordered.life_expectancy.gt(120)
    jump = consecutive & change.abs().gt(10)
    flags = []
    for index in ordered.index[extreme | jump]:
        row = ordered.loc[index]
        flags.append(
            {
                "country_code": row.country_code,
                "year": int(row.year),
                "life_expectancy": float(row.life_expectancy),
                "previous_year_value": float(previous.loc[index])
                if pd.notna(previous.loc[index]) and consecutive.loc[index]
                else None,
                "annual_change": float(change.loc[index])
                if jump.loc[index]
                else None,
                "review_reasons": [
                    reason
                    for reason, active in [
                        (
                            "positive value outside broad 20–120 review interval",
                            extreme.loc[index],
                        ),
                        (
                            "consecutive-year absolute change exceeds 10 years",
                            jump.loc[index],
                        ),
                    ]
                    if active
                ],
                "action": "retained unchanged; source/geographic review required before substantive analysis",
            }
        )
    return flags


def parse_fiscal_year(label: str) -> int:
    match = re.fullmatch(r"FY(\d{2}|\d{4})", str(label))
    if not match:
        raise CleaningError(f"Invalid fiscal-year header: {label!r}")
    number = int(match.group(1))
    return (
        number
        if len(match.group(1)) == 4
        else (1900 + number if number >= 80 else 2000 + number)
    )


def parse_income_workbook(
    path: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Read meaningful header pairs and all named economy rows, including YUGf."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = list(workbook["Country Analytical History"].values)
        if "Bank's fiscal year" not in str(
            rows[4][1]
        ) or "calendar year" not in str(rows[5][1]):
            raise CleaningError("Income workbook header layout changed")
        headers = []
        for index, value in enumerate(rows[4]):
            if not isinstance(value, str) or not value.startswith("FY"):
                continue
            fiscal = parse_fiscal_year(value)
            gni = rows[5][index]
            if not isinstance(gni, int) or fiscal - gni != 2:
                raise CleaningError(
                    f"Unexpected source fiscal/GNI header pair: {value}, {gni}"
                )
            headers.append(
                {
                    "column_index": index,
                    "fiscal_year": value,
                    "fiscal_year_number": fiscal,
                    "gni_reference_year": gni,
                }
            )
        if not headers or len(
            {h["fiscal_year_number"] for h in headers}
        ) != len(headers):
            raise CleaningError("Empty or duplicate fiscal-year headers")
        if not set(year + 1 for year in YEARS) <= {
            h["fiscal_year_number"] for h in headers
        }:
            raise CleaningError("Required FY(t+1) headers missing")
        economies = [
            row
            for row in rows[6:]
            if isinstance(row[0], str)
            and row[0].strip()
            and isinstance(row[1], str)
            and row[1].strip()
        ]
        if not economies:
            raise CleaningError("No named economy rows in workbook")
        wide = pd.DataFrame(
            [
                {
                    "source_country_code": row[0].strip(),
                    "source_country_name": row[1].strip(),
                    **{
                        header["fiscal_year"]: row[header["column_index"]]
                        for header in headers
                    },
                }
                for row in economies
            ]
        )
        if wide.source_country_code.duplicated().any():
            raise CleaningError("Duplicate source economy in workbook")
        notes = [
            str(value)
            for row in rows[6:]
            if row[0] is None
            for value in row
            if value is not None
        ]
        return wide, pd.DataFrame(headers), notes
    finally:
        workbook.close()


def reshape_income_history(
    wide: pd.DataFrame, headers: pd.DataFrame, notes: list[str]
) -> pd.DataFrame:
    """Turn one economy x FY cell into one row, preserving missing cells."""
    long = wide.melt(
        id_vars=["source_country_code", "source_country_name"],
        value_vars=headers.fiscal_year.tolist(),
        var_name="fiscal_year",
        value_name="income_group_raw",
    )
    long = long.merge(
        headers, on="fiscal_year", how="left", validate="many_to_one"
    )
    raw = long.income_group_raw.astype("string").str.strip()
    annotated = raw.eq("LM*").fillna(False)
    if annotated.any():
        verified = any(
            "Yemen" in note and "combined they would have been LM" in note
            for note in notes
        )
        if (
            not verified
            or not long.loc[annotated, "source_country_code"].eq("YEM").all()
        ):
            raise CleaningError("Unverified annotated income classification")
    normalized = raw.mask(annotated, "LM").replace({"..": pd.NA, "": pd.NA})
    unknown = normalized.notna() & ~normalized.isin(INCOME_GROUPS)
    if unknown.any():
        raise CleaningError(
            f"Unknown income classification codes: {raw.loc[unknown].unique().tolist()}"
        )
    long["income_group"] = normalized.map(INCOME_GROUPS).astype("string")
    original = long.income_group_raw.astype("string")
    long["income_group_raw"] = original.mask(raw.eq(""), pd.NA)
    long["year"] = long.fiscal_year_number.astype("int64") - 1
    long["gni_reference_year"] = long.gni_reference_year.astype("int64")
    return long


def clean_income_classifications(
    wide: pd.DataFrame,
    headers: pd.DataFrame,
    notes: list[str],
    registry: pd.DataFrame,
) -> tuple[pd.DataFrame, dict]:
    long = reshape_income_history(wide, headers, notes)
    audit = new_audit(len(long))
    audit["source_economy_rows"] = len(wide)
    audit["source_year_columns"] = len(headers)
    audit["full_source_code_counts"] = {
        "<blank>" if pd.isna(k) else str(k): int(v)
        for k, v in long.income_group_raw.value_counts(dropna=False).items()
    }
    audit["annotated_source_cells"] = long.loc[
        long.income_group_raw.eq("LM*").fillna(False),
        [
            "source_country_code",
            "fiscal_year",
            "gni_reference_year",
            "income_group_raw",
            "income_group",
        ],
    ].to_dict("records")
    audit["non_three_letter_source_codes"] = wide.loc[
        ~wide.source_country_code.str.fullmatch("[A-Z]{3}"),
        "source_country_code",
    ].tolist()
    frame = filter_period(long, audit)
    frame = normalize_country_codes(frame, "income_workbook", registry)
    return finalize_table(frame, "income_groups", audit), audit


def clean_country_metadata(
    countries: pd.DataFrame, registry: pd.DataFrame, vintage: str
) -> tuple[pd.DataFrame, dict]:
    require_columns(countries, ["id", "name", "region.id", "region.value"])
    frame = countries.rename(
        columns={
            "id": "source_country_code",
            "name": "source_country_name",
            "region.value": "region",
        }
    ).copy()
    audit = new_audit(len(frame))
    aggregate = frame["region.id"].eq("NA")
    audit["aggregate_rows"] = int(aggregate.sum())
    audit["exclusions"] = exclusion_counts(
        frame.loc[aggregate], "wb_aggregate"
    )
    frame = normalize_country_codes(
        frame.loc[~aggregate], "world_bank", registry
    )
    frame["metadata_vintage"] = vintage
    return finalize_table(frame, "country_metadata", audit), audit


def build_cleaned_tables(
    raw: Path = RAW, registry_path: Path = REGISTRY
) -> tuple[dict, dict, dict]:
    before = verify_raw_snapshot(raw)
    registry = read_registry(registry_path)
    countries = load_api("countries", raw)
    gdp, gdp_audit = clean_gdp_data(load_api("gdp", raw), countries, registry)
    life, life_audit = clean_life_expectancy_data(load_life(raw), registry)
    wide, headers, notes = parse_income_workbook(
        source_paths("income_history", raw)[0]
    )
    income, income_audit = clean_income_classifications(
        wide, headers, notes, registry
    )
    metadata, metadata_audit = clean_country_metadata(
        countries, registry, before["retrievals"]["countries"][0]
    )
    tables = {
        "gdp": gdp,
        "life_expectancy": life,
        "income_groups": income,
        "country_metadata": metadata,
    }
    audits = {
        "gdp": gdp_audit,
        "life_expectancy": life_audit,
        "income_groups": income_audit,
        "country_metadata": metadata_audit,
    }
    if verify_raw_snapshot(raw) != before:
        raise CleaningError(
            "Raw snapshot changed during transformation; nothing published"
        )
    return tables, audits, before


def main() -> int:
    if __package__:
        from .cleaning_report import run_pipeline
    else:
        from cleaning_report import run_pipeline
    try:
        result = run_pipeline()
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        print(
            f"CLEANING FAILED: {error}\nPrevious valid processed outputs were not accepted as a new run.",
            file=sys.stderr,
        )
        return 1
    for name, output in result["outputs"].items():
        print(
            f"VALIDATED {name}: {output['rows']:,} rows; SHA-256 {output['sha256']}"
        )
    print(
        "Raw source checksums and acquisition manifest unchanged; no analytical merge created."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
