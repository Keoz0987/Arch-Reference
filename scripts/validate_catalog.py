#!/usr/bin/env python3
"""Valida o catálogo contra as fontes reais.

Verifica, para cada entrada:
- se o pacote existe no repositório oficial informado ou na AUR;
- se a página da ArchWiki existe;
- se o repositório declarado bate com a realidade.

Requer rede. Imprime um relatório com a data da consulta.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from arch_reference.catalog import Catalog

UA = "arch-reference/0.2 (catalog validation)"


def check_package(client: httpx.Client, name: str, declared_repo: str) -> tuple[bool, str]:
    if declared_repo == "aur":
        response = client.get(f"https://aur.archlinux.org/rpc/v5/info?arg[]={quote(name)}")
        if response.status_code != 200:
            return False, f"AUR HTTP {response.status_code}"
        results = response.json().get("results") or []
        if not results:
            return False, "não encontrado na AUR"
        return True, f"AUR (versão {results[0].get('Version')})"

    response = client.get(f"https://archlinux.org/packages/search/json/?name={quote(name)}")
    if response.status_code != 200:
        return False, f"repos oficiais HTTP {response.status_code}"
    results = response.json().get("results") or []
    if not results:
        return False, "não encontrado nos repositórios oficiais"
    actual = results[0].get("repo")
    if actual != declared_repo:
        return False, f"declarado como {declared_repo}, mas está em {actual}"
    return True, f"{actual} (versão {results[0].get('pkgver')})"


def check_doc(client: httpx.Client, url: str) -> tuple[bool, str]:
    try:
        response = client.get(url)
    except httpx.HTTPError as exc:
        return False, f"erro de rede: {exc}"
    if response.status_code == 200:
        return True, "ok"
    return False, f"HTTP {response.status_code}"


def main() -> int:
    catalog = Catalog.load()
    errors = 0
    print(f"Validando {len(catalog.entries)} entradas do catálogo…")
    print(f"Data da consulta: {datetime.now(UTC).isoformat(timespec='seconds')}\n")

    with httpx.Client(headers={"User-Agent": UA}, timeout=25, follow_redirects=True) as client:
        for entry in catalog.entries:
            print(f"[{entry.id}]")
            for package in entry.packages:
                ok, detail = check_package(client, package.name, package.repo)
                mark = "OK  " if ok else "ERRO"
                print(f"  {mark} {package.name:32} {detail}")
                errors += 0 if ok else 1
            if entry.homepage:
                ok, detail = check_doc(client, entry.homepage)
                mark = "OK  " if ok else "ERRO"
                print(f"  {mark} {'site oficial':32} {detail}")
                errors += 0 if ok else 1
            for doc in entry.docs:
                ok, detail = check_doc(client, doc.url)
                mark = "OK  " if ok else "ERRO"
                print(f"  {mark} {doc.title:32} {detail}")
                errors += 0 if ok else 1

    print(f"\nConcluído com {errors} problema(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
