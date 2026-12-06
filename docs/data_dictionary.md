# Data dictionary

Generated from actual observed schemas by `scripts/inspect_data.py`. Raw files remain unchanged. Dot notation below denotes nested JSON fields flattened for inspection only; it is not the physical JSON schema.

## Observed gdp schema

| Source field | Proposed field | Observed dtype | Description | Unit | Missing behavior |
| --- | --- | --- | --- | --- | --- |
| countryiso3code | country_code | object | WB three-letter economy/aggregate code | identifier | 0 nulls; 120 blank strings observed; preserve source gaps |
| date | year | object | Calendar year, stored as a JSON string | year | 0 nulls; 0 blank strings observed; preserve source gaps |
| value | gdp_per_capita_ppp | float64 | GDP per capita PPP, constant 2021 prices | 2021 international dollars/person | 511 nulls; 0 blank strings observed; preserve source gaps |
| unit | metadata only | object | Original gdp metadata field `unit` | source metadata | 0 nulls; 6384 blank strings observed; preserve source gaps |
| obs_status | metadata only | object | Original gdp metadata field `obs_status` | source metadata | 0 nulls; 6384 blank strings observed; preserve source gaps |
| decimal | metadata only | int64 | Original gdp metadata field `decimal` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| indicator.id | metadata only | object | Original gdp metadata field `indicator.id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| indicator.value | metadata only | object | Original gdp metadata field `indicator.value` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| country.id | country_code (review mapping) | object | WB two-character source economy code | identifier | 0 nulls; 0 blank strings observed; preserve source gaps |
| country.value | country | object | WB economy or aggregate label | text | 0 nulls; 0 blank strings observed; preserve source gaps |

## Observed countries schema

| Source field | Proposed field | Observed dtype | Description | Unit | Missing behavior |
| --- | --- | --- | --- | --- | --- |
| id | metadata only | object | Original countries metadata field `id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| iso2Code | metadata only | object | Original countries metadata field `iso2Code` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| name | metadata only | object | Original countries metadata field `name` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| capitalCity | metadata only | object | Original countries metadata field `capitalCity` | source metadata | 0 nulls; 85 blank strings observed; preserve source gaps |
| longitude | metadata only | object | Original countries metadata field `longitude` | source metadata | 0 nulls; 85 blank strings observed; preserve source gaps |
| latitude | metadata only | object | Original countries metadata field `latitude` | source metadata | 0 nulls; 85 blank strings observed; preserve source gaps |
| region.id | metadata only | object | Original countries metadata field `region.id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| region.iso2code | metadata only | object | Original countries metadata field `region.iso2code` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| region.value | region | object | Current WB region label; aggregates are not countries | text | 0 nulls; 0 blank strings observed; preserve source gaps |
| adminregion.id | metadata only | object | Original countries metadata field `adminregion.id` | source metadata | 0 nulls; 165 blank strings observed; preserve source gaps |
| adminregion.iso2code | metadata only | object | Original countries metadata field `adminregion.iso2code` | source metadata | 0 nulls; 165 blank strings observed; preserve source gaps |
| adminregion.value | metadata only | object | Original countries metadata field `adminregion.value` | source metadata | 0 nulls; 165 blank strings observed; preserve source gaps |
| incomeLevel.id | metadata only | object | Original countries metadata field `incomeLevel.id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| incomeLevel.iso2code | metadata only | object | Original countries metadata field `incomeLevel.iso2code` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| incomeLevel.value | not used as historical income_group | object | Current WB income group | category | 0 nulls; 0 blank strings observed; preserve source gaps |
| lendingType.id | metadata only | object | Original countries metadata field `lendingType.id` | source metadata | 0 nulls; 79 blank strings observed; preserve source gaps |
| lendingType.iso2code | metadata only | object | Original countries metadata field `lendingType.iso2code` | source metadata | 0 nulls; 79 blank strings observed; preserve source gaps |
| lendingType.value | metadata only | object | Original countries metadata field `lendingType.value` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |

## Observed indicator schema

