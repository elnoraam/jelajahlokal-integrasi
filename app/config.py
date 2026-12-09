import os


def _bool(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in ("1", "true", "yes")


class Settings:
    core_url = os.getenv("CORE_API_URL", "https://chitatomigoreng.stei.site/api").rstrip("/")
    kotasiaga_url = os.getenv("KOTASIAGA_API_URL", "https://2bintang1hati.stei.site/api").rstrip("/")
    kotasiaga_key = os.getenv("KOTASIAGA_API_KEY", "")
    donorkita_url = os.getenv("DONORKITA_API_URL", "https://donorkita.stei.site/api").rstrip("/")
    donorkita_key = os.getenv("DONORKITA_API_KEY", "")
    donorkita_mock = _bool("DONORKITA_MOCK")
    timeout = float(os.getenv("HTTP_TIMEOUT_SECONDS", "8"))
    cache_ttl = int(os.getenv("CACHE_TTL_SECONDS", "120"))


settings = Settings()
