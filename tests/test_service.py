import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from service import app as app_module
from service.data import DEFAULT_EXTRACT, SERVICES, total_usage
from service.train import LABELS, assign

client = TestClient(app_module.app)


def test_clusters_match_the_original_output():
    totals = total_usage(DEFAULT_EXTRACT)
    original = pd.read_csv(DEFAULT_EXTRACT.parent / "df_no_personal_id_clustered.csv")
    assert totals.tolist() == original["TotalUsage"].tolist()
    mine = [LABELS[i] for i in assign(totals, app_module.MODEL["breaks"])]
    assert mine == original["Usage Cluster"].tolist()


def test_extract_with_missing_columns_is_refused(tmp_path):
    path = tmp_path / "extract.csv"
    path.write_text("personalid,projecttype_1_count\n1,2\n")
    with pytest.raises(ValueError, match="missing columns"):
        total_usage(path)


def test_predict_sums_every_service():
    fields = list(SERVICES.values())
    body = client.post("/predict", json={name: 1 for name in fields}).json()
    assert body == {"total_usage": 12, "cluster": "Very Low Use"}


def test_predict_beyond_the_training_range():
    assert client.post("/predict", json={"ESNights": 90000}).json()["cluster"] == "Very High Use"


@pytest.mark.parametrize("payload", [{"ES": -1}, {"personalid": 342}])
def test_predict_rejects_bad_input(payload):
    assert client.post("/predict", json=payload).status_code == 422


def test_live_data_is_cached_and_failures_are_reported(monkeypatch):
    app_module._cache.clear()
    calls = []
    monkeypatch.setattr(app_module, "phoenix", lambda d: calls.append(d) or [{"COUNT": 1}])
    for _ in range(2):
        assert client.get("/live/phoenix/exits").json()["rows"] == [{"COUNT": 1}]
    assert calls == ["exits"]

    def down(_):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(app_module, "phoenix", down)
    assert client.get("/live/phoenix/outcomes").status_code == 502
    assert client.get("/live/phoenix/other").status_code == 422
