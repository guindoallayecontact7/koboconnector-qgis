"""Contrôle qualité d'une collecte : précision GPS, durée d'entretien, positions en double,
points hors de la zone d'étude, synthèse par agent.

Ce module ne dépend pas de QGIS. La lecture de la couche et la création des couches de
résultat sont dans ``gis/monitoring.py``.
"""

import datetime as dt
import math
from dataclasses import dataclass, field
from statistics import median
from typing import Dict, Iterable, List, Optional, Set

GPS_MISSING = "gps_missing"
GPS_ACCURACY = "gps_accuracy"
TOO_SHORT = "too_short"
TOO_LONG = "too_long"
DUPLICATE = "duplicate_position"
OUTSIDE = "outside_area"
ISSUES = [GPS_MISSING, GPS_ACCURACY, TOO_SHORT, TOO_LONG, DUPLICATE, OUTSIDE]

EARTH_RADIUS_M = 6371008.8


@dataclass
class QcSettings:
    max_accuracy_m: float = 20.0      # 0 = pas de contrôle
    min_duration_min: float = 5.0     # 0 = pas de contrôle
    max_duration_min: float = 180.0   # 0 = pas de contrôle
    duplicate_distance_m: float = 10.0  # 0 = pas de contrôle


@dataclass
class Record:
    kobo_id: int
    agent: str = ""
    lon: Optional[float] = None
    lat: Optional[float] = None
    accuracy_m: Optional[float] = None
    start: Optional[dt.datetime] = None
    end: Optional[dt.datetime] = None

    @property
    def duration_min(self) -> Optional[float]:
        if self.start is None or self.end is None:
            return None
        a, b = self.start, self.end
        if (a.tzinfo is None) != (b.tzinfo is None):   # une heure avec fuseau, l'autre sans
            a, b = a.replace(tzinfo=None), b.replace(tzinfo=None)
        return (b - a).total_seconds() / 60.0


@dataclass
class AgentSummary:
    agent: str
    total: int = 0
    flagged: int = 0
    median_duration_min: Optional[float] = None


@dataclass
class QcReport:
    total: int = 0
    issues: Dict[int, List[str]] = field(default_factory=dict)       # kobo_id -> codes
    duplicate_of: Dict[int, List[int]] = field(default_factory=dict)  # kobo_id -> voisins proches
    agents: List[AgentSummary] = field(default_factory=list)

    @property
    def flagged(self) -> int:
        return len(self.issues)

    def count(self, code: str) -> int:
        return sum(1 for codes in self.issues.values() if code in codes)


def distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Distance orthodromique (haversine) en mètres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def find_duplicates(records: Iterable[Record], max_distance_m: float) -> Dict[int, List[int]]:
    """Soumissions dont la position est à moins de ``max_distance_m`` d'une autre.

    Les points sont rangés dans une grille de mailles un peu plus grandes que la distance,
    puis comparés aux seuls points des mailles voisines."""
    pts = [r for r in records if r.lon is not None and r.lat is not None]
    out: Dict[int, List[int]] = {}
    if max_distance_m <= 0 or len(pts) < 2:
        return out
    cell_lat = max_distance_m / 111_000.0 * 1.01
    grid: Dict[tuple, List[Record]] = {}
    for r in pts:
        cell_lon = cell_lat / max(0.01, math.cos(math.radians(r.lat)))
        grid.setdefault((int(math.floor(r.lat / cell_lat)), int(math.floor(r.lon / cell_lon))), []).append(r)
    for r in pts:
        cell_lon = cell_lat / max(0.01, math.cos(math.radians(r.lat)))
        ci, cj = int(math.floor(r.lat / cell_lat)), int(math.floor(r.lon / cell_lon))
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for o in grid.get((ci + di, cj + dj), ()):
                    if o.kobo_id != r.kobo_id and distance_m(r.lon, r.lat, o.lon, o.lat) <= max_distance_m:
                        out.setdefault(r.kobo_id, []).append(o.kobo_id)
    return {k: sorted(set(v)) for k, v in out.items()}


def check(records: List[Record], settings: QcSettings = QcSettings(),
          outside_ids: Optional[Set[int]] = None) -> QcReport:
    """Applique les contrôles. ``outside_ids`` : soumissions hors de la zone d'étude,
    calculées par la partie SIG (None = pas de zone choisie)."""
    rep = QcReport(total=len(records))
    rep.duplicate_of = find_duplicates(records, settings.duplicate_distance_m)
    for r in records:
        codes = []
        if r.lon is None or r.lat is None:
            codes.append(GPS_MISSING)
        elif settings.max_accuracy_m > 0 and r.accuracy_m is not None and r.accuracy_m > settings.max_accuracy_m:
            codes.append(GPS_ACCURACY)
        d = r.duration_min
        if d is not None:
            if settings.min_duration_min > 0 and d < settings.min_duration_min:
                codes.append(TOO_SHORT)
            elif settings.max_duration_min > 0 and d > settings.max_duration_min:
                codes.append(TOO_LONG)
        if r.kobo_id in rep.duplicate_of:
            codes.append(DUPLICATE)
        if outside_ids is not None and r.kobo_id in outside_ids:
            codes.append(OUTSIDE)
        if codes:
            rep.issues[r.kobo_id] = codes
    by_agent: Dict[str, List[Record]] = {}
    for r in records:
        by_agent.setdefault(r.agent or "", []).append(r)
    for agent in sorted(by_agent, key=lambda a: (-len(by_agent[a]), a)):
        rs = by_agent[agent]
        durations = [d for d in (r.duration_min for r in rs) if d is not None and d >= 0]
        rep.agents.append(AgentSummary(agent, len(rs), sum(1 for r in rs if r.kobo_id in rep.issues),
                                       round(median(durations), 1) if durations else None))
    return rep


def coverage_rate(count: int, target) -> Optional[float]:
    """Taux de réalisation en % (None si pas d'objectif utilisable)."""
    try:
        t = float(target)
    except (TypeError, ValueError):
        return None
    if t <= 0 or math.isnan(t):
        return None
    return round(100.0 * count / t, 1)
