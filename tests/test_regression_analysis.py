"""Validate simple-model mathematics, held-out fitting and data isolation."""

import hashlib
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests
import statsmodels.api as sm
from scipy import stats

from scripts.hypothesis_testing import sensitivity_samples
from scripts.merge_report import verify_analytical_snapshot
from scripts.regression_analysis import (
    MODEL_NAMES,
    centered_association,
    coefficient_table,
    cross_validate,
    design_matrix,
    deterministic_folds,
    fit_models,
    historical_common,
    influence_table,
    leave_one_out_prediction,
    log_model_contrasts,
    model_metrics,
    numeric_pair,
    region_validation,
    spearman_permutation,
    validate_cross,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        Mock(side_effect=AssertionError("Network forbidden")),
    )


def fixture_cross():
    gdp = np.arange(1, 11, dtype=float) * 1000
    return pd.DataFrame(
        dict(
            country_code=["BGR", *[f"C{i:02}" for i in range(1, 10)]],
            country=[f"Economy {i}" for i in range(10)],
            year=2023,
            gdp_per_capita_ppp=gdp,
            log_gdp=np.log(gdp),
            life_expectancy=[
                60.0,
                63.0,
                61.0,
                67.0,
                65.0,
                68.0,
                70.0,
                69.0,
                75.0,
                73.0,
            ],
            analysis_eligible=True,
            region_current=["A"] * 5 + ["B"] * 5,
            geography_review_status="Compatible",
            primary_pair_complete=True,
        )
    )


def test_centered_covariance_pearson_and_average_ranks():
    x, y = [2, 2, 3, 5, 8], [5, 3, 4, 9, 8]
    result = centered_association(x, y)
    assert result["covariance"] == pytest.approx(np.cov(x, y, ddof=1)[0, 1])
    assert result["pearson"] == pytest.approx(stats.pearsonr(x, y).statistic)
    assert result["spearman"] == pytest.approx(stats.spearmanr(x, y).statistic)
    assert stats.rankdata(x).tolist() == [1.5, 1.5, 3, 4, 5]
    assert result["spearman"] == pytest.approx(
        centered_association(np.log(x), y)["spearman"]
    )


@pytest.mark.parametrize(
    "x,y",
    [
        ([], []),
        ([1, 2], [1, 3]),
        ([1, 2, 3], [1, 2]),
        ([[1, 2, 3]], [[1, 2, 3]]),
        ([1, 1, 1], [1, 2, 3]),
        ([1, 2, 3], [2, 2, 2]),
        ([1, 2, np.nan], [1, 2, 3]),
        ([1, 2, 3], [1, np.inf, 3]),
    ],
)
def test_invalid_paired_inputs(x, y):
    with pytest.raises(ValueError):
        numeric_pair(x, y)


def test_permutation_is_reproducible_tie_aware_and_never_zero():
    first = spearman_permutation(
        [1, 2, 2, 4, 5], [2, 3, 3, 5, 7], resamples=199, seed=3
    )
    assert first == spearman_permutation(
        [1, 2, 2, 4, 5], [2, 3, 3, 5, 7], resamples=199, seed=3
    )
    assert first["p_raw"] == (first["exceedances"] + 1) / 200
    assert 0 < first["p_raw"] <= 1
    assert first == spearman_permutation(
        np.log([1, 2, 2, 4, 5]), [2, 3, 3, 5, 7], resamples=199, seed=3
    )
    with pytest.raises(ValueError):
        spearman_permutation([1, 2, 3], [2, 4, 3], resamples=0)


@pytest.mark.parametrize(
    "defect",
    [
        "duplicate",
        "year",
        "missing",
        "nonpositive",
        "log",
        "ineligible",
        "constant",
        "empty",
    ],
)
def test_cross_section_validation(defect):
    frame = fixture_cross()
    if defect == "duplicate":
        frame = pd.concat([frame, frame.iloc[[0]]])
    elif defect == "year":
        frame.loc[0, "year"] = 2000
    elif defect == "missing":
        frame.loc[0, "life_expectancy"] = np.nan
    elif defect == "nonpositive":
        frame.loc[0, "gdp_per_capita_ppp"] = 0
    elif defect == "log":
        frame.loc[0, "log_gdp"] += 0.1
    elif defect == "ineligible":
        frame.loc[0, "analysis_eligible"] = False
    elif defect == "constant":
        frame["gdp_per_capita_ppp"] = 5000
    else:
        frame = frame.iloc[:0]
    with pytest.raises(ValueError):
        validate_cross(frame)


