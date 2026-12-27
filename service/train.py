"""Recompute the usage clusters: python -m service.train

Set HMIS_EXTRACT to a path or URL to use a newer extract with the same columns.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import jenkspy
import numpy as np
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score

from .data import DEFAULT_EXTRACT, MIN_PEOPLE, extract_source, total_usage

ARTIFACT = Path(__file__).parent / "artifacts" / "model.json"
LABELS = ["Very Low Use", "Low Use", "Medium Use", "High Use", "Very High Use"]


def assign(totals, breaks):
    """Cluster index per total. Totals beyond the training range join the end clusters."""
    return np.searchsorted(breaks, totals, side="left")


def fit(totals):
    # jenkspy also returns the lowest and highest total, which no assignment needs.
    breaks = [float(b) for b in jenkspy.jenks_breaks(totals, n_classes=len(LABELS))[1:-1]]
    clusters = assign(totals, breaks)
    sizes = [int((clusters == i).sum()) for i in range(len(LABELS))]
    withhold = min(sizes) < MIN_PEOPLE
    column = np.asarray(totals).reshape(-1, 1)
    return {
        "breaks": breaks,
        "clusters": [
            {"label": label, "above": None if i == 0 else breaks[i - 1],
             "up_to": None if i == len(LABELS) - 1 else breaks[i],
             "people": None if size < MIN_PEOPLE else size}
            for i, (label, size) in enumerate(zip(LABELS, sizes))],
        # The total would reveal a size that is withheld above.
        "people": None if withhold else len(totals),
        "metrics": {
            "silhouette": round(float(silhouette_score(column, clusters)), 4),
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
    }
    ARTIFACT.write_text(json.dumps(artifact, indent=2) + "\n")
    print(json.dumps(artifact, indent=2))


if __name__ == "__main__":
    main()
