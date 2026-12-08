"""Composants d'interface réutilisables."""

import os
from typing import List, Optional

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QIcon
from qgis.PyQt.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar,
                                 QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..utils.i18n import tr

ICONS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "icons")


def icon(name: str) -> QIcon:
    path = os.path.join(ICONS, f"{name}.svg")
    return QIcon(path) if os.path.exists(path) else QIcon()


def button(text: str, kind: str = "", slot=None, icon_name: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if icon_name:
        b.setIcon(icon(icon_name))
    if slot:
        b.clicked.connect(slot)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def section(text: str) -> QLabel:
    return label(text, "SectionTitle")


def hint(text: str) -> QLabel:
    return label(text, "Hint", wrap=True)


def repolish(w: QWidget):
    w.style().unpolish(w)
    w.style().polish(w)


class Banner(QLabel):
    """Message contextuel coloré (info, success, warning, error)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Banner")
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.hide()

    def show_message(self, text: str, level: str = "info"):
        self.setProperty("level", level)
        self.setText(text)
        repolish(self)
        self.setVisible(bool(text))

    def clear_message(self):
        self.setText("")
        self.hide()


class Card(QFrame):
    """Carte d'indicateur : valeur + libellé."""

    def __init__(self, title: str, value: str = "–", icon_name: str = "", accent: str = "#1E9E6A"):
        super().__init__()
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icon(icon_name).pixmap(28, 28))
            ic.setFixedSize(40, 40)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setStyleSheet(f"background: {QColor(accent).lighter(185).name()}; border-radius: 20px;")
            lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = label(value, "CardValue")
        self.title = label(title, "CardLabel", wrap=True)
        col.addWidget(self.value)
        col.addWidget(self.title)
        lay.addLayout(col, 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value, tooltip: str = ""):
        self.value.setText(str(value))
        if tooltip:
            self.setToolTip(tooltip)


class ProgressPanel(QWidget):
    """Barre de progression + message + bouton Annuler."""

    cancel_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.msg = label("", "Hint")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.cancel = button(tr("btn.cancel"), "", self.cancel_requested.emit)
        lay.addWidget(self.msg)
        lay.addWidget(self.bar, 1)
        lay.addWidget(self.cancel)
        self.hide()

    def start(self, message: str, busy: bool = False, cancelable: bool = True):
        self.msg.setText(message)
        self.bar.setRange(0, 0 if busy else 100)
        self.bar.setValue(0)
        self.cancel.setVisible(cancelable)
        self.cancel.setEnabled(True)
        self.show()

    def set_progress(self, value: float, message: Optional[str] = None):
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 100)
        self.bar.setValue(int(value))
        if message:
            self.msg.setText(message)

    def finish(self):
        self.hide()


def make_table(headers: List[str], stretch_last: bool = True, sortable: bool = False) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setStretchLastSection(stretch_last)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    t.setSortingEnabled(sortable)
    t.setWordWrap(False)
    return t


def item(value, data=None, align_right: bool = False, color: Optional[str] = None) -> QTableWidgetItem:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        it = QTableWidgetItem()
        it.setData(Qt.ItemDataRole.DisplayRole, value)
    else:
        it = QTableWidgetItem("" if value is None else str(value))
    if data is not None:
        it.setData(Qt.ItemDataRole.UserRole, data)
    if align_right:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if color:
        it.setForeground(QColor(color))
    return it


def short_date(iso: str) -> str:
    """« 2026-12-05T14:57:12.53Z » -> « 2026-12-05 14:57 »."""
    if not iso:
        return ""
    s = str(iso).replace("T", " ")
    return s[:16]


class StepBar(QWidget):
    """Indicateur des étapes d'un assistant."""

    def __init__(self, titles: List[str]):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.labels = []
        for i, t in enumerate(titles):
            lbl = label(t, "Step")
            self.labels.append(lbl)
            lay.addWidget(lbl)
            if i < len(titles) - 1:
                sep = label("›", "Hint")
                lay.addWidget(sep)
        lay.addStretch(1)

    def set_current(self, idx: int):
        for i, lbl in enumerate(self.labels):
            lbl.setProperty("state", "current" if i == idx else ("done" if i < idx else ""))
            repolish(lbl)
