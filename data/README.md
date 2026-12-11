# Data storage and integrity

`raw/world_bank/` contains original WDI GDP API pages, country and indicator
metadata, the official classification-page HTML and historical-income workbook.
`raw/united_nations/` contains the unmodified OWID-distributed UN WPP 2024 life
expectancy CSV, chart metadata and linked full source metadata (including
original citations and declared source licenses). Source bytes are never cleaned
in place.

`raw/manifest.json` is tracked and records actual UTC retrieval times, URLs,
sizes and SHA-256 checksums. Downloaded source responses are ignored by Git to
keep the repository compact and acquisition explicit. WDI's indicator declares
CC BY 4.0; OWID's linked metadata records CC BY 3.0 IGO for the UN origins.
Workbook and website HTML redistribution terms require separate verification.
Source-specific terms and the rationale for excluding raw files are in [data
sources](../docs/data_sources.md).

Run `python scripts/download_data.py` from the repository root. Existing files
are reused only when their checksums, schemas and API pagination match the
manifest. Use `--force` only to explicitly refresh a snapshot; current endpoints
can revise historical data. If a valid file has no recorded provenance, it is
preserved and the script requests an explicit refresh rather than inventing its
retrieval history.

`processed/` contains four independent cleaned CSVs and a processed manifest:
`gdp_clean.csv`, `life_expectancy_clean.csv`, `income_groups_clean.csv` and
`country_metadata_clean.csv`. Run `python scripts/clean_data.py` using the
frozen snapshot; it performs no network access and changes no raw provenance.
All processed exports/manifests and full cleaned quality reports remain locally
generated and ignored by Git pending workbook-specific redistribution review.

`reference/country_code_mapping.csv` is the tracked reviewed
identity/eligibility registry, not an indicator dataset. It preserves source
identities, documents Kosovo's supported project code XKX and keeps CHI/GGY/JEY
separate. Missing values and legitimate extremes are retained; review-only
source-value flags are in the cleaned report. See
[methodology](../docs/data_cleaning_methodology.md).

The processed manifest records configuration, implementation/registry/source
hashes, schemas, dimensions and output hashes. Its verifier detects stale or
mixed generations. Re-running the same pipeline produces identical CSV bytes;
processing timestamps may change. The full audit counts absent records
separately from explicit nulls. No imputation or synthetic records are
introduced by cleaning. Do not copy manually altered files into `raw/` or
`processed/`.

## Data integration and validation

Run `python scripts/merge_data.py` offline after verifying the cleaned snapshot.
`merged_dataset.csv` retains the full primary union; `analysis_panel.csv` and
`analysis_2023.csv` apply explicit primary eligibility. `unmatched_keys.csv`
records source-exclusive keys, income-only histories, missing classes/metadata,
geographic decisions and exclusions. These outputs and
`analytical_manifest.json` are generated locally under `processed/` and remain
ignored by Git.

The cleaned `manifest.json` and CSVs remain unchanged. The separate analytical
manifest binds output hashes/schemas to input, review and implementation hashes.
Use `scripts.merge_report.verify_analytical_snapshot()` for verified loading.
Current regions are labeled `region_current`; historical income timing and
original source identifiers are preserved. Missing income/current metadata is
not itself a primary-pair exclusion. Reviewed life values remain unchanged.

The geographic and life review CSVs under `reference/` contain author-reviewed
public identity/evidence decisions. They do not replace the two primary data
series. Evidence and eligibility rationale are documented in [merging
methodology](../docs/data_merging_methodology.md).

## Exact snapshot and fresh-workflow reproduction

The intended repository files do not contain raw indicator responses, the
historical workbook, full processed exports or an existing environment.
Acquire responses directly from the publishers, then run inspection, cleaning
and merging as documented in the [project instructions](../README.md#running-the-project).
Keep a fresh reproduction in a separate directory; do not refresh the retained
December 6, 2026 research snapshot to make a check pass.

The development-time isolated December 11, 2026 check installed the locked dependencies and ran
the complete acquisition/preparation workflow successfully. Measurement and
classification bytes matched; two contextual metadata/HTML responses differed.
Four CSVs were identical and four differed only in `metadata_vintage`, which
must reflect the actual new acquisition time. New provenance/manifests therefore
need not match the old metadata bytes even when analytical values do.
Exact original full-file reproduction requires the frozen snapshot and the
same verified processing configuration, rather than a fabricated old timestamp.

The WDI indicator license and OWID-recorded UN license do not establish separate
workbook/HTML redistribution rights. Those permissions remain unverified, so
the direct-acquisition route is used for independent local review. The schema
dictionary and source registers remain available without redistributing the
full downloaded or merged datasets. Source-access qualifications are recorded
in the [provenance audit](../docs/data_sources.md#reference-access-and-reproducibility-audit).

Final submission-candidate verification is recorded in [the project README](../README.md#reproducibility), separately from the earlier development checks.
