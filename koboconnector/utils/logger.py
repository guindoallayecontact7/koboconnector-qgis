"""Journal du plugin : onglet « KoboConnector » du panneau des messages de QGIS.
Tout texte passe par ``redact`` : aucun jeton ne peut y apparaître."""

import logging

from ..core.security import redact

TAG = "KoboConnector"
_LEVELS = {"info": 0, "warning": 1, "error": 2, "success": 3}


def log(level: str, message: str) -> None:
    text = redact(str(message))
    try:
        from qgis.core import Qgis, QgsMessageLog
        lvl = {"info": Qgis.MessageLevel.Info, "warning": Qgis.MessageLevel.Warning, "error": Qgis.MessageLevel.Critical,
               "success": Qgis.MessageLevel.Success}.get(level, Qgis.MessageLevel.Info)
        QgsMessageLog.logMessage(text, TAG, lvl)
    except Exception:  # hors QGIS (tests) : journal Python standard
        logging.getLogger(TAG).log({"warning": logging.WARNING, "error": logging.ERROR}.get(level, logging.INFO), text)
