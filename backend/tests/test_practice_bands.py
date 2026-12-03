import pytest

from reading_metrics import ENGLISH_METHOD, reading_difficulty


@pytest.mark.parametrize(("band", "text"), [
    (1, "We took the train to the town by the sea. After lunch our teacher asked us to write a letter about our visit."),
    (2, "When the library extended its evening hours, students who worked during the day could finally attend the reading group."),
    (3, "The bus company compared different routes to see which one could carry the most people during the morning."),
    (4, "Although the initial observations appeared consistent with the proposed explanation, independent measurements revealed a discrepancy that the investigators could not readily explain."),
    (5, "The retrospective cohort analysis attributed substantial heterogeneity to unmeasured confounding, although the sensitivity estimates remained robust after stratification by socioeconomic status."),
])
def test_reference_passages_anchor_the_shelf_bands(band, text):
    level, details = reading_difficulty(text)
    assert level == band
    assert details["method"] == ENGLISH_METHOD
    assert 0 <= details["common_word_coverage"] <= 1
