"""Protections avant publication : champs à retirer et positions à généraliser.

Module sans dépendance à QGIS. Quatre traitements des positions :

- ``exact`` : position d'origine (arrondie au mètre) ;
- ``grid`` : chaque point est ramené au centre d'une maille carrée de *distance_m* ;
- ``jitter`` : chaque point est déplacé au hasard, entre un cinquième de *distance_m*
  et *distance_m* (déplacement en anneau : jamais nul) ;
- ``aggregate`` : les points sont comptés par maille ; les mailles de moins de
  *min_count* soumissions ne sont pas publiées.
"""

import math
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Set, Tuple

MODE_EXACT, MODE_GRID, MODE_JITTER, MODE_AGGREGATE = "exact", "grid", "jitter", "aggregate"
MODES = [MODE_EXACT, MODE_GRID, MODE_JITTER, MODE_AGGREGATE]

# raisons pour lesquelles un champ est décoché par défaut
R_PERSONAL, R_AGENT, R_MEDIA, R_LOCATION, R_TECHNICAL = "personal", "agent", "media", "location", "technical"

TECHNICAL_FIELDS = {"fid", "kobo_uuid", "instance_id", "form_version", "kc_hash", "kc_local_hash",
                    "kc_sync_status", "kc_synced_at", "kc_media"}
AGENT_FIELDS = {"submitted_by", "username", "deviceid", "device_id", "imei", "phonenumber", "subscriberid", "simserial"}
MEDIA_TYPES = {"image", "audio", "video", "file", "background-audio", "signature"}
LOCATION_TYPES = {"geopoint", "geotrace", "geoshape", "start-geopoint"}
# mots qui signalent une donnée personnelle (comparés sans accents ni majuscules)
PERSONAL_WORDS = {
    "nom", "noms", "name", "names", "prenom", "prenoms", "surname", "firstname", "lastname", "fullname",
    "phone", "telephone", "tel", "mobile", "portable", "whatsapp", "email", "mail", "courriel",
    "adresse", "address", "cni", "nina", "passport", "passeport", "signature", "contact",
    "naissance", "birth", "birthdate", "dob", "identite", "identity", "matricule", "photo",
}
PERSONAL_PARTS = ("phone", "telephone", "email", "passport", "passeport", "firstname", "lastname", "prenom")
# mots qui désignent l'enquêteur ou son appareil (« agent », « nom_enqueteur »…)
AGENT_WORDS = {"agent", "agents", "enqueteur", "enqueteurs", "enquetrice", "enumerator", "surveyor", "interviewer",
               "collector", "superviseur", "supervisor", "username", "device", "deviceid", "imei"}
LOCATION_WORDS = {"gps", "geopoint", "latitude", "longitude", "lat", "lon", "lng", "altitude", "accuracy",
                  "precision", "coordonnees", "coordinates", "geolocation"}

EARTH_M_PER_DEG = 111320.0


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _tokens(name: str) -> List[str]:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name or "")
    return [t for t in re.split(r"[^a-z0-9]+", _plain(spaced)) if t]


def classify_field(name: str, qtype: str = "", media: bool = False) -> str:
    """Raison de décocher le champ par défaut, ou chaîne vide si rien ne le signale."""
    low = _plain(name)
    if low in TECHNICAL_FIELDS:
        return R_TECHNICAL
    if low in AGENT_FIELDS:
        return R_AGENT
    if media or (qtype or "").lower() in MEDIA_TYPES:
        return R_MEDIA
    if (qtype or "").lower() in LOCATION_TYPES:
        return R_LOCATION
    toks = _tokens(name)
    if any(t in AGENT_WORDS for t in toks):
        return R_AGENT
    if any(t in PERSONAL_WORDS for t in toks) or any(p in low for p in PERSONAL_PARTS):
        return R_PERSONAL
    if any(t in LOCATION_WORDS for t in toks):
        return R_LOCATION
    return ""


