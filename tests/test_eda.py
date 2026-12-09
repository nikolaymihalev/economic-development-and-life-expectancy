"""Validate descriptive conventions and selection with small synthetic fixtures."""

import hashlib
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests
from scipy import stats

from scripts.eda import (
    INCOME_MARKERS,
    INCOME_PALETTE,
    descriptive_statistics,
    histogram_edges,
    income_composition,
    matched_endpoints,
    midrank_percentile,
    tukey_fences,
)
from scripts.merge_report import verify_analytical_snapshot


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        Mock(
            side_effect=AssertionError("Network forbidden in descriptive tests"),
        ),
    )


def test_descriptive_conventions_against_independent_formulas():
    values = np.array([0.0, 10.0, 20.0, 40.0])
    frame = pd.DataFrame({"value": [*values, np.nan]})
    original = frame.copy(deep=True)
    result = descriptive_statistics(frame, ["value"]).loc["value"]
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    assert result["count"] == 4
    assert result["missing"] == 1
    assert result["mean"] == pytest.approx(mean)
    assert result.sample_variance == pytest.approx(variance)
    assert result.sample_std == pytest.approx(variance**0.5)
    assert result.sample_variance != pytest.approx(np.var(values))
    assert result.q1 == 7.5
    assert result.q3 == 25.0
    assert result.iqr == 17.5
    assert result.skewness == pytest.approx(stats.skew(values, bias=False))
    assert result.excess_kurtosis == pytest.approx(
        stats.kurtosis(values, fisher=True, bias=False)
    )
    pd.testing.assert_frame_equal(frame, original)


def test_empty_constant_and_small_samples_are_explicit():
    empty = descriptive_statistics(pd.DataFrame({"x": [np.nan]}), ["x"]).loc["x"]
    assert empty["count"] == 0 and empty["missing"] == 1
    assert pd.isna(empty["mean"]) and pd.isna(empty.sample_variance)
    constant = descriptive_statistics(pd.DataFrame({"x": [4.0] * 5}), ["x"]).loc["x"]
    assert constant.sample_variance == 0 and constant.iqr == 0
    assert pd.isna(constant.skewness) and pd.isna(constant.excess_kurtosis)
    singleton = descriptive_statistics(pd.DataFrame({"x": [4.0]}), ["x"]).loc["x"]
    assert pd.isna(singleton.sample_variance) and pd.isna(singleton.sample_std)


def test_nonfinite_data_are_not_silently_removed():
    with pytest.raises(ValueError, match="nonfinite"):
        descriptive_statistics(pd.DataFrame({"x": [1.0, np.inf]}), ["x"])


def test_tukey_fences_with_linear_quartiles_and_missing_data():
    result = tukey_fences(pd.Series([0, 10, 20, 40, np.nan]))
    assert result.to_dict() == {
        "q1": 7.5,
        "q3": 25.0,
        "iqr": 17.5,
        "lower_fence": -18.75,
        "upper_fence": 51.25,
    }
    assert tukey_fences(pd.Series([], dtype=float)).isna().all()
    constant = tukey_fences(pd.Series([3.0] * 4))
    assert constant.lower_fence == constant.upper_fence == 3


def test_histogram_rule_and_boundary_cases():
    values = pd.Series([0, 1, 2, 3, 5, 8, 13, np.nan])
    edges, rule = histogram_edges(values)
    np.testing.assert_array_equal(
        edges, np.histogram_bin_edges(values.dropna(), bins="fd")
    )
    assert rule == "Freedman-Diaconis"
    edges, rule = histogram_edges(pd.Series([0, 0, 0, 0, 0, 1]))
    assert "Sturges" in rule and edges[0] <= 0 and edges[-1] >= 1
    edges, rule = histogram_edges(pd.Series([7, 7, 7]))
    assert len(edges) == 2 and edges[0] < 7 < edges[1]
    with pytest.raises(ValueError, match="at least one"):
        histogram_edges(pd.Series([], dtype=float))


