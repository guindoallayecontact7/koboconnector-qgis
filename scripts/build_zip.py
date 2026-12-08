"""Construit le ZIP installable de KoboConnector et vérifie sa structure.

Usage : python scripts/build_zip.py
Sortie : dist/KoboConnector_<version>.zip (version lue dans koboconnector/metadata.txt)

Le ZIP contient directement le dossier ``koboconnector/`` (exigence de QGIS). Les fichiers
README, CHANGELOG, LICENSE et le guide d'utilisation y sont copiés.
"""
import configparser
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = "koboconnector"
SRC = os.path.join(ROOT, PLUGIN)
DIST = os.path.join(ROOT, "dist")

EXCLUDE_DIRS = {"__pycache__", ".git", ".pytest_cache", ".idea", ".vscode"}
EXCLUDE_EXT = {".pyc", ".pyo", ".bak", ".orig", ".log"}
EXTRA = [("README.md", "README.md"), ("CHANGELOG.md", "CHANGELOG.md"), ("LICENSE", "LICENSE"),
         ("docs/USER_GUIDE.md", "docs/USER_GUIDE.md"), ("docs/INSTALLATION.md", "docs/INSTALLATION.md")]
# motifs qui ne doivent jamais se retrouver dans le paquet
SECRET_PATTERNS = [re.compile(rb"KOBO_TOKEN\s*=\s*\S{10,}"), re.compile(rb"Token [0-9a-f]{40}")]
REQUIRED = ["__init__.py", "metadata.txt", "icon.png", "plugin.py", "LICENSE", "docs/USER_GUIDE.md"]


def read_metadata():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(os.path.join(SRC, "metadata.txt"), encoding="utf-8")
    return cp["general"]


def check_version(meta):
    init = open(os.path.join(SRC, "__init__.py"), encoding="utf-8").read()
    m = re.search(r'__version__\s*=\s*"([^"]+)"', init)
    if not m or m.group(1) != meta["version"]:
        sys.exit(f"Version différente : metadata.txt={meta['version']} __init__.py={m and m.group(1)}")


def build(meta) -> str:
    os.makedirs(DIST, exist_ok=True)
    path = os.path.join(DIST, f"KoboConnector_{meta['version']}.zip")
    if os.path.exists(path):
        os.remove(path)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, dirs, files in os.walk(SRC):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
            for f in sorted(files):
                if os.path.splitext(f)[1].lower() in EXCLUDE_EXT:
                    continue
                full = os.path.join(folder, f)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                z.write(full, rel)
        present = set(z.namelist())
        for src, dest in EXTRA:
            arc = f"{PLUGIN}/{dest}"
            if arc not in present:
                z.write(os.path.join(ROOT, src), arc)
    return path


def verify(path, meta):
    problems = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bad = z.testzip()
        if bad:
            problems.append(f"fichier corrompu : {bad}")
        roots = {n.split("/")[0] for n in names}
        if roots != {PLUGIN}:
            problems.append(f"racine inattendue : {sorted(roots)}")
        for req in REQUIRED:
            if f"{PLUGIN}/{req}" not in names:
                problems.append(f"manquant : {req}")
        for n in names:
            if "__pycache__" in n or n.endswith((".pyc", ".pyo")):
                problems.append(f"fichier compilé : {n}")
            if "\\" in n:
                problems.append(f"séparateur Windows : {n}")
            data = z.read(n)
            for pat in SECRET_PATTERNS:
                if pat.search(data):
                    problems.append(f"motif de secret dans {n}")
        md = z.read(f"{PLUGIN}/metadata.txt").decode("utf-8")
        for key in ("name", "qgisMinimumVersion", "description", "about", "version", "author", "email"):
            if not re.search(rf"^{key}=.+", md, re.M):
                problems.append(f"metadata.txt : {key} absent ou vide")
        size = sum(i.file_size for i in z.infolist())
    return names, size, problems


def main():
    meta = read_metadata()
    check_version(meta)
    path = build(meta)
    names, size, problems = verify(path, meta)
    print(f"ZIP : {path}")
    print(f"{len(names)} fichiers, {size / 1024:.0f} Ko décompressés, {os.path.getsize(path) / 1024:.0f} Ko compressés")
    if problems:
        print("PROBLÈMES :")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("Structure vérifiée : racine koboconnector/, fichiers requis présents, aucun cache, aucun secret.")


if __name__ == "__main__":
    main()