@dataclass
class PrivacySettings:
    exclude: Set[str] = field(default_factory=set)
    mode: str = MODE_GRID
    distance_m: float = 100.0
    min_count: int = 5

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode inconnu : {self.mode}")
        if self.mode != MODE_EXACT and self.distance_m <= 0:
            raise ValueError("la distance doit être positive")
        self.min_count = max(1, int(self.min_count))


@dataclass
class Cell:
    row: int
    col: int
    count: int
    lon: float                     # centre
    lat: float
    bounds: Tuple[float, float, float, float]   # xmin, ymin, xmax, ymax (degrés)


def _cell_size(cell_m: float, lat_center: float) -> Tuple[float, float]:
    dlat = cell_m / EARTH_M_PER_DEG
    dlon = cell_m / (EARTH_M_PER_DEG * max(0.01, math.cos(math.radians(lat_center))))
    return dlon, dlat


def cell_of(lon: float, lat: float, cell_m: float) -> Tuple[int, int, Tuple[float, float, float, float]]:
    """Maille (ligne, colonne) contenant le point, et ses limites en degrés.
    La largeur en longitude est calculée à la latitude du centre de la ligne, pour
    que les mailles gardent à peu près *cell_m* de côté."""
    dlat = cell_m / EARTH_M_PER_DEG
    row = math.floor(lat / dlat)
    lat_c = (row + 0.5) * dlat
    dlon, _ = _cell_size(cell_m, lat_c)
    col = math.floor(lon / dlon)
    return row, col, (col * dlon, row * dlat, (col + 1) * dlon, (row + 1) * dlat)


def snap_to_grid(lon: float, lat: float, cell_m: float) -> Tuple[float, float]:
    _r, _c, (x0, y0, x1, y1) = cell_of(lon, lat, cell_m)
    return (x0 + x1) / 2, (y0 + y1) / 2


def jitter(lon: float, lat: float, max_m: float, rng=None) -> Tuple[float, float]:
    """Déplacement aléatoire dans un anneau [max_m/5, max_m] autour du point."""
    rng = rng or secrets.SystemRandom()
    r0 = max_m / 5
    r = math.sqrt(rng.random() * (max_m ** 2 - r0 ** 2) + r0 ** 2)
    a = rng.random() * 2 * math.pi
    dlon, dlat = _cell_size(1.0, lat)
    return lon + r * math.cos(a) * dlon, lat + r * math.sin(a) * dlat


def protect_point(lon: float, lat: float, settings: PrivacySettings, rng=None) -> Tuple[float, float]:
    """Position publiée d'un point selon le mode choisi (hors agrégation)."""
    if settings.mode == MODE_GRID:
        lon, lat = snap_to_grid(lon, lat, settings.distance_m)
    elif settings.mode == MODE_JITTER:
        lon, lat = jitter(lon, lat, settings.distance_m, rng)
    digits = 6 if settings.mode == MODE_EXACT else 5
    return round(lon, digits), round(lat, digits)


def aggregate(points: Iterable[Tuple[float, float]], cell_m: float, min_count: int) -> Tuple[List[Cell], int]:
    """Compte les points (lon, lat) par maille. Renvoie les mailles publiables et le nombre
    de points retirés (mailles trop petites). Les dates ne sont pas gardées : un cumul jour
    par jour ferait réapparaître des mailles de moins de *min_count* soumissions."""
    cells: Dict[Tuple[int, int], Cell] = {}
    for lon, lat in points:
        row, col, b = cell_of(lon, lat, cell_m)
        c = cells.get((row, col))
        if c is None:
            c = cells[(row, col)] = Cell(row, col, 0, round((b[0] + b[2]) / 2, 6), round((b[1] + b[3]) / 2, 6),
                                         tuple(round(v, 6) for v in b))
        c.count += 1
    kept = [c for c in cells.values() if c.count >= min_count]
    dropped = sum(c.count for c in cells.values() if c.count < min_count)
    kept.sort(key=lambda c: (c.row, c.col))
    return kept, dropped
