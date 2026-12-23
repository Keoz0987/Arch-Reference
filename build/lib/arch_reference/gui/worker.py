"""Execução da busca fora da thread da interface."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from ..models import SearchResults
from ..search.engine import SearchService


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class SearchWorker(QRunnable):
    def __init__(self, service: SearchService, query: str) -> None:
        super().__init__()
        self.service = service
        self.query = query
        self.signals = WorkerSignals()

    def run(self) -> None:  # pragma: no cover - executado em thread Qt
        try:
            result: SearchResults = self.service.search(self.query)
        except Exception as exc:  # noqa: BLE001 - a GUI precisa mostrar o erro
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.signals.finished.emit(result)
