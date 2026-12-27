import asyncio
import time
from types import SimpleNamespace

import httpx
import jenkspy
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from service import app as app_module
from service.data import DEFAULT_EXTRACT, PHOENIX_API, SERVICES, phoenix, total_usage
from service.stability import breaks_of
from service.train import LABELS, assign, fit

client = TestClient(app_module.app)
FULL_HEADER = ",".join(["personalid", *SERVICES])


@pytest.fixture(autouse=True)
def open_api(monkeypatch):
    """A key in the developer's shell must not change the results."""
    monkeypatch.delenv("API_KEY", raising=False)


def test_clusters_match_the_original_output():
    # Compared in pandas, so that a failure does not print anyone's totals.
    totals = total_usage(DEFAULT_EXTRACT)
    original = pd.read_csv(DEFAULT_EXTRACT.parent / "df_no_personal_id_clustered.csv")
    assert bool((totals == original["TotalUsage"]).all())
    mine = pd.Series([LABELS[i] for i in assign(totals, app_module.MODEL["breaks"])])
    assert bool((mine == original["Usage Cluster"]).all())
    # The API tells its users this.
    without_nights = original["ESNights"] == 0
    assert set(mine[without_nights]) == {"Very Low Use"}
    assert bool(((original["ES"] == 0) == without_nights).all())


def test_refit_reproduces_the_served_model():
    """In any row order, and with the scores of the 2022 model card."""
    totals = total_usage(DEFAULT_EXTRACT).sample(frac=1, random_state=1)
    refit = fit(totals)
    assert refit == {key: app_module.MODEL[key] for key in refit}
    assert refit["metrics"] == {
        "silhouette": 0.8495, "davies_bouldin": 0.462, "calinski_harabasz": 133475.1}


def test_small_clusters_are_withheld():
    # Invented totals: the last cluster has 10 people, the others 11 or more.
    totals = [1] * 50 + [100] * 20 + [200] * 20 + [300] * 11 + [400] * 10
    model = fit(totals)
    assert [c["people"] for c in model["clusters"]] == [50, 20, 20, 11, None]
    assert model["people"] is None
    # The highest total belongs to someone in the last cluster.
    assert model["breaks"] == [1, 100, 200, 300]


def test_quick_breaks_equal_jenkspy():
    totals = np.random.default_rng(0).geometric(0.05, 500)
    for k in (2, 5, 7):
        assert breaks_of(totals, k) == jenkspy.jenks_breaks(totals, n_classes=k)[1:-1]


@pytest.mark.parametrize("header, rows, message", [
    ("personalid,projecttype_1_count", ["1,2"], "missing columns"),
    (FULL_HEADER, ["1" + ",1" * 12, "1" + ",2" * 12], "one row per person"),
    (FULL_HEADER, ["1,-7" + ",1" * 11], "projecttype_1_bednights"),
    (FULL_HEADER, ["1,2.5" + ",1" * 11], "projecttype_1_bednights"),
    (FULL_HEADER, ["1,Ann" + ",1" * 11], "projecttype_1_bednights"),
])
def test_unusable_extracts_are_refused(tmp_path, header, rows, message):
    path = tmp_path / "extract.csv"
    path.write_text("\n".join([header, *rows]) + "\n")
    with pytest.raises(ValueError, match=message) as refusal:
        total_usage(path)
    assert not any(value in str(refusal.value) for value in ("-7", "2.5", "Ann"))


def test_predict_sums_every_service():
    fields = list(SERVICES.values())
    body = client.post("/predict", json={name: 1 for name in fields}).json()
    assert body == {"total_usage": 12, "bed_nights": 1, "service_counts": 11,
                    "cluster": "Very Low Use", "notes": []}


def test_predict_agrees_with_training(tmp_path):
    """Invented people on both sides of every break, through both code paths."""
    breaks = [int(b) for b in app_module.MODEL["breaks"]]
    for total in [1, 100000] + breaks + [b + 1 for b in breaks]:
        path = tmp_path / "extract.csv"
        row = dict.fromkeys(SERVICES, "") | {"projecttype_1_bednights": total}
        path.write_text(",".join(row) + "\n" + ",".join(map(str, row.values())) + "\n")
        trained = LABELS[assign(total_usage(path), app_module.MODEL["breaks"])[0]]
        assert client.post("/predict", json={"ESNights": total}).json()["cluster"] == trained


