# Data merging and validation methodology

## Scope, frozen inputs and joins

The integration pipeline combines the verified cleaned source tables for
2000–2023. It does not perform EDA, statistical graphics, tests, correlation,
regression or conclusions. The original eight raw responses, acquisition
manifest, country registry, four cleaned CSVs and cleaned-data manifest are
verified and preserved. Missing cleaned artifacts may be reproduced using the
existing offline cleaning pipeline only after raw verification; checksum/schema
failures require explicit recovery.

The composite key is \(k_{it}=(c_i,t)\). Let G and L be the sets of GDP and life
expectancy keys. An inner join retains \(G\cap L\); left and right joins retain
G and L respectively; a full outer join retains \(G\cup L\). For example, an
economy missing GDP remains visible in the outer audit, while an inner join
would hide the unmatched key. Matched keys can still have explicit null values.

The primary integration uses `how='outer', validate='one_to_one',
indicator=True` and rejects null/duplicate keys before merging. Validate the
identity \(|G\cup L|=|G|+|L|-|G\cap L|\). GDP-only/life-only/both labels and
boolean source presence distinguish absent records from present records with
missing values. Names are preserved with source prefixes and canonical names are
cross-checked; no country-name or fuzzy join is permitted.

Historical income is a one-to-one left join from the primary union. Income-only
keys are audited separately and cannot expand the union. Retain actual FY
labels, reference GNI years, raw classes and classification presence. FY(t+1)
remains the year-end convention; Bulgaria 2023 must be FY24 / reference GNI year
2022 / UM. Current metadata joins many-to-one by country code without row
expansion. Its region field is named `region_current` and retains its retrieval
vintage; current income groups are never imported.

## Evidence-based geographic policy

The reviewed register `data/reference/geographic_review.csv` applies explicit
country/year intervals. Unlisted individually reported source economies have
status **Compatible with documented limitations**: identifiers and source labels
are aligned, but identical historic boundaries are not certified by code alone.
Only Compatible or Compatible with documented limitations intervals qualify for
the primary sample. Incompatible and Unresolved observations remain in the
audit.

- **CHI/GGY/JEY:** combined Channel Islands GDP has no corresponding combined UN
  life series. CHI is incompatible with substituting either Bailiwick; Guernsey
  and Jersey remain valid separate source units. No averaging or mapping.
- **XKX:** WB and UN separately identify Kosovo. WB notes Serbia generally excludes
  Kosovo from 1999; UN's 2024 release note describes Serbia estimates excluding
  Kosovo. Retain the harmonized reporting entity with documented limitations.
- **FRA and overseas territories:** INSEE national accounts include overseas
  departments, while WPP/OWID supplies separate area series. The precise frozen
  PPP-per-capita/UN geographic equivalence was not established: FRA is Unresolved
  for 2000–2023 and excluded from the primary sample pending review. Individual
  overseas series are not combined or substituted.
- **PSE:** source labels concern West Bank/Gaza/Palestine, but IMF coverage
  documentation and dated PCBS exclusions differ on East Jerusalem. Frozen
  series equivalence is Unresolved across the intended period. Preserve all rows
  in the audit and exclude from the primary sample; this does not assert that
  every year is proven erroneous. Resolve source coverage before relaxation.
- **SDN/SSD:** pre-2012 and the 2011 transition remain Unresolved given secession,
  historic national-account coverage notes and calendar/fiscal timing. Retain
  2012 onward with limitations, including SSD fiscal-year national accounts.
- **SRB/MNE:** 2000–2006 are Unresolved because some WB histories combine the
  former union and the transition occurs during 2006. Retain 2007 onward with
  limitations. This is a conservative temporal restriction, not a reconstruction.
- **CUW/SXM/BES:** periods through the 2010 constitutional transition are
  Unresolved; retain 2011 onward with documented limitations. Do not reconstruct
  Netherlands Antilles observations from successor-area statistics.
- **Former entities:** ANT/CSK/SUN/YUG/YUGf remain distinct income-only source
  histories, not extra members of the primary join universe.

These decisions can selectively exclude economies and early years, affecting
regional/group composition and comparisons. The notebook separately evaluates
the documented assumption admitting complete unresolved FRA/PSE records in 2023;
that scenario does not change primary eligibility or validate source equivalence.

Evidence, reviewed December 6, 2026:

