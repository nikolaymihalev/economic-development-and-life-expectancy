# The Relationship Between Economic Development and Life Expectancy: A Global Statistical Analysis

## Overview

This project investigates the relationship between national economic resources
and population health using country-year observations for 2000–2023. It provides
reproducible acquisition, cleaning, integration, validation and descriptive
exploration of economic and demographic data. The notebook reports distribution
diagnostics, income-group and regional summaries, annual trends, matched endpoint
changes, unusual observations and Bulgaria comparisons. Conditional model-based
hypothesis tests, nominal confidence intervals and multiplicity-adjusted
comparisons accompany explicit assumptions and sensitivity analyses.
Pearson and Spearman association, raw/log GDP regression, held-out errors,
residual diagnostics and Bulgaria's model-relative outcomes extend the analysis.

GDP per capita adjusted for purchasing power parity (PPP), in constant 2021
international dollars, measures economic output per person while accounting for
price-level differences. It is a proxy for development, not a complete measure
of living standards. Period life expectancy at birth summarizes how long a
newborn would live under the period's age-specific mortality rates; it does not
predict the realized lifespan of a birth cohort.

## Research Objectives

The research framework relates economic resources to longevity, distinguishes
historical income classifications from GDP, and makes data coverage, geographic
comparability and sample selection explicit. The mathematical motivation is the
Preston Curve, which suggests examining a positive association with diminishing
returns without assuming that this shape holds in the selected data.

## Research Questions

1. Is GDP per capita positively associated with life expectancy?
2. Does average life expectancy differ between historical income groups?
3. Are life expectancy differences smaller at higher GDP levels?
4. How does the relationship differ between 2000 and 2023?
5. Which economies have unusual life expectancy relative to economic resources?
6. How does Bulgaria compare with other countries and economies?

## Data Sources

