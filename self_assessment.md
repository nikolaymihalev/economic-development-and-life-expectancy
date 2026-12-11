# Academic self-assessment

Scores remain pending a final review of the complete research evidence against
the six assessment categories. Data preparation and validation alone do not
establish a completed-project grade.

| Criterion | Maximum | Self-assessed score | Evidence for assessment |
| --- | ---: | --- | --- |
| Problem understanding, formulation, and significance | 15 | Pending | Research questions, scope, variable definitions, public-health relevance |
| Writing and documentation | 20 | Pending | English narrative, source citations, reproducibility, clear limitations |
| Mathematical understanding and research | 15 | Pending | Statistical assumptions, derivations/interpretation, verified conceptual references |
| Code quality | 15 | Pending | Readable functions, portable paths, error handling, meaningful tests |
| Methods and data handling | 20 | Pending | Independent sources, provenance, data-quality decisions, valid methods |
| Communication | 15 | Pending | Executed notebook, legible figures, coherent explanations and defensible conclusions |
| Total | 100 | Pending | Complete evidence review |

## Available evidence and assessment limits

The [academic notebook](notebooks/analysis.ipynb) presents the research questions,
mathematical motivation, source inspection, cleaning, validated integration
and exploratory data analysis, followed by conditional model-based inference.
Supporting evidence includes the [source documentation](docs/data_sources.md),
[cleaning methodology](docs/data_cleaning_methodology.md),
[integration methodology](docs/data_merging_methodology.md) and automated tests.
The notebook includes explicit descriptive formulas, manual verification,
distribution diagnostics, group and historical summaries, matched endpoints,
outlier and sensitivity descriptions, and Bulgaria comparisons. Tests validate
calculation conventions and sample isolation. Attributed scientific figures use
consistent category encodings, visible sample denominators, mean/median guides,
matched changes, composition percentages and separate Bulgaria benchmarks.
Plotted values, membership and percentages are checked against the verified data.
Visible formulas and library cross-checks cover Student t confidence intervals,
Welch independent t and ANOVA, classical ANOVA decomposition, Pearson chi-square,
Cramér's V, paired endpoint t and Holm correction. Four principal tests form one
family; six gated pairwise comparisons have a separate follow-up correction.
Nominal effect intervals, variance and Q-Q diagnostics, endpoint matching,
source-review and geographic sensitivity comparisons are explicit. Tests cover
invalid inputs, numerical agreement, sample isolation and unchanged analytical
bytes. Three additional figures distinguish nominal intervals from simultaneous
inference. Independence, selection, analysis after EDA and demographic uncertainty
remain limitations. Correlation calculations, rank invariance, simple raw/log
OLS coefficients, normal equations, fit metrics and HC3/influence formulas are
verified. Shared reproducible cross-validation folds fit training data only;
regional holdouts report extrapolations. Residual diagnostics, derivative-based
log-model interpretations, common-membership historical comparisons, Bulgaria's
leave-one-out prediction and documented sample alternatives accompany explicit
observational and dependence limits. Four additional figures support those
comparisons. Final scientific conclusions are not provided; assessment scores
remain pending.

## AI assistance acknowledgment

OpenAI Codex assisted with project setup, acquisition and inspection code,
cleaning, integration, descriptive exploration, source review, tests,
documentation and notebook preparation, including editorial refinement.
This work is not represented as
independently authored by the student. The student is responsible for reviewing,
understanding and explaining the code, sources, results and methodological
decisions, and for complying with the course's academic integrity requirements.
