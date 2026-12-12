"""Paired, provider-blind judgments on ordered canonical venue IDs. No network access."""

import argparse
import json
from math import log2
from pathlib import Path
from random import Random
from statistics import fmean


def score(grades, ranked):
    if not isinstance(ranked, list) or any(not isinstance(k, str) or not k for k in ranked):
        raise ValueError("Expected a list of canonical IDs")
    if len(set(ranked)) != len(ranked):
        raise ValueError("Collapse duplicate canonical IDs before scoring")
    if any(k not in grades for k in ranked[:10]):
        raise ValueError("Pool and judge both providers' top ten results first")
    if any(type(g) is not int or not 0 <= g <= 3 for g in grades.values()):
        raise ValueError("Grades must be integers from 0 through 3")
    positives = sum(g >= 2 for g in grades.values())
    if not positives:
        raise ValueError("Use a separate abstention set for queries without a relevant venue")
    values = [grades[k] for k in ranked[:10]]

    def dcg(scores):
        return sum((2**g - 1) / log2(i + 2) for i, g in enumerate(scores))

    return {
        "ndcg10": dcg(values) / dcg(sorted(grades.values(), reverse=True)[:10]),
        "recall10": sum(g >= 2 for g in values) / positives,
        "precision5": sum(g >= 2 for g in values[:5]) / 5,
        "mrr10": next((1 / i for i, g in enumerate(values, 1) if g >= 2), 0.0),
        "zero_results": int(not ranked),
    }


def evaluate(rows):
    groups = {}
    seen = set()
    for row in rows:
        if not row["id"] or row["id"] in seen or not row["segment"] or row["segment"] == "all":
            raise ValueError("Use unique query IDs and non-empty segments other than 'all'")
        seen.add(row["id"])
        pair = {name: score(row["grades"], row[name]) for name in ("engine", "qloo")}
        for segment in ("all", row["segment"]):
            groups.setdefault(segment, []).append(pair)
    if not seen:
        raise ValueError("No judgments")
    result = {}
    for segment, pairs in groups.items():
        n = len(pairs)
        stats = {
            name: {metric: fmean(p[name][metric] for p in pairs) for metric in pairs[0][name]}
            for name in ("engine", "qloo")
        }
        deltas = [p["engine"]["ndcg10"] - p["qloo"]["ndcg10"] for p in pairs]
        rng = Random(47)
        samples = sorted(fmean(rng.choices(deltas, k=n)) for _ in range(2000))
        result[segment] = {
            "queries": n,
            **stats,
            "delta_ndcg10": fmean(deltas),
            "paired_95pct": [samples[49], samples[1949]],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("judgments", type=Path)
    args = parser.parse_args()
    with args.judgments.open(encoding="utf-8") as f:
        print(json.dumps(evaluate(json.loads(line) for line in f if line.strip()), indent=2))


if __name__ == "__main__":
    main()
