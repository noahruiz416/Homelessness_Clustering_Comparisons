"""Recompute the usage clusters: python -m service.train

Set HMIS_EXTRACT to a path or URL to use a newer extract with the same columns.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import jenkspy
import numpy as np
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score

from .data import DEFAULT_EXTRACT, extract_source, total_usage

ARTIFACT = Path(__file__).parent / "artifacts" / "model.json"
LABELS = ["Very Low Use", "Low Use", "Medium Use", "High Use", "Very High Use"]


def assign(totals, breaks):
    """Cluster index per total. Totals beyond the training range join the end clusters."""
    return np.searchsorted(breaks[1:-1], totals, side="left")


def fit(totals):
    breaks = [float(b) for b in jenkspy.jenks_breaks(totals, n_classes=len(LABELS))]
    clusters = assign(totals, breaks)
    column = np.asarray(totals).reshape(-1, 1)
    return {
        "breaks": breaks,
        "clusters": [
            {"label": label, "above": None if i == 0 else breaks[i],
             "up_to": None if i == len(LABELS) - 1 else breaks[i + 1],
             "people": int((clusters == i).sum())}
            for i, label in enumerate(LABELS)],
        "metrics": {
            # A fixed sample, because the full pairwise distances need gigabytes.
            "silhouette": round(float(silhouette_score(
                column, clusters, sample_size=min(10000, len(column)), random_state=0)), 4),
            "davies_bouldin": round(float(davies_bouldin_score(column, clusters)), 4),
            "calinski_harabasz": round(float(calinski_harabasz_score(column, clusters)), 1),
        },
    }


def main():
    source = extract_source()
    totals = total_usage(source)
    artifact = fit(totals) | {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        # The path or URL of a private extract does not belong in a public API.
        "source": "bundled 2014-2018 extract" if source == str(DEFAULT_EXTRACT) else "HMIS_EXTRACT",
        "people": len(totals),
    }
    ARTIFACT.write_text(json.dumps(artifact, indent=2) + "\n")
    print(json.dumps(artifact, indent=2))


if __name__ == "__main__":
    main()
