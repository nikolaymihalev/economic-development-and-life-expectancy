"""Small descriptive-statistics helpers; never modify analytical input tables."""

from __future__ import annotations

import numpy as np
import pandas as pd


def numeric_observations(values: pd.Series) -> pd.Series:
    """Retain finite numeric observations, omitting only explicit missing values."""
    observed = values.dropna().astype(float)
    if not np.isfinite(observed.to_numpy()).all():
        raise ValueError("Descriptive input contains nonfinite observations")
    return observed


def descriptive_statistics(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Summarize columns with ddof=1, linear quartiles and corrected moments.

    Skewness is the adjusted Fisher-Pearson coefficient. Kurtosis is corrected
    Fisher excess kurtosis. Standardized moments are undefined for a constant
    sample; the minimum sizes are three and four observations respectively.
    """
    rows = []
    for column in columns:
        observed = numeric_observations(frame[column])
        count = len(observed)
        quartiles = observed.quantile([0.25, 0.75], interpolation="linear")
        nonconstant = count > 0 and observed.nunique() > 1
        rows.append(
            {
                "variable": column,
                "count": count,
                "missing": int(frame[column].isna().sum()),
                "mean": observed.mean(),
                "median": observed.median(),
                "sample_variance": observed.var(ddof=1),
                "sample_std": observed.std(ddof=1),
                "minimum": observed.min(),
                "maximum": observed.max(),
                "range": observed.max() - observed.min(),
                "q1": quartiles.loc[0.25],
                "q3": quartiles.loc[0.75],
                "iqr": quartiles.loc[0.75] - quartiles.loc[0.25],
                "skewness": observed.skew() if count >= 3 and nonconstant else np.nan,
                "excess_kurtosis": observed.kurt()
                if count >= 4 and nonconstant
                else np.nan,
            }
        )
    return pd.DataFrame(rows).set_index("variable")


def tukey_fences(values: pd.Series) -> pd.Series:
    """Return linear quartiles and 1.5-IQR fences; fence equality is not unusual."""
    observed = numeric_observations(values)
    q1, q3 = observed.quantile([0.25, 0.75], interpolation="linear")
    iqr = q3 - q1
    return pd.Series(
        {
            "q1": q1,
            "q3": q3,
            "iqr": iqr,
            "lower_fence": q1 - 1.5 * iqr,
            "upper_fence": q3 + 1.5 * iqr,
        }
    )


def histogram_edges(values: pd.Series) -> tuple[np.ndarray, str]:
    """Use Freedman-Diaconis bins, Sturges for zero IQR, or one constant bin."""
    observed = numeric_observations(values).to_numpy()
    if not len(observed):
        raise ValueError("A histogram requires at least one observation")
    if np.ptp(observed) == 0:
        return np.histogram_bin_edges(observed, bins=1), "one bin: constant sample"
    q1, q3 = np.quantile(observed, [0.25, 0.75], method="linear")
    if q3 == q1:
        return np.histogram_bin_edges(observed, bins="sturges"), "Sturges: zero IQR"
    return np.histogram_bin_edges(observed, bins="fd"), "Freedman-Diaconis"


def matched_endpoints(
    panel: pd.DataFrame,
    start_year: int = 2000,
    end_year: int = 2023,
) -> tuple[pd.DataFrame, dict]:
    """Join primary-eligible endpoints by code and calculate descriptive changes."""
    if start_year >= end_year:
        raise ValueError("Endpoint years must be increasing")
    if panel[["country_code", "year"]].isna().any().any():
        raise ValueError("Endpoint input contains missing keys")
    if panel.duplicated(["country_code", "year"]).any():
        raise ValueError("Endpoint input contains duplicate country-year keys")
    if not panel.analysis_eligible.fillna(False).all():
        raise ValueError("Endpoint input must contain only primary-eligible rows")
    columns = ["country_code", "country", "gdp_per_capita_ppp", "life_expectancy"]
    start = panel.loc[panel.year.eq(start_year), columns]
    end = panel.loc[panel.year.eq(end_year), columns]
    indicators = ["gdp_per_capita_ppp", "life_expectancy"]
    for frame in [start, end]:
        values = frame[indicators].to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values <= 0).any():
            raise ValueError("Endpoint indicators must be present, finite and positive")
    joined = start.merge(
        end,
        on="country_code",
        how="outer",
        validate="one_to_one",
        indicator=True,
        suffixes=("_start", "_end"),
    )
    pairs = joined.loc[joined["_merge"].eq("both")].copy()
    pairs["country"] = pairs.country_end
    pairs["life_change"] = pairs.life_expectancy_end - pairs.life_expectancy_start
    pairs["gdp_change"] = pairs.gdp_per_capita_ppp_end - pairs.gdp_per_capita_ppp_start
    pairs["gdp_change_percent"] = (
        pairs.gdp_change / pairs.gdp_per_capita_ppp_start * 100
    )
    diagnostics = {
        "start_year": start_year,
        "end_year": end_year,
        "start_economies": len(start),
        "end_economies": len(end),
        "matched_economies": len(pairs),
        "start_only_codes": sorted(
            joined.loc[joined["_merge"].eq("left_only"), "country_code"]
        ),
        "end_only_codes": sorted(
            joined.loc[joined["_merge"].eq("right_only"), "country_code"]
        ),
    }
    return pairs.drop(columns="_merge").sort_values("country_code").reset_index(
        drop=True
    ), diagnostics


def midrank_percentile(values: pd.Series, value: float) -> float:
    """Empirical mid-distribution percentage: 100 * (less + equal/2) / n."""
    observed = numeric_observations(values)
    if observed.empty or not np.isfinite(value):
        return float("nan")
    return float(
        100
        * ((observed < value).sum() + 0.5 * (observed == value).sum())
        / len(observed)
    )