| Source field | Proposed field | Observed dtype | Description | Unit | Missing behavior |
| --- | --- | --- | --- | --- | --- |
| id | metadata only | object | Original indicator metadata field `id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| name | metadata only | object | Original indicator metadata field `name` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| unit | metadata only | object | Original indicator metadata field `unit` | source metadata | 0 nulls; 1 blank strings observed; preserve source gaps |
| sourceNote | metadata only | object | Original indicator metadata field `sourceNote` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| sourceOrganization | metadata only | object | Original indicator metadata field `sourceOrganization` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| topics | metadata only | object | Original indicator metadata field `topics` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| source.id | metadata only | object | Original indicator metadata field `source.id` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |
| source.value | metadata only | object | Original indicator metadata field `source.value` | source metadata | 0 nulls; 0 blank strings observed; preserve source gaps |

## Observed life_expectancy schema

| Source field | Proposed field | Observed dtype | Description | Unit | Missing behavior |
| --- | --- | --- | --- | --- | --- |
| Entity | country | object | OWID country, territory or regional entity | text | 0 nulls; 0 blank strings observed; preserve source gaps |
| Code | country_code (review mapping) | object | OWID code; null and special codes possible | identifier | 370 nulls; 0 blank strings observed; preserve source gaps |
| Year | year | int64 | Calendar year of period life expectancy estimate | year | 0 nulls; 0 blank strings observed; preserve source gaps |
| Life expectancy at birth | life_expectancy | float64 | Both-sexes period life expectancy at birth | years | 0 nulls; 0 blank strings observed; preserve source gaps |

## Other raw schemas

World Bank API files are two-element JSON arrays: a pagination object (`page`, `pages`, `per_page`, `total`, and GDP update/source fields where supplied) and a record array. Nested GDP `country` and `indicator` objects contain `id` and `value`. Country metadata contains nested region, incomeLevel, adminregion and lendingType objects. Indicator metadata contains nested source and topic objects and textual source notes.

OWID metadata is a JSON object with `chart`, `columns`, and `dateDownloaded`. `columns['Life expectancy - Sex: all - Age: 0 - Variant: estimates']` identifies both-sexes birth historical estimates, even when the CSV uses the shorter label `Life expectancy at birth`. Publisher dates inside metadata are distinct from this project's UTC retrieval timestamps.

Linked full source metadata contains indicator `id`, `datasetName`, `datasetVersion`, `timespan`, `nonRedistributable` and an `origins` array. Each origin records producer, title, source URLs, publication and access dates, citation and a nested license name/URL. These are metadata, not analytical observations; preserve source-specific terms.

The HTML snapshot preserves the official page linking the historical workbook. The manifest is acquisition metadata, not observations; each file entry stores path, filename, URL, UTC retrieval, bytes, SHA-256 and available HTTP validators.

## Observed income workbook schema

| Physical source field | Proposed field | Type | Meaning / missing behavior |
| --- | --- | --- | --- |
| Country Analytical History!A7:A... | country_code | text | WB economy identifier; retain historical codes |
| Country Analytical History!B7:B... | country | text | Economy label; no name normalization yet |
| Row 5 from column C | classification_fiscal_year | text | FY labels; do not confuse with calendar year |
| Row 6 from column C | gni_reference_year | integer | Underlying Atlas GNI calendar year |
| Economy × year cells | income_group (future mapping) | text | L=Low; LM=Lower-middle; UM=Upper-middle; H=High; '..'=unclassified; LM*=annotated source code pending review; blanks preserved |

Observed year headers: [1987, 2025]; codes: `['..', 'H', 'L', 'LM', 'LM*', 'UM']`. See the generated quality report for sheet dimensions, header previews and counts.

## Proposed analytical schema — not created in Stage 1

| Column | Intended type | Definition / unit |
| --- | --- | --- |
| country_code | string | Standardized country identifier after explicit compatibility review |
| country | string | Country or economy name |
| year | integer | Calendar observation year |
| gdp_per_capita_ppp | float | Constant 2021 international dollars/person |
| life_expectancy | float | Period life expectancy at birth, both sexes, years |
| income_group | category | Historical Atlas-GNI income classification; year alignment pending |
| region | category | Geographical classification with vintage documented |

No mapping, filtering, type conversion or schema above has been saved as an analytical dataset.

## Stage 2 processed source schemas

Generated from validated output tables by scripts/clean_data.py. These are independent source tables; the final analytical merge does not yet exist. Full CSVs and manifests are generated locally and ignored by Git. Re-run cleaning after changing inputs or code.

### gdp_clean.csv

Observed shape: 5208 rows × 7 columns. Key: (country_code, year).

| Field | Dtype | Meaning / unit | Missing behavior |
| --- | --- | --- | --- |
| country_code | string | Project identifier, not a universal ISO guarantee | 0 nulls observed; no imputation |
| country | string | Canonical English display label selected by reviewed source identifiers | 0 nulls observed; no imputation |
| year | int64 | Analytical calendar year, 2000–2023 | 0 nulls observed; no imputation |
| gdp_per_capita_ppp | float64 | Constant 2021 international dollars/person; source precision preserved | 487 nulls observed; no imputation |
| source_country_code | string | Original WB/OWID/workbook source identifier, preserved | 0 nulls observed; no imputation |
| source_country_name | string | Original source economy label, preserved | 0 nulls observed; no imputation |
| source_country_id | string | Original WB two-character API identifier; literal NA is Namibia | 0 nulls observed; no imputation |

### life_expectancy_clean.csv

Observed shape: 5688 rows × 6 columns. Key: (country_code, year).

| Field | Dtype | Meaning / unit | Missing behavior |
| --- | --- | --- | --- |
| country_code | string | Project identifier, not a universal ISO guarantee | 0 nulls observed; no imputation |
| country | string | Canonical English display label selected by reviewed source identifiers | 0 nulls observed; no imputation |
| year | int64 | Analytical calendar year, 2000–2023 | 0 nulls observed; no imputation |
| life_expectancy | float64 | Period years at birth, both sexes, historical estimates | 0 nulls observed; no imputation |
| source_country_code | string | Original WB/OWID/workbook source identifier, preserved | 0 nulls observed; no imputation |
| source_country_name | string | Original source economy label, preserved | 0 nulls observed; no imputation |

### income_groups_clean.csv

Observed shape: 5376 rows × 9 columns. Key: (country_code, year).

| Field | Dtype | Meaning / unit | Missing behavior |
| --- | --- | --- | --- |
| country_code | string | Project identifier, not a universal ISO guarantee | 0 nulls observed; no imputation |
| country | string | Canonical English display label selected by reviewed source identifiers | 0 nulls observed; no imputation |
| year | int64 | Analytical calendar year, 2000–2023 | 0 nulls observed; no imputation |
| income_group | string | Historical Atlas-GNI income category; null remains unclassified | 254 nulls observed; no imputation |
| fiscal_year | string | Original WB FY label; FY(t+1) for observation year t | 0 nulls observed; no imputation |
| gni_reference_year | int64 | Actual workbook GNI calendar-year header, normally t−1 | 0 nulls observed; no imputation |
| income_group_raw | string | Original source code/annotation; '..' retained; blank cells null | 117 nulls observed; no imputation |
| source_country_code | string | Original WB/OWID/workbook source identifier, preserved | 0 nulls observed; no imputation |
| source_country_name | string | Original source economy label, preserved | 0 nulls observed; no imputation |

### country_metadata_clean.csv

Observed shape: 217 rows × 6 columns. Key: country_code.

| Field | Dtype | Meaning / unit | Missing behavior |
| --- | --- | --- | --- |
| country_code | string | Project identifier, not a universal ISO guarantee | 0 nulls observed; no imputation |
| country | string | Canonical English display label selected by reviewed source identifiers | 0 nulls observed; no imputation |
| region | string | Current WB region label, trimmed; not a historical geography panel | 0 nulls observed; no imputation |
| source_country_code | string | Original WB/OWID/workbook source identifier, preserved | 0 nulls observed; no imputation |
| source_country_name | string | Original source economy label, preserved | 0 nulls observed; no imputation |
| metadata_vintage | string | Actual UTC retrieval time of current WB country metadata | 0 nulls observed; no imputation |

Source identifiers and names are audit fields, not alternative join keys. Nullable strings are preserved during CSV reading with keep_default_na=False and na_values=['']; the literal WB identifier NA must not become missing. Former-source codes (including YUGf) remain distinct and require historical eligibility review at Stage 3.
