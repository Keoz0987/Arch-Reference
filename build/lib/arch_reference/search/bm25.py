"""Classificação BM25 implementada localmente (sem dependências)."""

from __future__ import annotations

import math
from collections import Counter


def bm25_scores(query: list[str], docs: list[list[str]], *, k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Retorna um score BM25 por documento."""
    n = len(docs)
    if n == 0:
        return []
    counts_per_doc = [Counter(doc) for doc in docs]
    total_len = sum(len(doc) for doc in docs)
    avgdl = (total_len / n) or 1.0

    df: Counter[str] = Counter()
    for counts in counts_per_doc:
        df.update(counts.keys())

    idf = {
        term: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
        for term, freq in df.items()
    }

    scores: list[float] = []
    for counts in counts_per_doc:
        dl = sum(counts.values()) or 1
        score = 0.0
        for term in query:
            tf = counts.get(term, 0)
            if not tf:
                continue
            denom = tf + k1 * (1 - b + b * dl / avgdl)
            score += idf.get(term, 0.0) * (tf * (k1 + 1)) / denom
        scores.append(score)
    return scores


def field_tokens(*, name: str = "", description: str = "", extra: str = "", name_weight: int = 4) -> list[str]:
    """Constrói o "documento" com pesos por repetição de campo."""
    tokens: list[str] = []
    if name:
        tokens.extend(name.split() * name_weight)
    if extra:
        tokens.extend(extra.split() * 2)
    if description:
        tokens.extend(description.split())
    return tokens


def coverage(query_terms: list[str], doc_tokens: list[str]) -> float:
    """Fração dos termos da consulta presentes no documento."""
    if not query_terms:
        return 0.0
    present = set(doc_tokens)
    hits = sum(1 for term in set(query_terms) if term in present)
    return hits / len(set(query_terms))
