#!/usr/bin/env python3
"""Ferramenta de depuração: pesquisa pelo terminal e imprime um resumo.

Não é uma CLI de produto; serve para inspecionar o núcleo sem abrir a GUI.
"""

from __future__ import annotations

import argparse
import sys

from arch_reference.search.engine import SearchService


def main() -> int:
    parser = argparse.ArgumentParser(description="Arch Reference (modo de depuração)")
    parser.add_argument("query", nargs="+", help="termos da pesquisa")
    parser.add_argument("--limit", type=int, default=8, help="máximo de resultados por seção")
    parser.add_argument(
        "--distro",
        default="arch",
        help="distribuição-alvo (arch, fedora, debian, ubuntu, mint, opensuse, bazzite)",
    )
    args = parser.parse_args()

    results = SearchService().search(" ".join(args.query), distro=args.distro)
    print(
        f"alvo: {results.target_name} | modo: {results.mode} | "
        f"{results.elapsed_ms} ms | offline: {results.offline}"
    )
    print("termos:", ", ".join(results.terms))

    print("\nFERRAMENTAS")
    for tool in results.tools[: args.limit]:
        packages = ", ".join(f"{p.name} ({p.repo})" for p in tool.packages[:3])
        print(f"  [{tool.score:6.2f}] {tool.name} — {tool.category}")
        print(f"           {tool.summary}")
        print(f"           pacotes: {packages}")
        for doc in tool.docs:
            print(f"           doc: {doc.url}")

    print("\nDIOLINUX")
    for doc in results.diolinux[: args.limit]:
        print(f"  {doc.title} — {doc.url}")
        if doc.excerpt:
            print(f"    {doc.excerpt[:220]}")

    print("\nDOCUMENTAÇÃO")
    for doc in results.docs[: args.limit]:
        kind = doc.source.kind if doc.source else "?"
        print(f"  [{kind}] {doc.title} [{doc.language}] {doc.url}")
        if doc.excerpt:
            print(f"    {doc.excerpt[:220]}")

    if results.warnings:
        print("\nAVISOS")
        for warning in results.warnings:
            print("  -", warning)
    return 0


if __name__ == "__main__":
    sys.exit(main())
