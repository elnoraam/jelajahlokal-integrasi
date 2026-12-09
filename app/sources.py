"""Adapter per sumber: KotaSiaga (Smart City), DonorKita (Health), dan core JelajahLokal.

Tiap fungsi mengembalikan data sudah divalidasi seperlunya. Kegagalan sumber dilempar sebagai
UpstreamError, lalu diubah menjadi bagian respons yang "tidak tersedia" oleh main.py.
"""
from datetime import datetime, timedelta, timezone

from .config import settings
from .upstream import UpstreamError, cached_call, call


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _data(payload, service: str):
    if not isinstance(payload, dict) or "data" not in payload:
        raise UpstreamError(service, f"format respons {service} tidak dikenali")
    return payload["data"]


# ---- JelajahLokal core (detail destinasi, publik) -------------------------------------------
def get_destination(destination_id: str) -> tuple[dict, bool]:
    payload, stale = cached_call("jelajahlokal", f"dest:{destination_id}", "GET",
                                 f"{settings.core_url}/destinations/{destination_id}")
    d = _data(payload, "jelajahlokal")
    if not isinstance(d, dict) or "lat" not in d or "lon" not in d:
        raise UpstreamError("jelajahlokal", "format destinasi dari core tidak dikenali")
    return d, stale


# ---- KotaSiaga (Smart City) -----------------------------------------------------------------
def _ks_headers() -> dict:
    return {"X-API-Key": settings.kotasiaga_key} if settings.kotasiaga_key else {}


def get_city_status(lat: float, lon: float, radius_m: int) -> tuple[dict, bool]:
    key = f"ks-status:{round(lat, 4)}:{round(lon, 4)}:{radius_m}"
    payload, stale = cached_call("kotasiaga", key, "GET", f"{settings.kotasiaga_url}/status",
                                 params={"lat": round(lat, 4), "lon": round(lon, 4), "radius_m": radius_m},
                                 headers=_ks_headers())
    d = _data(payload, "kotasiaga")
    if not isinstance(d, dict) or d.get("risk_level") not in ("safe", "caution", "danger"):
        raise UpstreamError("kotasiaga", "format status dari KotaSiaga tidak dikenali")
    stale = stale or (isinstance(payload.get("meta"), dict) and payload["meta"].get("stale") is True)
    return d, stale


def get_safe_route(origin: tuple[float, float], dest: tuple[float, float]) -> tuple[dict, bool]:
    body = {"origin": {"lat": origin[0], "lon": origin[1]}, "destination": {"lat": dest[0], "lon": dest[1]},
            "alternatives": 3}
    key = f"ks-route:{origin}:{dest}"
    # POST tetap di-cache per pasangan titik agar tahan gangguan (sama dengan perilaku KotaSiaga sendiri)
    payload, stale = cached_call("kotasiaga", key, "POST", f"{settings.kotasiaga_url}/routes/safe",
                                 json=body, headers=_ks_headers())
    d = _data(payload, "kotasiaga")
    routes = d.get("routes") if isinstance(d, dict) else None
    if not routes:
        raise UpstreamError("kotasiaga", "KotaSiaga tidak mengembalikan rute")
    rec = next((r for r in routes if r.get("id") == d.get("recommended_id")), routes[0])
    stale = stale or (isinstance(payload.get("meta"), dict) and payload["meta"].get("stale") is True)
    return {"recommended_id": rec.get("id"), "distance_m": rec.get("distance_m"),
            "duration_s": rec.get("duration_s"), "max_risk_level": rec.get("max_risk_level"),
            "reasons": rec.get("reasons", []), "geometry": rec.get("geometry"),
            "alternatives_count": len(routes)}, stale


# ---- DonorKita (Health) ---------------------------------------------------------------------
def _mock_donations(lat: float, lon: float) -> list[dict]:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return [
        {"id": "evt_mock_1", "name": "Donor Darah Kampus (contoh)", "organizer": "PMI Kota Bandung", "address": "Lokasi simulasi",
         "lat": round(lat + 0.01, 5), "lon": round(lon + 0.008, 5), "opens_at": _iso(now + timedelta(hours=2)),
         "closes_at": _iso(now + timedelta(hours=8)), "slots_free": 14, "status": "open", "distance_m": 1500},
        {"id": "evt_mock_2", "name": "Donor Darah Balai Warga (contoh)", "organizer": "UDD PMI", "address": "Lokasi simulasi",
         "lat": round(lat - 0.015, 5), "lon": round(lon - 0.01, 5), "opens_at": _iso(now + timedelta(days=1)),
         "closes_at": _iso(now + timedelta(days=1, hours=6)), "slots_free": 30, "status": "open",
         "distance_m": 2300},
    ]


def get_donation_events(lat: float, lon: float, radius_m: int) -> tuple[list, bool, str]:
    """Kembalikan (daftar kegiatan, stale, source). source = live atau mock."""
    if settings.donorkita_mock:
        return _mock_donations(lat, lon), False, "mock"
    headers = {"X-API-Key": settings.donorkita_key} if settings.donorkita_key else {}
    key = f"dk-events:{round(lat, 4)}:{round(lon, 4)}:{radius_m}"
    payload, stale = cached_call("donorkita", key, "GET", f"{settings.donorkita_url}/donation-events",
                                 params={"lat": round(lat, 4), "lon": round(lon, 4), "radius_m": radius_m,
                                         "limit": 10}, headers=headers)
    items = _data(payload, "donorkita")
    if not isinstance(items, list):
        raise UpstreamError("donorkita", "format kegiatan donor tidak dikenali")
    meta = payload.get("meta") if isinstance(payload, dict) else None
    stale = stale or (isinstance(meta, dict) and meta.get("stale") is True)
    source = meta.get("source", "live") if isinstance(meta, dict) else "live"
    keep = ("id", "name", "organizer", "address", "lat", "lon", "opens_at", "closes_at", "slots_free",
            "status", "needed_blood_types", "distance_m")
    return [{k: e.get(k) for k in keep if k in e} for e in items], stale, source
