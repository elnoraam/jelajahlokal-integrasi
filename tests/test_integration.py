import pytest
from fastapi.testclient import TestClient

from app import upstream
from app.config import settings
from app.main import app
from app.upstream import UpstreamError

client = TestClient(app)

DEST = {"data": {"id": "3", "name": "Curug Cimahi", "category": "nature", "description": "Air terjun",
                 "lat": -6.811, "lon": 107.556, "hidden_gem": True, "rating_avg": None, "review_count": 0},
        "meta": {"seq": 1, "source": "live", "stale": False}}
STATUS = {"data": {"cell_id": "c_1_2", "risk_level": "caution",
                   "weather": {"temperature_c": 22.0, "rain_mm_h": 3.1, "condition": "rain", "forecast_6h": []},
                   "active_reports": 1, "disaster_signals": 0},
          "meta": {"seq": 9, "source": "live", "stale": False}}
ROUTE = {"data": {"recommended_id": "r1", "routes": [
    {"id": "r1", "distance_m": 9000, "duration_s": 1200, "risk_penalty": 0.1, "max_risk_level": "safe",
     "geometry": {"type": "LineString", "coordinates": [[107.6, -6.9], [107.556, -6.811]]}, "reasons": ["rute terpendek"]},
    {"id": "r2", "distance_m": 11000, "duration_s": 1500, "risk_penalty": 0.4, "max_risk_level": "caution",
     "geometry": {"type": "LineString", "coordinates": []}, "reasons": []}]},
    "meta": {"seq": 9, "source": "live", "stale": False}}
EVENTS = {"data": [{"id": "evt_1", "name": "Donor Darah", "lat": -6.82, "lon": 107.56, "opens_at": "2026-12-12T02:00:00Z",
                    "closes_at": "2026-12-12T08:00:00Z", "slots_free": 10, "status": "open", "distance_m": 1200,
                    "internal_field": "dibuang"}],
          "meta": {"seq": 5, "source": "mock", "stale": False, "total": 1}}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    upstream.clear_cache()
    monkeypatch.setattr(settings, "donorkita_mock", False)
    monkeypatch.setattr(settings, "kotasiaga_key", "ks-key")
    monkeypatch.setattr(settings, "donorkita_key", "dk-key")
    calls = []

    def fake(service, method, url, *, params=None, json=None, headers=None):
        calls.append((service, method, url, headers))
        if fake.down and service in fake.down:
            raise UpstreamError(service, f"{service} tidak dapat dihubungi")
        if url.endswith("/destinations/3"):
            return DEST
        if url.endswith("/destinations/99"):
            raise UpstreamError(service, "HTTP 404", 404)
        if url.endswith("/status"):
            return STATUS
        if url.endswith("/routes/safe"):
            return ROUTE
        if url.endswith("/donation-events"):
            return EVENTS
        raise AssertionError(url)

    fake.down = set()
    fake.calls = calls
    monkeypatch.setattr(upstream, "call", fake)
    return fake


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["service"] == "integration"


def test_trip_brief_combines_three_sources(fresh):
    r = client.get("/api/trip-brief/3", params={"from_lat": -6.9, "from_lon": 107.6})
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["destination"]["name"] == "Curug Cimahi"
    assert d["city"]["data"]["risk_level"] == "caution"
    assert d["safe_route"]["data"]["recommended_id"] == "r1" and d["safe_route"]["data"]["alternatives_count"] == 2
    ev = d["donation_events"]["data"]
    assert ev[0]["id"] == "evt_1" and "internal_field" not in ev[0]
    # DonorKita sedang mock (meta.source=mock di EVENTS), jadi respons gabungan ikut ditandai mock
    assert r.json()["meta"]["source"] == "mock"
    assert d["donation_events"]["source"] == "donorkita:mock"
    services = {c[0] for c in fresh.calls}
    assert services == {"jelajahlokal", "kotasiaga", "donorkita"}
    # kunci dikirim lewat header X-API-Key ke masing-masing kelompok
    keys = {c[0]: c[3].get("X-API-Key") for c in fresh.calls if c[3]}
    assert keys == {"kotasiaga": "ks-key", "donorkita": "dk-key"}


