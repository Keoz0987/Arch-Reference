"""Léxico PT↔EN e perfis de intenção (dados, não código).

O léxico não é um catálogo de respostas: ele apenas traduz e expande termos
para melhorar o recall. Se um termo não existir aqui, a busca continua
funcionando com o termo original.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources

import yaml

from .normalize import normalize_text, tokenize


@dataclass
class Lexicon:
    terms: dict[str, list[str]] = field(default_factory=dict)
    phrases: list[tuple[str, list[str]]] = field(default_factory=list)
    intents: dict[str, dict[str, list[str]]] = field(default_factory=dict)

    @classmethod
    def load(cls, name: str = "lexicon.yaml") -> Lexicon:
        try:
            raw = resources.files("arch_reference.data").joinpath(name).read_text(encoding="utf-8")
        except (FileNotFoundError, ModuleNotFoundError):
            return cls()
        data = yaml.safe_load(raw) or {}
        terms = {
            normalize_text(str(k)): [normalize_text(str(v)) for v in (vals or [])]
            for k, vals in (data.get("terms") or {}).items()
        }
        phrases = []
        for item in data.get("phrases") or []:
            pt = normalize_text(str(item.get("pt", "")))
            en = [normalize_text(str(v)) for v in (item.get("en") or [])]
            if pt and en:
                phrases.append((pt, en))
        intents: dict[str, dict[str, list[str]]] = {}
        for key, spec in (data.get("intents") or {}).items():
            spec = spec or {}
            intents[str(key)] = {
                "triggers": [normalize_text(str(t)) for t in (spec.get("triggers") or [])],
                "terms": [normalize_text(str(t)) for t in (spec.get("terms") or [])],
            }
        return cls(terms=terms, phrases=phrases, intents=intents)

    def translations(self, token: str) -> list[str]:
        return self.terms.get(token, [])

    def related(self, token: str) -> list[str]:
        """Termos do mesmo grupo semântico (ex.: game, gaming, jogo)."""
        out: list[str] = [token]
        out.extend(self.terms.get(token, []))
        for key, values in self.terms.items():
            if key == token or token in values:
                out.append(key)
                out.extend(values)
        return _dedupe(out)

    def phrase_translations(self, normalized_query: str) -> list[str]:
        found: list[str] = []
        for pt, en in self.phrases:
            if pt and pt in normalized_query:
                found.extend(en)
        return found

    def detect_intents(self, tokens: list[str]) -> tuple[list[str], list[str]]:
        """Retorna (intenções, termos de expansão)."""
        token_set = set(tokens)
        matched: list[str] = []
        extra_terms: list[str] = []
        for name, spec in self.intents.items():
            triggers = set(spec.get("triggers", []))
            # "fps" e afins aparecem como token singularizado
            if token_set & triggers:
                matched.append(name)
                extra_terms.extend(spec.get("terms", []))
        return matched, _dedupe(extra_terms)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def tokens_of(text: str) -> list[str]:
    return tokenize(text)
