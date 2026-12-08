"""Conversion des valeurs entre QGIS et le format texte attendu par Kobo (XForm).

Formats XForm : date ``AAAA-MM-JJ``, heure ``HH:MM:SS.sss+HH:MM``, date-heure ISO 8601,
nombres avec point décimal, choix multiples séparés par une espace, géopoint
``lat lon alt précision``, géotrace/géoshape = géopoints séparés par ``;``.
"""

import datetime as dt
import math
import re
from typing import List, Optional, Sequence, Tuple

from ..core.asset_manager import Question


class ConversionError(ValueError):
    """Valeur impossible à convertir ; ``code`` sert de clé de traduction."""

    def __init__(self, code: str, value=None, hint: str = ""):
        super().__init__(code)
        self.code = code
        self.value = value
        self.hint = hint


def is_null(value) -> bool:
    if value is None:
        return True
    # QVariant NULL (PyQt5) : objet dont isNull() est vrai
    is_null_fn = getattr(value, "isNull", None)
    if callable(is_null_fn):
        try:
            return bool(is_null_fn())
        except TypeError:
            pass
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip() == ""


def _py(value):
    """Convertit les types Qt (QDate, QDateTime, QTime) en types Python."""
    for attr in ("toPyDateTime", "toPyDate", "toPyTime"):
        fn = getattr(value, attr, None)
        if callable(fn):
            return fn()
    return value


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def to_integer(value) -> str:
    if isinstance(value, bool):
        raise ConversionError("not_integer", value)
    if isinstance(value, int):
        return str(value)
    try:
        f = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ConversionError("not_integer", value)
    if not f.is_integer():
        raise ConversionError("not_integer", value, str(round(f)))
    return str(int(f))


def to_decimal(value) -> str:
    if isinstance(value, bool):
        raise ConversionError("not_number", value)
    try:
        f = float(str(value).strip().replace(",", ".")) if not isinstance(value, (int, float)) else float(value)
    except ValueError:
        raise ConversionError("not_number", value)
    if math.isinf(f) or math.isnan(f):
        raise ConversionError("not_number", value)
    text = repr(f)
    return text[:-2] if text.endswith(".0") else text


_DATE_PATTERNS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y")


def to_date(value) -> str:
    value = _py(value)
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    text = str(value).strip()
    for pat in _DATE_PATTERNS:
        try:
            return dt.datetime.strptime(text[:10], pat).date().isoformat()
        except ValueError:
            continue
    raise ConversionError("not_date", value, "AAAA-MM-JJ")


def to_time(value) -> str:
    value = _py(value)
    if isinstance(value, dt.datetime):
        value = value.time()
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S.000") + "+00:00"
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?", str(value).strip())
    if not m:
        raise ConversionError("not_time", value, "HH:MM")
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if h > 23 or mi > 59 or s > 59:
        raise ConversionError("not_time", value, "HH:MM")
    return f"{h:02d}:{mi:02d}:{s:02d}.000+00:00"


def to_datetime(value) -> str:
    value = _py(value)
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt.timezone.utc)
        return value.isoformat(timespec="milliseconds")
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc).isoformat(timespec="milliseconds")
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        for pat in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M"):
            try:
                parsed = dt.datetime.strptime(text, pat)
                break
            except ValueError:
                continue
        else:
            raise ConversionError("not_datetime", value, "AAAA-MM-JJTHH:MM:SS")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.isoformat(timespec="milliseconds")


def match_choice(q: Question, value) -> str:
    """Retrouve le nom du choix à partir du nom ou du libellé (casse et espaces ignorés)."""
    text = str(value).strip()
    names = q.choice_names()
    if not q.choices or text in names:
        return text
    key = _norm(text)
    for c in q.choices:
        if _norm(c.name) == key or _norm(c.label) == key:
            return c.name
    # valeur numérique 1.0 pour un choix "1"
    try:
        as_int = str(int(float(text)))
        if as_int in names:
            return as_int
    except ValueError:
        pass
    raise ConversionError("unknown_choice", value, ", ".join(names[:15]))


