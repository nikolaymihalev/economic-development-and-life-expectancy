"""Check inference mathematics, invalid inputs and sample isolation."""

import hashlib
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests
from scipy import stats
from statsmodels.stats.oneway import anova_oneway

from scripts.eda import matched_endpoints
from scripts.hypothesis_testing import (
    INCOME_ORDER,
    anova_comparison,
    contingency_result,
    holm_adjust,
    income_samples,
    mean_interval,
    paired_test,
    principal_results,
    sensitivity_samples,
    welch_test,
)
from scripts.merge_report import verify_analytical_snapshot


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        Mock(side_effect=AssertionError("Network forbidden")),
    )


def test_mean_interval_matches_scipy_and_counts_missing():
    values = pd.Series([2, 4, 7, 9, np.nan])
    original = values.copy()
    result = mean_interval(values)
    expected = stats.t.interval(0.95, 3, loc=5.5, scale=stats.sem(values.dropna()))
    assert result["n"] == 4 and result["missing"] == 1 and result["df"] == 3
    assert result["mean"] == 5.5
    np.testing.assert_allclose([result["ci_low"], result["ci_high"]], expected)
    pd.testing.assert_series_equal(values, original)


@pytest.mark.parametrize(
    "values, message",
    [
        ([], "two"),
        ([np.nan], "two"),
        ([1], "two"),
        ([4, 4], "constant"),
        ([2, np.inf], "nonfinite"),
        ([2, -np.inf], "nonfinite"),
    ],
)
def test_invalid_mean_inputs_are_explicit(values, message):
    with pytest.raises(ValueError, match=message):
        mean_interval(values)


@pytest.mark.parametrize("alpha", [0, 1, -0.1, np.nan])
def test_invalid_interval_alpha(alpha):
    with pytest.raises(ValueError, match="alpha"):
        mean_interval([1, 2, 4], alpha)


def test_manual_welch_statistic_df_p_and_difference_interval():
    first, second = [2, 7, 8, 12, 14], [-1, 1, 2, 4]
    result = welch_test(first, second)
    library = stats.ttest_ind(first, second, equal_var=False)
    np.testing.assert_allclose(
        [result["statistic"], result["df"], result["p_raw"]],
        [library.statistic, library.df, library.pvalue],
        rtol=1e-12,
    )
    np.testing.assert_allclose(
        [result["ci_low"], result["ci_high"]], library.confidence_interval()
    )
    reversed_result = welch_test(second, first)
    assert reversed_result["statistic"] == pytest.approx(-result["statistic"])
    assert reversed_result["p_raw"] == pytest.approx(result["p_raw"])
    assert reversed_result["ci_low"] == pytest.approx(-result["ci_high"])


def test_classical_sums_of_squares_and_welch_anova():
    groups = {"a": [1, 2, 5], "b": [3, 8, 10, 14], "c": [2, 3, 5, 6, 8]}
    result = anova_comparison(groups)
    all_values = np.concatenate(list(groups.values()))
    total_ss = np.sum((all_values - all_values.mean()) ** 2)
    assert result["ss_between"] + result["ss_within"] == pytest.approx(total_ss)
    classic = stats.f_oneway(*groups.values())
    welch = anova_oneway(list(groups.values()), use_var="unequal")
    assert result["classical_f"] == pytest.approx(classic.statistic)
    assert result["classical_p"] == pytest.approx(classic.pvalue)
    assert result["classical_df_num"] == 2 and result["classical_df_den"] == 9
    assert result["statistic"] == pytest.approx(welch.statistic)
    assert result["p_raw"] == pytest.approx(welch.pvalue)
    assert 0 <= result["eta_squared"] <= 1


def synthetic_cross():
    return pd.DataFrame(
        [
            dict(
                country_code=f"C{j}{i}",
                year=2023,
                analysis_eligible=True,
                income_group=group,
                life_expectancy=float(60 + j * 4 + i),
                geography_review_status="Compatible",
                primary_pair_complete=True,
                life_expectancy_review_flag=False,
            )
            for j, group in enumerate(INCOME_ORDER)
            for i in range(3)
        ]
    )


def test_group_selection_order_missing_classification_and_isolation():
    cross = synthetic_cross()
    cross.loc[len(cross)] = ["NOG", 2023, True, None, 70, "Compatible", True, False]
    original = cross.copy(deep=True)
    result = income_samples(cross.sample(frac=1, random_state=5))
    assert tuple(result) == INCOME_ORDER
    assert [len(v) for v in result.values()] == [3] * 4
    result["Low income"].iloc[0] = 900
    pd.testing.assert_frame_equal(cross, original)


@pytest.mark.parametrize(
    "defect",
    ["duplicate", "year", "unknown", "ineligible", "missing", "nonfinite", "empty"],
)
def test_invalid_group_selection(defect):
    cross = synthetic_cross()
    if defect == "duplicate":
        cross = pd.concat([cross, cross.iloc[[0]]])
    elif defect == "year":
        cross.loc[0, "year"] = 2022
    elif defect == "unknown":
        cross.loc[0, "income_group"] = "Unknown"
    elif defect == "ineligible":
        cross.loc[0, "analysis_eligible"] = False
    elif defect == "missing":
        cross.loc[0, "life_expectancy"] = np.nan
    elif defect == "nonfinite":
        cross.loc[0, "life_expectancy"] = np.inf
    else:
        cross = cross.iloc[:0]
    with pytest.raises(ValueError):
        income_samples(cross)


