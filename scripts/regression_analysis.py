"""Readable correlation, simple OLS and cross-sectional validation helpers."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

MODEL_NAMES = ("Linear GDP", "Log GDP")
VALIDATION_SEED = 20261209


def log_model_contrasts(slope: float) -> dict:
    """Return fitted year differences for proportional GDP differences."""
    if not np.isfinite(slope):
        raise ValueError("A finite log-model slope is required")
    return dict(
        doubling=float(slope * np.log(2)), ten_percent=float(slope * np.log(1.1))
    )


def numeric_pair(
    x: Sequence[float], y: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    """Require complete, nonconstant paired vectors; never silently drop rows."""
    first, second = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if first.ndim != 1 or second.ndim != 1 or first.shape != second.shape:
        raise ValueError("Paired vectors must be one-dimensional with equal lengths")
    if len(first) < 3:
        raise ValueError("At least three paired observations are required")
    if not np.isfinite(first).all() or not np.isfinite(second).all():
        raise ValueError("Paired observations must be complete and finite")
    if np.ptp(first) == 0 or np.ptp(second) == 0:
        raise ValueError("Constant inputs do not identify correlation or regression")
    return first.copy(), second.copy()


def centered_association(x: Sequence[float], y: Sequence[float]) -> dict:
    """Calculate covariance, Pearson and average-rank Spearman explicitly."""
    x, y = numeric_pair(x, y)
    dx, dy = x - x.mean(), y - y.mean()
    rx, ry = stats.rankdata(x, method="average"), stats.rankdata(y, method="average")
    rx, ry = rx - rx.mean(), ry - ry.mean()
    return dict(
        n=len(x),
        covariance=float(dx @ dy / (len(x) - 1)),
        pearson=float((dx @ dy) / np.sqrt((dx @ dx) * (dy @ dy))),
        spearman=float((rx @ ry) / np.sqrt((rx @ rx) * (ry @ ry))),
    )


def spearman_permutation(
    x: Sequence[float],
    y: Sequence[float],
    *,
    resamples: int = 19999,
    seed: int = VALIDATION_SEED,
) -> dict:
    """Monte Carlo random-pairing test on |rho|, with the conservative +1 rule.

    Exchangeability of different economy outcomes is a working assumption.
    A finite randomization count limits tail resolution; this is not an exact
    continuous p-value or a dependence-robust test.
    """
    x, y = numeric_pair(x, y)
    if not isinstance(resamples, int) or resamples < 1:
        raise ValueError("A positive integer resample count is required")
    rx, ry = stats.rankdata(x), stats.rankdata(y)
    rx, ry = rx - rx.mean(), ry - ry.mean()
    rx, ry = rx / np.linalg.norm(rx), ry / np.linalg.norm(ry)
    observed = abs(rx @ ry)
    rng = np.random.default_rng(seed)
    exceedances = sum(
        abs(rx @ rng.permutation(ry)) >= observed - 1e-14 for _ in range(resamples)
    )
    return dict(
        p_raw=(int(exceedances) + 1) / (resamples + 1),
        exceedances=int(exceedances),
        resamples=resamples,
        resolution=1 / (resamples + 1),
        seed=seed,
    )


def validate_cross(frame: pd.DataFrame, *, allow_unresolved: bool = False) -> None:
    """Validate one economy/year sample, admitting only the documented exception."""
    if (
        frame.empty
        or frame.country_code.isna().any()
        or frame.country_code.duplicated().any()
    ):
        raise ValueError("Cross-section requires unique nonmissing economy codes")
    if frame.year.isna().any() or frame.year.nunique() != 1:
        raise ValueError("Cross-section requires a single nonmissing year")
    eligible = frame.analysis_eligible.fillna(False)
    if allow_unresolved:
        eligible = eligible | (
            frame.year.eq(2023)
            & frame.country_code.isin(["FRA", "PSE"])
            & frame.geography_review_status.eq("Unresolved")
            & frame.primary_pair_complete.fillna(False)
        )
    if not eligible.all():
        raise ValueError("Ineligible economies require explicit geographic review")
    gdp, _ = numeric_pair(frame.gdp_per_capita_ppp, frame.life_expectancy)
    if (gdp <= 0).any():
        raise ValueError("GDP must be positive for the natural logarithm")
    logged = frame.log_gdp.to_numpy(dtype=float)
    if not np.isfinite(logged).all() or not np.allclose(
        logged, np.log(gdp), rtol=0, atol=1e-10
    ):
        raise ValueError("Stored natural logarithms do not match positive GDP")


def design_matrix(gdp: Sequence[float], model: str) -> np.ndarray:
    """Build explicit intercept/predictor columns, preserving original dollar units."""
    values = np.asarray(gdp, dtype=float)
    if (
        values.ndim != 1
        or not len(values)
        or not np.isfinite(values).all()
        or (values <= 0).any()
    ):
        raise ValueError("GDP must be a nonempty finite positive vector")
    if model not in MODEL_NAMES:
        raise ValueError("Unrecognized simple-regression specification")
    predictor = values / 1000 if model == "Linear GDP" else np.log(values)
    return np.column_stack([np.ones(len(values)), predictor])


def fit_models(frame: pd.DataFrame, *, allow_unresolved: bool = False) -> dict:
    """Fit both OLS specifications to exactly the same validated observations."""
    validate_cross(frame, allow_unresolved=allow_unresolved)
    results = {}
    for model in MODEL_NAMES:
        design = design_matrix(frame.gdp_per_capita_ppp, model)
        if np.linalg.matrix_rank(design) != 2 or len(frame) <= 2:
            raise ValueError("OLS requires full column rank and positive residual df")
        results[model] = sm.OLS(
            frame.life_expectancy.to_numpy(dtype=float),
            design,
            hasconst=True,
            missing="raise",
        ).fit()
    return results


def model_metrics(
    y: Sequence[float], fitted: Sequence[float], predictors: int = 1
) -> dict:
    """Return year-scale errors and explained variation on a common response scale."""
    actual, predicted = np.asarray(y, dtype=float), np.asarray(fitted, dtype=float)
    if actual.ndim != 1 or actual.shape != predicted.shape or not len(actual):
        raise ValueError("Metrics require aligned nonempty vectors")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError("Metrics require complete finite values")
    if (
        not isinstance(predictors, int)
        or predictors < 0
        or len(actual) <= predictors + 1
    ):
        raise ValueError("Metrics require positive residual degrees of freedom")
    residual = actual - predicted
    sst = np.sum((actual - actual.mean()) ** 2)
    if sst == 0:
        raise ValueError("R-squared is undefined for a constant response")
    sse = np.sum(residual**2)
    r_squared = 1 - sse / sst
    return dict(
        n=len(actual),
        sst=float(sst),
        sse=float(sse),
        r_squared=float(r_squared),
        adjusted_r_squared=float(
            1 - (1 - r_squared) * (len(actual) - 1) / (len(actual) - predictors - 1)
        ),
        mae=float(np.mean(abs(residual))),
        rmse=float(np.sqrt(np.mean(residual**2))),
        residual_se=float(np.sqrt(sse / (len(actual) - predictors - 1))),
    )


def coefficient_table(fits: dict) -> pd.DataFrame:
    """Contrast classical and primary HC3 standard errors and nominal t intervals."""
    rows = []
    for model, result in fits.items():
        robust = result.get_robustcov_results(cov_type="HC3", use_t=True)
        classical_ci, robust_ci = result.conf_int(), robust.conf_int()
        for i, term in enumerate(["Intercept", "Slope"]):
            rows.append(
                dict(
                    model=model,
                    term=term,
                    estimate=result.params[i],
                    classical_se=result.bse[i],
                    hc3_se=robust.bse[i],
                    classical_ci_low=classical_ci[i, 0],
                    classical_ci_high=classical_ci[i, 1],
                    hc3_ci_low=robust_ci[i, 0],
                    hc3_ci_high=robust_ci[i, 1],
                    df_resid=result.df_resid,
                )
            )
    return pd.DataFrame(rows)


def influence_table(frame: pd.DataFrame, result, model: str) -> pd.DataFrame:
    """Return descriptive influence screens with economy identifiers and units."""
    design = design_matrix(frame.gdp_per_capita_ppp, model)
    if result.model.exog.shape != design.shape or not np.allclose(
        result.model.exog, design
    ):
        raise ValueError("Influence rows must match fitted design order")
    if not np.allclose(result.model.endog, frame.life_expectancy.to_numpy(dtype=float)):
        raise ValueError("Influence responses must match fitted order")
    if result.mse_resid <= np.finfo(float).eps:
        raise ValueError("Near-perfect residual fit requires explicit influence review")
    influence = result.get_influence()
    table = (
        frame[["country_code", "country", "gdp_per_capita_ppp", "life_expectancy"]]
        .copy()
        .reset_index(drop=True)
    )
    table["model"] = model
    table["fitted"] = result.fittedvalues
    table["residual"] = result.resid
    table["leverage"] = influence.hat_matrix_diag
    table["studentized_internal"] = influence.resid_studentized_internal
    table["cooks_distance"] = influence.cooks_distance[0]
    table["cook_screen"] = table.cooks_distance > 4 / len(frame)
    table["leverage_screen"] = table.leverage > 4 / len(frame)
    table["residual_screen"] = table.studentized_internal.abs() > 2
    return table


def deterministic_folds(
    codes: Sequence[str], n_splits: int = 5, seed: int = VALIDATION_SEED
) -> pd.DataFrame:
    """Assign sorted unique economy codes to balanced reproducible random folds."""
    values = pd.Series(codes)
    if values.isna().any() or values.duplicated().any() or len(values) < n_splits:
        raise ValueError("Folds require unique nonmissing codes and enough economies")
    if not isinstance(n_splits, int) or n_splits < 2:
        raise ValueError("At least two folds are required")
    ordered = np.sort(values.to_numpy(dtype=str))
    shuffled = np.random.default_rng(seed).permutation(len(ordered))
    fold_ids = np.empty(len(ordered), dtype=int)
    for fold, positions in enumerate(np.array_split(shuffled, n_splits), start=1):
        fold_ids[positions] = fold
    return pd.DataFrame({"country_code": ordered, "fold": fold_ids})


def cross_validate(
    frame: pd.DataFrame, *, seed: int = VALIDATION_SEED
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Five folds shared by both models; all coefficients are training-only."""
    validate_cross(frame)
    folds = deterministic_folds(frame.country_code, seed=seed)
    working = (
        frame.merge(folds, on="country_code", validate="one_to_one")
        .sort_values("country_code")
        .reset_index(drop=True)
    )
    predictions = working[["country_code", "fold", "life_expectancy"]].copy()
    rows, summary = [], []
    for model in MODEL_NAMES:
        predictions[model] = np.nan
        for fold in sorted(folds.fold.unique()):
            held_out = working.fold.eq(fold).to_numpy()
            training = ~held_out
            if training.sum() < 3:
                raise ValueError("Training folds need at least three economies")
            design = design_matrix(working.loc[training, "gdp_per_capita_ppp"], model)
            if np.linalg.matrix_rank(design) != 2:
                raise ValueError("Training fold design is rank deficient")
            beta = np.linalg.lstsq(
                design, working.loc[training, "life_expectancy"], rcond=None
            )[0]
            fitted = (
                design_matrix(working.loc[held_out, "gdp_per_capita_ppp"], model) @ beta
            )
            predictions.loc[held_out, model] = fitted
            errors = working.loc[held_out, "life_expectancy"].to_numpy() - fitted
            rows.append(
                dict(
                    model=model,
                    fold=int(fold),
                    n_train=int(training.sum()),
                    n_test=int(held_out.sum()),
                    mae=float(np.mean(abs(errors))),
                    rmse=float(np.sqrt(np.mean(errors**2))),
                )
            )
        errors = predictions.life_expectancy - predictions[model]
        if predictions[model].isna().any():
            raise AssertionError("Incomplete held-out prediction coverage")
        summary.append(
            dict(
                model=model,
                cv_mae=float(np.mean(abs(errors))),
                cv_rmse=float(np.sqrt(np.mean(errors**2))),
            )
        )
    return pd.DataFrame(rows), predictions, pd.DataFrame(summary)


