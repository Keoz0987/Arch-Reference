"""Ranking de documentação (modo B).

Compartilha a infraestrutura com o modo A, mas usa outro critério: título e
trecho da página, com preferência por páginas em inglês e por seções de
solução de problemas.
"""

from __future__ import annotations

from ..models import Doc
from .bm25 import bm25_scores, coverage
from .normalize import name_key, tokenize
from .planner import QueryPlan


def rank_docs(
    docs: list[Doc],
    plan: QueryPlan,
    *,
    limit: int = 8,
    tool_names: list[str] | None = None,
    strict: bool = False,
    strict_terms: list[str] | None = None,
) -> list[Doc]:
    if not docs:
        return []

    tool_keys = {name_key(name) for name in (tool_names or []) if name}
    # Nomes próprios ("gamescope") pesam mais que traduções genéricas ("game").
    query_terms = plan.identity * 3 + plan.strong + plan.weak
    documents = [
        tokenize(doc.title) * 4 + tokenize(doc.excerpt) + tokenize(doc.section)
        for doc in docs
    ]
    scores = bm25_scores(query_terms, documents)

    ranked: list[tuple[float, Doc]] = []
    for index, doc in enumerate(docs):
        # O aplicativo fala português e inglês; páginas em outros idiomas
        # aparecem na busca da wiki, mas não ajudam o usuário.
        if doc.language not in ("en", "pt", ""):
            continue
        if strict and not _is_title_relevant(
            doc, strict_terms or plan.identity + plan.strong, tool_keys
        ):
            continue
        score = scores[index] + 1.0 * coverage(query_terms, documents[index])
        title_key = name_key(doc.title)
        for term in plan.strong:
            key = name_key(term)
            if key and key in title_key:
                score += 1.3
                break
        if title_key in tool_keys:
            score += 4.0
        elif any(key and key in title_key for key in tool_keys):
            score += 1.0
        if "troubleshoot" in doc.title.lower():
            # Em uma busca por problema, a página de solução de problemas é
            # mais útil do que a página principal da ferramenta.
            score += 2.5
        if doc.language == "en":
            score += 0.3
        elif doc.language == "pt":
            score -= 0.3
        else:
            score -= 0.1
        if score > 0:
            ranked.append((score, doc))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return [doc for _, doc in ranked[:limit]]


def _is_title_relevant(doc: Doc, terms: list[str], tool_keys: set[str]) -> bool:
    """No modo ferramentas, só entram páginas ligadas ao assunto pesquisado.

    A busca textual da wiki devolve páginas que apenas mencionam "fps" ou
    "frame rate" em um parágrafo; sem este filtro, Bumblebee, ATI e FFmpeg
    aparecem para quem só quer monitorar FPS.
    """
    # Documentação do catálogo foi escolhida a dedo para a ferramenta; o
    # título pode não conter o termo pesquisado (ex.: OBS Studio →
    # "Open Broadcaster Software").
    if doc.source is not None and doc.source.kind == "catalog":
        return True
    title_tokens = set(tokenize(doc.title))
    if title_tokens & tool_keys:
        return True
    keys = {name_key(term) for term in terms if len(name_key(term)) >= 3}
    return bool(title_tokens & keys)
