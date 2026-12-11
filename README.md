# The Relationship Between Economic Development and Life Expectancy: A Global Statistical Analysis

## Overview

This study examines economic resources and period life expectancy across
countries and economies during 2000–2023. It combines independent World Bank
economic and United Nations demographic publishing sources, with historical
income classifications as supplementary context. The primary 2023 comparison
contains 195 eligible economies. The [executed academic notebook](notebooks/analysis.ipynb)
contains the abstract, mathematics, Python calculations, figures, research
findings, discussion, limitations, conclusion and references.

## Research objectives and questions

GDP per capita PPP is an incomplete development proxy. The study asks:

1. Is GDP per capita positively associated with life expectancy?
2. Do means differ among historical income groups?
3. Does a concave specification describe smaller longevity differences at higher GDP?
4. How do observed associations and matched longevity change over time?
5. Which outcomes are unusual relative to a fitted economic benchmark?
6. How does Bulgaria compare descriptively and relative to the fitted relationship?

## Key findings

- Pearson correlation is **0.743275** on raw GDP and **0.858141** on natural log
  GDP; average-rank Spearman is **0.868890** on either scale.
- High-minus-Low mean life expectancy differs by **16.702903 years**, with an
  individual nominal 95% model-based interval **[14.840844, 18.564963]**.
  The four principal hypotheses reject after their four-test Holm correction,
  conditional on the working assumptions. Six follow-up comparisons use a
  separate correction; correlation tests form another secondary family.
- Mean matched 2000–2023 life expectancy increases by **6.485778 years** among
  185 economies, with nominal interval **[5.891476, 7.080081]**. This improvement
  is not attributed to GDP growth.

Both regressions use the same 195 outcomes; RMSE is in years.

| Specification | R² | Training RMSE | Five-fold OOF RMSE | Regional OOF RMSE |
| --- | ---: | ---: | ---: | ---: |
| Raw GDP | 0.552458 | 4.720862 | 4.793627 | 5.735275 |
| Log GDP | 0.736405 | 3.623038 | 3.657360 | 3.896736 |

Log GDP is the preferred descriptive reference on shape, fit, validation and
influence, while neither model is fully adequate. Its fitted GDP-doubling
contrast is **3.626781 years**, a property of the specification rather than a
causal effect. Bulgaria's observed **75.636 years** exceeds unadjusted overall
and historical Upper-middle medians, but its log-model residual is **−1.702456
years**. Its residual changes sign under raw GDP; it is not a healthcare score.

## Data sources

