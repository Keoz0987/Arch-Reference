"""Ranking de ferramentas/pacotes (modo A).

Recebe pacotes já coletados das fontes e produz resultados agrupados por
ferramenta, com pontuação explicável e sobreposição do catálogo curado.
"""

from __future__ import annotations

import math
import re

from ..catalog import Catalog
from ..models import CatalogEntry, Doc, Origin, Package, Source, ToolResult
from .bm25 import bm25_scores, coverage
from .normalize import name_key, tokenize
from .planner import QueryPlan

GROUP_SUFFIXES = (
    "-git", "-bin", "-svn", "-hg", "-nightly", "-beta", "-dev", "-appimage",
    "-source", "-staging",
)

CATEGORY_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("Jogos", ("game", "gaming", "fps", "steam", "proton", "wine", "emulator", "vulkan", "overlay", "joystick")),
    ("Áudio", ("audio", "sound", "microphone", "equalizer", "pipewire", "pulseaudio", "noise")),
    ("Vídeo / Gravação", ("video", "record", "streaming", "capture", "codec", "obs", "screenshot")),
    ("Contêineres", ("container", "docker", "podman", "distrobox", "virtualization")),
    ("GPU", ("gpu", "nvidia", "amdgpu", "radeon", "driver", "vulkan", "opengl")),
    ("Monitoramento", ("monitor", "monitoring", "sensor", "temperature", "usage", "benchmark")),
    ("Rede", ("network", "wifi", "dns", "vpn", "firewall", "proxy", "ssh")),
    ("Sistema / Pacotes", ("package", "repository", "aur", "boot", "service", "system", "kernel")),
    ("Editores", ("editor", "vim", "neovim", "code", "text")),
]


def group_key(package_name: str) -> str:
    base = package_name.lower()
    base = base.removeprefix("lib32-")
    for suffix in GROUP_SUFFIXES:
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return re.sub(r"[^a-z0-9]", "", base)


def infer_category(text: str) -> str:
    tokens = set(tokenize(text))
    for category, hints in CATEGORY_HINTS:
        if tokens & set(hints):
            return category
    return "Ferramenta"


def _role_rank(role: str) -> int:
    return {"essential": 0, "recommended": 1, "optional": 2}.get(role, 3)


def _merge_catalog_packages(packages: list[Package], entry: CatalogEntry) -> list[Package]:
    by_name = {p.name: p for p in packages}
    merged: list[Package] = []
    for catalog_package in entry.packages:
        package = by_name.pop(catalog_package.name, None)
        if package is None:
            package = Package(
                name=catalog_package.name,
                repo=catalog_package.repo,
                version="",
                description="",
                origin=Origin.AUR if catalog_package.repo == "aur" else Origin.OFFICIAL,
                source=None,
            )
        package.role = catalog_package.role
        package.note = catalog_package.note
        merged.append(package)
    merged.extend(by_name.values())
    merged.sort(key=lambda p: (_role_rank(p.role), 0 if p.origin is Origin.OFFICIAL else 1, p.name))
    return merged


