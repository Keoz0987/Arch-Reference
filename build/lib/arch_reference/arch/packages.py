"""Consulta aos repositórios oficiais do Arch Linux e à AUR.

Fontes:
- https://archlinux.org/packages/search/json/  (repositórios oficiais)
- https://aur.archlinux.org/rpc/v5/            (AUR RPC v5)

Nenhum nome de pacote é inventado: tudo vem dessas respostas.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from ..http import TTL_PACKAGES, HttpClient
from ..models import Origin, Package, Source

OFFICIAL_SEARCH = "https://archlinux.org/packages/search/json/?q={term}"
OFFICIAL_PACKAGE = "https://archlinux.org/packages/{repo}/{arch}/{name}/"
AUR_SEARCH = "https://aur.archlinux.org/rpc/v5/search/{term}?by=name-desc"
AUR_PACKAGE = "https://aur.archlinux.org/packages/{name}"

MAX_AUR_RESULTS = 400


class ArchPackages:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def search_official(self, term: str) -> tuple[list[Package], str | None]:
        url = OFFICIAL_SEARCH.format(term=quote(term))
        result = self.http.get_json(url, ttl=TTL_PACKAGES)
        if result is None:
            return [], f"Falha ao consultar os repositórios oficiais para “{term}”."
        payload, fetch = result
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            return [], f"Resposta inesperada dos repositórios oficiais para “{term}”."

        packages: list[Package] = []
        for item in payload["results"]:
            package = _official_package(item, fetch.fetched_at, fetch.stale)
            if package:
                packages.append(package)
        return packages, None

    def search_aur(self, term: str) -> tuple[list[Package], str | None]:
        url = AUR_SEARCH.format(term=quote(term))
        result = self.http.get_json(url, ttl=TTL_PACKAGES)
        if result is None:
            return [], f"Falha ao consultar a AUR para “{term}”."
        payload, fetch = result
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            return [], f"Resposta inesperada da AUR para “{term}”."

        packages: list[Package] = []
        for item in payload["results"][:MAX_AUR_RESULTS]:
            package = _aur_package(item, fetch.fetched_at, fetch.stale)
            if package:
                packages.append(package)
        return packages, None

    def search(self, terms: list[str], aur_terms: list[str]) -> tuple[list[Package], list[str]]:
        """Consulta oficial e AUR em paralelo; devolve pacotes deduplicados."""
        warnings: list[str] = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            official_future = pool.submit(self._many_official, terms)
            aur_future = pool.submit(self._many_aur, aur_terms)
            official, official_warnings = official_future.result()
            aur, aur_warnings = aur_future.result()

        warnings.extend(official_warnings)
        warnings.extend(aur_warnings)

        merged: dict[str, Package] = {}
        for package in official:
            merged[package.name] = package
        for package in aur:
            # Repositório oficial tem prioridade sobre a AUR para o mesmo nome.
            merged.setdefault(package.name, package)

        return list(merged.values()), _dedupe(warnings)

    def _many_official(self, terms: list[str]) -> tuple[list[Package], list[str]]:
        if not terms:
            return [], []
        with ThreadPoolExecutor(max_workers=min(4, len(terms))) as pool:
            results = list(pool.map(self.search_official, terms))
        return _flatten(results)

    def _many_aur(self, terms: list[str]) -> tuple[list[Package], list[str]]:
        if not terms:
            return [], []
        with ThreadPoolExecutor(max_workers=min(3, len(terms))) as pool:
            results = list(pool.map(self.search_aur, terms))
        return _flatten(results)


def _official_package(item: object, fetched_at: str, stale: bool) -> Package | None:
    if not isinstance(item, dict):
        return None
    name = str(item.get("pkgname") or "").strip()
    if not name:
        return None
    repo = str(item.get("repo") or "unknown")
    arch = str(item.get("arch") or "x86_64")
    url = OFFICIAL_PACKAGE.format(repo=repo, arch=arch, name=name)
    return Package(
        name=name,
        repo=repo,
        version=str(item.get("pkgver") or ""),
        description=str(item.get("pkgdesc") or ""),
        origin=Origin.OFFICIAL,
        url=str(item.get("url") or "") or None,
        depends=[str(d) for d in (item.get("depends") or [])],
        provides=[str(p) for p in (item.get("provides") or [])],
        licenses=[str(lic) for lic in (item.get("licenses") or [])],
        out_of_date=bool(item.get("flag_date")),
        last_update=str(item.get("last_update") or "") or None,
        source=Source(
            kind="official",
            label=f"Repositório oficial ({repo})",
            url=url,
            fetched_at=fetched_at,
            stale=stale,
        ),
    )


def _aur_package(item: object, fetched_at: str, stale: bool) -> Package | None:
    if not isinstance(item, dict):
        return None
    name = str(item.get("Name") or "").strip()
    if not name:
        return None
    return Package(
        name=name,
        repo="aur",
        version=str(item.get("Version") or ""),
        description=str(item.get("Description") or ""),
        origin=Origin.AUR,
        url=str(item.get("URL") or "") or None,
        depends=[str(d) for d in (item.get("Depends") or [])],
        provides=[str(p) for p in (item.get("Provides") or [])],
        licenses=[str(lic) for lic in (item.get("License") or [])],
        out_of_date=bool(item.get("OutOfDate")),
        last_update=str(item.get("LastModified") or "") or None,
        votes=int(item.get("NumVotes") or 0),
        popularity=float(item.get("Popularity") or 0.0),
        source=Source(
            kind="aur",
            label="AUR",
            url=AUR_PACKAGE.format(name=name),
            fetched_at=fetched_at,
            stale=stale,
        ),
    )


def _flatten(results: list[tuple[list[Package], str | None]]) -> tuple[list[Package], list[str]]:
    packages: list[Package] = []
    warnings: list[str] = []
    for found, warning in results:
        packages.extend(found)
        if warning:
            warnings.append(warning)
    return packages, warnings


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
