# Data cleaning and transformation methodology

## Scope and reproducibility

The cleaning pipeline creates independent country/economy-year tables for
2000–2023. It does not join GDP, life expectancy and income values into an
analytical dataset. Original SHA-256 checksums, source schemas and indicator
identities are verified before and after processing. Neither raw responses nor
the acquisition manifest may change. The pipeline is offline; missing/invalid
inputs require explicit recovery and are never silently downloaded.

Every variable is a column, every observation a row, and each observational unit
has its own table. For each indicator the primary key is \(k_{it}=(c_i,t)\).
Uniqueness prevents accidental multiple weighting of a country-year in a later
join or statistical calculation. Income observations are first
economy/fiscal-year cells, then explicitly aligned to observation years. Schema
normalization standardizes names, types and identifiers; numerical scaling would
change the values' numerical representation. GDP and life expectancy retain
meaningful source units; no scaling is justified here.

## Eligibility and reviewed registry

The source-specific universe consists of individually reported economies and
territories, not just sovereign UN member states. The observed World Bank
metadata's region marker `NA` identifies aggregates, matched to original GDP
`country.id` through metadata `iso2Code`. This catches blank ISO3 aggregate
codes. The lookup must be many-to-one with no missing metadata matches. A
separately reported Channel Islands economy remains in the WB table, but its
geography is not interchangeable with Jersey or Guernsey.

The UN/OWID inventory contains World, four income groups, six UN regions and
five explicitly named development groups. These are reviewed aggregate
exclusions. The five missing-code entities are development groups, not unknown
countries. `OWID_KOS` is Kosovo and is retained. No prefix-only exclusion or
three-letter-only eligibility inference is used.

`data/reference/country_code_mapping.csv` is the frozen, reviewed source-entity
registry, including identity decisions, exclusions and evidence. A new or
renamed entity must be reviewed before processing succeeds; no fuzzy name match
or automatic successor-state mapping is allowed. Canonical display names use
World Bank metadata where shared, otherwise the individual UN/source name. Nauru
uses its UN English name rather than the metadata's `Naoero` label. Name
selection is by verified source identifiers, not by name similarity.

## Kosovo and geographic exceptions

The local WB metadata identifies `XKX` as Kosovo, and the UN/OWID CSV identifies
`OWID_KOS` as Kosovo. UN WPP separately reports Kosovo (under UNSC resolution
1244), so both refer to the Kosovo reporting geography, not Serbia as a whole.
Normalize OWID_KOS to project identifier **XKX**, preserving the original source
code. This confirms entity identity, not equality of measurement methods. XKX is
not an officially assigned ISO alpha-3 code.