| Role | Publisher and distribution | Definition |
| --- | --- | --- |
| Economic primary source | [World Bank WDI](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD) | GDP per capita PPP, `NY.GDP.PCAP.PP.KD`, constant 2021 international dollars/person |
| Demographic primary source | [UN DESA Population Division, WPP 2024](https://population.un.org/wpp/), [distributed by OWID](https://ourworldindata.org/grapher/life-expectancy-unwpp) | Period life expectancy at birth, both sexes, years |
| Supplementary classification | [World Bank historical income groups](https://datahelpdesk.worldbank.org/knowledgebase/articles/906519-world-bank-country-and-lending-groups) | Atlas-method GNI classification; actual FY(t+1) headers |

World Bank and the United Nations are the two independent primary publishing
organizations. OWID is the demographic distributor; World Bank income groups
are not a third independent primary source. The research snapshot was retrieved
on December 6, 2026. Definitions, actual UTC retrievals, licenses, source-review
evidence and access qualifications are in [data sources](docs/data_sources.md).

## Dataset description

The locally generated audit contains 5,712 economy-year rows. Its eligible
2000–2023 panel contains 4,634 observations across 197 economies, including
195 in 2023; 185 economies have matched endpoints. Missing values remain
missing. The [data dictionary](docs/data_dictionary.md) describes the source
and analytical tables, eligibility fields and provenance.

## Methodology

Acquisition preserves source bytes and records URLs, UTC times, sizes and
SHA-256 hashes. Cleaning verifies the snapshot, uses reviewed identities,
preserves missing values/extremes and aligns historical income to year-end
FY(t+1). Integration uses cardinality-checked joins, retains the primary union
for audit and separates primary eligibility from income completeness.
Unresolved geographic cases remain excluded from the primary analysis.
See the [cleaning](docs/data_cleaning_methodology.md) and
[integration](docs/data_merging_methodology.md) methodologies.

The four principal tests are High-versus-Low Welch t, four-group Welch ANOVA,
exploratory income/75-year-category chi-square, and paired endpoint t. Holm
correction is explicit for each stated family; effect intervals remain individual
nominal 95%. Pearson, average-rank Spearman and raw/log OLS calculations are
manually verified. HC3 t intervals are primary for conditional coefficient uncertainty.

Both regressions include an intercept and use the same outcomes. Shared
five-fold splits fit coefficients on training data only; regional holdouts
also identify GDP extrapolation. Residual diagnostics, Bulgaria's withheld
prediction and source/geography alternatives qualify the descriptive comparison.
The notebook contains all fifteen attributed figures and their mathematical
explanations. Execution regenerates separate figure exports locally.

## Project structure

```text
README.md                  Research summary and reproduction instructions
requirements.txt           Portable dependency ranges for Python 3.12
requirements-lock.txt      Original verified Windows dependency versions
self_assessment.md         Assessment and assistance acknowledgment
notebooks/analysis.ipynb    Executed academic analysis, figures and references
scripts/                   Acquisition, preparation and statistical helpers
data/README.md             Storage and source-integrity policy
data/raw/manifest.json     Original research acquisition provenance
data/reference/            Identity, geography and source-value review registers
docs/                      Sources, schemas and preparation methodology
```

Source responses, processed tables, reports, environments and separate figure
exports are generated locally and excluded from Git. Output directories are
created automatically. Development-time automated tests remain in the original
development workspace and are not part of this submission or its runtime.

## Installation

Use an installed **Python 3.12** interpreter. In Windows PowerShell, from a
fresh clone's root:

```powershell
python --version  # Must report Python 3.12.x
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

If `python` selects another version, use the full path to an installed Python
3.12 interpreter for the first two commands, or `py -3.12` if the Python launcher
is available. Activate the new environment before running the analysis:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell activation is restricted, use `.\.venv\Scripts\python.exe` in
place of `python` in the commands below. On macOS/Linux, create a Python 3.12
virtual environment, activate it with `source .venv/bin/activate`, and install
`requirements.txt`; the recovered Windows lockfile includes platform-specific
packages. Its optional development packages, including pytest, are retained
unchanged to preserve the verified environment; no test suite is required.
Cross-platform execution has not been independently verified.

## Running the project

In the activated environment, run these commands from the repository root:

```bash
python scripts/download_data.py
python scripts/inspect_data.py
python scripts/clean_data.py
python scripts/merge_data.py
python -m jupyter notebook notebooks/analysis.ipynb
```

Run each command only after the previous one succeeds. Stop on acquisition,
checksum or schema failure; do not silently substitute a different snapshot.
Default acquisition reuses verified local responses. `--force` is an explicit
refresh and should be used in a separate reproduction directory when retaining
the original research snapshot. Source-specific manual-access instructions are
in [data sources](docs/data_sources.md#manual-download-and-network-blockers).

Select the environment's Python kernel. Normal notebook execution loads only
local verified files and works from the root or `notebooks/`; it makes no live
requests. For headless execution from the root:

```bash
python -c "from pathlib import Path; Path('reports/execution').mkdir(parents=True, exist_ok=True)"
python -m nbconvert --to notebook --execute notebooks/analysis.ipynb --output analysis.executed.ipynb --output-dir reports/execution --ExecutePreprocessor.timeout=180
```

## Reproducibility

**Exact snapshot reproduction** requires the original frozen response bytes and
verified processing configuration. **Workflow reproduction** reacquires sources
and records a fresh vintage; publisher revisions and retrieval metadata can
differ. The repository contains code, documentation, review registers and the
original acquisition manifest, without cached responses or processed exports.
Use a separate copy for fresh acquisition to preserve a retained research snapshot.

Earlier development-time checks exercised isolated acquisition, preparation
and notebook execution. Those checks predate the final submission cleanup.
Final-candidate verification is recorded below separately from that evidence.

The final 25-file submission candidate was checked on December 11, 2026 in an
isolated copy with a newly installed Python 3.12.16 environment and the unchanged
recovered lockfile. Acquisition, inspection, cleaning, merging and all 74 notebook
code cells completed successfully without the omitted tests, pytest configuration,
publication inventory or pre-existing reports. All fifteen figure exports and
four saved result summaries matched the development reference byte for byte.
Measurement/classification source bytes were unchanged; chart metadata and page
HTML differed. Four CSVs were identical and four differed only in the actual
metadata retrieval time. This verifies the workflow at that date, not permanent
source availability or exact archival provenance. All relative documentation
links were also checked.

WDI's indicator declares CC BY 4.0; OWID's linked metadata records CC BY 3.0 IGO
for the UN origins. Workbook-specific and website-HTML redistribution rights
remain unestablished. Reviewers should acquire those files directly from the
publishers for local execution. Full raw/processed exports remain excluded from
Git; attribution and storage details are in [data storage and integrity](data/README.md).

## Limitations

These are observational, unweighted economy comparisons. Selective coverage,
unresolved geography, demographic estimation, historical income timing and
current regional metadata affect interpretation. Shared context and repeated
annual observations limit independence. Nominal inference after EDA is conditional;
multiplicity correction and HC3 do not repair all assumption violations or
source uncertainty. Omitted health determinants and residual shape concerns
remain. Cross-sectional validation is not future forecasting, and association
does not establish causation. Some verified publisher references reject automated
access; two PCBS evidence PDFs remain unverified because TLS checks fail.

## References

- World Bank WDI, UN DESA Population Division WPP 2024 via OWID, and historical
  World Bank income classifications: [definitions and provenance](docs/data_sources.md).
- Preston, S. H. (1975). The changing relation between mortality and level of
  economic development. *Population Studies, 29*(2), 231–248.
  [DOI](https://doi.org/10.1080/00324728.1975.10410201).
- Full APA-style bibliography and method-specific citations:
  [academic notebook](notebooks/analysis.ipynb#18.-References).
- [Assessment evidence and academic assistance acknowledgment](self_assessment.md).
