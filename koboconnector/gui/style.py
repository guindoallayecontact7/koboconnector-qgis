"""Charte graphique : vert (collecte KoboToolbox), bleu (données géospatiales), fond blanc,
surfaces gris clair. Feuille de style limitée à la fenêtre du plugin."""

GREEN = "#1E9E6A"
GREEN_DARK = "#167A52"
GREEN_SOFT = "#E6F5EE"
BLUE = "#1F6FB2"
BLUE_DARK = "#17568C"
BLUE_SOFT = "#E7F0F9"
TEXT = "#1D2733"
MUTED = "#5F6B7A"
BORDER = "#DDE3EA"
SURFACE = "#F4F6F8"
WHITE = "#FFFFFF"
RED = "#C0392B"
RED_SOFT = "#FBEAEA"
AMBER = "#B7791F"
AMBER_SOFT = "#FDF4E3"

QSS = f"""
QDialog#KoboConnectorMain {{ background: {WHITE}; }}
QWidget#Sidebar {{ background: {SURFACE}; border-right: 1px solid {BORDER}; }}
QListWidget#Nav {{ background: transparent; border: none; outline: 0; font-size: 10pt; }}
QListWidget#Nav::item {{ padding: 9px 12px; margin: 1px 8px; border-radius: 6px; color: {TEXT}; }}
QListWidget#Nav::item:hover {{ background: #E9EDF1; }}
QListWidget#Nav::item:selected {{ background: {WHITE}; color: {GREEN_DARK}; border-left: 3px solid {GREEN}; font-weight: 600; }}
QLabel#Brand {{ font-size: 12pt; font-weight: 700; color: {TEXT}; }}
QLabel#Slogan {{ color: {MUTED}; font-size: 7.5pt; }}
QWidget#Header {{ background: {WHITE}; border-bottom: 1px solid {BORDER}; }}
QLabel#PageTitle {{ font-size: 15pt; font-weight: 600; color: {TEXT}; }}
QLabel#Subtitle {{ color: {MUTED}; }}
QLabel#ConnBadge {{ padding: 4px 10px; border-radius: 11px; background: {SURFACE}; color: {MUTED}; }}
QLabel#ConnBadge[state="on"] {{ background: {GREEN_SOFT}; color: {GREEN_DARK}; }}
QLabel#SectionTitle {{ font-size: 11pt; font-weight: 600; color: {TEXT}; margin-top: 6px; }}
QLabel#Hint {{ color: {MUTED}; font-size: 8.5pt; }}
QFrame#Card {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#CardValue {{ font-size: 18pt; font-weight: 700; color: {TEXT}; }}
QLabel#CardLabel {{ color: {MUTED}; font-size: 9pt; }}
QFrame#Panel {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; }}
QPushButton {{ padding: 6px 14px; border-radius: 6px; border: 1px solid {BORDER}; background: {WHITE}; color: {TEXT}; }}
QPushButton:hover {{ background: {SURFACE}; }}
QPushButton:disabled {{ color: #A0A9B4; background: {SURFACE}; }}
QPushButton[kind="primary"] {{ background: {GREEN}; border: 1px solid {GREEN}; color: white; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {GREEN_DARK}; }}
QPushButton[kind="primary"]:disabled {{ background: #9FD3BC; border-color: #9FD3BC; color: white; }}
QPushButton[kind="secondary"] {{ background: {BLUE}; border: 1px solid {BLUE}; color: white; font-weight: 600; }}
QPushButton[kind="secondary"]:hover {{ background: {BLUE_DARK}; }}
QPushButton[kind="danger"] {{ color: {RED}; border-color: #E8B4AE; }}
QPushButton[kind="link"] {{ border: none; color: {BLUE}; background: transparent; padding: 2px 4px; text-align: left; }}
QLineEdit, QComboBox, QSpinBox, QDateEdit, QPlainTextEdit, QTextBrowser {{ border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 6px; background: {WHITE}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{ border: 1px solid {BLUE}; }}
QTableWidget, QTreeWidget {{ border: 1px solid {BORDER}; border-radius: 6px; gridline-color: #EEF1F4; background: {WHITE};
    alternate-background-color: #FAFBFC; selection-background-color: {BLUE_SOFT}; selection-color: {TEXT}; }}
QHeaderView::section {{ background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER}; padding: 5px; font-weight: 600; color: {TEXT}; }}
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 6px; background: {SURFACE}; text-align: center; height: 16px; }}
QProgressBar::chunk {{ border-radius: 5px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {GREEN}, stop:1 {BLUE}); }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 8px; margin-top: 12px; padding-top: 8px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {TEXT}; }}
QLabel#Banner {{ padding: 8px 12px; border-radius: 6px; }}
QLabel#Banner[level="info"] {{ background: {BLUE_SOFT}; color: {BLUE_DARK}; }}
QLabel#Banner[level="success"] {{ background: {GREEN_SOFT}; color: {GREEN_DARK}; }}
QLabel#Banner[level="warning"] {{ background: {AMBER_SOFT}; color: {AMBER}; }}
QLabel#Banner[level="error"] {{ background: {RED_SOFT}; color: {RED}; }}
QLabel#Step {{ padding: 4px 8px; border-radius: 10px; color: {MUTED}; }}
QLabel#Step[state="current"] {{ background: {GREEN}; color: white; font-weight: 600; }}
QLabel#Step[state="done"] {{ color: {GREEN_DARK}; }}
QScrollArea {{ border: none; background: transparent; }}
"""
