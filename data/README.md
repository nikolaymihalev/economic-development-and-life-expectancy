# Data storage and integrity

`raw/world_bank/` contains original WDI GDP API pages, country and indicator
metadata, the official classification-page HTML and historical-income workbook.
`raw/united_nations/` contains the unmodified OWID-distributed UN WPP 2024 life
expectancy CSV, chart metadata and linked full source metadata (including
original citations and declared source licenses). Source bytes are never
cleaned in place.

`raw/manifest.json` is tracked and records actual UTC retrieval times, URLs,
sizes and SHA-256 checksums. Downloaded source responses are ignored by Git to
keep the repository compact and acquisition explicit. WDI's indicator declares
CC BY 4.0; OWID's linked metadata records CC BY 3.0 IGO for the UN origins.
Workbook and website HTML redistribution terms require separate verification.
Source-specific terms and the rationale for excluding raw files are in
[data sources](../docs/data_sources.md).

Run `python scripts/download_data.py` from the repository root. Existing files
are reused only when their checksums, schemas and API pagination match the
manifest. Use `--force` only to explicitly refresh a snapshot; current endpoints
can revise historical data. If a valid file has no recorded provenance, it is
preserved and the script requests an explicit refresh rather than inventing
its retrieval history.

`processed/` is intentionally empty in Stage 1. No final eligibility rules,
country mappings, imputation, normalized tables or merged analysis files exist.
The inspection report and schema dictionary are diagnostic outputs, not data
preprocessing. Do not copy manually altered files into `raw/`.