| Role | Publisher / distributor | Measure |
| --- | --- | --- |
| Primary economic data | [World Bank WDI](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD) | `NY.GDP.PCAP.PP.KD`, constant 2021 international dollars/person |
| Primary demographic data | [UN DESA Population Division, WPP 2024](https://population.un.org/wpp/), [distributed by OWID](https://ourworldindata.org/grapher/life-expectancy-unwpp) | Period life expectancy at birth, both sexes, years |
| Supplementary classification | [World Bank historical income classifications](https://datahelpdesk.worldbank.org/knowledgebase/articles/906519-world-bank-country-and-lending-groups) | Income groups based on Atlas-method GNI per capita |

World Bank and the United Nations are the two independent primary publishing
organizations. OWID processes and distributes the UN series. Income groups are
supplementary World Bank data and are not another independent primary source.
[Source documentation](docs/data_sources.md) records attribution, versions,
licenses and actual retrieval times for the December 6, 2026 snapshot.

## Dataset Description

The 2000–2023 window spans 24 years and supports comparisons over time within
the historical-estimate period of the selected UN release. The primary
cross-sectional reference year, 2023, is its latest historical year. Geographic
and completeness rules yield 195 eligible economies in that year.

| Locally generated dataset | Rows | Columns | Purpose |
| --- | ---: | ---: | --- |
| `gdp_clean.csv` | 5,208 | 7 | Independent economic observations |
| `life_expectancy_clean.csv` | 5,688 | 6 | Independent demographic observations |
| `income_groups_clean.csv` | 5,376 | 9 | Historical classifications aligned to observation years |
| `country_metadata_clean.csv` | 217 | 6 | Current metadata with retrieval vintage |
| `merged_dataset.csv` | 5,712 | 43 | Full primary-key union for audit, 238 economies |
| `analysis_panel.csv` | 4,634 | 43 | Eligible indicator pairs, 197 economies, 2000–2023 |
| `analysis_2023.csv` | 195 | 43 | One eligible observation per economy in 2023 |
| `unmatched_keys.csv` | 2,981 | 5 | Source-presence, missingness and exclusion audit |

Key fields are `country_code`, `country`, `year`, `gdp_per_capita_ppp`,
`life_expectancy`, historical `income_group`, and `log_gdp`. Source identifiers,
classification timing, current metadata vintage, review flags and eligibility
fields preserve the audit trail. See the [data dictionary](docs/data_dictionary.md).

## Methodology

Cleaning verifies the original bytes and manifest, removes reviewed aggregates,
normalizes schemas and preserves missing values and legitimate extremes. A
reviewed registry harmonizes Kosovo's alias to project code `XKX`; Channel
Islands, Jersey and Guernsey remain separate. Historical income for year t uses
the actual FY(t+1) header, the classification in effect at year-end. Bulgaria's
2023 classification is FY24, reference GNI year 2022, Upper-middle income.

Integration uses a one-to-one country/year outer join for the two primary
indicators, a one-to-one left join for historical income, and a many-to-one
country-code join for current metadata. Primary eligibility requires both valid
indicators and reviewed geographic compatibility. Missing income or current
metadata does not exclude an otherwise eligible pair; income-group comparisons
have a separate completeness mask. The natural logarithm of positive GDP is
retained alongside the original dollar measure. No imputation is performed.

Schemas, keys, row reconciliation, source presence, classifications and output
hashes are validated before local file replacement. CSV serialization is
deterministic. Detailed decisions and evidence are in the
[cleaning methodology](docs/data_cleaning_methodology.md) and
[integration methodology](docs/data_merging_methodology.md).

Exploration uses the 2023 cross-section for between-economy descriptions and
the panel for annual summaries with changing-coverage warnings. Sample variance
uses `ddof=1`; quartiles use linear interpolation. Corrected skewness and excess
kurtosis, Freedman–Diaconis histograms and 1.5-IQR candidate fences have explicit
definitions. A one-to-one code join compares 185 economies eligible in both
2000 and 2023. Limited descriptive scenarios omit direct life-review records
or separately admit unresolved FRA/PSE observations, preserving the primary
sample. Mathematical verification and interpretations appear in the
[academic notebook](notebooks/analysis.ipynb).

Scientific figures use consistent historical income-group colors and marker
shapes, explicit mean/median guides, source notes and sample denominators.
The visual comparisons include distributions and boxplots, raw/log GDP
scatterplots, aligned annual summaries and coverage, matched life expectancy
changes, an income-composition donut, and Bulgaria's trajectory with separate
2023 median benchmarks. They describe economies rather than population shares;
these exploratory figures retain their original descriptive presentation.

Statistical inference uses 195 eligible economies in 2023 and 185 code-matched
2000/2023 endpoint pairs. Four principal tests form one Holm-adjusted family:
High-versus-Low Welch t, four-group Welch ANOVA, exploratory income membership
versus a 75-year life expectancy threshold, and paired endpoint t. Classical
ANOVA is an educational comparison; median-centered Levene and Q-Q plots are
diagnostics. Six pairwise Welch contrasts follow an adjusted omnibus rejection
and use a separate six-comparison Holm family. Mean differences in years and
Cramér's V accompany p-values; mean and contrast intervals are individual,
nominal 95% intervals rather than simultaneous intervals. Manual calculations
are checked against SciPy and statsmodels. Secondary source-review and
FRA/PSE geography scenarios retain the original primary sample and apply Holm
within each scenario's four tests, without adjustment across scenarios.

The hypotheses follow EDA. Economy-level independence is unverified, the
economies are not a probability sample of people, and conventional inference
does not account for all regional dependence, selective coverage or demographic
estimation uncertainty. Results are exploratory and conditional on the working
models; they do not establish causal effects or population-weighted outcomes.

Correlation and regression use the same verified 195-economy 2023 sample.
Pearson coefficients on raw/log GDP and average-rank Spearman are mathematically
verified. A separate secondary three-test Holm family covers the two Pearson
tests and one seeded Spearman random-pairing test; log Spearman is redundant.
The randomization uses 19,999 permutations and reports its finite resolution.
Both OLS specifications include an intercept: raw GDP is scaled to thousands
of constant 2021 international dollars, while the natural logarithm uses the
original dollar values. Coefficients, explained variation and year-scale errors
are checked manually. Individual nominal HC3 t intervals are primary for
coefficient uncertainty, with classical errors shown for comparison.

Five-fold cross-validation uses shared economy-code folds and seed 20261209,
with coefficients fitted only on training observations. Leave-one-current-region-out
validation reports GDP extrapolations. Residual shape, studentized errors,
leverage and Cook's distance inform the comparison; screening heuristics do not
remove observations. The log-GDP model serves as the descriptive reference on
the observed fit, validation and diagnostics, with neither model fully adequate.
Derivative-based proportional GDP contrasts, common-membership 2000/2010/2023
comparisons, Bulgaria's leave-one-out prediction and the documented source/geography
alternatives remain conditional descriptions. Cross-sectional validation does
not establish future forecasting accuracy or causal effects.

## Project Structure

```text
data/raw/manifest.json      Original-response provenance; source files stored locally
data/reference/            Reviewed identity, geography and source-value registers
data/processed/            Generated CSVs and processing manifests
notebooks/analysis.ipynb    Academic narrative, validation, exploration and inference
scripts/                   Acquisition, preparation, descriptive and inference helpers
tests/                     Automated checks
docs/                      Sources, schemas and methodology
reports/                   Locally generated quality audits and execution artifacts
figures/                   Figure directory
self_assessment.md         Assessment criteria and academic acknowledgment
```

## Technologies

Python 3.12, pandas, NumPy, requests, openpyxl, Jupyter, nbformat, nbconvert and
pytest support the implemented data workflow. The dependency files also include
matplotlib, seaborn, SciPy and statsmodels. Matplotlib and Seaborn produce the
scientific figures; SciPy and statsmodels supply the verified inferential APIs.
Simple OLS is implemented without additional modeling dependencies.

## Installation

From the repository root in Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

The verified environment is Python 3.12.16. Replace `py -3.12` with a Python 3.12
executable if needed. The lockfile records the Windows environment, including
platform-specific packages. For macOS/Linux, use the portable requirements:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Running the Project

With the environment active, acquire or reuse manifest-verified original files:

```bash
python scripts/download_data.py
python scripts/inspect_data.py
```

Default acquisition reuses verified local responses without changing their
retrieval times. `python scripts/download_data.py --force` explicitly refreshes
the snapshot and may obtain revised historical values. Retain the original
snapshot for exact vintage reproduction. Manual access and provenance
requirements are in the [source documentation](docs/data_sources.md#manual-download-and-network-blockers).

Create the cleaned and integrated datasets locally, then run the checks:

```bash
python scripts/clean_data.py
python scripts/merge_data.py
python -m pytest -q
python -m jupyter notebook notebooks/analysis.ipynb
```

Cleaning and integration are offline and verify frozen input hashes. Existing
verified cleaned inputs can be reused directly by the merger. A checksum
failure requires explicit recovery. Select the project's Python kernel; the
notebook loads local files from either the root or `notebooks/` and makes no live
requests. It regenerates eight attributed PNGs at 200 DPI under `figures/eda/`;
these local files are ignored, and figures are also embedded in the executed notebook.
Three additional statistical figures (nominal mean intervals, Q-Q diagnostics
and pairwise mean differences) are generated under ignored `figures/inference/`.
Four regression figures (fitted relationships, residuals, influence and selected
model-relative outcomes) are generated under ignored `figures/regression/`.
For headless execution:

```bash
python -c "from pathlib import Path; Path('reports/execution').mkdir(parents=True, exist_ok=True)"
python -m nbconvert --to notebook --execute notebooks/analysis.ipynb --output analysis.executed.ipynb --output-dir reports/execution --ExecutePreprocessor.timeout=180
```

Raw downloads, generated datasets, processing manifests and full data-rich
audits are stored locally under the source-specific redistribution policy.
The tracked acquisition manifest and code support verified reproduction;
publisher revisions can prevent recovery of the identical vintage from live
endpoints. See [data storage and integrity](data/README.md).

## Limitations

Missingness and conservative geographic restrictions affect sample composition.
FRA/PSE coverage questions and specified transition intervals remain unresolved
in the audit. Unusual life expectancy estimates are retained with review flags;
agreement with FRED/World Bank may share UN origins and is not independent
demographic validation. Limited descriptive sensitivity summaries quantify selected flagged-value and
geography choices. Alternative income timing and broader sensitivity questions
remain unexamined; small net differences do not establish robustness.
Limited inferential sensitivity comparisons do not constitute independent
confirmation or establish equivalence. Nominal confidence intervals do not
measure uncertainty in the published UN observations themselves.

Current regions are not historical geography. National means conceal inequality,
GDP omits dimensions of development, and period life expectancy involves
demographic estimation. Repeated country observations are dependent. Unweighted
country comparisons concern eligible economies, not population-weighted global
or individual longevity. Association cannot establish causation.

## References

- World Bank, *World Development Indicators*, `NY.GDP.PCAP.PP.KD`;
  UN DESA Population Division, *World Population Prospects 2024*, distributed by
  OWID; and historical World Bank income classifications. Full citations and
  access records are in [data sources](docs/data_sources.md).
- Preston, S. H. (1975). *The changing relation between mortality and level of
  economic development*. Population Studies, 29(2), 231–248.
  [DOI](https://doi.org/10.1080/00324728.1975.10410201).
- [Assessment criteria and acknowledgment](self_assessment.md).
