# The Relationship Between Economic Development and Life Expectancy: A Global Statistical Analysis

## Overview and objectives

This project will examine how national economic resources relate to population
health using country-year observations for 2000–2023. Economic development is
represented by GDP per capita adjusted for purchasing power parity (PPP), in
constant 2021 international dollars. Health is represented by period life
expectancy at birth for both sexes, in years. GDP is a limited proxy for
development, and statistical association cannot establish causation.

The planned research questions concern positive association, differences between
historical income groups, diminishing returns (the Preston Curve), changes
between 2000 and 2023, countries with unusual outcomes, and Bulgaria's position.
The proposed cross-sectional reference year is 2023, subject to data completeness.

[the notebook](notebooks/analysis.ipynb),
[cleaning methodology](docs/data_cleaning_methodology.md) and
[Stage 2 handoff](reports/stage2_implementation.md).

## Sources and acknowledgments

| Role | Publisher / distributor | Indicator |
| --- | --- | --- |
| Primary economic data | [World Bank WDI](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD) | `NY.GDP.PCAP.PP.KD`, constant 2021 international dollars/person |
| Primary demographic data | [UN DESA Population Division WPP 2024](https://population.un.org/wpp/), [distributed by OWID](https://ourworldindata.org/grapher/life-expectancy-unwpp) | Life expectancy at birth, both sexes, historical estimates, years |
| Supplementary classification | [World Bank historical income classifications](https://datahelpdesk.worldbank.org/knowledgebase/articles/906519-world-bank-country-and-lending-groups) | Historical Atlas-GNI income groups |

World Bank and the United Nations are the two independent primary publishing
organizations. OWID is the demographic distributor, and the income workbook
does not constitute another independent organization. Attribution, source
versions, licensing distinctions, retrieval times and manual instructions are
in [data sources](docs/data_sources.md). Raw responses are stored locally and
excluded from Git; the acquisition manifest is tracked.

## Environment and installation

Use **Python 3.12**. The verified environment uses Python 3.12.16.
`requirements.txt` describes the intended dependency ranges;
`requirements-lock.txt` records the exact packages used on Windows. The lock
includes Windows-specific packages, so macOS/Linux users should install the
portable requirements file and record their own resolved environment.

Windows PowerShell, from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

If the Python launcher is unavailable, replace `py -3.12` with your Python 3.12
executable. Activation is optional: `.\.venv\Scripts\python.exe` works directly.
In this workspace, an ignored local Python installation is under `.python/`.

macOS/Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The stack is pandas, NumPy, matplotlib, seaborn, SciPy, statsmodels, requests,
openpyxl, Jupyter, ipykernel, nbformat, nbconvert and pytest. Statistical and
plotting libraries are reserved for later stages; Stage 1 does not fit models.

## Reproduce acquisition and inspection

With the virtual environment active:

```bash
python scripts/download_data.py
python scripts/inspect_data.py
python -m pytest -q
```

The downloader uses explicit timeouts, two limited transport retries and
source-schema validation. Each original API page is preserved without
reserializing it. Default execution reuses manifest-verified local responses;
it does not alter their retrieval timestamps. To deliberately refresh:

```bash
python scripts/download_data.py --force
```

Refresh can retrieve revised source values. Preserve a copy of the old raw
snapshot if you need that exact vintage. A manifest records original UTC
retrievals, requested/resolved URLs, filenames, byte counts and SHA-256 hashes.
Do not invent a retrieval timestamp for manually downloaded files. Untracked,
schema-valid local files are preserved until explicitly replaced with `--force`.
Network failures are reported per source, saved to the manifest and return a
nonzero exit code; other sources continue. See [manual steps](docs/data_sources.md#manual-download-and-network-blockers).

The inspection writes the initial Markdown/JSON quality report and regenerates
the raw schema dictionary while preserving the separately generated processed
schema section. Raw files, nulls and aggregate records stay intact.

## Reproduce Stage 2 offline

With the frozen Stage 1 snapshot already available, run:

```bash
python scripts/inspect_data.py
python scripts/clean_data.py
python -m pytest -q
```

Cleaning verifies every raw hash and the acquisition manifest before and after,
without downloading or changing provenance. It removes reviewed aggregates,
normalizes schemas and Kosovo's alias, preserves missing values/extremes, and
reshapes historical income groups using FY(t+1), the year-end classification.
2023 uses FY24 / reference GNI year 2022; Bulgaria is Upper-middle income in the
preserved workbook. Original identifiers and classification cells remain auditable.

Four independent CSVs, a processed manifest and full quality reports are generated
locally. All CSVs are schema/key validated and sorted; repeated runs produce
identical analytical bytes. The manifest includes source, configuration,
implementation, registry and output hashes. `scripts/cleaning_report.py` provides
`verify_processed_snapshot()` for safe local loading, including CSV parsing that
preserves Namibia's literal WB identifier `NA`.

Full processed exports, processed manifests and data-rich cleaned reports remain
ignored by Git pending workbook-specific redistribution verification. They are
recreated by the command above; a clean checkout does not contain them. The
tracked registry contains reviewed identity/eligibility decisions. No analytical
merge or imputation has been performed. See [the methodology](docs/data_cleaning_methodology.md).

## Run the notebook

After acquisition and cleaning, launch Jupyter using the project environment:

```bash
python -m jupyter notebook notebooks/analysis.ipynb
```

Select the environment's Python kernel. The notebook finds the root when
launched from either the repository root or `notebooks/`. It reads only local
source files, verifies their hashes and displays real inspection results.
Missing files raise an actionable error instead of showing invented outputs.

For a reproducible headless execution (create the output directory first):

```bash
python -c "from pathlib import Path; Path('reports/execution').mkdir(parents=True, exist_ok=True)"
python -m nbconvert --to notebook --execute notebooks/analysis.ipynb --output analysis.executed.ipynb --output-dir reports/execution --ExecutePreprocessor.timeout=180
```

Execution artifacts and local Jupyter configuration are ignored by Git. The
primary notebook includes verified Stage 1 and Stage 2 execution outputs.

## Repository layout

```text
.
├── data/
│   ├── raw/
│   │   ├── world_bank/       # Original JSON, HTML and XLSX responses (ignored)
│   │   ├── united_nations/   # Original OWID CSV and metadata (ignored)
│   │   └── manifest.json    # Tracked acquisition provenance
│   ├── reference/country_code_mapping.csv
│   ├── processed/           # Four CSVs and manifest, generated locally (ignored)
│   └── README.md
├── notebooks/analysis.ipynb
├── scripts/{download_data,inspect_data,clean_data,cleaning_report}.py
├── tests/{test_data_acquisition,test_inspection,test_data_cleaning}.py
├── docs/{data_sources,data_dictionary,data_cleaning_methodology,development_log}.md
├── reports/
│   ├── data_quality_initial.md
│   ├── data_quality_initial.json
│   ├── stage1_implementation.md
│   ├── data_quality_cleaned.{md,json}  # Generated locally (ignored)
│   └── stage2_implementation.md
├── figures/.gitkeep
├── AGENTS.md
├── README.md
├── requirements.txt
├── requirements-lock.txt
├── self_assessment.md
├── .python-version
└── .gitignore
```
