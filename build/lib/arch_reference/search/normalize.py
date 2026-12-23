"""Normalização de texto para português e inglês.

Sem dependências externas: apenas unicodedata + regras simples.
"""

from __future__ import annotations

import re
import unicodedata

STOPWORDS_PT = {
    "a", "o", "os", "as", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "para", "pra", "com", "sem", "que", "se",
    "meu", "minha", "meus", "minhas", "eu", "quero", "queria", "preciso", "gostaria",
    "como", "onde", "qual", "quais", "quando", "mais", "muito", "ver", "usar", "fazer",
    "tem", "ter", "e", "ou", "ao", "aos", "pelo", "pela", "me", "te", "lhe", "isso",
    "isto", "esse", "essa", "este", "esta", "aquele", "aquela", "num", "numa", "sobre",
    "entre", "ate", "depois", "antes", "tambem", "ja", "ainda", "so", "bem", "mal",
    "ser", "estou", "sao", "foi", "era", "vou", "posso", "poderia", "devo",
    "dele", "dela", "deles", "delas", "aqui", "ali", "la", "entao", "porque",
    "consigo", "ficar", "deixar", "faz", "funciona", "tipo", "nao",
}

STOPWORDS_EN = {
    "the", "a", "an", "of", "to", "in", "on", "for", "with", "and", "or", "is", "are",
    "was", "were", "be", "my", "i", "want", "how", "do", "does", "not", "no", "it",
    "this", "that", "at", "from", "by", "as", "can", "cant", "cannot", "when", "where",
    "why", "what", "which", "should", "would", "will", "me", "you", "we", "they", "he",
    "she", "get", "got", "have", "has", "had", "use", "using", "make", "need", "some",
    "any", "all", "just", "also", "but", "if", "then", "than", "there", "here",
}

STOPWORDS = STOPWORDS_PT | STOPWORDS_EN

# Termos genéricos: úteis para recall nos repositórios oficiais, mas ruins
# para a AUR (que devolve milhares de resultados alfabéticos).
GENERIC_TERMS = {
    "monitor", "system", "tool", "tools", "manager", "client", "app", "application",
    "program", "programa", "ferramenta", "config", "configuracao", "setup", "install",
    "instalar", "support", "suporte", "utility", "utilitario", "linux", "arch",
}

# Palavras que sinalizam problema, mas não ajudam a recuperar pacotes/páginas.
# A detecção do modo usa a frase original; estas palavras saem dos termos.
PROBLEM_WORDS = {
    "nao", "abre", "abrir", "funciona", "funcionar", "inicia", "iniciar", "roda",
    "rodar", "carrega", "carregar", "erro", "error", "falha", "failure", "crash",
    "trava", "travando", "freeze", "bug", "problema", "issue", "broken", "parou",
    "quebrou", "resolve", "tela", "screen", "preta", "preto", "black", "sem",
    "launching", "launch", "launches", "starting", "opening", "working", "detected",
}

# Verbos/termos de ação: úteis para o BM25, ruins como consulta de pacote.
WEAK_VERBS = {
    "view", "visualize", "show", "display", "see", "measure", "test", "debug",
    "clean", "remove", "uninstall", "install", "update", "upgrade", "configure",
    "use", "play", "record", "capture", "start", "stop", "restart", "enable",
    "disable", "mount", "format", "compress", "extract", "download", "upload",
    "recover", "restore", "browsing",
}

_WORD_RE = re.compile(r"[a-z0-9]+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text: str) -> str:
    """Minúsculas, sem acentos, espaços normalizados. Preserva hífens."""
    text = strip_accents(text.lower())
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def singularize(token: str) -> str:
    if len(token) <= 3:
        return token
    if token.endswith("oes") and len(token) > 4:
        return token[:-3] + "ao"
    if token.endswith("ais") and len(token) > 4:
        return token[:-3] + "al"
    if token.endswith("s") and not token.endswith(("ss", "us", "is", "as", "os")):
        return token[:-1]
    if token.endswith(("as", "os")) and len(token) > 4:
        return token[:-1]
    return token


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    normalized = normalize_text(text)
    tokens: list[str] = []
    for raw in _WORD_RE.findall(normalized):
        if not keep_stopwords and raw in STOPWORDS:
            continue
        token = singularize(raw)
        if len(token) >= 2 or token.isdigit():
            tokens.append(token)
    return tokens


def name_key(text: str) -> str:
    """Chave para comparar nomes de programas/pacotes."""
    return re.sub(r"[^a-z0-9]", "", normalize_text(text))


def is_generic(token: str) -> bool:
    return token in GENERIC_TERMS