Evidence: [WB Kosovo metadata](https://databank.worldbank.org/metadataglossary/world-development-indicators/country/XKX), [UN
WPP Kosovo
entry](https://data.un.org/Data.aspx?d=PopDiv&f=variableID:12%3BcrID:412&q=Kosovo),
[WB publication explaining
XKX](https://documents1.worldbank.org/curated/en/898381536311950659/pdf/129794-PUB-v1-overview-PUBLIC-PUBDATE-sept-5-ADD-serries-Europe-and-Central-Asia-Studies.pdf),
[OWID code
documentation](https://docs.owid.io/projects/etl/api/).

**CHI, GGY and JEY remain distinct.** UN M49 lists Guernsey and Jersey
separately; the Channel Islands government describes the two Bailiwicks as the
Channel Islands. Neither a one-to-one substitution nor a simple average of life
expectancies is defensible. Retain the independent observations and document the
mismatch in the integration audit. See [UN
M49](https://unstats.un.org/unsd/methodology/m49/) and [Channel Islands
government
evidence](https://www.gov.je/SiteCollectionDocuments/Government%20and%20administration/ID%20Channel%20Islands%20contribution%20to%20Call%20for%20evidence%2029%20January%202016%20final%2020160218%20JB.pdf).

Other individually reported UN territories absent from GDP remain in the UN
table; absent GDP records are not fabricated. Historic income rows for former
states are kept under their distinct source identifiers, including `YUGf` as an
explicitly supported non-ISO project identifier. They are never mapped to
successor states. Blank classifications after dissolution are preserved as blank
source cells, not evidence that the former state remained active. Dates of
independence and source back-casting for SRB/MNE, SDN/SSD and ANT/CUW/SXM/BES
require period-specific geographic review. FRA and its separately reported
overseas territories and PSE's source territorial definitions also require
comparability review, as documented in the [integration
methodology](data_merging_methodology.md). Shared code alone does not establish
historical geographic equivalence.

## Types, missingness and validity

Years must be finite integers. Blank strings and source nulls become pandas
nullable values. Indicator columns are float64; nonmissing values must be finite
and positive. Invalid numeric inputs are replaced by missing values **only in
the cleaned table** and retained verbatim with keys/reasons in the
numeric-issues audit. Invalid years, unreviewed identities or conflicting keys
stop publication and preserve previously valid outputs. Exactly identical
duplicates may be removed with an explicit audit; conflicting duplicates are
never averaged or resolved by keeping the first row.

Missing indicators and classifications remain missing: no mean/median/zero
imputation, filling, interpolation or generated observations. Full row/country/
year missingness diagnostics distinguish explicit nulls from absent records.
Potential coverage denominators use the observed eligible source economies times
the 24 intended years. This diagnostic rectangle is not a geopolitical
population frame; former states and source territorial vintages need review. No
absent country-year records are inserted into the cleaned datasets.

\[r_{\mathrm{missing}}=n_{\mathrm{missing}}/n_{\mathrm{total}}\times100\%\]

Here the denominator is the number of retained records in the stated table or
country/year subgroup. An empty subgroup has no defined percentage.

\[r_{\mathrm{coverage}}=n_{\mathrm{available}}/n_{\mathrm{eligible}}\times100\%\]

Here the denominator is explicitly the source's retained economy set crossed
with the intended years; availability means a nonmissing valid indicator (or
classification). Absent-record counts and explicit missing counts are separate.
Selective missingness can bias later country and income-group comparisons;
missingness is not assumed random.

High GDP and low life expectancy are not automatically errors. Minima, maxima,
1st/25th/50th/75th/99th percentiles and invalid counts are diagnostic summaries.
Positive life expectancy below 20 or above 120 years, and consecutive-year
changes exceeding 10 years in absolute magnitude, trigger **review-only** flags.
These are broad, transparent screening rules, not demographic validity bounds.
No positive value is removed or replaced because of these rules. The acquired
snapshot contains notably low CAF values and sharp temporal changes; their
source and annual-allocation interpretation is documented in the [integration
methodology](data_merging_methodology.md). Review flags alone do not establish
measurement error. No statistical outlier deletion, capping or winsorization is
performed.

## Income reshaping and timing

Read `Country Analytical History` directly: row 5 fiscal labels, row 6 GNI
reference years, row 7 onward economy rows. Validate meaningful header pairs,
ignore formatted empty columns and preserve all named source-code rows, even
nonstandard historic codes. The stale Parameters sheet is not used.

Reshape using `pandas.melt`, retaining each raw cell. Map L, LM, UM and H to
Low, Lower-middle, Upper-middle and High income; `..` and blanks remain missing.
The source note explains Yemen's LM* as the combined interpretation of its
pre-unification entities. Normalize it to Lower-middle income while preserving
the annotation in full-source diagnostics; it is not a fifth group.

**Primary convention:** observation year t uses FY(t+1), the group in effect on
December 31 of t. The full fiscal-year integer is parsed from the actual header,
and the original FY label and actual GNI reference year are retained. The
observed headers' normal two-year FY/GNI difference is validated, not used in
place of the actual lookup. 2023 must map to FY24 / reference GNI year 2022;
Bulgaria is checked against that exact cell (Upper-middle income in this
snapshot).

Alternative beginning-of-year alignment would use FY(t); retrospective GNI-year
alignment would select the column whose GNI year is t, generally FY(t+2). The
latter uses a classification published after the observation year. Neither
alternative is mixed into the primary table; both are future sensitivity work.

## Audit, safe outputs and licensing

Sequential exclusions are disjoint: outside-period first, then aggregate
entities, then exact duplicates. The audit reconciles
\(N_{input}=N_{retained}+N_{excluded}\). Numeric conversion, identifier mappings
and missing-value preservation do not remove rows. Full income counts use the
wide table's meaningful economy × fiscal-year cells as input observations.

The pipeline validates all four tables in memory before publishing any output,
prepares complete temporary files, and rolls back replacements on ordinary write
failure. The manifest is published last, making incomplete/crash-interrupted
generations detectable by checksum verification. It records source, registry,
configuration and output hashes, schemas and row counts. Repeated runs must
produce identical analytical CSV bytes; processing timestamps may change. Never
mix concurrent runs.

WDI's indicator declares CC BY 4.0; linked OWID metadata records CC BY 3.0 IGO
for UN origins. Workbook-specific redistribution terms remain uncertain, as
documented in the [source notes](data_sources.md). Full processed exports,
processed manifests and data-rich quality audits are therefore generated locally
and ignored by Git. Tracked code, methodology, mapping decisions and short
attributed notebook examples enable reproduction without redistributing the full
source or derived tables. Transforming data does not grant new redistribution
rights. Keep original publisher/distributor attribution in all future uses.
