# Data sources and provenance

## Acquisition record

The authoritative machine-readable record is
[`data/raw/manifest.json`](../data/raw/manifest.json). Timestamps below are
actual UTC retrieval times from executed requests, not publisher dates or
planned downloads. Each entry also records requested/resolved URLs, filenames,
byte counts and SHA-256 hashes. Source responses are preserved byte for byte.

| Source response | Original retrieval (UTC, 2026-12-06) | Local path under data/raw |
| --- | --- | --- |
| WDI GDP API | 13:31:12+00:00 | world_bank/gdp.page-001.json |
| WB countries metadata | 13:31:12+00:00 | world_bank/countries.page-001.json |
| WB indicator metadata | 13:31:13+00:00 | world_bank/indicator.page-001.json |
| UN/OWID life expectancy CSV | 13:37:52+00:00 | united_nations/life-expectancy-unwpp.csv |
| UN/OWID chart metadata | 13:31:13+00:00 | united_nations/life-expectancy-unwpp.metadata.json |
| UN/OWID linked source metadata | 13:52:23+00:00 | united_nations/life-expectancy-unwpp.source-metadata.json |
| WB classification-page HTML | 13:31:14+00:00 | world_bank/income_classification_source.html |
| WB historical classifications | 13:31:18+00:00 | world_bank/historical_income_classification.xlsx |

This table describes the initial snapshot. After an explicit refresh, consult
the manifest for the current retrievals and regenerate inspection outputs. A
fresh download is reproducible acquisition, but cannot guarantee the original
vintage if publishers revise their endpoints. Retain the local snapshot to
reproduce exact historical bytes.

## Primary economic source — World Bank

- **Publisher/dataset:** World Bank, World Development Indicators (WDI), source
  ID `2`; indicator `NY.GDP.PCAP.PP.KD`.
- **Definition/unit:** GDP per person, PPP adjusted, in constant 2021
  international dollars. Neither nominal dollars nor current PPP dollars is an
  acceptable substitute. GDP is not GNI and is only one dimension of development.
- **Version:** live WDI snapshot; not a separately numbered release. The API
  `lastupdated` field and the retrieved indicator source notes are preserved.
- **Sources behind WDI:** retrieved indicator metadata credits ICP, Eurostat,
  OECD, World Bank estimates and other national-accounts providers. These are
  acknowledged without treating them as extra primary datasets in this project.
- **Coverage requested:** all economies and aggregates, 2000–2023 inclusive.
  Null values and aggregate records are retained.
- **Original structure:** two-element JSON array: pagination metadata and
  records, with nested indicator/country objects. Country metadata includes
  regions, lending types and **current** income classifications.

Source access links:

