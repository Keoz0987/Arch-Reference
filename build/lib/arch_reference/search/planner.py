"""Plano de consulta: normalização, expansão e detecção de intenção."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .lexicon import Lexicon
from .normalize import PROBLEM_WORDS, WEAK_VERBS, is_generic, normalize_text, tokenize

PROBLEM_PATTERNS = [
    r"\bnao\b[^.]{0,25}\b(abre|abrir|funciona|funcionar|inicia|iniciar|roda|rodar|carrega|carregar)\b",
    r"\b(erro|error|falha|failure|crash|trava|travando|freeze|bug|problema|issue|broken)\b",
    r"\b(tela preta|black screen|sem som|no sound|nao detecta|not detected)\b",
    r"\b(not|isnt|doesnt|wont|stopped)\b[^.]{0,25}\b(working|launching|starting|opening|detected)\b",
    r"\b(parou de|quebrou|corrompeu|nao resolve)\b",
]

_PROBLEM_RE = [re.compile(p) for p in PROBLEM_PATTERNS]


@dataclass
class QueryPlan:
    raw: str
    normalized: str
    mode: str  # "tools" | "problems"
    tokens: list[str] = field(default_factory=list)
    strong: list[str] = field(default_factory=list)
    weak: list[str] = field(default_factory=list)
    identity: list[str] = field(default_factory=list)
    package_terms: list[str] = field(default_factory=list)
    aur_terms: list[str] = field(default_factory=list)
    wiki_queries: list[str] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    context_terms: list[str] = field(default_factory=list)

    @property
    def terms_display(self) -> list[str]:
        return _dedupe(self.strong + self.weak)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def detect_mode(normalized: str) -> str:
    return "problems" if any(pattern.search(normalized) for pattern in _PROBLEM_RE) else "tools"


def build_plan(query: str, lexicon: Lexicon) -> QueryPlan:
    normalized = normalize_text(query)
    tokens = [t for t in tokenize(query) if t not in PROBLEM_WORDS]
    mode = detect_mode(normalized)

    intents, intent_terms = lexicon.detect_intents(tokens)
    phrases = lexicon.phrase_translations(normalized)

    strong: list[str] = []
    weak: list[str] = []
    identity: list[str] = []
    for token in tokens:
        translations = lexicon.translations(token)
        if translations:
            strong.extend(translations)
            if token in translations:
                # Mapeamento de identidade (ex.: steam, fps): já é o termo técnico.
                identity.append(token)
            else:
                # O termo em português ainda é pesquisado, mas com peso menor.
                weak.append(token)
        else:
            # Termo que já é "nome próprio" (ex.: gamescope, nvidia).
            strong.append(token)
            identity.append(token)

    strong = _dedupe(strong)
    weak = _dedupe([t for t in weak if t not in strong] + intent_terms)
    weak = [t for t in weak if t not in strong]

    # Termos para consultar as APIs de pacotes: prioriza substantivos técnicos
    # e nomes próprios (ex.: "gamescope") sobre palavras traduzidas genéricas.
    specific = [t for t in strong if not is_generic(t) and t not in WEAK_VERBS]
    specific = _dedupe([t for t in identity if t in specific] + specific)
    intent_specific = [t for t in weak if t in intent_terms and t not in WEAK_VERBS]
    single = [t for t in specific if " " not in t]
    multi = [t for t in specific if " " in t]
    package_terms = _dedupe(single[:3] + multi[:1] + intent_specific[:1])
    if not package_terms:
        package_terms = _dedupe(tokens[:3])
    # A busca da AUR é AND e devolve resultados em ordem alfabética:
    # frases com espaço raramente ajudam, então usamos apenas termos únicos.
    aur_terms = [t for t in package_terms if not is_generic(t) and " " not in t][:3]

    if mode == "problems":
        # Em problemas, o nome próprio da ferramenta é o sinal mais forte.
        base_terms = (identity or specific or strong or tokens)[:1]
    else:
        base_terms = (specific or strong or tokens)[:2]
    wiki_base = " ".join(base_terms)
    wiki_queries: list[str] = []
    if mode == "problems":
        if phrases:
            wiki_queries.append(_join_unique(wiki_base, phrases[0]))
        else:
            # Consulta já em inglês (ex.: "steam not launching").
            wiki_queries.append(normalized)
    wiki_queries.append(wiki_base)
    if normalized != wiki_base:
        wiki_queries.append(normalized)
    wiki_queries = [q.strip() for q in _dedupe(wiki_queries) if q.strip()][:3]

    # Termos usados apenas para escolher o trecho da wiki (não para buscar).
    context_terms: list[str] = []
    if mode == "problems":
        for phrase in phrases:
            for word in phrase.split():
                context_terms.append(word)
                if word.endswith("ing") and len(word) > 5:
                    context_terms.append(word[:-3])
                if word in {"launching", "starting", "opening", "working"}:
                    context_terms.append("crash")

    return QueryPlan(
        raw=query,
        normalized=normalized,
        mode=mode,
        tokens=tokens,
        strong=strong,
        weak=weak,
        package_terms=package_terms,
        aur_terms=aur_terms,
        wiki_queries=wiki_queries,
        intents=intents,
        phrases=phrases,
        identity=_dedupe(identity),
        context_terms=_dedupe(context_terms),
    )


def _join_unique(*parts: str) -> str:
    seen: set[str] = set()
    words: list[str] = []
    for part in parts:
        for word in part.split():
            if word not in seen:
                seen.add(word)
                words.append(word)
    return " ".join(words)