def rank_tools(
    packages: list[Package],
    plan: QueryPlan,
    catalog: Catalog,
    *,
    limit: int = 12,
    lexicon=None,
) -> list[ToolResult]:
    if not packages:
        return []

    raw_groups: dict[str, list[Package]] = {}
    for package in packages:
        raw_groups.setdefault(group_key(package.name), []).append(package)

    # Pacotes diferentes podem pertencer à mesma ferramenta do catálogo
    # (ex.: docker e docker-compose). Sem unir esses grupos, a mesma
    # ferramenta aparece duas vezes na lista.
    group_entry: dict[str, CatalogEntry | None] = {}
    groups: dict[str, list[Package]] = {}
    for key, group in raw_groups.items():
        entry = catalog.find(name=key, packages=[p.name for p in group])
        final_key = entry.id if entry else key
        if final_key not in groups:
            groups[final_key] = []
            group_entry[final_key] = entry
        groups[final_key].extend(group)
    groups = {key: _dedupe_packages(group) for key, group in groups.items()}

    query_terms = plan.strong + plan.strong + plan.weak
    documents: list[list[str]] = []
    entries: list[CatalogEntry | None] = []
    names: list[str] = []
    summaries: list[str] = []

    for key, group in groups.items():
        entry = group_entry[key]
        entries.append(entry)
        primary = _primary(group)
        name = entry.name if entry else primary.name
        summary = entry.summary if entry else primary.description
        names.append(name)
        summaries.append(summary)
        extra = " ".join(p.name for p in group)
        if entry:
            extra += " " + " ".join(entry.tags)
        tokens = tokenize(name) * 2 + tokenize(extra) * 2 + tokenize(summary)
        documents.append(tokens)

    scores = bm25_scores(query_terms, documents)
    results: list[ToolResult] = []
    for index, (key, group) in enumerate(groups.items()):
        entry = entries[index]
        primary = _primary(group)
        name = names[index]
        summary = summaries[index]

        score = (
            scores[index]
            + 1.0 * coverage(query_terms, documents[index])
            + 2.0 * coverage(plan.strong, documents[index])
        )
        if entry:
            score += 4.5
            tag_tokens = set(tokenize(" ".join(entry.tags)))
            if lexicon is not None:
                for tag_token in list(tag_tokens):
                    for translation in lexicon.translations(tag_token):
                        tag_tokens.update(tokenize(translation))
            tag_hits = len(tag_tokens & set(query_terms))
            score += min(2.1, 0.7 * tag_hits)
        if any(p.origin is Origin.OFFICIAL for p in group):
            score += 2.5
        else:
            score -= 1.5
        name_tokens = set(tokenize(name))
        if name_key(plan.normalized) and name_key(plan.normalized) == name_key(name):
            # O nome pesquisado é exatamente o nome da ferramenta.
            score += 10.0
        elif any(name_key(term) in name_tokens for term in plan.identity):
            score += 3.0
        if any(name_key(term) and name_key(term) in name_key(name) for term in plan.strong):
            score += 0.8
        if any(p.out_of_date for p in group):
            score -= 0.8
        aur = [p for p in group if p.origin is Origin.AUR]
        if aur:
            popularity = max((p.popularity for p in aur), default=0.0)
            votes = max((p.votes for p in aur), default=0)
            score += min(1.2, math.log1p(popularity) * 0.15 + math.log1p(votes) * 0.04)
            # Pacotes AUR obscuros não devem competir com ferramentas estabelecidas.
            if not any(p.origin is Origin.OFFICIAL for p in group) and votes < 5:
                score -= 1.5

        if score <= 0:
            continue

        matched = [
            term
            for term in plan.terms_display
            if term in documents[index] or name_key(term) in name_key(name)
        ][:6]

        merged_packages = _merge_catalog_packages(group, entry) if entry else _sort_packages(group)
        docs = [
            Doc(
                title=doc.title,
                url=doc.url,
                language="en",
                source=Source(kind="catalog", label="Catálogo curado", url=doc.url),
            )
            for doc in (entry.docs if entry else [])
        ]

        results.append(
            ToolResult(
                name=name,
                summary=summary,
                category=entry.category if entry else infer_category(name + " " + summary),
                packages=merged_packages,
                docs=docs,
                matched=matched,
                score=round(score, 4),
                curated=entry is not None,
                notes=list(entry.notes) if entry else [],
                hardware=list(entry.hardware) if entry else [],
                key=key,
            )
        )

    results.sort(key=lambda result: result.score, reverse=True)
    return results[:limit]


def _dedupe_packages(packages: list[Package]) -> list[Package]:
    """Remove duplicatas do mesmo pacote, preferindo o repositório oficial."""
    best: dict[str, Package] = {}
    for package in packages:
        current = best.get(package.name)
        if current is None or (
            current.origin is Origin.AUR and package.origin is Origin.OFFICIAL
        ):
            best[package.name] = package
    return list(best.values())


def _primary(group: list[Package]) -> Package:
    official = [p for p in group if p.origin is Origin.OFFICIAL]
    return (official or group)[0]


def _sort_packages(group: list[Package]) -> list[Package]:
    return sorted(group, key=lambda p: (0 if p.origin is Origin.OFFICIAL else 1, p.name))