@pytest.fixture
def endpoint_panel():
    return pd.DataFrame(
        {
            "country_code": ["A", "B", "A", "C"],
            "country": ["Old name", "B", "New name", "C"],
            "year": [2000, 2000, 2023, 2023],
            "gdp_per_capita_ppp": [100.0, 50.0, 200.0, 300.0],
            "life_expectancy": [70.0, 60.0, 72.0, 80.0],
            "analysis_eligible": [True] * 4,
        }
    )


def test_matched_endpoints_use_codes_and_correct_denominators(endpoint_panel):
    original = endpoint_panel.copy(deep=True)
    pairs, counts = matched_endpoints(endpoint_panel)
    assert counts["start_economies"] == counts["end_economies"] == 2
    assert counts["matched_economies"] == 1
    assert counts["start_only_codes"] == ["B"]
    assert counts["end_only_codes"] == ["C"]
    assert pairs.country.tolist() == ["New name"]
    assert pairs.life_change.iloc[0] == 2
    assert pairs.gdp_change.iloc[0] == 100
    assert pairs.gdp_change_percent.iloc[0] == 100
    pd.testing.assert_frame_equal(endpoint_panel, original)


@pytest.mark.parametrize(
    "problem", ["duplicate", "missing_key", "ineligible", "zero_gdp"]
)
def test_invalid_endpoint_inputs_require_review(endpoint_panel, problem):
    if problem == "duplicate":
        endpoint_panel = pd.concat([endpoint_panel, endpoint_panel.iloc[[0]]])
    elif problem == "missing_key":
        endpoint_panel.loc[0, "country_code"] = None
    elif problem == "ineligible":
        endpoint_panel.loc[0, "analysis_eligible"] = False
    else:
        endpoint_panel.loc[0, "gdp_per_capita_ppp"] = 0
    with pytest.raises(ValueError):
        matched_endpoints(endpoint_panel)


def test_endpoint_selection_handles_an_empty_intersection(endpoint_panel):
    pairs, counts = matched_endpoints(
        endpoint_panel.loc[endpoint_panel.country_code.ne("A")]
    )
    assert pairs.empty and counts["matched_economies"] == 0
    with pytest.raises(ValueError, match="increasing"):
        matched_endpoints(endpoint_panel, 2023, 2000)


def test_empirical_percentiles_use_midpoints_for_ties():
    values = pd.Series([10, 20, 20, 40, np.nan])
    assert midrank_percentile(values, 20) == 50
    assert midrank_percentile(values, 10) == 12.5
    assert midrank_percentile(values, 40) == 87.5
    assert midrank_percentile(values, 0) == 0
    assert pd.isna(midrank_percentile(pd.Series([], dtype=float), 1))


