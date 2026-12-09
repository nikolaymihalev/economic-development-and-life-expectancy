"""Small model-based inference calculations; analytical inputs are never edited."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.oneway import anova_oneway

from scripts.eda import INCOME_PALETTE, matched_endpoints, numeric_observations

INCOME_ORDER = tuple(INCOME_PALETTE)


def mean_interval(values: Sequence[float], alpha: float = 0.05) -> dict:
    """Return a nominal t interval, explicitly counting omitted missing values.

    Empty, singleton, nonfinite and zero-variance samples require review rather
    than a misleading inferential result. No observations are imputed.
    """
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between zero and one")
    original = pd.Series(values, dtype=float)
    sample = numeric_observations(original)
    n = len(sample)
    if n < 2:
        raise ValueError("At least two observed values are required")
    sd = float(sample.std(ddof=1))
    if sd <= 0:
        raise ValueError("A constant sample requires explicit review")
    mean = float(sample.mean())
    se = sd / np.sqrt(n)
    critical = stats.t.ppf(1 - alpha / 2, n - 1)
    return dict(
        n=n,
        missing=int(original.isna().sum()),
        mean=mean,
        sd=sd,
        se=se,
        df=n - 1,
        critical=critical,
        ci_low=mean - critical * se,
        ci_high=mean + critical * se,
    )


def welch_test(first: Sequence[float], second: Sequence[float]) -> dict:
    """Calculate first-minus-second Welch statistics and nominal 95% limits."""
    x, y = mean_interval(first), mean_interval(second)
    a, b = x["sd"] ** 2 / x["n"], y["sd"] ** 2 / y["n"]
    se = np.sqrt(a + b)
    difference = x["mean"] - y["mean"]
    df = (a + b) ** 2 / (a * a / (x["n"] - 1) + b * b / (y["n"] - 1))
    statistic = difference / se
    margin = stats.t.ppf(0.975, df) * se
    return dict(
        n_first=x["n"],
        n_second=y["n"],
        mean_first=x["mean"],
        mean_second=y["mean"],
        sd_first=x["sd"],
        sd_second=y["sd"],
        missing_first=x["missing"],
        missing_second=y["missing"],
        difference=difference,
        se=se,
        statistic=statistic,
        df=df,
        p_raw=2 * stats.t.sf(abs(statistic), df),
        ci_low=difference - margin,
        ci_high=difference + margin,
    )


def income_samples(
    cross: pd.DataFrame, *, allow_unresolved: bool = False
) -> dict[str, pd.Series]:
    """Select reviewed 2023 groups; only explicit FRA/PSE scenario rows may enter.

    Missing classifications are excluded only from group comparisons. The caller
    separately reports their number and retains them in the overall mean.
    """
    if cross.empty or cross.country_code.isna().any():
        raise ValueError("A nonempty cross-section with nonmissing codes is required")
    if cross.country_code.duplicated().any() or not cross.year.eq(2023).all():
        raise ValueError("Cross-section requires unique codes and year 2023")
    eligible = cross.analysis_eligible.fillna(False)
    if allow_unresolved:
        eligible = eligible | (
            cross.country_code.isin(["FRA", "PSE"])
            & cross.geography_review_status.eq("Unresolved")
            & cross.primary_pair_complete.fillna(False)
        )
    if not eligible.all():
        raise ValueError("Cross-section contains unauthorized ineligible rows")
    complete = cross.income_group.notna()
    if not cross.loc[complete, "income_group"].isin(INCOME_ORDER).all():
        raise ValueError("Unrecognized historical income group")
    samples = {}
    for group in INCOME_ORDER:
        values = cross.loc[cross.income_group.eq(group), "life_expectancy"]
        if values.isna().any():
            raise ValueError("Eligible group contains a missing life expectancy")
        mean_interval(values)
        samples[group] = values.astype(float).copy()
    return samples


def anova_comparison(groups: Mapping[str, Sequence[float]]) -> dict:
    """Return educational classical ANOVA and principal corrected Welch ANOVA."""
    if len(groups) < 2:
        raise ValueError("ANOVA requires at least two groups")
    summaries = [mean_interval(values) for values in groups.values()]
    samples = [numeric_observations(pd.Series(v)) for v in groups.values()]
    n = np.array([s["n"] for s in summaries])
    means = np.array([s["mean"] for s in summaries])
    variances = np.array([s["sd"] ** 2 for s in summaries])
    k, total = len(samples), int(n.sum())
    grand = np.sum(n * means) / total
    ss_between = float(np.sum(n * (means - grand) ** 2))
    ss_within = float(sum(np.sum((v - m) ** 2) for v, m in zip(samples, means)))
    classical_f = (ss_between / (k - 1)) / (ss_within / (total - k))
    weights = n / variances
    shares = weights / weights.sum()
    weighted_mean = np.sum(shares * means)
    adjustment = np.sum((1 - shares) ** 2 / (n - 1))
    welch_f = (np.sum(weights * (means - weighted_mean) ** 2) / (k - 1)) / (
        1 + 2 * (k - 2) * adjustment / (k * k - 1)
    )
    df_den = (k * k - 1) / (3 * adjustment)
    library = anova_oneway(samples, use_var="unequal", welch_correction=True)
    np.testing.assert_allclose(
        [welch_f, k - 1, df_den], [library.statistic, *library.df], rtol=1e-12
    )
    return dict(
        n=total,
        ss_between=ss_between,
        ss_within=ss_within,
        classical_f=classical_f,
        classical_df_num=k - 1,
        classical_df_den=total - k,
        classical_p=stats.f.sf(classical_f, k - 1, total - k),
        eta_squared=ss_between / (ss_between + ss_within),
        statistic=float(library.statistic),
        df_num=float(library.df[0]),
        df_den=float(library.df[1]),
        p_raw=float(library.pvalue),
    )


def contingency_result(
    groups: Mapping[str, Sequence[float]], threshold: float = 75.0
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Calculate Pearson chi-square only when every expected count is at least 5.

    Insufficient expected counts raise a review error; no category merging or
    automatic search for another threshold is performed. Observed zeros alone
    do not invalidate a positive, adequate expected count.
    """
    if not np.isfinite(threshold) or len(groups) < 2:
        raise ValueError("A finite threshold and at least two groups are required")
    counts = []
    for values in groups.values():
        sample = numeric_observations(pd.Series(values))
        counts.append(
            [int((sample < threshold).sum()), int((sample >= threshold).sum())]
        )
    observed = pd.DataFrame(
        counts, index=list(groups), columns=["Below 75", "At least 75"]
    )
    # Labels follow the actual cut point when this reusable helper is tested.
    observed.columns = [f"Below {threshold:g}", f"At least {threshold:g}"]
    matrix = observed.to_numpy()
    if (matrix.sum(axis=0) == 0).any() or (matrix.sum(axis=1) == 0).any():
        raise ValueError("Contingency margins must be positive")
    n = int(matrix.sum())
    expected = np.outer(matrix.sum(axis=1), matrix.sum(axis=0)) / n
    if expected.min() < 5:
        raise ValueError("Expected counts below 5 require exact or simulation review")
    statistic = float(np.sum((matrix - expected) ** 2 / expected))
    df = (matrix.shape[0] - 1) * (matrix.shape[1] - 1)
    return (
        observed,
        pd.DataFrame(expected, index=observed.index, columns=observed.columns),
        dict(
            n=n,
            statistic=statistic,
            df=df,
            p_raw=stats.chi2.sf(statistic, df),
            min_expected=float(expected.min()),
            cramers_v=np.sqrt(
                statistic / (n * min(matrix.shape[0] - 1, matrix.shape[1] - 1))
            ),
        ),
    )


