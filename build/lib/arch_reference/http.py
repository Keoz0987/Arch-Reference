"""Cliente HTTP com cache, limite de taxa e fallback offline."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from .cache import Cache, utc_now

USER_AGENT = (
    "arch-reference/0.1 (ferramenta pessoal de pesquisa; contato: usuario local)"
)

# TTLs (segundos). A wiki muda pouco; as consultas de pacotes mudam mais.
TTL_PACKAGES = 6 * 3600
TTL_WIKI_SEARCH = 12 * 3600
TTL_WIKI_PAGE = 7 * 24 * 3600


class HttpError(RuntimeError):
    pass


@dataclass
class FetchResult:
    body: str
    fetched_at: str
    stale: bool = False


class HttpClient:
    def __init__(
        self,
        cache: Cache | None = None,
        *,
        timeout: float = 15.0,
        min_interval: float = 0.25,
        retries: int = 2,
    ) -> None:
        self.cache = cache or Cache()
        self.min_interval = min_interval
        self.retries = retries
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"},
            timeout=timeout,
            follow_redirects=True,
        )
        self._lock = threading.Lock()
        self._last_request: dict[str, float] = {}
        self.last_error: str | None = None
        self.saw_stale = False

    def _throttle(self, host: str) -> None:
        with self._lock:
            last = self._last_request.get(host, 0.0)
            wait = self.min_interval - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
            self._last_request[host] = time.monotonic()

    def get(self, url: str, *, ttl: float, allow_stale: bool = True) -> FetchResult | None:
        cached = self.cache.get(url)
        if cached and self.cache.age_seconds(cached[1]) < ttl:
            return FetchResult(cached[0], cached[1], stale=False)

        host = urlsplit(url).netloc
        error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                self._throttle(host)
                response = self._client.get(url)
                if response.status_code == 429 or response.status_code >= 500:
                    raise HttpError(f"HTTP {response.status_code} em {url}")
                response.raise_for_status()
                fetched_at = utc_now()
                self.cache.put(url, response.text, fetched_at)
                return FetchResult(response.text, fetched_at, stale=False)
            except Exception as exc:  # noqa: BLE001 - queremos fallback, não crash
                error = exc
                if attempt < self.retries:
                    time.sleep(0.4 * (attempt + 1))

        self.last_error = f"{type(error).__name__}: {error}" if error else None
        if allow_stale and cached:
            self.saw_stale = True
            return FetchResult(cached[0], cached[1], stale=True)
        return None

    def get_json(self, url: str, *, ttl: float, allow_stale: bool = True) -> tuple[object, FetchResult] | None:
        result = self.get(url, ttl=ttl, allow_stale=allow_stale)
        if result is None:
            return None
        try:
            payload = json.loads(result.body)
        except json.JSONDecodeError:
            self.last_error = f"JSON inválido em {url}"
            return None
        return payload, result

    def close(self) -> None:
        self._client.close()