def test_verified_real_snapshot_selection_sensitivity_and_preservation():
    root = Path(__file__).resolve().parents[1]
    paths = [p for p in (root / "data").rglob("*") if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    tables = verify_analytical_snapshot()
    audit, panel, cross = (tables[k] for k in ["audit", "panel", "cross_section"])
    pd.testing.assert_frame_equal(
        panel.loc[panel.year.eq(2023)].reset_index(drop=True),
        cross,
    )
    assert not cross.country_code.duplicated().any()
    assert cross.analysis_eligible.all()
    np.testing.assert_allclose(
        cross.log_gdp, np.log(cross.gdp_per_capita_ppp), rtol=1e-14
    )
    original = panel.copy(deep=True)
    annual = panel.groupby("year").agg(
        n=("country_code", "nunique"), life_n=("life_expectancy", "count")
    )
    assert annual.n.sum() == len(panel)
    assert annual.n.equals(annual.life_n)
    without_direct = panel.loc[~panel.life_expectancy_review_flag].copy()
    assert len(without_direct) + int(panel.life_expectancy_review_flag.sum()) == len(
        panel
    )
    alternatives = audit.loc[
        audit.year.eq(2023)
        & audit.country_code.isin(["FRA", "PSE"])
        & audit.primary_pair_complete
        & audit.geography_review_status.eq("Unresolved")
    ].copy()
    assert not alternatives.analysis_eligible.any()
    assert not alternatives.country_code.isin(cross.country_code).any()
    pairs, _ = matched_endpoints(panel)
    matched_codes = set(panel.loc[panel.year.eq(2000), "country_code"]) & set(
        cross.country_code
    )
    assert set(pairs.country_code) == matched_codes
    bulgaria = cross.loc[cross.country_code.eq("BGR")].iloc[0]
    expected = (
        100
        * (
            (cross.life_expectancy < bulgaria.life_expectancy).sum()
            + 0.5 * (cross.life_expectancy == bulgaria.life_expectancy).sum()
        )
        / len(cross)
    )
    assert (
        midrank_percentile(cross.life_expectancy, bulgaria.life_expectancy) == expected
    )
    assert bulgaria.income_group == "Upper-middle income"
    pd.testing.assert_frame_equal(panel, original)
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def test_composition_order_denominator_and_deterministic_inputs():
    sample = pd.DataFrame(
        {
            "country_code": ["A", "B", "C", "D"],
            "income_group": [
                "Upper-middle income",
                "Low income",
                "High income",
                "Upper-middle income",
            ],
            "analysis_eligible": [True] * 4,
        }
    )
    original = sample.copy(deep=True)
    result = income_composition(sample)
    assert result.index.tolist() == [
        "Low income",
        "Lower-middle income",
        "Upper-middle income",
        "High income",
    ]
    assert result.economies.tolist() == [1, 0, 2, 1]
    assert result.percent.tolist() == [25, 0, 50, 25]
    assert result.percent.sum() == 100
    pd.testing.assert_frame_equal(result, income_composition(sample.iloc[::-1]))
    pd.testing.assert_frame_equal(sample, original)
    assert list(INCOME_PALETTE) == list(INCOME_MARKERS) == result.index.tolist()
    assert len(set(INCOME_PALETTE.values())) == len(set(INCOME_MARKERS.values())) == 4


@pytest.mark.parametrize(
    "problem", ["empty", "duplicate", "missing", "unknown", "ineligible"]
)
def test_incomplete_composition_is_not_silently_renormalized(problem):
    sample = pd.DataFrame(
        {
            "country_code": ["A", "B"],
            "income_group": ["Low income", "High income"],
            "analysis_eligible": [True, True],
        }
    )
    if problem == "empty":
        sample = sample.iloc[:0]
    elif problem == "duplicate":
        sample.loc[1, "country_code"] = "A"
    elif problem == "missing":
        sample.loc[1, "income_group"] = None
    elif problem == "unknown":
        sample.loc[1, "income_group"] = "Unreviewed category"
    else:
        sample.loc[1, "analysis_eligible"] = False
    with pytest.raises(ValueError):
        income_composition(sample)


def test_composition_and_boxplot_inputs_match_verified_cross_section():
    from matplotlib.cbook import boxplot_stats

    cross = verify_analytical_snapshot()["cross_section"]
    original = cross.copy(deep=True)
    composition = income_composition(cross)
    assert composition.economies.sum() == len(cross)
    assert composition.percent.sum() == pytest.approx(100)
    for group, row in composition.iterrows():
        members = cross.loc[cross.income_group.eq(group)]
        assert row.economies == members.country_code.nunique()
        assert row.percent == pytest.approx(100 * len(members) / len(cross))
        actual = boxplot_stats(members.life_expectancy, whis=1.5)[0]
        quartiles = members.life_expectancy.quantile(
            [0.25, 0.5, 0.75], interpolation="linear"
        )
        np.testing.assert_allclose(
            [actual["q1"], actual["med"], actual["q3"]], quartiles
        )
        fences = tukey_fences(members.life_expectancy)
        inside = members.life_expectancy.between(fences.lower_fence, fences.upper_fence)
        assert actual["whislo"] == members.loc[inside, "life_expectancy"].min()
        assert actual["whishi"] == members.loc[inside, "life_expectancy"].max()
    pd.testing.assert_frame_equal(cross, original)
