from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton,
    QTextBrowser, QTextEdit, QVBoxLayout,
)


class HelpDialog(QDialog):
    """Each second-level heading in the local guide is a searchable topic."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Family Video Editor Help")
        self.resize(870, 585)
        guide = Path(__file__).with_name("GUIDE.md").read_text(encoding="utf8")
        self.pages = {}
        for section in guide.split("\n## ")[1:]:
            title, body = section.split("\n", 1)
            self.pages[title] = body.strip()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(QLabel("Editor help", objectName="title"))
        header.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search help   Ctrl+F")
        self.search.setMinimumWidth(275)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Search help")
        header.addWidget(self.search)
        layout.addLayout(header)

        content = QHBoxLayout()
        self.topics = QListWidget(objectName="topics")
        self.topics.setAccessibleName("Help topics")
        self.topics.setFixedWidth(222)
        self.page = QTextBrowser(objectName="guide")
        self.page.setOpenLinks(False)
        content.addWidget(self.topics)
        content.addWidget(self.page, 1)
        layout.addLayout(content, 1)
        footer = QHBoxLayout()
        footer.addWidget(QLabel("Keep this window open while you edit."))
        footer.addStretch()
        close = QPushButton("Close")
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

        self.search.textChanged.connect(self.filter_topics)
        self.topics.currentTextChanged.connect(self.display)
        self.search.returnPressed.connect(self.topics.setFocus)
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.focus_search)
        self.filter_topics("")

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def filter_topics(self, query):
        query = query.strip().casefold()
        matches = [title for title, body in self.pages.items()
                   if query in (title + "\n" + body.replace("**", "")).casefold()]
        matches.sort(key=lambda title: query not in title.casefold())
        self.topics.clear()
        self.topics.addItems(matches)
        if matches:
            self.topics.setCurrentRow(0)
        else:
            self.page.setPlainText("No matching topics. Try a shorter search or clear the search box.")

    def display(self, title):
        if not title:
            return
        self.page.setMarkdown(f"## {title}\n\n{self.pages[title]}")
        query = self.search.text().strip()
        highlights = []
        if query:
            cursor = self.page.document().find(query)
            while not cursor.isNull():
                hit = QTextEdit.ExtraSelection()
                hit.cursor = cursor
                hit.format.setBackground(QColor("#ffd07a"))
                hit.format.setForeground(QColor("#10151e"))
                highlights.append(hit)
                cursor = self.page.document().find(query, cursor)
        self.page.setExtraSelections(highlights)
        self.page.verticalScrollBar().setValue(0)
        if highlights:
            cursor = highlights[0].cursor
            cursor.clearSelection()
            self.page.setTextCursor(cursor)
            self.page.ensureCursorVisible()


def show_help(parent, topic=None):
    dialog = getattr(parent, "help_dialog", None)
    if dialog is None:
        dialog = parent.help_dialog = HelpDialog(parent)
    if topic:
        dialog.search.clear()
        dialog.topics.setCurrentRow(list(dialog.pages).index(topic))
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    dialog.focus_search()