def test_geography_exception_requires_code_status_and_complete_pair():
    cross = synthetic_cross()
    extra = cross.iloc[[0]].copy()
    extra.loc[:, "country_code"] = "FRA"
    extra.loc[:, "analysis_eligible"] = False
    extra.loc[:, "geography_review_status"] = "Unresolved"
    scenario = pd.concat([cross, extra], ignore_index=True)
    assert len(income_samples(scenario, allow_unresolved=True)["Low income"]) == 4
    for column, value in [
        ("country_code", "CHI"),
        ("geography_review_status", "Incompatible"),
        ("primary_pair_complete", False),
    ]:
        invalid = scenario.copy()
        invalid.loc[len(invalid) - 1, column] = value
        with pytest.raises(ValueError, match="ineligible"):
            income_samples(invalid, allow_unresolved=True)


def test_contingency_expected_chi_square_and_cramers_v():
    groups = {"a": [60] * 15 + [80] * 5, "b": [60] * 5 + [80] * 15}
    observed, expected, result = contingency_result(groups)
    np.testing.assert_array_equal(observed, [[15, 5], [5, 15]])
    np.testing.assert_array_equal(expected, [[10, 10], [10, 10]])
    library = stats.chi2_contingency(observed, correction=False)
    assert result["statistic"] == 10 and result["df"] == 1
    assert result["p_raw"] == pytest.approx(library.pvalue)
    assert result["cramers_v"] == 0.5


def test_contingency_zero_observation_valid_but_sparse_expectations_rejected():
    _, expected, result = contingency_result(
        {"a": [60] * 20, "b": [60] * 10 + [80] * 30}
    )
    assert expected.to_numpy().min() >= 5 and np.isfinite(result["p_raw"])
    with pytest.raises(ValueError, match="Expected"):
        contingency_result({"a": [60, 80], "b": [60, 80]})
    with pytest.raises(ValueError, match="margins"):
        contingency_result({"a": [60] * 20, "b": [65] * 20})


def test_code_matched_endpoints_and_paired_manual_calculation():
    panel = pd.DataFrame(
        [
            dict(
                country_code=code,
                country=code,
                year=year,
                analysis_eligible=True,
                gdp_per_capita_ppp=100,
                life_expectancy=value,
            )
            for code, start, end in [("AAA", 60, 63), ("BBB", 65, 70), ("CCC", 70, 71)]
            for year, value in [(2000, start), (2023, end)]
        ]
    ).sample(frac=1, random_state=4)
    pairs, coverage = matched_endpoints(panel)
    result = paired_test(pairs)
    library = stats.ttest_rel([63, 70, 71], [60, 65, 70])
    assert coverage["matched_economies"] == 3 and result["mean"] == 3
    assert result["df"] == 2
    assert result["statistic"] == pytest.approx(library.statistic)
    assert result["p_raw"] == pytest.approx(library.pvalue)
    np.testing.assert_allclose(
        [result["ci_low"], result["ci_high"]], library.confidence_interval()
    )
    invalid = pairs.copy()
    invalid.loc[0, "life_expectancy_end"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        paired_test(invalid)
    with pytest.raises(ValueError, match="unique"):
        paired_test(pd.concat([pairs, pairs.iloc[[0]]]))
    constant = pairs.copy()
    constant["life_expectancy_end"] = constant.life_expectancy_start + 2
    with pytest.raises(ValueError, match="constant"):
        paired_test(constant)


def test_holm_step_down_ties_order_and_monotonicity():
    p = np.array([0.04, 0.001, 0.03, 0.01])
    adjusted = holm_adjust(p)
    np.testing.assert_allclose(adjusted, [0.06, 0.004, 0.06, 0.03])
    np.testing.assert_allclose(holm_adjust([0.02, 0.02, 1, 0]), [0.06, 0.06, 1, 0])
    assert (adjusted >= p).all()
    assert holm_adjust([0.1])[0] == 0.1


@pytest.mark.parametrize("values", [[], [np.nan], [np.inf], [-0.1], [1.01], [[0.1]]])
def test_invalid_holm_family(values):
    with pytest.raises(ValueError):
        holm_adjust(values)


def test_snapshot_sensitivity_isolation_and_frozen_bytes():
    root = Path(__file__).resolve().parents[1]
    paths = [p for p in (root / "data").rglob("*") if p.is_file()]
    before_bytes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    tables = verify_analytical_snapshot()
    originals = {name: table.copy(deep=True) for name, table in tables.items()}
    scenarios = sensitivity_samples(
        tables["cross_section"], tables["panel"], tables["audit"]
    )
    pairs, _ = matched_endpoints(tables["panel"])
    source_cross, source_pairs = scenarios["Exclude direct source-review flags"]
    geo_cross, geo_pairs = scenarios["Admit unresolved FRA/PSE in 2023"]
    flagged_codes = set(
        tables["panel"].loc[
            tables["panel"].year.isin([2000, 2023])
            & tables["panel"].life_expectancy_review_flag,
            "country_code",
        ]
    )
    assert not set(source_pairs.country_code) & flagged_codes
    assert not source_cross.life_expectancy_review_flag.any()
    assert set(geo_cross.country_code) - set(tables["cross_section"].country_code) == {
        "FRA",
        "PSE",
    }
    pd.testing.assert_frame_equal(pairs, geo_pairs)
    repeated = principal_results(source_cross, source_pairs)
    assert len(repeated) == 4 and (repeated.p_holm >= repeated.p_raw).all()
    source_cross.iloc[0, source_cross.columns.get_loc("life_expectancy")] = -1
    for name in tables:
        pd.testing.assert_frame_equal(tables[name], originals[name])
    assert before_bytes == {
        p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