def split_multi(value) -> List[str]:
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if not is_null(v)]
    text = str(value).strip()
    for sep in (";", ",", "|"):
        if sep in text:
            return [p.strip() for p in text.split(sep) if p.strip()]
    return [p for p in text.split() if p]


def to_select_multiple(q: Question, value) -> str:
    parts = split_multi(value)
    if q.choices and str(value).strip() and not any(sep in str(value) for sep in ";,|"):
        # Une seule valeur peut être un libellé contenant des espaces
        try:
            return match_choice(q, value)
        except ConversionError:
            pass
    out = []
    for p in parts:
        name = match_choice(q, p)
        if " " in name:
            raise ConversionError("unknown_choice", p)
        if name not in out:
            out.append(name)
    return " ".join(out)


def to_text(value) -> str:
    value = _py(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dt.datetime):
        return value.isoformat()
    return str(value)


def convert_value(q: Question, value) -> Optional[str]:
    """Valeur QGIS -> texte XForm. ``None`` si la valeur est vide."""
    if is_null(value):
        return None
    fam = q.family
    if fam == "integer":
        return to_integer(value)
    if fam == "decimal":
        return to_decimal(value)
    if fam == "date":
        return to_date(value)
    if fam == "time":
        return to_time(value)
    if fam == "datetime":
        return to_datetime(value)
    if fam == "select_one":
        return match_choice(q, value)
    if fam == "select_multiple":
        return to_select_multiple(q, value)
    if fam in ("geopoint", "geotrace", "geoshape"):
        text = str(value).strip()
        parse_geo(text)  # vérifie le format
        return text
    return to_text(value)


# ---------------------------------------------------------------------- géométrie
def _fmt(v: float) -> str:
    return f"{v:.8f}".rstrip("0").rstrip(".")


def check_lonlat(lon: float, lat: float) -> None:
    if any(math.isnan(v) or math.isinf(v) for v in (lon, lat)):
        raise ConversionError("bad_coordinates", (lon, lat))
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise ConversionError("coordinates_out_of_range", (lon, lat))


def point_to_geopoint(lon: float, lat: float, alt: float = 0.0, acc: float = 0.0) -> str:
    check_lonlat(lon, lat)
    return f"{_fmt(lat)} {_fmt(lon)} {_fmt(alt or 0.0)} {_fmt(acc or 0.0)}"


def line_to_geotrace(coords: Sequence[Tuple[float, float]]) -> str:
    if len(coords) < 2:
        raise ConversionError("too_few_vertices", len(coords))
    return ";".join(point_to_geopoint(x, y) for x, y in coords)


def ring_to_geoshape(coords: Sequence[Tuple[float, float]]) -> str:
    pts = list(coords)
    if len(pts) >= 2 and pts[0] != pts[-1]:
        pts.append(pts[0])
    if len(pts) < 4:
        raise ConversionError("too_few_vertices", len(pts))
    return ";".join(point_to_geopoint(x, y) for x, y in pts)


def parse_geo(text: str) -> List[Tuple[float, float, float, float]]:
    """Lit un géopoint, une géotrace ou une géoshape Kobo -> [(lat, lon, alt, acc)]."""
    pts = []
    for part in str(text or "").strip().split(";"):
        part = part.strip()
        if not part:
            continue
        nums = part.split()
        if len(nums) < 2:
            raise ConversionError("bad_coordinates", part)
        try:
            vals = [float(n) for n in nums[:4]]
        except ValueError:
            raise ConversionError("bad_coordinates", part)
        while len(vals) < 4:
            vals.append(0.0)
        lat, lon = vals[0], vals[1]
        check_lonlat(lon, lat)
        pts.append((lat, lon, vals[2], vals[3]))
    if not pts:
        raise ConversionError("bad_coordinates", text)
    return pts
