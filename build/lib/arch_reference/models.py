"""Modelos de domínio do Arch Reference.

Todos os modelos são independentes de interface (GUI/CLI) e de rede.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Origin(str, Enum):
    """Origem de um pacote. Nunca misturar as duas sem sinalizar."""

    OFFICIAL = "official"
    AUR = "aur"

    @property
    def label(self) -> str:
        return "Repositório oficial" if self is Origin.OFFICIAL else "AUR"


@dataclass(frozen=True)
class Source:
    """Proveniência de um dado externo."""

    kind: str  # "official" | "aur" | "wiki" | "catalog"
    label: str
    url: str
    fetched_at: str | None = None
    stale: bool = False


@dataclass
class Package:
    """Um pacote concreto, como devolvido por uma fonte oficial."""

    name: str
    repo: str  # core, extra, multilib ou "aur"
    version: str
    description: str
    origin: Origin
    url: str | None = None
    depends: list[str] = field(default_factory=list)
    provides: list[str] = field(default_factory=list)
    licenses: list[str] = field(default_factory=list)
    out_of_date: bool = False
    last_update: str | None = None
    votes: int = 0
    popularity: float = 0.0
    source: Source | None = None
    role: str = ""  # essential | recommended | optional (quando vem do catálogo)
    note: str = ""  # observação do catálogo sobre este pacote

    @property
    def is_multilib(self) -> bool:
        return self.repo == "multilib"

    @property
    def ref(self) -> str:
        """Referência curta para exibição: nome (repo)."""
        return f"{self.name} ({self.repo})"


@dataclass
class Doc:
    """Trecho de documentação com proveniência."""

    title: str
    url: str
    excerpt: str = ""
    section: str = ""
    language: str = "en"
    revision: str | None = None
    source: Source | None = None


@dataclass
class InstallCommand:
    """Comando apenas para consulta/cópia. Nunca é executado."""

    label: str
    command: str
    note: str = ""
    target: str = "arch"


@dataclass
class ToolResult:
    """Uma ferramenta agrupada, com seus pacotes e documentação."""

    name: str
    summary: str
    category: str
    packages: list[Package] = field(default_factory=list)
    docs: list[Doc] = field(default_factory=list)
    matched: list[str] = field(default_factory=list)
    score: float = 0.0
    curated: bool = False
    notes: list[str] = field(default_factory=list)
    hardware: list[str] = field(default_factory=list)
    key: str = ""

    @property
    def primary_package(self) -> Package | None:
        if not self.packages:
            return None
        official = [p for p in self.packages if p.origin is Origin.OFFICIAL]
        return (official or self.packages)[0]

    @property
    def has_aur(self) -> bool:
        return any(p.origin is Origin.AUR for p in self.packages)


@dataclass
class SearchResults:
    query: str
    mode: str  # "tools" | "problems"
    terms: list[str] = field(default_factory=list)
    tools: list[ToolResult] = field(default_factory=list)
    docs: list[Doc] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    offline: bool = False
    target: str = "arch"


@dataclass
class CatalogPackage:
    name: str
    repo: str
    role: str = "essential"  # essential | recommended | optional
    note: str = ""


@dataclass
class CatalogDoc:
    title: str
    url: str


@dataclass
class CatalogEntry:
    id: str
    name: str
    category: str
    summary: str
    tags: list[str] = field(default_factory=list)
    packages: list[CatalogPackage] = field(default_factory=list)
    docs: list[CatalogDoc] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    hardware: list[str] = field(default_factory=list)
