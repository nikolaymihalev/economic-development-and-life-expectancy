# Academic self-assessment

My provisional assessment is **88/100**, using the six categories in SoftUni's
*Final Exam: Project Guidelines*. This is a self-assessment, not an awarded grade.

| Criterion | Maximum | Self-assessed score | Evidence and remaining weaknesses |
| --- | ---: | ---: | --- |
| Problem understanding, formulation, and significance | 15 | 14 | Six research questions connect economic resources to period life expectancy. GDP is only one dimension of development. |
| Writing layout | 20 | 17 | An abstract, contents, mathematical explanations, findings and references organize the report. The notebook remains long, and some wide tables and multi-panel figures need zooming. |
| Mathematical understanding and research | 15 | 14 | Explicit calculations cover descriptive statistics, hypothesis tests, Holm correction, correlations, OLS, HC3 and influence. Library comparisons support numerical correctness; some approximations are referenced rather than fully derived. |
| Code quality | 15 | 13 | Functions, portable paths, deterministic outputs and integrity checks support reproduction. Some table-building cells and report functions are lengthy. Development-time automated tests are supplementary and are not included in this submission. |
| Methods; data handling / analysis / processing | 20 | 17 | Independent World Bank/UN sources, reviewed identities, checked joins, matched samples and training-only validation support the analysis. Dependence, measurement uncertainty and model inadequacy remain unresolved. |
| Communication | 15 | 13 | Fifteen attributed figures, interpretable differences in years and Bulgaria's case connect results to the research questions. The volume of outputs can obscure the main findings. |
| Total | 100 | 88 | Provisional assessment of the completed project. |

## Evidence and limitations

The [notebook](notebooks/analysis.ipynb) presents the calculations and connects
its [findings](notebooks/analysis.ipynb#13.-Research-Questions-and-Findings) to the
[discussion](notebooks/analysis.ipynb#14.-Discussion) and
[conclusion](notebooks/analysis.ipynb#17.-Conclusion). Source attribution,
schemas and preparation decisions are documented in [data sources](docs/data_sources.md),
the [dictionary](docs/data_dictionary.md), and the
[cleaning](docs/data_cleaning_methodology.md) and
[integration](docs/data_merging_methodology.md) methodologies.

The [reproduction instructions](README.md#reproducibility) distinguish fresh
workflow verification from exact reproduction of the original snapshot.
Workbook/HTML redistribution rights and two TLS-blocked PCBS references remain
unresolved. Statistical checks do not establish independence, causality or a
fully adequate model, and successful execution does not demonstrate personal
understanding of every method.

The course handout requires credited sources and prohibits cheating and
plagiarism; it does not specify a generative-assistance policy.

## AI assistance acknowledgment

OpenAI Codex materially assisted with project setup, acquisition and inspection
code, cleaning, integration, source review, descriptive analysis, statistical
reasoning and hypothesis testing, correlation and regression analysis,
validation, development-time tests, documentation and notebook preparation,
including editorial refinement. This work is not represented as independently
authored by the student. The student remains responsible for reviewing and
explaining the code, sources, results and methodological decisions, and for
complying with the course's academic integrity requirements.
