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

| Locally generated file | Rows | Purpose |
| --- | ---: | --- |
| `merged_dataset.csv` | 5,712 | Full primary-key union for audit, including excluded/incomplete observations |
| `analysis_panel.csv` | 4,634 | Eligible observations across 197 economies, 2000–2023 |
| `analysis_2023.csv` | 195 | One eligible primary pair per economy in 2023 |
| `unmatched_keys.csv` | 2,981 | Source presence, missingness and exclusion audit |

Four independent cleaned source tables precede integration. Identifiers, fiscal
and GNI reference years, current-region vintage, review flags and explicit
eligibility fields retain the audit trail. The 185 matched endpoint economies
are selected in memory by code. See the [schema dictionary](docs/data_dictionary.md).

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

Both models include an intercept. Raw GDP uses thousands of constant 2021
international dollars; log GDP uses natural logarithms of the original values.
Five-fold validation uses shared sorted-code folds and seed 20261209, fitting
training data only. Regional holdouts report GDP extrapolation. Residual and
influence diagnostics retain every legitimate primary observation. Common-membership
historical comparisons, Bulgaria's leave-one-out prediction and documented
source/geography alternatives are descriptive; no pooled annual OLS or causal
identification is claimed.

## Scientific visualizations

Fifteen attributed figures are embedded in the notebook: distributions, group
comparisons, annual coverage, matched changes, Bulgaria, nominal intervals,
Q-Q diagnostics, fitted relationships, influence and model-relative outcomes.
Standalone 200-DPI PNGs are regenerated locally under `figures/eda/` (eight),
`figures/inference/` (three) and `figures/regression/` (four). Historical income
colors and sample denominators are consistent. Residual ranks are conditional
on the fitted model and are not national-performance rankings.

## Project structure

```text
notebooks/analysis.ipynb    Complete academic analysis and conclusion
scripts/                   Acquisition, preparation and statistical helpers
tests/                     Automated numerical and integrity checks
data/raw/manifest.json     Frozen-response provenance; response files generated locally
data/reference/            Reviewed identity, geography and source-value registers
data/processed/            Locally generated source and analytical tables
docs/                      Definitions, sources and methodology
figures/                   Locally generated scientific exports
self_assessment.md         Criteria, evidence and academic acknowledgment
```

## Technologies

Python 3.12, pandas, NumPy, SciPy, statsmodels, Matplotlib, Seaborn, requests,
openpyxl, Jupyter and pytest. The verified Windows environment is Python 3.12.16,
SciPy 1.18.1 and statsmodels 0.14.6. The lockfile records exact tested dependency
versions; portable requirements describe supported ranges.

## Installation

From a fresh project directory in Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

Use a Python 3.12 executable if the `py` launcher is unavailable. On macOS/Linux,
create and activate a Python 3.12 environment and install `requirements.txt`;
the Windows lockfile contains platform-specific packages. The independent
environment check was performed on Windows, not all supported platforms.

## Running the project

In the activated environment, run these commands from the repository root:

```bash
python scripts/download_data.py
python scripts/inspect_data.py
python scripts/clean_data.py
python scripts/merge_data.py
python -m pytest -q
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
and generates a newly documented vintage; live revisions and retrieval metadata
can differ. The intended [file list](docs/public_repository_files.txt) contains
code, documentation, references and the acquisition manifest, without cached
indicator files, processing outputs or a virtual environment.

An isolated public-file copy was tested on December 11, 2026 using a newly
installed environment and direct acquisition, inspection, cleaning and merging.
The measurement and classification source bytes matched the research snapshot;
chart metadata and classification-page HTML changed. Four regenerated CSVs were
byte-identical; the other four differed only in `metadata_vintage`, reflecting
the actual new retrieval time. This demonstrates the workflow at the tested
date, not permanent archival availability. Preserving the original snapshot
remains necessary for byte-identical provenance and full exports.
The independently executed notebook reproduced the numerical result summaries
and all fifteen figure exports byte for byte.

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