- [UN M49 area definitions](https://unstats.un.org/unsd/methodology/m49/).
- [WB Serbia notes](https://databank.worldbank.org/metadataglossary/world-development-indicators/country/SRB)
  and [UN WPP release note](https://population.un.org/wpp/assets/Files/WPP2024_Release-Note.pdf).
- [INSEE economic territory](https://www.insee.fr/en/metadonnees/definition/c1535).
- [IMF Palestinian national-account coverage](https://dsbb.imf.org/sdds/dqaf-base/country/WBG/category/NAG00),
  [PCBS 2020 account footnote](https://www.pcbs.gov.ps/portals/_pcbs/PressRelease/Press_En_30-6-2020-NA-en.pdf)
  and [PCBS 2023 report](https://www.pcbs.gov.ps/portals/_pcbs/PressRelease/Press_Ar_QNAQ42023A.pdf).
- [WB Sudan coverage note](https://databank.worldbank.org/metadataglossary/jobs/country/SDN)
  and [South Sudan independence](https://www.worldbank.org/ext/en/country/southsudan).
- [Dutch government transition](https://www.government.nl/themes/government-and-democracy/caribbean-parts-of-the-kingdom).

## Review of unusual life expectancy observations

The register `data/reference/life_expectancy_review.csv` must cover exactly the
keys recomputed by the cleaning pipeline's broad screening rules. Values are
compared with the frozen cleaned series and retained unchanged. All fifteen
flagged values also match the published FRED/WB series reviewed below; those
distributions may share UN origins, so agreement establishes source consistency,
not independent statistical confirmation or proof of measurement accuracy.

CAF's extreme estimates are published source values. OWID describes how survey
excess mortality is concentrated into survey years, creating isolated declines;
annual timing remains a methodological concern. Recovery-year flags are not new
low-level anomalies. HTI's earthquake and Somalia's famine provide documented
shock context; SSD conflict mortality research provides context but does not
verify the exact annual allocation. PSE's published decline has conflict context
and source/vintage differences; no alternative number replaces the chosen UN
series. There is no confirmed transcription error among the reviewed keys.

The primary policy retains reviewed unusual values when geography and primary
indicators qualify. It avoids systematically deleting genuine mortality crises.
Registers distinguish source-confirmed estimates, shocks, recovery and
unresolved annual estimation concerns. Separate booleans identify unusual
levels, annual change flags, adjacent years and methodological concerns for
separate sensitivity selection. A review flag is not an exclusion rule. The
notebook’s direct-flag exclusion scenario preserves the primary observations.

Evidence, reviewed December 6, 2026:

- [FRED CAF](https://fred.stlouisfed.org/data/SPDYNLE00INCAF),
  [HTI](https://fred.stlouisfed.org/data/SPDYNLE00INHTI),
  [SOM](https://fred.stlouisfed.org/data/SPDYNLE00INSOM),
  [SSD](https://fred.stlouisfed.org/data/SPDYNLE00INSSD),
  [PSE](https://fred.stlouisfed.org/data/SPDYNLE00INPSE).
- [OWID methodological context](https://ourworldindata.org/grapher/life-expectancy)
  and [Gang et al. survey study](https://doi.org/10.1186/s13031-023-00514-z).
- [UN Haiti earthquake record](https://peacekeeping.un.org/en/node/104023),
  [FAO/FEWS NET Somalia mortality study](https://www.ipcinfo.org/ipcinfo-website/resources/resources-details/en/c/1129216/),
  [LSHTM South Sudan study](https://www.lshtm.ac.uk/newsevents/news/2025/war-south-sudan-estimated-have-led-almost-400000-excess-deaths),
  [Palestinian conflict mortality research](https://doi.org/10.1186/s12963-025-00369-x).

External research provides review evidence only. Normal merging, tests and
notebook execution use the saved register configuration offline; research does
not refresh, replace or augment the two primary measurement series.

## Eligibility, audit and statistical assumptions

The audit dataset preserves the complete primary union. `primary_pair_complete`
requires both records and both nonmissing positive indicators.
`geography_eligible` is separate. `analysis_eligible` is their conjunction;
missing income or current metadata does not affect it. `income_group_complete`
additionally requires a present nonmissing historical classification, and
`income_analysis_eligible` combines that requirement with primary eligibility.
Source flags remain separate. `analysis_panel.csv` is the primary-eligible
subset; `analysis_2023.csv` is its 2023 slice, one row per economy. No
balancing, interpolation or imputation.

The natural-log derivative `log_gdp = ln(gdp_per_capita_ppp)` is computed only
for positive nonmissing GDP, without replacing the original dollar measure or
filling missing logarithms. The pipeline computes this variable; the notebook
fits and evaluates the statistical models separately.

Merge match rates use different source denominators: \(r_G=|G\cap
L|/|G|\times100\%\) and \(r_L=|G\cap L|/|L|\times100\%\). Match rates describe
key agreement, not complete or geographically eligible observations. Exclusion
accounting uses a disjoint first reason (source absence, present-but-missing
indicator, then geography); overlapping reasons are separately reported instead
of double-counted.

The 2023 cross-section is intended for between-economy comparisons. Repeated
annual observations of an economy are dependent; neither this panel nor a
regionally connected cross-section automatically satisfies independence for
ordinary hypothesis tests. Unweighted summaries estimate an average
across eligible economies, not population-weighted global life expectancy or
individual longevity. A later population-weighted analysis would need a separate
population measure and estimand. Paired 2000/2023 comparisons must retain the
same eligible economies at both endpoints. Income-group completeness is required
only for analyses that use income groups. The notebook evaluates selected geographic and direct-flag alternatives;
alternative income-timing conventions remain unexamined.

## Output integrity and redistribution

All outputs are validated before safe staged replacement; the analytical
manifest is published last. It records input hashes, review/configuration
hashes, schemas, dimensions and output hashes. Repeated CSV content is
deterministic; generation timestamps may change. Data-rich audits and analytical
CSVs remain local under the source-specific redistribution policy documented in
[data sources](data_sources.md). Publisher and distributor attribution is
preserved in the documentation and notebook.

Current citation locations were checked on December 11, 2026; original dated
URLs in the frozen review registers remain unchanged. See the [source-access
audit](data_sources.md#reference-access-and-reproducibility-audit) for automated
HTTP/TLS limitations and the distinction between contextual review evidence
and independent demographic validation.