@pytest.mark.parametrize("model", MODEL_NAMES)
def test_manual_ols_coefficients_orthogonality_and_metrics(model):
    frame = fixture_cross()
    original = frame.copy(deep=True)
    result = fit_models(frame)[model]
    x = design_matrix(frame.gdp_per_capita_ppp, model)
    z, y = x[:, 1], frame.life_expectancy.to_numpy()
    slope = np.sum((z - z.mean()) * (y - y.mean())) / np.sum((z - z.mean()) ** 2)
    np.testing.assert_allclose(
        result.params, [y.mean() - slope * z.mean(), slope], rtol=1e-12
    )
    np.testing.assert_allclose(x.T @ result.resid, [0, 0], atol=1e-9)
    metrics = model_metrics(y, result.fittedvalues)
    assert metrics["r_squared"] == pytest.approx(result.rsquared)
    assert metrics["adjusted_r_squared"] == pytest.approx(result.rsquared_adj)
    assert metrics["r_squared"] == pytest.approx(stats.pearsonr(z, y).statistic ** 2)
    assert metrics["mae"] == pytest.approx(np.abs(result.resid).mean())
    assert metrics["rmse"] == pytest.approx(np.sqrt(np.mean(result.resid**2)))
    assert metrics["residual_se"] == pytest.approx(np.sqrt(result.mse_resid))
    pd.testing.assert_frame_equal(frame, original)


def test_design_and_metric_errors_and_log_contrasts():
    for values, model in [
        ([], "Log GDP"),
        ([0, 1], "Log GDP"),
        ([1, np.inf], "Linear GDP"),
        ([1, 2], "Unknown"),
    ]:
        with pytest.raises(ValueError):
            design_matrix(values, model)
    for y, fitted in [
        ([1, 1, 1], [1, 2, 3]),
        ([1, 2], [1, 2]),
        ([1, 2, 3], [1, 2]),
        ([1, np.nan, 3], [1, 2, 3]),
    ]:
        with pytest.raises(ValueError):
            model_metrics(y, fitted)
    contrasts = log_model_contrasts(4)
    assert contrasts["doubling"] == pytest.approx(4 * (np.log(20000) - np.log(10000)))
    assert contrasts["ten_percent"] == pytest.approx(
        4 * (np.log(11000) - np.log(10000))
    )


def test_hc3_and_influence_manual_against_library():
    frame = fixture_cross()
    fits = fit_models(frame)
    coefficients = coefficient_table(fits)
    assert len(coefficients) == 4
    for model, result in fits.items():
        table = influence_table(frame, result, model)
        design = result.model.exog
        pinv = np.linalg.pinv(design)
        leverage = np.sum(design * pinv.T, axis=1)
        cook = result.resid**2 / (2 * result.mse_resid) * leverage / (1 - leverage) ** 2
        np.testing.assert_allclose(table.leverage, leverage)
        np.testing.assert_allclose(table.cooks_distance, cook)
        np.testing.assert_allclose(
            table.studentized_internal,
            result.resid / np.sqrt(result.mse_resid * (1 - leverage)),
        )
        hc3 = (pinv * (result.resid / (1 - leverage)) ** 2) @ pinv.T
        robust = result.get_robustcov_results(cov_type="HC3", use_t=True)
        np.testing.assert_allclose(robust.cov_params(), hc3, rtol=1e-12)
        with pytest.raises(ValueError, match="order"):
            influence_table(frame.iloc[::-1], result, model)