@pytest.mark.parametrize("payload, note", [
    ({"ESNights": 3, "ES": 1}, None),
    ({"Other": 3}, None),
    ({"ES": 1}, "missing ESNights"),
    ({"ESNights": 3}, "missing ESNights"),
    ({"ESNights": 1826, "ES": 1}, None),
    ({"ESNights": 1827, "ES": 1}, "more than the 1826 days"),
])
def test_predict_points_out_doubtful_input(payload, note):
    notes = client.post("/predict", json=payload).json()["notes"]
    assert len(notes) == (note is not None)
    assert note is None or note in notes[0]


@pytest.mark.parametrize("payload", [{"ES": -1}, {"personalid": 342}, {}, {"ES": 0}])
def test_predict_rejects_bad_input(payload):
    assert client.post("/predict", json=payload).status_code == 422


@pytest.mark.parametrize("body", ['{"ES": NaN}', '{"ES": 1e400}', '{"personalid": "Ann"}', "[]", "x"])
def test_refusals_do_not_crash_or_repeat_the_input(body):
    answer = client.post("/predict", content=body, headers={"content-type": "application/json"})
    assert answer.status_code == 422
    assert all(set(error) == {"type", "loc", "msg"} for error in answer.json()["detail"])
    assert "Ann" not in answer.text


@pytest.fixture
def phoenix_feed(monkeypatch):
    """Phoenix answers with one row until the test sets `down` to an error."""
    feed = SimpleNamespace(calls=0, down=None, now=1000.0)

    def fetch(_):
        feed.calls += 1
        if feed.down:
            raise feed.down
        return [{"COUNT": 100}]
    monkeypatch.setattr(app_module, "phoenix", fetch)
    monkeypatch.setattr(app_module.time, "monotonic", lambda: feed.now)
    monkeypatch.setattr(app_module, "_cache", {})
    monkeypatch.setattr(app_module, "_retry_at", {})
    return feed


def test_live_data_is_cached(phoenix_feed):
    for _ in range(2):
        body = client.get("/live/phoenix/exits").json()
        assert (body["rows"], body["stale"]) == ([{"COUNT": 100}], False)
    assert phoenix_feed.calls == 1
    assert client.get("/live/phoenix/other").status_code == 422


def test_live_data_without_any_copy_reports_the_failure(phoenix_feed):
    phoenix_feed.down = httpx.ConnectError("down")
    assert client.get("/live/phoenix/outcomes").status_code == 502
    # Phoenix can take 30 seconds to fail, so the next caller must not wait for it again.
    assert client.get("/live/phoenix/outcomes").status_code == 502
    assert phoenix_feed.calls == 1
    phoenix_feed.now += app_module.RETRY_SECONDS + 1
    phoenix_feed.down = None
    assert client.get("/live/phoenix/outcomes").status_code == 200


def test_live_data_falls_back_to_the_last_copy(phoenix_feed):
    first = client.get("/live/phoenix/exits").json()
    phoenix_feed.now += app_module.CACHE_SECONDS + 1
    phoenix_feed.down = httpx.ReadTimeout("slow")
    old = client.get("/live/phoenix/exits").json()
    assert old == first | {"stale": True}
    phoenix_feed.now += app_module.RETRY_SECONDS + 1
    phoenix_feed.down = None
    assert client.get("/live/phoenix/exits").json()["stale"] is False


