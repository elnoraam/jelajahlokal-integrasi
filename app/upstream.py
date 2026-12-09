"""Satu pintu untuk semua panggilan ke layanan lain: timeout, cache, fallback data basi, dan log xcall.

Log xcall dipakai sebagai bukti panggilan antar-grup (README bagian Bukti).
"""
import logging
import time
from typing import Any, Optional

import httpx

from .config import settings

log = logging.getLogger("integration")
_cache: dict[str, tuple[float, Any]] = {}


class UpstreamError(Exception):
    def __init__(self, service: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.service, self.message, self.status = service, message, status


def call(service: str, method: str, url: str, *, params: Optional[dict] = None, json: Any = None,
         headers: Optional[dict] = None) -> Any:
    """Panggil layanan lain. Mengembalikan JSON, atau melempar UpstreamError."""
    started = time.time()
    status = 0
    try:
        resp = httpx.request(method, url, params=params, json=json, headers=headers, timeout=settings.timeout)
        status = resp.status_code
        if status >= 400:
            raise UpstreamError(service, f"{service} menjawab HTTP {status}", status)
        return resp.json()
    except UpstreamError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise UpstreamError(service, f"{service} tidak dapat dihubungi: {type(exc).__name__}") from exc
    finally:
        path = url.split("//", 1)[-1].split("/", 1)[-1]
        log.info("xcall service=%s path=/%s status=%s ms=%d", service, path, status or "error",
                 int((time.time() - started) * 1000))


def cached_call(service: str, key: str, method: str, url: str, **kw) -> tuple[Any, bool]:
    """Kembalikan (data, stale). Bila sumber gagal dan ada salinan lama, salinan itu dipakai (stale=True)."""
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < settings.cache_ttl:
        return hit[1], False
    try:
        data = call(service, method, url, **kw)
    except UpstreamError:
        if hit:
            return hit[1], True
        raise
    _cache[key] = (now, data)
    return data, False


def clear_cache() -> None:
    _cache.clear()
