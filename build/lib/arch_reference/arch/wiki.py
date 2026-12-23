"""Integração com a ArchWiki via API do MediaWiki.

A busca padrão da wiki é por título; para texto completo usamos
``srwhat=text``. Trechos são exibidos como citação, com link e data da
revisão. Nunca reescrevemos o conteúdo original.
"""

from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import quote

from ..http import TTL_WIKI_PAGE, TTL_WIKI_SEARCH, HttpClient
from ..models import Doc, Source
from ..search.normalize import name_key, normalize_text, tokenize

API = "https://wiki.archlinux.org/api.php"
WIKI = "https://wiki.archlinux.org/title/"

LANG_SUFFIXES = (
    "Português", "Español", "Français", "Deutsch", "Italiano", "Русский", "日本語",
    "中文", "Magyar", "Dansk", "Polski", "Čeština", "Nederlands", "한국어", "Türkçe",
    "Українська", "Svenska", "Suomi", "Norsk", "Indonesia", "ไทย", "Tiếng Việt",
    "Ελληνικά", "עברית", "العربية", "Srpski", "Română", "Български", "हिन्दी",
    "Lietuviškai", "Lietuvių", "Latviešu", "Eesti", "Slovenčina", "Hrvatski",
    "Македонски", "Беларуская", "ქართული", "Azərbaycanca", "Bosanski", "Српски",
)
_LANG_RE = re.compile(r"\s*\(" + "|".join(re.escape(s) for s in LANG_SUFFIXES) + r"\)\s*$")