def test_route_only_when_origin_given(fresh):
    d = client.get("/api/trip-brief/3").json()["data"]
    assert "safe_route" not in d
    assert not any(c[2].endswith("/routes/safe") for c in fresh.calls)


def test_origin_must_be_pair():
    r = client.get("/api/trip-brief/3", params={"from_lat": -6.9})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_unknown_destination_404():
    r = client.get("/api/trip-brief/99")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_one_source_down_does_not_break_response(fresh):
    fresh.down = {"donorkita"}
    r = client.get("/api/trip-brief/3")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["donation_events"]["available"] is False and "tidak tersedia" in d["donation_events"]["message"]
    assert d["city"]["available"] is True


def test_stale_cache_when_source_dies_after_success(fresh):
    assert client.get("/api/trip-brief/3").json()["meta"]["stale"] is False
    settings_ttl = settings.cache_ttl
    try:
        settings.cache_ttl = 0  # paksa cache dianggap kedaluwarsa
        fresh.down = {"kotasiaga", "donorkita", "jelajahlokal"}
        r = client.get("/api/trip-brief/3")
    finally:
        settings.cache_ttl = settings_ttl
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["stale"] is True
    assert body["data"]["city"]["stale"] is True and body["data"]["city"]["available"] is True


def test_core_down_without_cache_is_503(fresh):
    fresh.down = {"jelajahlokal"}
    r = client.get("/api/trip-brief/3")
    assert r.status_code == 503 and r.json()["error"]["code"] == "upstream_unavailable"


def test_donorkita_mock_mode(fresh, monkeypatch):
    monkeypatch.setattr(settings, "donorkita_mock", True)
    r = client.get("/api/donation-events", params={"lat": -6.9, "lon": 107.6})
    assert r.status_code == 200
    assert r.json()["meta"]["source"] == "mock" and len(r.json()["data"]) == 2
    assert not any(c[0] == "donorkita" for c in fresh.calls)


def test_invalid_risk_format_marks_city_unavailable(fresh, monkeypatch):
    bad = {"data": {"risk_level": "purple"}, "meta": {}}
    orig = upstream.call
    monkeypatch.setattr(upstream, "call", lambda s, m, u, **kw: bad if u.endswith("/status") else orig(s, m, u, **kw))
    d = client.get("/api/trip-brief/3").json()["data"]
    assert d["city"]["available"] is False


def test_nearby_matches_mobile_contract(fresh):
    r = client.get("/api/nearby/3")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"data", "meta"}
    assert body["data"][0]["id"] == "evt_1" and body["meta"]["total"] == 1
    assert {"source", "stale", "updated_at", "total"} <= set(body["meta"])
    event = body["data"][0]
    assert isinstance(event["id"], str) and event["id"]
    assert isinstance(event["name"], str) and event["name"]
    assert event["opens_at"] == "2026-12-12T02:00:00Z"
    assert type(event["slots_free"]) is int and event["slots_free"] == 10
    assert type(event["distance_m"]) in (int, float) and event["distance_m"] == 1200


def test_nearby_errors(fresh):
    assert client.get("/api/nearby/99").status_code == 404
    assert client.get("/api/nearby/0").status_code == 422
    fresh.down = {"donorkita"}
    r = client.get("/api/nearby/3")
    assert r.status_code == 503 and "DonorKita" in r.json()["error"]["message"]


def test_root_health_and_cors():
    assert client.get("/health").json()["status"] == "ok"
    r = client.get("/api/health", headers={"Origin": "http://localhost:8081"})
    assert r.headers.get("access-control-allow-origin") == "*"
