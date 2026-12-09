"""Layanan Integrasi JelajahLokal: menggabungkan JelajahLokal + KotaSiaga (Smart City) + DonorKita (Health).

Dijalankan di luar STB (laptop, VM, atau hosting). Aplikasi mobile memanggil layanan ini, bukan
KotaSiaga atau DonorKita langsung, sehingga API key kelompok lain tetap di sisi server.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import sources
from .upstream import UpstreamError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
app = FastAPI(title="JelajahLokal Layanan Integrasi", version="1.0.0",
              description="Ringkasan perjalanan: destinasi + risiko dan rute aman (KotaSiaga) + kegiatan donor darah (DonorKita).")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])
router = APIRouter(prefix="/api")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"error": {"code": code, "message": message, "request_id": uuid.uuid4().hex}})


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException):
    code = {404: "not_found", 422: "validation_error", 503: "upstream_unavailable"}.get(exc.status_code, "error")
    return _err(exc.status_code, code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError):
    return _err(422, "validation_error", "Parameter tidak valid: " + "; ".join(
        f"{'.'.join(str(p) for p in e['loc'][1:])} {e['msg']}" for e in exc.errors()))


def _section(fn, *args, label: str):
    """Jalankan satu sumber. Gagal => bagian tidak tersedia, bukan seluruh respons gagal."""
    try:
        return {"available": True, **fn(*args)}
    except UpstreamError as exc:
        return {"available": False, "stale": False, "message": f"{label} tidak tersedia: {exc.message}"}


def _city(lat: float, lon: float, radius_m: int) -> dict:
    d, stale = sources.get_city_status(lat, lon, radius_m)
    return {"stale": stale, "source": "kotasiaga", "data": {
        "risk_level": d["risk_level"], "cell_id": d.get("cell_id"), "weather": d.get("weather"),
        "active_reports": d.get("active_reports"), "disaster_signals": d.get("disaster_signals")}}


def _route(origin: tuple, dest: tuple) -> dict:
    d, stale = sources.get_safe_route(origin, dest)
    return {"stale": stale, "source": "kotasiaga", "data": d}


def _donations(lat: float, lon: float, radius_m: int) -> dict:
    items, stale, source = sources.get_donation_events(lat, lon, radius_m)
    return {"stale": stale, "source": f"donorkita:{source}", "data": items, "total": len(items)}


@router.get("/health", summary="Cek layanan hidup")
def health():
    return {"status": "ok", "service": "integration", "version": app.version}


@app.get("/health", include_in_schema=False)
def health_root():
    return {"status": "ok", "service": "integration", "version": app.version}


@router.get("/nearby/{destination_id}", summary="Kegiatan donor di sekitar destinasi (dipakai aplikasi mobile)")
def nearby(destination_id: int = Path(ge=1, le=2_147_483_647)):
    """Kontrak yang sudah dipakai aplikasi mobile: {data: [kegiatan], meta: {source, stale, updated_at, total}}."""
    try:
        dest, _ = sources.get_destination(str(destination_id))
    except UpstreamError as exc:
        if exc.status == 404:
            raise HTTPException(404, "Destinasi tidak ditemukan.")
        raise HTTPException(503, "Layanan JelajahLokal belum dapat diakses.")
    try:
        items, stale, source = sources.get_donation_events(dest["lat"], dest["lon"], 3000)
    except UpstreamError:
        raise HTTPException(503, "Layanan DonorKita belum dapat diakses.")
    return {"data": items, "meta": {"source": source, "stale": stale, "updated_at": _now(), "total": len(items)}}


@router.get("/trip-brief/{destination_id}", summary="Ringkasan perjalanan ke satu destinasi")
def trip_brief(destination_id: str,
               from_lat: Optional[float] = Query(default=None, ge=-90, le=90),
               from_lon: Optional[float] = Query(default=None, ge=-180, le=180),
               radius_m: int = Query(default=3000, ge=100, le=10000)):
    if (from_lat is None) != (from_lon is None):
        raise HTTPException(422, "from_lat dan from_lon harus diisi bersamaan")
    try:
        dest, dest_stale = sources.get_destination(destination_id)
    except UpstreamError as exc:
        if exc.status == 404:
            raise HTTPException(404, "Destinasi tidak ditemukan")
        raise HTTPException(503, exc.message)
    lat, lon = dest["lat"], dest["lon"]
    sections = {
        "city": _section(_city, lat, lon, radius_m, label="Status kota (KotaSiaga)"),
        "donation_events": _section(_donations, lat, lon, radius_m, label="Kegiatan donor (DonorKita)"),
    }
    if from_lat is not None:
        sections["safe_route"] = _section(_route, (from_lat, from_lon), (lat, lon), label="Rute aman (KotaSiaga)")
    stale = dest_stale or any(s.get("stale") for s in sections.values())
    mock = any(str(s.get("source", "")).endswith("mock") for s in sections.values())
    return {"data": {"destination": {k: dest.get(k) for k in ("id", "name", "category", "description", "lat", "lon",
                                                             "hidden_gem", "rating_avg", "review_count")},
                     **sections},
            "meta": {"updated_at": _now(), "source": "mock" if mock else "live", "stale": stale}}


@router.get("/donation-events", summary="Kegiatan donor darah di sekitar titik")
def donation_events(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
                    radius_m: int = Query(default=3000, ge=100, le=10000)):
    sec = _section(_donations, lat, lon, radius_m, label="Kegiatan donor (DonorKita)")
    if not sec["available"]:
        raise HTTPException(503, sec["message"])
    return {"data": sec["data"], "meta": {"updated_at": _now(), "stale": sec["stale"], "total": sec["total"],
                                          "source": "mock" if sec["source"].endswith("mock") else "live"}}


app.include_router(router)
