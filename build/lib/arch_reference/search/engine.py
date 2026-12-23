"""Serviço de pesquisa: única porta de entrada para GUI e scripts.

Une o plano de consulta, as fontes dinâmicas (repos oficiais, AUR, ArchWiki)
e o catálogo curado (opcional).
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from ..arch.packages import ArchPackages
from ..arch.wiki import ArchWiki, dedupe_docs
from ..catalog import Catalog
from ..http import HttpClient
from ..models import SearchResults, Source
from .lexicon import Lexicon
from .planner import build_plan
from .problems import rank_docs
from .tools import rank_tools


class SearchService:
    def __init__(
        self,
        http: HttpClient | None = None,
        catalog: Catalog | None = None,
        lexicon: Lexicon | None = None,
    ) -> None:
        self.http = http or HttpClient()
        self.packages = ArchPackages(self.http)
        self.wiki = ArchWiki(self.http)
        self.catalog = catalog if catalog is not None else Catalog.load()
        self.lexicon = lexicon or Lexicon.load()

    def search(self, query: str) -> SearchResults:
        started = time.monotonic()
        self.http.saw_stale = False
        plan = build_plan(query, self.lexicon)

        if not plan.tokens:
            return SearchResults(
                query=query,
                mode=plan.mode,
                warnings=["Digite um termo para pesquisar (ex.: “monitorar fps” ou “gamescope não abre”)."],
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )

        warnings: list[str] = []

        with ThreadPoolExecutor(max_workers=2) as pool:
            packages_future = pool.submit(
                self.packages.search, plan.package_terms, plan.aur_terms
            )
            docs_future = pool.submit(
                self.wiki.search_many, plan.wiki_queries, text=True, limit=8
            )
            packages, package_warnings = packages_future.result()
            docs, wiki_warnings = docs_future.result()
        warnings.extend(package_warnings)
        warnings.extend(wiki_warnings)

        tools = rank_tools(packages, plan, self.catalog, lexicon=self.lexicon)
        tool_names = [tool.name for tool in tools[:6]]
        if plan.mode == "tools":
            # A documentação de cada ferramenta encontrada é mais útil do que
            # páginas genéricas que só citam "fps" em algum parágrafo.
            tool_docs = [doc for tool in tools[:6] for doc in tool.docs]
            docs = dedupe_docs(tool_docs + docs)
        strict_terms: list[str] | None = None
        if plan.mode == "tools":
            expanded: list[str] = []
            for term in plan.identity + plan.strong:
                expanded.extend(self.lexicon.related(term))
            strict_terms = _dedupe(expanded)
        docs = rank_docs(
            docs,
            plan,
            tool_names=tool_names,
            strict=plan.mode == "tools",
            strict_terms=strict_terms,
        )

        # Termos de contexto (ex.: "launch", "crash") ajudam a escolher a
        # seção certa da página, mas não viram termos de busca.
        terms = plan.strong + plan.weak + plan.context_terms
        with ThreadPoolExecutor(max_workers=2) as pool:
            docs_future = pool.submit(
                self.wiki.enrich,
                docs,
                terms,
                limit=4 if plan.mode == "problems" else 2,
                prefer_intro=plan.mode == "tools",
            )
            tool_docs_future = pool.submit(self._enrich_tool_docs, tools, terms)
            docs_future.result()
            tool_docs_future.result()

        if not tools and not docs:
            warnings.append(
                "Nenhuma fonte retornou resultados para esta consulta. "
                "Tente termos mais específicos ou em inglês."
            )

        offline = self.http.saw_stale or any(
            p.source and p.source.stale for p in packages
        ) or any(d.source and d.source.stale for d in docs)

        return SearchResults(
            query=query,
            mode=plan.mode,
            terms=plan.terms_display,
            tools=tools,
            docs=docs,
            warnings=_dedupe(warnings),
            elapsed_ms=int((time.monotonic() - started) * 1000),
            offline=offline,
        )

    def _enrich_tool_docs(self, tools, terms: list[str]) -> None:
        """Busca um trecho da wiki para a documentação de cada ferramenta."""
        seen: set[str] = set()
        for tool in tools[:4]:
            for doc in tool.docs:
                if not doc.title or doc.title in seen:
                    continue
                seen.add(doc.title)
                # Para a doc de uma ferramenta, prefira a introdução da página:
                # uma seção que só repete o nome da ferramenta costuma ser
                # irrelevante (ex.: "Steam Input Configurator").
                enriched = self.wiki.excerpt_for_title(
                    doc.title, [tool.name], prefer_intro=True
                )
                if enriched is None:
                    continue
                doc.excerpt = enriched.excerpt
                doc.section = enriched.section
                doc.revision = enriched.revision
                doc.url = enriched.url
                doc.source = Source(
                    kind="wiki",
                    label="ArchWiki",
                    url=enriched.url,
                    fetched_at=doc.source.fetched_at if doc.source else None,
                )


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
