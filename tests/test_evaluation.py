import pytest
from lifestyle_intelligence.evaluate import evaluate, score


def test_paired_ranking_with_missing_results():
    row = {
        "id": "osu",
        "segment": "food",
        "grades": {"a": 3, "b": 0, "c": 2},
        "engine": ["a", "c"],
        "qloo": [],
    }
    report = evaluate([row])
    assert report["all"] == report["food"]
    assert report["all"]["paired_95pct"] == [1, 1]
    assert report["all"]["engine"] == dict(
        ndcg10=1, recall10=1, precision5=0.4, mrr10=1, zero_results=0
    )
    assert report["all"]["qloo"]["zero_results"] == 1
    assert score(row["grades"], ["b", "a"])["mrr10"] == 0.5
    with pytest.raises(ValueError):
        evaluate([row, row])


@pytest.mark.parametrize("bad", [["a", "a"], ["u"]])
def test_invalid_rankings_are_rejected(bad):
    with pytest.raises(ValueError):
        score({"a": 2}, bad)
