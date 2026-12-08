"""KoboConnector : extension QGIS pour échanger des données avec KoboToolbox.

Connect. Transfer. Synchronize.
"""

__version__ = "1.2.0"


def classFactory(iface):  # noqa: N802 (nom imposé par QGIS)
    from .plugin import KoboConnectorPlugin
    return KoboConnectorPlugin(iface)