_TEMPLATE_RE = re.compile(r"\{\{([^{}]*)\}\}")
_TABLE_RE = re.compile(r"\{\|.*?\|\}", re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_HEADING_RE = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")
_KEEP_TEMPLATES = {"note", "tip", "warning", "important", "aur", "pkg", "ic", "man"}


@dataclass
class Section:
    heading: str
    text: str
    level: int = 2


@dataclass
class Page:
    title: str
    revision: str | None
    sections: list[Section] = field(default_factory=list)


def detect_language(title: str) -> str:
    match = _LANG_RE.search(title)
    if not match:
        return "en"
    return "pt" if "Português" in match.group(0) else "other"


def base_title(title: str) -> str:
    return _LANG_RE.sub("", title).strip()


def wiki_url(title: str, heading: str = "") -> str:
    url = WIKI + quote(title.replace(" ", "_"), safe="()_,-")
    if heading:
        url += "#" + quote(heading.replace(" ", "_"), safe="()_,-")
    return url


def _template_replacement(match: re.Match[str]) -> str:
    parts = [part.strip() for part in match.group(1).split("|")]
    name = parts[0].lower() if parts else ""
    if name in _KEEP_TEMPLATES and len(parts) > 1:
        # Parâmetros nomeados chegam como "1=texto"; o número não faz parte
        # do conteúdo exibido.
        values = [re.sub(r"^\d+=", "", part).strip() for part in parts[1:]]
        return " ".join(value for value in values if value)
    return ""


def clean_wikitext(text: str) -> str:
    """Remove marcação da wiki preservando o texto legível."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    previous = None
    while previous != text:
        previous = text
        text = _TEMPLATE_RE.sub(_template_replacement, text)
    text = _TABLE_RE.sub("", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<ref[^>]*/>", "", text, flags=re.IGNORECASE)
    text = _TAG_RE.sub("", text)
    # Links de idioma/categoria/arquivo
    text = re.sub(
        r"\[\[(?:File|Image|Category|[A-Za-z-]{2,12}):[^\]]*\]\]", "", text, flags=re.IGNORECASE
    )
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"\[https?://[^\]]*\]", "", text)
    text = re.sub(r"'{2,5}", "", text)
    text = re.sub(r"^[#*:;]+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_sections(wikitext: str) -> list[Section]:
    sections: list[Section] = []
    heading = ""
    level = 2
    buffer: list[str] = []

    def flush() -> None:
        cleaned = clean_wikitext("\n".join(buffer))
        if cleaned:
            sections.append(Section(heading=heading, text=cleaned, level=level))

    for line in wikitext.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            flush()
            level = len(match.group(1))
            heading = clean_wikitext(match.group(2))
            buffer = []
        else:
            buffer.append(line)
    flush()
    return sections


def choose_excerpt(
    sections: list[Section],
    terms: list[str],
    *,
    max_chars: int = 650,
    prefer_intro: bool = False,
    ignore_heading_terms: list[str] | None = None,
) -> tuple[str, str]:
    """Escolhe a seção mais relevante e recorta um trecho em volta do termo.

    ``prefer_intro`` é usado na documentação de uma ferramenta: o resumo do
    topo da página costuma ser mais útil do que uma seção que apenas repete o
    nome da ferramenta no título.

    ``ignore_heading_terms`` evita que o próprio nome da página (presente em
    quase todas as seções) domine a escolha do trecho.
    """
    normalized_terms = [normalize_text(t) for t in terms if t]
    ignored = {normalize_text(t) for t in (ignore_heading_terms or []) if t}
    heading_terms = [term for term in normalized_terms if term not in ignored]
    body_tokens = {token for term in normalized_terms for token in tokenize(term)}
    heading_tokens = {token for term in heading_terms for token in tokenize(term)}
    best: Section | None = None
    best_score = 0
    for section in sections:
        if not section.text:
            continue
        # Cobertura de termos distintos evita que uma seção longa vença só
        # por repetir muitas vezes a mesma palavra.
        score = 2 * len(body_tokens & set(tokenize(section.text)))
        score += 6 * len(heading_tokens & set(tokenize(section.heading)))
        # Em caso de empate, prefere a seção mais específica (mais adiante).
        if score > 0 and score >= best_score:
            best_score = score
            best = section

    if prefer_intro:
        intro = next((s for s in sections if not s.heading and s.text), None)
        if intro is not None:
            best = intro

    if best is None:
        best = next((s for s in sections if s.text), None)
    if best is None:
        return "", ""

    text = best.text
    haystack = normalize_text(text)
    position = -1
    for term in normalized_terms:
        found = haystack.find(term)
        if found >= 0 and (position < 0 or found < position):
            position = found

    if position < 0:
        start = 0
    else:
        start = max(0, position - 180)
        if start > 0:
            space = text.find(" ", start)
            if 0 <= space < start + 40:
                start = space + 1
    end = min(len(text), start + max_chars)
    if end < len(text):
        cut = text.rfind(". ", start, end)
        if cut > start + max_chars // 2:
            end = cut + 1
        else:
            space = text.rfind(" ", start, end)
            if space > start:
                end = space

    excerpt = text[start:end].strip()
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(text):
        excerpt = excerpt + "…"
    return best.heading, excerpt


class ArchWiki:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def search_text(self, query: str, *, limit: int = 8) -> tuple[list[Doc], str | None]:
        return self._search(query, text=True, limit=limit)

    def search_title(self, query: str, *, limit: int = 5) -> tuple[list[Doc], str | None]:
        return self._search(query, text=False, limit=limit)

    def _search(self, query: str, *, text: bool, limit: int) -> tuple[list[Doc], str | None]:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srnamespace": 0,
            "srlimit": limit,
            "srprop": "snippet|timestamp|redirect",
            "format": "json",
            "formatversion": 2,
        }
        if text:
            params["srwhat"] = "text"
        else:
            params["srwhat"] = "title"
        url = API + "?" + "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        result = self.http.get_json(url, ttl=TTL_WIKI_SEARCH)
        if result is None:
            return [], f"Falha ao consultar a ArchWiki para “{query}”."
        payload, fetch = result
        try:
            hits = payload["query"]["search"]
        except (KeyError, TypeError):
            return [], f"Resposta inesperada da ArchWiki para “{query}”."

        docs: list[Doc] = []
        for hit in hits:
            if hit.get("redirect"):
                continue
            title = str(hit.get("title") or "")
            if not title:
                continue
            snippet = html.unescape(_TAG_RE.sub("", str(hit.get("snippet") or "")))
            snippet = re.sub(r"\s+", " ", snippet).strip()
            docs.append(
                Doc(
                    title=title,
                    url=wiki_url(title),
                    excerpt=snippet,
                    language=detect_language(title),
                    revision=str(hit.get("timestamp") or "") or None,
                    source=Source(
                        kind="wiki",
                        label="ArchWiki",
                        url=wiki_url(title),
                        fetched_at=fetch.fetched_at,
                        stale=fetch.stale,
                    ),
                )
            )
        return docs, None

    def page(self, title: str) -> Page | None:
        params = {
            "action": "query",
            "prop": "revisions",
            "rvslots": "main",
            "rvprop": "content|timestamp",
            "titles": title,
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        }
        url = API + "?" + "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        result = self.http.get_json(url, ttl=TTL_WIKI_PAGE)
        if result is None:
            return None
        payload, _ = result
        try:
            page = payload["query"]["pages"][0]
            if page.get("missing"):
                return None
            revision = page["revisions"][0]
            content = revision["slots"]["main"]["content"]
        except (KeyError, IndexError, TypeError):
            return None
        return Page(
            title=str(page.get("title") or title),
            revision=str(revision.get("timestamp") or "") or None,
            sections=parse_sections(content),
        )

    def excerpt_for_title(
        self, title: str, terms: list[str], *, prefer_intro: bool = False
    ) -> Doc | None:
        page = self.page(title)
        if page is None:
            return None
        heading, excerpt = choose_excerpt(
            page.sections,
            terms,
            prefer_intro=prefer_intro,
            ignore_heading_terms=[page.title],
        )
        return Doc(
            title=page.title,
            url=wiki_url(page.title, heading),
            excerpt=excerpt,
            section=heading,
            language=detect_language(page.title),
            revision=page.revision,
            source=Source(
                kind="wiki",
                label="ArchWiki",
                url=wiki_url(page.title),
                fetched_at=None,
            ),
        )

    def enrich(
        self,
        docs: list[Doc],
        terms: list[str],
        *,
        limit: int = 3,
        prefer_intro: bool = False,
    ) -> None:
        """Completa os primeiros resultados com um trecho da própria página."""
        for doc in docs[:limit]:
            page = self.page(doc.title)
            if page is None:
                continue
            heading, excerpt = choose_excerpt(
                page.sections,
                terms,
                prefer_intro=prefer_intro,
                ignore_heading_terms=[page.title],
            )
            if excerpt:
                doc.excerpt = excerpt
            doc.section = heading
            doc.revision = page.revision
            doc.url = wiki_url(page.title, heading)
            if doc.source:
                doc.source = Source(
                    kind="wiki",
                    label="ArchWiki",
                    url=wiki_url(page.title),
                    fetched_at=doc.source.fetched_at,
                    stale=doc.source.stale,
                )

    def search_many(self, queries: list[str], *, text: bool, limit: int = 8) -> tuple[list[Doc], list[str]]:
        if not queries:
            return [], []
        with ThreadPoolExecutor(max_workers=min(3, len(queries))) as pool:
            results = list(
                pool.map(
                    lambda query: self.search_text(query, limit=limit)
                    if text
                    else self.search_title(query, limit=limit),
                    queries,
                )
            )
        docs: list[Doc] = []
        warnings: list[str] = []
        for found, warning in results:
            docs.extend(found)
            if warning:
                warnings.append(warning)
        return dedupe_docs(docs), _dedupe(warnings)


def dedupe_docs(docs: list[Doc]) -> list[Doc]:
    """Remove duplicatas por título-base, preferindo a versão em inglês."""
    best: dict[str, Doc] = {}
    for doc in docs:
        key = name_key(base_title(doc.title))
        current = best.get(key)
        if current is None or current.language != "en" and doc.language == "en":
            best[key] = doc
    return list(best.values())


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
