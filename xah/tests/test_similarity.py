from typing import ClassVar

import pytest

from xah.toolsets.fs.similarity import SimilarityValidator


class Checker(SimilarityValidator):
    MESSAGE: ClassVar[str] = "similar at {similarity}%"


LONG = "alpha " * 60
NEAR = LONG[:-1] + "b"
UNRELATED = "beta " * 60


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("a", "a", 100),
        ("", "", 100),
        ("abc", "xyz", 0),
    ],
)
def test_similarity_scores_identical_and_unrelated_text(before, after, expected):
    assert Checker.score(before, after) == expected


def test_warning_reports_similarity_for_long_near_identical_text():
    assert Checker().similarity_warnings(LONG, NEAR) == ["similar at 100%"]


def test_no_warning_below_the_length_floor():
    assert Checker().similarity_warnings("short", "shorter") == []


def test_no_warning_below_the_similarity_floor():
    assert Checker().similarity_warnings(LONG, UNRELATED) == []
