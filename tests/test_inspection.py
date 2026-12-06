"""Ensure independent inspection retains nulls and excludes blank-code aggregates."""

import pandas as pd

from scripts.inspect_data import frame_summary, key_overlap


def test_key_overlap_counts_nonmissing_pairs_without_mutating_sources():
    gdp = pd.DataFrame(
        {
            "countryiso3code": ["BGR", "USA", "WLD", ""],
            "date": ["2023"] * 4,
            "value": [10, None, 20, 30],
        }
    )
    life = pd.DataFrame(
        {
            "Entity": ["Bulgaria", "United States", "World"],
            "Code": ["BGR", "USA", "OWID_WRL"],
            "Year": [2023] * 3,
            "Life expectancy at birth": [75, 78, 70],
        }
    )
    original = gdp.copy(deep=True)
    summary = key_overlap(gdp, life, {"WLD"})
    assert summary["potential_common_keys"] == 2
    assert summary["common_nonmissing_2023"] == 1
    pd.testing.assert_frame_equal(gdp, original)


def test_nulls_and_empty_strings_have_separate_counts():
    data = pd.DataFrame({"key": ["A", "B"], "value": [None, ""]})
    summary = frame_summary(data, ["key"])
    assert summary["missing"]["value"]["count"] == 1
    assert summary["missing"]["value"]["percent"] == 50
    assert summary["blank_strings"]["value"] == 1
