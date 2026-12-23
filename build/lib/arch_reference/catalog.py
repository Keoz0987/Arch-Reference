"""Carregamento e validação do catálogo curado.

O catálogo é opcional em runtime: ele complementa a pesquisa dinâmica com
resumos em português, relações verificadas e observações.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .models import CatalogDoc, CatalogEntry, CatalogPackage
from .search.normalize import name_key

VALID_REPOS = {"core", "extra", "multilib", "aur"}
VALID_ROLES = {"essential", "recommended", "optional"}


class CatalogError(ValueError):
    pass


class Catalog:
    def __init__(self, entries: list[CatalogEntry] | None = None) -> None:
        self.entries = entries or []
        self._by_package: dict[str, CatalogEntry] = {}
        self._by_key: dict[str, CatalogEntry] = {}
        for entry in self.entries:
            self._by_key[name_key(entry.name)] = entry
            self._by_key[name_key(entry.id)] = entry
            for package in entry.packages:
                self._by_package[name_key(package.name)] = entry

    @classmethod
    def load(cls, directory: Path | None = None) -> Catalog:
        base = directory or (Path(__file__).resolve().parent / "data" / "catalog" / "arch" / "tools")
        if not base.exists():
            return cls([])
        entries = []
        for path in sorted(base.glob("*.yaml")):
            entries.append(_parse_entry(path))
        return cls(entries)

    def find(self, *, name: str = "", packages: list[str] | None = None) -> CatalogEntry | None:
        for package in packages or []:
            entry = self._by_package.get(name_key(package))
            if entry:
                return entry
        return self._by_key.get(name_key(name)) if name else None


def _require(data: dict, key: str, path: Path) -> object:
    value = data.get(key)
    if value in (None, "", []):
        raise CatalogError(f"{path.name}: campo obrigatório ausente ou vazio: {key}")
    return value


def _parse_entry(path: Path) -> CatalogEntry:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise CatalogError(f"{path.name}: YAML inválido: {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name}: conteúdo deve ser um mapa YAML")

    packages: list[CatalogPackage] = []
    for item in data.get("packages") or []:
        name = str(_require(item, "name", path))
        repo = str(_require(item, "repo", path))
        role = str(item.get("role", "essential"))
        if repo not in VALID_REPOS:
            raise CatalogError(f"{path.name}: repositório inválido para {name}: {repo}")
        if role not in VALID_ROLES:
            raise CatalogError(f"{path.name}: papel inválido para {name}: {role}")
        packages.append(CatalogPackage(name=name, repo=repo, role=role, note=str(item.get("note") or "")))

    docs = []
    for item in data.get("docs") or []:
        docs.append(
            CatalogDoc(
                title=str(_require(item, "title", path)),
                url=str(_require(item, "url", path)),
            )
        )

    return CatalogEntry(
        id=str(_require(data, "id", path)),
        name=str(_require(data, "name", path)),
        category=str(_require(data, "category", path)),
        summary=str(_require(data, "summary", path)),
        tags=[str(t) for t in (data.get("tags") or [])],
        packages=packages,
        docs=docs,
        notes=[str(n) for n in (data.get("notes") or [])],
        hardware=[str(h) for h in (data.get("hardware") or [])],
    )
