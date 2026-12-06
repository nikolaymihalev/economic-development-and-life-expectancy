# Data sources and provenance

## Acquisition record

The authoritative machine-readable record is
[`data/raw/manifest.json`](../data/raw/manifest.json). Timestamps below are actual
UTC retrieval times from executed requests, not publisher dates or planned
downloads. Each entry also records requested/resolved URLs, filenames, byte
counts and SHA-256 hashes. Source responses are preserved byte for byte.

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

Verified links:

- [Indicator and license declaration](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD).
- [GDP API](https://api.worldbank.org/v2/country/all/indicator/NY.GDP.PCAP.PP.KD?date=2000:2023&format=json&per_page=20000&source=2).
- [Country metadata](https://api.worldbank.org/v2/country?format=json&per_page=400).
- [Indicator metadata](https://api.worldbank.org/v2/indicator/NY.GDP.PCAP.PP.KD?format=json&source=2&per_page=100).
- [API documentation](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures).

The script explicitly pins source `2` to disambiguate WDI. It checks page counts,
page indices, totals, per-page lengths and metadata consistency across pages.
Every downloaded page remains an original response; concatenation exists only
in memory during inspection. The current snapshot fits in one page for each
API endpoint; mocked tests exercise multiple-page acquisition and truncation.

**License/attribution:** the indicator page explicitly declares **CC BY 4.0**.
Credit World Bank WDI and `NY.GDP.PCAP.PP.KD`, the source URL, retrieval date,
license and any future transformations. Review source-specific restrictions
and do not imply World Bank endorsement. The
[World Bank terms page](https://www.worldbank.org/ext/en/legal/terms-conditions)
distinguishes dataset-specific terms from general website content; it is not
evidence that every response has the indicator's license.

**Limitations:** national accounting and PPP estimates are revised; territorial
coverage and aggregates differ from UN definitions. Metadata geography is current.
Some GDP aggregate records have blank ISO3 fields, so `country.id` must be
compared with country metadata's `iso2Code` to identify them reliably. A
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
- **Coverage:** downloaded file 1950–2023; intended future analysis 2000–2023.
  The full raw source is preserved, rather than saving a trimmed copy.
- **Metadata version:** `lastUpdated` is 2024-07-12. The live OWID source page
  also lists a WPP interim update for Togo retrieved by OWID on 2026-03-31.
  Therefore this is the current OWID distribution of WPP 2024, not a claim that
  every byte matches the July 2024 initial release. Both metadata and checksums
  identify the acquired snapshot.

Verified links:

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

**License/attribution:** OWID's own work is CC BY, but its source page explicitly
states that third-party data retain the original provider's terms. Cite both
UN DESA Population Division WPP 2024 and OWID's processing/distribution, with
URLs and retrieval date. The linked full indicator metadata records **CC BY 3.0
IGO** for both UN origins and marks the distribution `nonRedistributable=false`.
This is the distributor's explicit license metadata; the linked primary UN
downloads page did not expose a readable license statement in the web tool.
Preserve that distinction rather than assigning OWID's own license to all UN
data. Raw source responses are excluded from Git to keep acquisition explicit
and the repository compact; the workbook/HTML redistribution terms also remain
to be verified before redistributing those particular files.

**Limitations:** territorial codes, UN regions, OWID income aggregates, uncoded
development groups and `OWID_KOS` coexist in the raw file. Special codes are
not uniformly aggregates. Do not silently drop Kosovo or standardize names.
The data contain period estimates and reflect revisions and estimation
uncertainty. OWID processing needs to be acknowledged in later outputs.

Suggested attribution (adapted, with this project's actual access date):
United Nations DESA, Population Division (2024), *World Population Prospects 2024,
Online Edition*, including the interim update listed by OWID; processed and
distributed by Our World in Data, *Life expectancy at birth — UN WPP*.
Retrieved December 6, 2026. Preserve both publishers' citations in later figures.

## Supplementary source — historical World Bank income groups

The [official country/lending groups page](https://datahelpdesk.worldbank.org/knowledgebase/articles/906519-world-bank-country-and-lending-groups)
links the [historical income workbook](https://ddh-openapi.worldbank.org/resources/DR0095334/download).
The script discovers the historical link by its label on the official page,
checks that it remains a World Bank HTTPS link, and saves both the page and XLSX.
It does not confuse the current-classification link with the historical one.

The workbook's `Country Analytical History` sheet is the relevant source. Row 5
contains fiscal-year labels; row 6 contains the **GNI reference calendar year**;
economies begin at row 7, with code in A and name in B. The observed history
spans reference GNI years 1987–2025 (FY89–FY27), with 223 coded economy rows.
Other sheets are Parameters, Thresholds, Operational Category Change and Country
Indebtedness History. Physical dimensions include empty formatted cells.
The Parameters sheet still describes FY21 and must not determine the vintage
or coverage of the updated historical table.

Income groups are based on **GNI per capita, Atlas method, in US dollars**,
not PPP GDP. Source codes are `L`, `LM`, `UM`, `H`, plus `..` and blanks for
unclassified/unavailable entries. Annotated `LM*` occurs for Yemen in GNI years
1987–1988 (outside this project's intended period); its footnote concerns the
pre-unification entities. Preserve the annotation for review rather than
inventing a fifth group. Stage 2 will map the four substantive codes to
Low, Lower-middle, Upper-middle and High income.

**Proposed alignment, not implemented:** for a calendar observation year t,
use FY(t+1), the classification in effect on December 31 of t, typically based
on GNI from t−1. For example, a 2023 observation would use the FY24 column,
whose GNI reference-year header is 2022, rather than the column headed 2023
(FY25). The workbook note confirms annual July 1 classification updates and
fixed fiscal-year assignments ending June 30. This convention captures the
year-end published classification and avoids using a later July's information.
An alternative is matching the GNI reference year directly to observation year;
that captures contemporaneous GNI but uses a classification published later.
Stage 2 must explicitly adopt and validate a convention and consider sensitivity
to the alternative. Current API income groups must never substitute for history.

**Stage 2 update:** the year-end FY(t+1) convention is now implemented and
validated in `scripts/clean_data.py`. The proposal above records the Stage 1
decision history. The actual FY24 / reference GNI year 2022 cell supplies
Bulgaria's 2023 Upper-middle income assignment. Alternative alignments remain
future sensitivity work; see `docs/data_cleaning_methodology.md`.

**Version/license:** live official workbook, no stable release identifier is
asserted; its checksum, source link and historical headers identify this
snapshot. A workbook-specific redistribution license was not established, so
the original XLSX and website HTML are kept locally and excluded from Git.
Credit World Bank and the historical classification page in subsequent work.

## Manual download and network blockers

The initial sandbox denied socket access (`WinError 10013`). Downloads subsequently
succeeded with authorized network execution. No required source is currently
blocked. If offline later, default acquisition will reuse verified local files.
Unavailable sources produce explicit manifest errors and a nonzero exit code.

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
economic development*. Population Studies, 29(2), 231–248.
[DOI: 10.1080/00324728.1975.10410201](https://doi.org/10.1080/00324728.1975.10410201).
The bibliographic record is [indexed by PubMed](https://pubmed.ncbi.nlm.nih.gov/11630494/);
an accessible [2007 reprint](https://doi.org/10.1093/ije/dym075) discusses the
international income–mortality relationship. The Preston Curve motivates
investigating a concave association; it is not a result established by Stage 1
or a causal model for this project.
