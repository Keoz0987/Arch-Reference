"""Smoke test do Flatpak: busca real, cache e janela offscreen.

Executado dentro do sandbox com:
  flatpak run --command=python3 --filesystem=<projeto>:ro \
    io.github.archreference.ArchReference /caminho/flatpak_smoke.py
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    print("cache env:", os.environ.get("XDG_CACHE_HOME"))
    print("home:", os.path.expanduser("~"))

    from arch_reference.host import cache_dir

    print("cache dir:", cache_dir())

    from arch_reference.search.engine import SearchService

    service = SearchService()

    tools = service.search("quero ver fps nos jogos")
    print("modo ferramentas:", tools.mode)
    print("offline:", tools.offline)
    print("ferramentas:", [tool.name for tool in tools.tools[:6]])
    print("docs:", [doc.title for doc in tools.docs[:4]])
    if not tools.tools:
        print("ERRO: nenhuma ferramenta retornada", file=sys.stderr)
        return 1

    problems = service.search("gamescope não abre")
    print("modo problemas:", problems.mode)
    print("docs problemas:", [doc.title for doc in problems.docs[:4]])
    if problems.mode != "problems":
        print("ERRO: modo problemas não detectado", file=sys.stderr)
        return 1

    # O mesmo binário precisa pesquisar para outra distribuição sem confundir
    # o host (Bazzite) com o alvo. Este teste não exige que o Repology esteja
    # no ar: apenas confere o alvo e mostra o que foi traduzido.
    fedora = service.search("monitorar fps nos jogos", distro="fedora")
    print("alvo Fedora:", fedora.target_name)
    print("ferramentas Fedora:", [tool.name for tool in fedora.tools[:4]])
    print(
        "comandos Fedora:",
        [command.command for tool in fedora.tools for command in tool.commands][:3],
    )
    if fedora.target_name != "Fedora Linux":
        print("ERRO: alvo Fedora não respeitado", file=sys.stderr)
        return 1

    # O smoke test roda sem tela; forçamos offscreen mesmo que o manifesto
    # defina Wayland para o uso normal.
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from arch_reference.gui.window import MainWindow

    app = QApplication([])
    window = MainWindow()
    window.show()
    QTimer.singleShot(1200, app.quit)
    app.exec()
    print("janela: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