- [Indicator and license declaration](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD).
- [GDP API](https://api.worldbank.org/v2/country/all/indicator/NY.GDP.PCAP.PP.KD?date=2000:2023&format=json&per_page=20000&source=2).
- [Country metadata](https://api.worldbank.org/v2/country?format=json&per_page=400).
- [Indicator metadata](https://api.worldbank.org/v2/indicator/NY.GDP.PCAP.PP.KD?format=json&source=2&per_page=100).
- [API documentation](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures).

The script explicitly pins source `2` to disambiguate WDI. It checks page
counts, page indices, totals, per-page lengths and metadata consistency across
pages. Every downloaded page remains an original response; concatenation exists
only in memory during inspection. The current snapshot fits in one page for each
API endpoint. Development-time mocked tests exercised multiple-page acquisition
and truncation; that supplementary suite is not included in this submission.

**License/attribution:** the indicator page explicitly declares **CC BY 4.0**.
Credit World Bank WDI and `NY.GDP.PCAP.PP.KD`, the source URL, retrieval date,
license and any future transformations. Review source-specific restrictions and
do not imply World Bank endorsement. The [World Bank terms
page](https://www.worldbank.org/ext/en/legal/terms-conditions) distinguishes
dataset-specific terms from general website content; it is not evidence that
every response has the indicator's license.

**Limitations:** national accounting and PPP estimates are revised; territorial
coverage and aggregates differ from UN definitions. Metadata geography is
current. Some GDP aggregate records have blank ISO3 fields, so `country.id` must
be compared with country metadata's `iso2Code` to identify them reliably. A
three-letter code is not proof of ISO membership or historical comparability.

## Primary demographic source — United Nations, distributed by OWID

- **Original publisher:** United Nations, Department of Economic and Social
  Affairs, Population Division.
- **Dataset:** *World Population Prospects 2024, Online Edition*, 28th edition.
- **Distributor:** Our World in Data (OWID); it applies processing and supplies
  country/entity labels and codes. This is not a direct UN bulk-file download.
- **Indicator:** period life expectancy at birth, both sexes combined, in years.
  It summarizes mortality rates for a period, not the realized lifespan of a
  particular newborn cohort.
- **Observed CSV field:** `Life expectancy at birth`. The accompanying metadata
  uses `Life expectancy - Sex: all - Age: 0 - Variant: estimates`, with short name
  `life_expectancy__sex_all__age_0__variant_estimates` and OWID variable ID `950927`.
- **Coverage:** downloaded file 1950–2023; analytical period 2000–2023.
  The full raw source is preserved, rather than saving a trimmed copy.
- **Metadata version:** `lastUpdated` is 2024-07-12. The live OWID source page
  also lists a WPP interim update for Togo retrieved by OWID on 2026-03-31.
  Therefore this is the current OWID distribution of WPP 2024, not a claim that
  every byte matches the July 2024 initial release. Both metadata and checksums
  identify the acquired snapshot.

Source access links:

- [Original UN publisher](https://population.un.org/wpp/).
- [OWID dataset, processing, source citations and reuse conditions](https://ourworldindata.org/grapher/life-expectancy-unwpp).
- [Original downloaded CSV endpoint](https://ourworldindata.org/grapher/life-expectancy-unwpp.csv).
- [Original downloaded metadata endpoint](https://ourworldindata.org/grapher/life-expectancy-unwpp.metadata.json).
- [Linked full indicator/source metadata](https://api.ourworldindata.org/v1/indicators/950927.metadata.json),
  preserved with `datasetVersion=2024-07-12`, original source citations,
  dates, download URLs and licenses for both the original and interim origins.
- [UN WPP 2024 methodology, introduction](https://population.un.org/wpp/assets/Files/WPP2024_Methodology.pdf).

**Historical estimates verification:** downloaded metadata identifies the
`estimates` variant, both sexes (`Sex: all`), birth (`Age: 0`), unit `years` and
timespan `1950-2023`. The CSV validator checks these years without removing
rows. The UN methodology distinguishes estimates through 2023 from projection
years starting in 2024. Consequently the intended 2000–2023 period lies within
historical estimates. This does not imply error-free vital registration: WPP
historical estimates can themselves involve demographic estimation.

**License/attribution:** OWID's own work is CC BY, but its source page
explicitly states that third-party data retain the original provider's terms.
Cite both UN DESA Population Division WPP 2024 and OWID's
processing/distribution, with URLs and retrieval date. The linked full indicator
metadata records **CC BY 3.0 IGO** for both UN origins and marks the
distribution `nonRedistributable=false`. This is the distributor's explicit
license metadata; the linked primary UN downloads page did not expose a readable
license statement during source review. Preserve that distinction rather than
assigning OWID's own license to all UN data. Raw source responses are excluded
from Git to keep acquisition explicit and the repository compact; the
workbook/HTML redistribution terms also remain to be verified before
redistributing those particular files.

**Limitations:** territorial codes, UN regions, OWID income aggregates, uncoded
development groups and `OWID_KOS` coexist in the raw file. Special codes are not
uniformly aggregates. Do not silently drop Kosovo or standardize names. The data
contain period estimates and reflect revisions and estimation uncertainty. OWID
processing needs to be acknowledged in later outputs.

Suggested attribution (adapted, with this project's actual access date): United
Nations DESA, Population Division (2024), *World Population Prospects 2024,
Online Edition*, including the interim update listed by OWID; processed and
distributed by Our World in Data, *Life expectancy at birth — UN WPP*. Retrieved
December 6, 2026. Preserve both publishers' citations in later figures.

## Supplementary source — historical World Bank income groups

The [official country/lending groups
page](https://datahelpdesk.worldbank.org/knowledgebase/articles/906519-world-bank-country-and-lending-groups)
links the [historical income
workbook](https://ddh-openapi.worldbank.org/resources/DR0095334/download). The
script discovers the historical link by its label on the official page, checks
that it remains a World Bank HTTPS link, and saves both the page and XLSX. It
does not confuse the current-classification link with the historical one.

The workbook's `Country Analytical History` sheet is the relevant source. Row 5
contains fiscal-year labels; row 6 contains the **GNI reference calendar year**;
economies begin at row 7, with code in A and name in B. The observed history
spans reference GNI years 1987–2025 (FY89–FY27), with 224 named source-code
rows, including `YUGf`; the three-letter-code inspection counts 223. Other
sheets are Parameters, Thresholds, Operational Category Change and Country
Indebtedness History. Physical dimensions include empty formatted cells. The
Parameters sheet still describes FY21 and must not determine the vintage or
coverage of the updated historical table.

Income groups are based on **GNI per capita, Atlas method, in US dollars**, not
PPP GDP. Source codes are `L`, `LM`, `UM`, `H`, plus `..` and blanks for
unclassified/unavailable entries. Annotated `LM*` occurs for Yemen in GNI years
1987–1988 (outside this project's intended period); its footnote concerns the
pre-unification entities. Preserve the annotation for review rather than
inventing a fifth group. Cleaning maps the four substantive codes to Low,
Lower-middle, Upper-middle and High income.

**Classification alignment:** calendar observation year t uses FY(t+1), the
classification in effect on December 31 of t, typically based on GNI from t−1.
The actual source headers determine the fiscal and reference years. For 2023,
FY24 has reference GNI year 2022; FY25 is the later classification headed GNI
year 2023. The workbook note describes annual July 1 updates and fiscal-year
assignments ending June 30. The convention captures year-end published
information and avoids using a later July's classification. It is implemented
and validated in `scripts/clean_data.py`; Bulgaria's FY24 source cell supplies
its 2023 Upper-middle income assignment.

Beginning-of-year FY(t) and direct GNI-year alignment are alternative
sensitivity conventions and are not mixed into the primary table. Current API
income groups never substitute for historical classifications. See the [cleaning
methodology](data_cleaning_methodology.md).

**Version/license:** live official workbook, no stable release identifier is
asserted; its checksum, source link and historical headers identify this
snapshot. A workbook-specific redistribution license was not established, so the
original XLSX and website HTML are kept locally and excluded from Git. Credit
World Bank and the historical classification page in subsequent work.

## Manual download and network blockers

Default acquisition reuses manifest-verified local files when available. If a
source is unavailable, its network error is recorded without inventing a
successful retrieval or timestamp. Unavailable sources produce explicit manifest
errors and a nonzero exit code.

Verified manual access routes:

1. Open each GDP/country/indicator API link above and save the complete JSON
   response. Check `pages`; repeat with `&page=2` and later pages if needed.
   Never paste partial browser previews into raw source files.
2. Open the exact OWID CSV and chart metadata endpoints above and save them
   unchanged. Also save the linked full indicator/source JSON. The OWID page's
   Download/API section provides the chart endpoints; `fullMetadata` in its
   JSON links the source metadata.
3. Open the official World Bank classification page and choose **historical
   classification by income in XLSX format**, not the current classification.
4. Record the real retrieval time and original URL in a separate note; a manual
   download is not automatically certified by the script. Prefer rerunning the
   downloader when network access is restored. To replace manually saved,
   untracked files with authenticated script downloads, review them and use
   `python scripts/download_data.py --force`. Never fabricate a manifest entry.

## Conceptual research reference

Preston, S. H. (1975). *The changing relation between mortality and level of
economic development*. Population Studies, 29(2), 231–248. [DOI:
10.1080/00324728.1975.10410201](https://doi.org/10.1080/00324728.1975.10410201).
The bibliographic record is [indexed by
PubMed](https://pubmed.ncbi.nlm.nih.gov/11630494/); an accessible [2007
reprint](https://doi.org/10.1093/ije/dym075) discusses the international
income–mortality relationship. The historical reference motivates the specification; it does not establish
the current sample’s functional form or identify a causal effect.

## Geographic and demographic review evidence

Geographic definitions and unusual life expectancy observations were reviewed
using authoritative metadata and historical/methodological references. FRED
distributes a World Bank life series that can share UN origins; agreement is
source consistency rather than an independent demographic confirmation. No
external review series replaces or augments the two primary datasets. Evidence,
review dates and explicit decisions are in the geographic/life review registers
and [merging methodology](data_merging_methodology.md). Normal execution uses
the saved configuration offline and never refreshes the frozen data.

## Reference access and reproducibility audit

During development on December 11, 2026, an isolated copy of the then-intended repository files was
given a new environment from `requirements-lock.txt`. No cached source
responses, generated tables or existing virtual environment were copied.
The documented downloader obtained all eight required responses, and inspection,
cleaning and integration succeeded without changing the research snapshot.
GDP, country/indicator metadata, life expectancy, full source metadata and the
historical workbook matched their original bytes. Chart metadata and the
classification-page HTML differed. Four CSVs matched byte for byte; the remaining
four differed only in `metadata_vintage`, which correctly records fresh retrieval.
Exact archival reproduction therefore still requires the retained frozen bytes,
even when analytical measurements and the workflow are reproduced.
The independently executed notebook also reproduced all four saved numerical
result summaries and all fifteen figure exports byte for byte.

The workbook and OWID chart-metadata endpoints returned HTTP 404 to generic HEAD
checks but succeeded through the actual downloader's GET requests. They are
**not established broken acquisition URLs**. The original acquisition URLs,
response bytes, UTC times and hashes in the research manifest are unchanged.
A future endpoint revision must be reviewed rather than silently substituted on
a checksum failure.

The obsolete OWID API-documentation link is replaced by the
[current official documentation](https://docs.owid.io/projects/etl/api/), linked
from its chart page. World Bank Kosovo documentation is available in the
[country metadata glossary](https://databank.worldbank.org/metadataglossary/world-development-indicators/country/XKX).
The Somalia review uses the publisher's
[English resource record](https://www.ipcinfo.org/ipcinfo-website/resources/resources-details/en/c/1129216/).
The South Sudan story's
[current URL](https://www.lshtm.ac.uk/newsevents/news/2025/war-south-sudan-estimated-have-led-almost-400000-excess-deaths)
contains 2025, but its displayed publication date is September 26, 2018.
The UN [MINUSTAH fact sheet](https://peacekeeping.un.org/en/node/104023) provides
authoritative Haiti earthquake context in place of an unverified legacy node.
These are citation repairs or alternative publisher records; frozen review-register
URLs and scientific decisions remain unchanged.

HTTP 403 on World Bank, journal DOI, IPC, LSHTM or UN pages is an automated-access
limitation, not by itself evidence that a reference is invalid. Titles, authors,
years and relevant content were checked through publisher or authoritative
indexed records. The two retained PCBS PDF URLs still fail TLS verification and
their full bibliographic/source details remain unverified. TLS verification was
not disabled and this review does not resolve Palestinian geographic coverage.

The WDI indicator's CC BY 4.0 declaration was rechecked. OWID explicitly retains
third-party provider terms; its saved full metadata records CC BY 3.0 IGO for
the UN origins, while a readable primary UN download-page license statement was
not independently established. General World Bank website terms do not establish
workbook-specific or HTML redistribution permission. Those rights remain
unverified: keep full source files and processed exports local, and let reviewers
acquire required responses directly from the publishers. The completed
notebook's bibliography consolidates APA-style scientific and software references.

Final submission-candidate verification is recorded in [the project README](../README.md#reproducibility), separately from the earlier development checks.