def test_deterministic_balanced_folds_invariant_to_row_order():
    frame = fixture_cross()
    folds = deterministic_folds(frame.country_code)
    pd.testing.assert_frame_equal(
        folds, deterministic_folds(frame.country_code.iloc[::-1])
    )
    assert folds.groupby("fold").size().tolist() == [2] * 5
    assert set(folds.country_code) == set(frame.country_code)
    assert not folds.country_code.duplicated().any()
    for codes in [["a", "a", "b", "c", "d"], ["a", None, "b", "c", "d"], ["a"]]:
        with pytest.raises(ValueError):
            deterministic_folds(codes)


def test_cv_shared_folds_no_leakage_and_complete_oof_predictions():
    frame = fixture_cross()
    rows, predictions, summary = cross_validate(frame)
    assert len(rows) == 10 and predictions[list(MODEL_NAMES)].notna().all().all()
    for fold in range(1, 6):
        targets = predictions.loc[predictions.fold.eq(fold), "country_code"]
        train = frame.loc[~frame.country_code.isin(targets)]
        test = frame.set_index("country_code").loc[targets]
        assert not set(train.country_code) & set(targets)
        assert set(rows.loc[rows.fold.eq(fold), "n_test"]) == {2}
        for model in MODEL_NAMES:
            independent = sm.OLS(
                train.life_expectancy, design_matrix(train.gdp_per_capita_ppp, model)
            ).fit()
            np.testing.assert_allclose(
                predictions.loc[predictions.fold.eq(fold), model],
                independent.predict(design_matrix(test.gdp_per_capita_ppp, model)),
            )
    changed = frame.copy()
    changed.loc[
        changed.country_code.isin(
            predictions.loc[predictions.fold.eq(1), "country_code"]
        ),
        "life_expectancy",
    ] += 100
    _, changed_predictions, _ = cross_validate(changed)
    np.testing.assert_allclose(
        predictions.loc[predictions.fold.eq(1), list(MODEL_NAMES)],
        changed_predictions.loc[changed_predictions.fold.eq(1), list(MODEL_NAMES)],
    )
    for row in summary.itertuples():
        error = predictions.life_expectancy - predictions[row.model]
        assert row.cv_rmse == pytest.approx(np.sqrt(np.mean(error**2)))
        assert row.cv_mae == pytest.approx(np.mean(abs(error)))


def test_historical_membership_and_bulgaria_leave_one_out():
    frame = fixture_cross()
    panel = pd.concat(
        [frame.assign(year=year) for year in [2000, 2010, 2023]], ignore_index=True
    )
    panel = panel.loc[~(panel.year.eq(2000) & panel.country_code.eq("C09"))]
    common, coverage = historical_common(panel.sample(frac=1, random_state=3))
    assert coverage.common_n.tolist() == [9, 9, 9]
    assert common.groupby("year").country_code.apply(set).iloc[0] == set(
        frame.country_code
    ) - {"C09"}
    for model in MODEL_NAMES:
        result = leave_one_out_prediction(frame, model)
        expected = fit_models(frame.loc[~frame.country_code.eq("BGR")])[model].predict(
            design_matrix([1000], model)
        )[0]
        assert result["n_train"] == 9 and result["predicted"] == pytest.approx(expected)
        assert result["outside_training_range"]
    with pytest.raises(ValueError):
        historical_common(pd.concat([panel, panel.iloc[[0]]]))
    with pytest.raises(ValueError):
        leave_one_out_prediction(frame, "Log GDP", "NONE")
    regional = region_validation(frame)
    assert len(regional) == 4 and regional.extrapolated_n.sum() == 20


def test_frozen_inputs_and_sensitivity_sample_isolation():
    root = Path(__file__).resolve().parents[1]
    paths = [p for p in (root / "data").rglob("*") if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    tables = verify_analytical_snapshot()
    originals = {k: v.copy(deep=True) for k, v in tables.items()}
    alternatives = sensitivity_samples(
        tables["cross_section"], tables["panel"], tables["audit"]
    )
    for name, (cross, _) in alternatives.items():
        fits = fit_models(cross, allow_unresolved="FRA/PSE" in name)
        assert all(result.nobs == len(cross) for result in fits.values())
        cross.iloc[0, cross.columns.get_loc("life_expectancy")] = -1
    for name in tables:
        pd.testing.assert_frame_equal(tables[name], originals[name])
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
