"""Janela principal do Arch Reference (PySide6, sem firulas)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..arch.commands import install_commands
from ..host import detect_host, target_notice
from ..models import SearchResults, ToolResult
from ..search.engine import SearchService
from .render import doc_html, empty_html, tool_html, warnings_html
from .worker import SearchWorker

EXAMPLES = [
    "jogos",
    "monitorar fps nos jogos",
    "meu jogo não abre no gamescope",
    "monitorar temperatura da gpu",
    "btop",
]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Arch Reference")
        self.resize(1120, 720)

        self.host = detect_host()
        self.service = SearchService()
        self.pool = QThreadPool.globalInstance()
        self._worker: SearchWorker | None = None
        self._running = False
        self._results: SearchResults | None = None
        self._current_tool: ToolResult | None = None
        self._current_doc = None

        self._build_ui()
        self._show_empty()
        self._update_buttons()

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(8)

        title = QLabel("Arch Reference")
        title.setStyleSheet("font-size: 20pt; font-weight: 700;")
        subtitle = QLabel(target_notice(self.host))
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #546e7a; font-size: 9.5pt;")

        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch(1)
        layout.addLayout(header)
        layout.addWidget(subtitle)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Ex.: monitorar FPS nos jogos · jogo não abre no Gamescope · btop"
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.returnPressed.connect(self.start_search)

        self.search_button = QPushButton("Pesquisar")
        self.search_button.setCursor(Qt.PointingHandCursor)
        self.search_button.clicked.connect(self.start_search)

        search_row = QHBoxLayout()
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_button)
        layout.addLayout(search_row)

        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        self.warning_label.setTextFormat(Qt.RichText)
        self.warning_label.hide()
        layout.addWidget(self.warning_label)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.itemSelectionChanged.connect(self._show_selected)

        self.detail = QTextBrowser()
        self.detail.setOpenLinks(False)
        self.detail.setOpenExternalLinks(False)
        self.detail.anchorClicked.connect(self._on_anchor)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.tree)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([340, 780])
        layout.addWidget(splitter, 1)

        self.status_label = QLabel("Pronto.")
        self.status_label.setStyleSheet("color: #546e7a; font-size: 9pt;")

        self.copy_button = QPushButton("Copiar comando")
        self.copy_button.clicked.connect(self._copy_command)
        self.doc_button = QPushButton("Abrir documentação")
        self.doc_button.clicked.connect(self._open_documentation)
        self.source_button = QPushButton("Abrir fonte")
        self.source_button.clicked.connect(self._open_source)

        buttons = QHBoxLayout()
        buttons.addWidget(self.status_label, 1)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.doc_button)
        buttons.addWidget(self.source_button)
        layout.addLayout(buttons)

        self.setCentralWidget(central)

        shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        shortcut.activated.connect(self._focus_search)

    def _focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _show_empty(self) -> None:
        self.detail.setHtml(empty_html(EXAMPLES))

    # ------------------------------------------------------------ busca
    def start_search(self) -> None:
        query = self.search_input.text().strip()
        if not query or self._running:
            return
        self._running = True
        self.search_button.setEnabled(False)
        self.status_label.setText("Pesquisando nos repositórios oficiais, AUR e ArchWiki…")
        self.warning_label.hide()

        worker = SearchWorker(self.service, query)
        worker.signals.finished.connect(self._on_results)
        worker.signals.failed.connect(self._on_error)
        self._worker = worker
        self.pool.start(worker)

    def _on_results(self, results: SearchResults) -> None:
        self._running = False
        self.search_button.setEnabled(True)
        self._results = results
        self._populate(results)

        mode = "problema técnico" if results.mode == "problems" else "ferramentas"
        status = (
            f"{len(results.tools)} ferramentas · {len(results.docs)} páginas · "
            f"{results.elapsed_ms} ms · modo: {mode}"
        )
        if results.offline:
            status += " · offline (cache)"
        self.status_label.setText(status)

        warning = warnings_html(results.warnings, results.offline, results.elapsed_ms)
        if warning:
            self.warning_label.setText(warning)
            self.warning_label.show()
        else:
            self.warning_label.hide()

    def _on_error(self, message: str) -> None:
        self._running = False
        self.search_button.setEnabled(True)
        self.status_label.setText("A busca falhou.")
        self.warning_label.setText(
            f'<div style="background:#ffebee; border:1px solid #ef9a9a; padding:6px 10px;">'
            f"Erro na busca: {message}</div>"
        )
        self.warning_label.show()

    def _populate(self, results: SearchResults) -> None:
        self.tree.clear()
        self._current_tool = None
        self._current_doc = None

        tool_root = QTreeWidgetItem([f"Ferramentas ({len(results.tools)})"])
        doc_root = QTreeWidgetItem([f"Documentação ({len(results.docs)})"])

        for index, tool in enumerate(results.tools):
            item = QTreeWidgetItem([f"{tool.name}  ·  {tool.category}"])
            item.setData(0, Qt.UserRole, ("tool", index))
            tool_root.addChild(item)
        for index, doc in enumerate(results.docs):
            label = doc.title + (f"  ·  {doc.section}" if doc.section else "")
            item = QTreeWidgetItem([label])
            item.setData(0, Qt.UserRole, ("doc", index))
            doc_root.addChild(item)

        self.tree.addTopLevelItem(tool_root)
        self.tree.addTopLevelItem(doc_root)
        tool_root.setExpanded(True)
        doc_root.setExpanded(True)

        first = None
        if results.mode == "problems" and doc_root.childCount():
            first = doc_root.child(0)
        elif tool_root.childCount():
            first = tool_root.child(0)
        elif doc_root.childCount():
            first = doc_root.child(0)

        if first is not None:
            self.tree.setCurrentItem(first)
        else:
            self.detail.setHtml(
                "<h2>Nenhum resultado</h2>"
                "<p>Nenhuma fonte retornou resultados. Tente termos mais específicos "
                "ou em inglês.</p>"
            )
        self._update_buttons()

    # --------------------------------------------------------- seleção
    def _show_selected(self) -> None:
        item = self.tree.currentItem()
        if item is None or self._results is None:
            return
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        kind, index = data
        self._current_tool = None
        self._current_doc = None
        if kind == "tool" and 0 <= index < len(self._results.tools):
            self._current_tool = self._results.tools[index]
            self.detail.setHtml(tool_html(self._current_tool))
        elif kind == "doc" and 0 <= index < len(self._results.docs):
            self._current_doc = self._results.docs[index]
            self.detail.setHtml(doc_html(self._current_doc))
        self._update_buttons()

    def _update_buttons(self) -> None:
        tool = self._current_tool
        doc = self._current_doc
        self.copy_button.setEnabled(bool(tool and install_commands(tool.packages)))
        self.doc_button.setEnabled(
            bool((tool and tool.docs) or doc)
        )
        self.source_button.setEnabled(
            bool(
                (tool and tool.primary_package and tool.primary_package.source)
                or (doc and doc.source)
            )
        )

    # ----------------------------------------------------------- ações
    def _copy_command(self) -> None:
        if self._current_tool is None:
            return
        commands = install_commands(self._current_tool.packages)
        if not commands:
            return
        QApplication.clipboard().setText(commands[0].command)
        self.status_label.setText("Comando copiado — destinado ao Arch Linux.")

    def _open_documentation(self) -> None:
        url = None
        if self._current_tool and self._current_tool.docs:
            url = self._current_tool.docs[0].url
        elif self._current_doc is not None:
            url = self._current_doc.url
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _open_source(self) -> None:
        url = None
        if self._current_tool and self._current_tool.primary_package:
            source = self._current_tool.primary_package.source
            url = source.url if source else None
        elif self._current_doc is not None and self._current_doc.source:
            url = self._current_doc.source.url
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _on_anchor(self, url: QUrl) -> None:
        if url.scheme() == "search":
            self.search_input.setText(url.path() or url.toString()[len("search:") :])
            self.start_search()
            return
        QDesktopServices.openUrl(url)
