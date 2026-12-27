import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from service import app as app_module
from service.data import DEFAULT_EXTRACT, SERVICES, total_usage
from service.train import LABELS, assign

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def open_api(monkeypatch):
    """A key in the developer's shell must not change the results."""
    monkeypatch.delenv("API_KEY", raising=False)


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


@pytest.mark.parametrize("body", ['{"ES": NaN}', '{"ES": 1e400}', '{"personalid": "Ann"}', "[]", "x"])
def test_refusals_do_not_crash_or_repeat_the_input(body):
    answer = client.post("/predict", content=body, headers={"content-type": "application/json"})
    assert answer.status_code == 422
    assert all(set(error) == {"type", "loc", "msg"} for error in answer.json()["detail"])
    assert "Ann" not in answer.text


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


def test_api_key_guards_everything_but_health_and_docs(monkeypatch):
    monkeypatch.setenv("API_KEY", "clé")
    for path in ("/health", "/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 200
    for headers in ({}, {"X-API-Key": "wrong"}, {"X-API-Key": ""}):
        assert client.get("/model", headers=headers).status_code == 401
        assert client.get("/live/phoenix/exits", headers=headers).status_code == 401
        # The key is checked before the body is read.
        refused = client.post("/predict", content="not json", headers=headers)
        assert (refused.status_code, refused.json()) == (
            401, {"detail": "Missing or wrong X-API-Key header"})
    right = {"X-API-Key": "clé".encode()}
    assert client.get("/model", headers=right).status_code == 200
    assert client.post("/predict", json={"ES": 1}, headers=right).status_code == 200


@pytest.mark.parametrize("key, warnings", [(None, 1), ("", 1), ("secret", 0)])
def test_open_api_warns_once_at_startup(monkeypatch, caplog, key, warnings):
    monkeypatch.delenv("API_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("API_KEY", key)
    with TestClient(app_module.app) as running:
        assert running.get("/model").status_code == (401 if key else 200)
    assert sum("API_KEY is not set" in r.message for r in caplog.records) == warnings
