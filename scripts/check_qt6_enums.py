"""Cherche les énumérations Qt et QGIS écrites sans leur nom d'énumération (refusées par Qt6
et par la vérification Qt6 de plugins.qgis.org), par exemple :

    Qt.AlignTop                        -> Qt.AlignmentFlag.AlignTop
    QgsFileWidget.SaveFile             -> QgsFileWidget.StorageMode.SaveFile
    QgsMapLayerProxyModel.VectorLayer  -> QgsMapLayerProxyModel.Filter.VectorLayer

À lancer avec le Python de QGIS :
    python-qgis-ltr.bat scripts/check_qt6_enums.py koboconnector [--apply]
Code de sortie 1 s'il reste des énumérations à corriger (sans --apply).
"""

import ast
import glob
import importlib
import io
import os
import sys

SKIP_TYPES = {"function", "builtin_function_or_method", "method_descriptor", "pyqtBoundSignal", "pyqtSignal",
              "wrappertype", "sipwrappertype", "staticmethod", "classmethod", "property"}


def resolve(module: str, name: str):
    try:
        mod = importlib.import_module(module)
    except ImportError:
        return None
    return getattr(mod, name, None)


def scan_file(path: str, apply: bool):
    src = io.open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    imported = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and (n.module.startswith("qgis.") or n.module == "qgis"):
            for a in n.names:
                obj = resolve(n.module, a.name)
                if obj is not None:
                    imported[a.asname or a.name] = obj
    found = []
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in imported):
            continue
        cls = imported[n.value.id]
        if n.value.id == "QVariant" or not hasattr(cls, n.attr):
            continue
        v = getattr(cls, n.attr)
        t = type(v)
        if t.__name__ in SKIP_TYPES or isinstance(v, type) or not isinstance(v, int):
            continue
        ename = t.__name__
        if ename == n.attr or ename in ("int", "bool"):
            continue
        if not (hasattr(cls, ename) and getattr(getattr(cls, ename), n.attr, None) is not None):
            # énumération déplacée dans Qgis et gardée sous un alias de la classe
            # (QgsMapLayerProxyModel.Filter = Qgis.LayerFilter) : chercher cet alias
            ename = next((a for a in dir(cls) if not a.startswith("_") and a != n.attr
                          and isinstance(getattr(cls, a, None), type)
                          and getattr(getattr(cls, a), n.attr, None) is not None), "")
            if not ename:
                continue
        found.append((n.lineno, n.col_offset, n.end_col_offset, n.value.id, ename, n.attr))
    if apply and found:
        lines = src.split("\n")
        for (ln, c, ec, base, ename, attr) in sorted(set(found), reverse=True):
            b = lines[ln - 1].encode("utf-8")
            assert b[c:ec] == f"{base}.{attr}".encode(), (path, ln)
            lines[ln - 1] = (b[:c] + f"{base}.{ename}.{attr}".encode() + b[ec:]).decode("utf-8")
        io.open(path, "w", encoding="utf-8", newline="").write("\n".join(lines))
    return sorted(set(found))


def main(argv):
    apply = "--apply" in argv
    roots = [a for a in argv if not a.startswith("--")] or ["."]
    total = 0
    for root in roots:
        files = [root] if root.endswith(".py") else glob.glob(os.path.join(root, "**", "*.py"), recursive=True)
        for p in sorted(files):
            for (ln, c, _ec, base, ename, attr) in scan_file(p, apply):
                total += 1
                print(f"{p}:{ln}:{c + 1}: {base}.{attr} -> {base}.{ename}.{attr}")
    print(f"{total} énumération(s) {'corrigée(s)' if apply else 'à corriger'}")
    return 1 if total and not apply else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