def test_one_request_at_a_time_asks_a_slow_phoenix(phoenix_feed, monkeypatch):
    def slow(_):
        phoenix_feed.calls += 1
        time.sleep(0.3)
        raise httpx.ReadTimeout("slow")

    async def ask_together():
        # Locks belong to the event loop that first waits for them.
        monkeypatch.setattr(app_module, "_asking", {"exits": asyncio.Lock()})
        transport = httpx.ASGITransport(app=app_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            return await asyncio.gather(*(api.get("/live/phoenix/exits") for _ in range(5)))

    fetch = app_module.phoenix
    monkeypatch.setattr(app_module, "phoenix", slow)
    assert [r.status_code for r in asyncio.run(ask_together())] == [502] * 5
    assert phoenix_feed.calls == 1

    phoenix_feed.now += app_module.RETRY_SECONDS + 1
    monkeypatch.setattr(app_module, "phoenix", fetch)
    client.get("/live/phoenix/exits")
    phoenix_feed.now += app_module.CACHE_SECONDS + 1
    monkeypatch.setattr(app_module, "phoenix", slow)
    assert [r.json()["stale"] for r in asyncio.run(ask_together())] == [True] * 5
    assert phoenix_feed.calls == 3


@pytest.mark.parametrize("reply", [
    httpx.Response(200, json={"success": False, "result": None}),
    httpx.Response(200, json=[]),
    httpx.Response(200, json={"result": {"records": None}}),
    httpx.Response(200, json={"result": {"records": []}}),
    httpx.Response(200, json={"result": {"records": ["row"]}}),
    httpx.Response(200, text="<html>Maintenance</html>"),
    httpx.Response(503),
])
def test_unusable_phoenix_replies_are_reported(monkeypatch, reply):
    reply.request = httpx.Request("GET", PHOENIX_API)
    monkeypatch.setattr(httpx, "get", lambda *_, **__: reply)
    monkeypatch.setattr(app_module, "_cache", {})
    monkeypatch.setattr(app_module, "_retry_at", {})
    assert client.get("/live/phoenix/exits").status_code == 502


def test_small_program_counts_are_withheld(monkeypatch):
    # Invented figures.
    records = [
        {"_id": 1, "PROGRAM_TYPE": "A", "COUNT_CLIENTS_UNIQUE_ID": 200, "AVG_LOS": 5,
         "EXIT_POSITIVE": 10, "EXIT_TOTAL": 11, "DOE_COUNT": 0, "CONTACT_COUNT": None},
        {"_id": 2, "PROGRAM_TYPE": "B", "COUNT_CLIENTS_UNIQUE_ID": 4, "AVG_LOS": 40,
         "EXIT_POSITIVE": 0, "EXIT_TOTAL": 30, "DOE_COUNT": 0, "CONTACT_COUNT": None},
    ]
    reply = httpx.Response(200, json={"result": {"records": records}},
                           request=httpx.Request("GET", PHOENIX_API))
    monkeypatch.setattr(httpx, "get", lambda *_, **__: reply)
    large, small = phoenix("outcomes")
    assert large == {"PROGRAM_TYPE": "A", "COUNT_CLIENTS_UNIQUE_ID": 200, "AVG_LOS": 5,
                     "EXIT_POSITIVE": None, "EXIT_TOTAL": 11, "DOE_COUNT": 0, "CONTACT_COUNT": None}
    # Every figure about a small group describes the same few people.
    assert small == dict.fromkeys(large) | {"PROGRAM_TYPE": "B"}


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
    # The caller chooses the Host header, so it must not decide which route is open.
    assert client.get("/model", headers={"Host": "x/health?"}).status_code == 401
    right = {"X-API-Key": "clé".encode()}
    assert client.get("/model", headers=right).status_code == 200
    assert client.post("/predict", json={"ES": 1}, headers=right).status_code == 200


def test_open_paths_stay_open_behind_a_path_prefix(monkeypatch):
    monkeypatch.setenv("API_KEY", "secret")
    prefixed = TestClient(app_module.app, root_path="/api")
    assert prefixed.get("/api/health").status_code == 200
    for path in ("/api/model", "/model", "/api/health/model", "/apihealth"):
        assert prefixed.get(path).status_code == 401


@pytest.mark.parametrize("key, warnings", [(None, 1), ("", 1), ("secret", 0)])
def test_open_api_warns_once_at_startup(monkeypatch, caplog, key, warnings):
    monkeypatch.delenv("API_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("API_KEY", key)
    with TestClient(app_module.app) as running:
        assert running.get("/model").status_code == (401 if key else 200)
    assert sum("API_KEY is not set" in r.message for r in caplog.records) == warnings