def paired_test(pairs: pd.DataFrame) -> dict:
    """Infer mean end-minus-start change for already code-matched endpoint rows."""
    if pairs.country_code.isna().any() or pairs.country_code.duplicated().any():
        raise ValueError("Paired input requires unique nonmissing codes")
    endpoints = pairs[["life_expectancy_start", "life_expectancy_end"]].to_numpy(
        dtype=float
    )
    if not np.isfinite(endpoints).all():
        raise ValueError("Paired endpoints must be complete and finite")
    differences = endpoints[:, 1] - endpoints[:, 0]
    interval = mean_interval(differences)
    statistic = interval["mean"] / interval["se"]
    return dict(
        **interval,
        mean_start=float(endpoints[:, 0].mean()),
        mean_end=float(endpoints[:, 1].mean()),
        median=float(np.median(differences)),
        statistic=statistic,
        p_raw=2 * stats.t.sf(abs(statistic), interval["df"]),
    )


def holm_adjust(pvalues: Sequence[float]) -> np.ndarray:
    """Adjust one explicitly defined, nonempty family of valid p-values."""
    values = np.asarray(pvalues, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Holm requires a nonempty finite one-dimensional family")
    if ((values < 0) | (values > 1)).any():
        raise ValueError("P-values must be within [0, 1]")
    return multipletests(values, alpha=0.05, method="holm")[1]


def sensitivity_samples(
    cross: pd.DataFrame, panel: pd.DataFrame, audit: pd.DataFrame
) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    """Copy two documented alternatives; remove whole pairs for flagged endpoints."""
    income_samples(cross)
    pairs, _ = matched_endpoints(panel)
    flagged_codes = panel.loc[
        panel.year.isin([2000, 2023]) & panel.life_expectancy_review_flag,
        "country_code",
    ]
    reviewed_cross = cross.loc[~cross.life_expectancy_review_flag].copy()
    reviewed_pairs = pairs.loc[~pairs.country_code.isin(flagged_codes)].copy()
    additions = audit.loc[
        audit.year.eq(2023)
        & audit.country_code.isin(["FRA", "PSE"])
        & audit.geography_review_status.eq("Unresolved")
        & audit.primary_pair_complete
        & ~audit.analysis_eligible
    ].copy()
    geographic_cross = pd.concat([cross, additions], ignore_index=True).sort_values(
        "country_code"
    )
    income_samples(geographic_cross, allow_unresolved=True)
    return {
        "Exclude direct source-review flags": (reviewed_cross, reviewed_pairs),
        "Admit unresolved FRA/PSE in 2023": (geographic_cross.copy(), pairs.copy()),
    }


def principal_results(
    cross: pd.DataFrame, pairs: pd.DataFrame, *, allow_unresolved: bool = False
) -> pd.DataFrame:
    """Repeat the fixed four-test protocol for a clearly labeled secondary sample."""
    groups = income_samples(cross, allow_unresolved=allow_unresolved)
    welch = welch_test(groups["High income"], groups["Low income"])
    omnibus = anova_comparison(groups)
    _, _, chi = contingency_result(groups)
    paired = paired_test(pairs)
    rows = [
        dict(
            test="High minus Low: Welch t",
            n=welch["n_first"] + welch["n_second"],
            n_first=welch["n_first"],
            n_second=welch["n_second"],
            statistic=welch["statistic"],
            df_num=welch["df"],
            df_den=np.nan,
            effect=welch["difference"],
            effect_unit="years",
            ci_low=welch["ci_low"],
            ci_high=welch["ci_high"],
            p_raw=welch["p_raw"],
        ),
        dict(
            test="Four groups: Welch ANOVA",
            n=omnibus["n"],
            statistic=omnibus["statistic"],
            df_num=omnibus["df_num"],
            df_den=omnibus["df_den"],
            effect=np.nan,
            effect_unit="not summarized by one mean contrast",
            p_raw=omnibus["p_raw"],
        ),
        dict(
            test="Income and threshold: chi-square",
            n=chi["n"],
            statistic=chi["statistic"],
            df_num=chi["df"],
            df_den=np.nan,
            effect=chi["cramers_v"],
            effect_unit="Cramer's V",
            p_raw=chi["p_raw"],
        ),
        dict(
            test="2023 minus 2000: paired t",
            n=paired["n"],
            statistic=paired["statistic"],
            df_num=paired["df"],
            df_den=np.nan,
            effect=paired["mean"],
            effect_unit="years",
            ci_low=paired["ci_low"],
            ci_high=paired["ci_high"],
            p_raw=paired["p_raw"],
        ),
    ]
    result = pd.DataFrame(rows)
    result["p_holm"] = holm_adjust(result.p_raw)
    result["alpha"] = 0.05
    result["decision"] = np.where(
        result.p_holm <= 0.05, "reject H0", "fail to reject H0"
    )
    return result
