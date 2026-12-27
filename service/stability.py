"""Check how far the clusters depend on chance and on bed nights: python -m service.stability

Uses the same extract as training. Prints shares and break points, never people.
"""
import json

import numpy as np
from sklearn.metrics import silhouette_score

from .data import extract_source, usage_counts
from .train import LABELS, assign

RESAMPLES = 1000


def breaks_of(totals, n_classes=len(LABELS)):
    """The interior breaks of jenkspy.jenks_breaks, from the distinct totals.

    jenkspy handles every person separately and takes about two seconds per fit. Few totals
    are distinct, so weighting them gives the same optimum in milliseconds.
    """
    values, people = np.unique(np.asarray(totals, float), return_counts=True)
    n = len(values)
    weight, first, second = (
        np.r_[0, np.cumsum(people * values ** power)] for power in (0, 1, 2))
    start, end = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    # Squared deviations within one class that runs from start to end.
    inside = np.maximum(weight[end + 1] - weight[start], 1)
    cost = second[end + 1] - second[start] - (first[end + 1] - first[start]) ** 2 / inside
    cost[start > end] = np.inf
    best, starts = cost[0], []
    for _ in range(n_classes - 1):
        options = np.r_[np.inf, best[:-1]][:, None] + cost
        starts.append(options.argmin(axis=0))
        best = options.min(axis=0)
    breaks, last = [], n - 1
    for begin in reversed(starts):
        last = begin[last] - 1
        breaks.insert(0, float(values[last]))
    return breaks


def report(counts, resamples=RESAMPLES):
    totals = counts.sum(axis=1).to_numpy()
    breaks = breaks_of(totals)
    clusters = assign(totals, breaks)
    random = np.random.default_rng(0)
    samples = np.array([breaks_of(random.choice(totals, len(totals))) for _ in range(resamples)])
    low, high = np.percentile(samples, [2.5, 97.5], axis=0)
    moved = [float((assign(totals, sample) != clusters).mean()) for sample in samples]
    unsure = ((totals[:, None] > low) & (totals[:, None] <= high)).any(axis=1)

    nights = counts["ESNights"].to_numpy()
    services = totals - nights
    column = totals.reshape(-1, 1)
    return {
        "breaks": breaks,
        "break_intervals_95": [[float(a), float(b)] for a, b in zip(low, high)],
        "share_changing_cluster": {
            "mean": round(float(np.mean(moved)), 4), "highest": round(max(moved), 4)},
        "share_inside_an_interval": {
            label: round(float(unsure[clusters == i].mean()), 3)
            for i, label in enumerate(LABELS)},
        "silhouette_by_number_of_clusters": {
            k: round(float(silhouette_score(column, assign(totals, breaks_of(totals, k)))), 4)
            for k in range(2, 8)},
        "bed_nights_share_of_usage": round(float(nights.sum() / totals.sum()), 3),
        "share_of_people_without_bed_nights": round(float((nights == 0).mean()), 3),
        "same_cluster_without_counting_bed_nights": round(float(
            (assign(services, breaks_of(services)) == clusters).mean()), 3),
    }


if __name__ == "__main__":
    print(json.dumps(report(usage_counts(extract_source())), indent=2))