def region_validation(frame: pd.DataFrame) -> pd.DataFrame:
    """Leave each current region out, explicitly counting GDP extrapolations."""
    validate_cross(frame)
    regions = frame.region_current.fillna("Missing current region")
    rows = []
    for region in sorted(regions.unique()):
        train, test = frame.loc[~regions.eq(region)], frame.loc[regions.eq(region)]
        fits = fit_models(train)
        lower, upper = train.gdp_per_capita_ppp.min(), train.gdp_per_capita_ppp.max()
        for model, result in fits.items():
            fitted = result.predict(design_matrix(test.gdp_per_capita_ppp, model))
            errors = test.life_expectancy.to_numpy() - fitted
            outside = test.gdp_per_capita_ppp.lt(lower) | test.gdp_per_capita_ppp.gt(
                upper
            )
            rows.append(
                dict(
                    region=region,
                    model=model,
                    n_train=len(train),
                    n_test=len(test),
                    train_gdp_min=lower,
                    train_gdp_max=upper,
                    extrapolated_n=int(outside.sum()),
                    extrapolated_codes=", ".join(
                        sorted(test.loc[outside, "country_code"])
                    ),
                    mae=float(np.mean(abs(errors))),
                    rmse=float(np.sqrt(np.mean(errors**2))),
                )
            )
    return pd.DataFrame(rows)


def historical_common(
    panel: pd.DataFrame, years: tuple[int, ...] = (2000, 2010, 2023)
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep the same codes in each reference year; never pool annual model fits."""
    if len(set(years)) != len(years) or len(years) < 2:
        raise ValueError("Historical comparison requires distinct reference years")
    if (
        panel[["country_code", "year"]].isna().any().any()
        or panel.duplicated(["country_code", "year"]).any()
    ):
        raise ValueError(
            "Historical panel requires unique nonmissing country/year keys"
        )
    if not panel.analysis_eligible.fillna(False).all():
        raise ValueError("Historical panel must be primary eligible")
    selected = panel.loc[panel.year.isin(years)].copy()
    if set(selected.year) != set(years):
        raise ValueError("A requested historical year has no observations")
    common_codes = (
        selected.groupby("country_code")
        .year.nunique()
        .loc[lambda n: n.eq(len(years))]
        .index
    )
    common = selected.loc[selected.country_code.isin(common_codes)].copy()
    coverage = []
    for year in years:
        available = selected.loc[selected.year.eq(year)]
        subset = common.loc[common.year.eq(year)]
        validate_cross(available)
        validate_cross(subset)
        coverage.append(
            dict(
                year=year,
                available_n=len(available),
                common_n=len(subset),
                omitted_codes=", ".join(
                    sorted(set(available.country_code) - set(common_codes))
                ),
            )
        )
    return common.sort_values(["year", "country_code"]).reset_index(
        drop=True
    ), pd.DataFrame(coverage)


def leave_one_out_prediction(
    frame: pd.DataFrame, model: str, code: str = "BGR"
) -> dict:
    """Predict one economy using coefficients fitted without its response."""
    validate_cross(frame)
    target = frame.loc[frame.country_code.eq(code)]
    if len(target) != 1:
        raise ValueError("Exactly one target economy is required")
    training = frame.loc[~frame.country_code.eq(code)]
    result = fit_models(training)[model]
    prediction = float(
        result.predict(design_matrix(target.gdp_per_capita_ppp, model))[0]
    )
    actual = float(target.life_expectancy.iloc[0])
    return dict(
        country_code=code,
        model=model,
        n_train=len(training),
        observed=actual,
        predicted=prediction,
        residual=actual - prediction,
        outside_training_range=bool(
            target.gdp_per_capita_ppp.iloc[0] < training.gdp_per_capita_ppp.min()
            or target.gdp_per_capita_ppp.iloc[0] > training.gdp_per_capita_ppp.max()
        ),
    )
