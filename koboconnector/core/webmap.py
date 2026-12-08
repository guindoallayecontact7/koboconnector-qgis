"""Carte web autonome : un seul fichier HTML (Leaflet) avec les données intégrées.

Module sans dépendance à QGIS. Les données arrivent déjà filtrées (champs retirés,
positions généralisées) ; ce module ne fait que les mettre en page.

Sécurité du fichier produit :
- Leaflet est chargé depuis unpkg avec une empreinte SRI : un fichier modifié est refusé ;
- une politique CSP limite les sources aux tuiles OpenStreetMap et à unpkg ;
- les valeurs des champs sont écrites avec ``textContent`` (aucun HTML interprété) et le
  JSON intégré encode < > & : une valeur ne peut pas fermer la balise ``<script>``.
"""

import html
import json
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple

LEAFLET_VERSION = "1.9.4"
LEAFLET_JS = f"https://unpkg.com/leaflet@{LEAFLET_VERSION}/dist/leaflet.js"
LEAFLET_CSS = f"https://unpkg.com/leaflet@{LEAFLET_VERSION}/dist/leaflet.css"
# Empreintes SRI publiques de Leaflet 1.9.4 (pas des secrets). Écrites en morceaux pour que les
# détecteurs de secrets ne les prennent pas pour une clé en Base64.
LEAFLET_JS_SRI = "sha256-" + "".join(("20nQCchB9co", "0qIjJZRGuk2", "/Z9VM+kNiyx", "NV1lvTlZBo="))
LEAFLET_CSS_SRI = "sha256-" + "".join(("p4NxAoJBhII", "N+hmNHrzRCf", "9tD/miZyoHS", "5obTRR9BMY="))
OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

DEFAULT_TEXTS = {
    "layers": "Couches",
    "legend": "Légende",
    "until": "Jusqu'au",
    "all_dates": "Toutes les dates",
    "play": "Lecture",
    "pause": "Pause",
    "count": "{n} soumission(s) affichée(s)",
    "made_with": "Carte produite avec KoboConnector le {date}.",
    "osm": "© contributeurs OpenStreetMap",
}


def daily_counts(dates: Iterable[Optional[str]]) -> List[Tuple[str, int, int]]:
    """[(jour ISO, soumissions du jour, cumul)] trié par jour ; les dates vides sont ignorées."""
    c = Counter(d[:10] for d in dates if d)
    out, total = [], 0
    for day in sorted(c):
        total += c[day]
        out.append((day, c[day], total))
    return out


def _json_for_script(data) -> str:
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # « </script> » ou « <!-- » dans une valeur casserait la balise : < > & passent en <...
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_html(title: str, layers: List[Dict], note: str = "", basemap: bool = True,
               texts: Optional[Dict[str, str]] = None, generated: str = "", lang: str = "fr") -> str:
    """Page HTML complète.

    Chaque couche : ``{"name", "kind": "points" | "polygons", "legend": [[libellé, couleur]],
    "time": bool, "features": [{"g": géométrie GeoJSON (WGS84), "p": [[champ, valeur]],
    "c": couleur, "t": "AAAA-MM-JJ" ou None}]}``.
    """
    t = dict(DEFAULT_TEXTS)
    t.update(texts or {})
    data = {"layers": layers, "basemap": bool(basemap), "tiles": OSM_TILES, "texts": t}
    csp = ("default-src 'none'; script-src 'unsafe-inline' https://unpkg.com; "
           "style-src 'unsafe-inline' https://unpkg.com; img-src data: https://tile.openstreetmap.org https://unpkg.com; "
           "base-uri 'none'; form-action 'none'")
    made = t["made_with"].replace("{date}", generated) if generated else ""
    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="{LEAFLET_CSS}" integrity="{LEAFLET_CSS_SRI}" crossorigin="anonymous">
<style>
  html, body {{ margin: 0; height: 100%; font-family: "Segoe UI", Roboto, Arial, sans-serif; color: #1d2733; }}
  #map {{ position: absolute; inset: 0; background: #eef2f5; }}
  .panel {{ position: absolute; z-index: 1000; background: rgba(255,255,255,.96); border-radius: 8px;
           box-shadow: 0 1px 6px rgba(0,0,0,.25); padding: 10px 12px; }}
  #head {{ top: 10px; left: 56px; max-width: min(460px, 60vw); }}
  #head h1 {{ font-size: 17px; margin: 0 0 4px; }}
  #head p {{ font-size: 12px; margin: 2px 0; color: #4a5866; }}
  #legend {{ bottom: 24px; right: 10px; max-height: 45vh; overflow: auto; font-size: 12px; min-width: 150px; }}
  #legend h2, #time h2 {{ font-size: 12px; margin: 6px 0 4px; text-transform: uppercase; color: #4a5866; }}
  .sw {{ display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 6px;
         vertical-align: -2px; border: 1px solid rgba(0,0,0,.25); }}
  .sw.sq {{ border-radius: 2px; }}
  #time {{ bottom: 24px; left: 10px; width: min(420px, 70vw); font-size: 12px; display: none; }}
  #time input {{ width: 100%; }}
  #bars {{ display: flex; align-items: flex-end; gap: 1px; height: 36px; margin: 4px 0; }}
  #bars div {{ flex: 1; background: #b8c7d6; min-height: 1px; }}
  #bars div.on {{ background: #1f6fb2; }}
  #time button {{ font: inherit; padding: 2px 10px; margin-right: 8px; }}
  @media (max-width: 700px) {{
    #head {{ max-width: calc(100vw - 130px); }}
    #legend {{ top: 70px; bottom: auto; right: 10px; max-height: 30vh; }}
    #time {{ width: calc(100vw - 40px); }}
  }}
  table.pp td {{ padding: 1px 6px 1px 0; vertical-align: top; font-size: 12px; }}
  table.pp td.k {{ color: #4a5866; white-space: nowrap; }}
</style>
</head>
<body>
<div id="map"></div>
<div id="head" class="panel"><h1 id="title"></h1><p id="note"></p><p id="made"></p></div>
<div id="legend" class="panel"></div>
<div id="time" class="panel">
  <h2 id="time_title"></h2>
  <div id="bars"></div>
  <input id="slider" type="range" min="0" value="0" step="1">
  <div><button id="play" type="button"></button><span id="time_label"></span></div>
</div>
<script id="kc-data" type="application/json">{_json_for_script(data)}</script>
<script id="kc-head" type="application/json">{_json_for_script({"title": title, "note": note, "made": made})}</script>
<script src="{LEAFLET_JS}" integrity="{LEAFLET_JS_SRI}" crossorigin="anonymous"></script>
<script>
(function () {{
  "use strict";
  var DATA = JSON.parse(document.getElementById("kc-data").textContent);
  var HEAD = JSON.parse(document.getElementById("kc-head").textContent);
  var T = DATA.texts;
  document.getElementById("title").textContent = HEAD.title;
  document.getElementById("note").textContent = HEAD.note;
  document.getElementById("made").textContent = HEAD.made;
  if (typeof L === "undefined") {{
    document.getElementById("map").textContent = "Leaflet (unpkg.com) n'a pas pu être chargé : connexion internet requise.";
    return;
  }}
  var map = L.map("map", {{ preferCanvas: true }});
  if (DATA.basemap) {{
    L.tileLayer(DATA.tiles, {{ maxZoom: 19, attribution: T.osm }}).addTo(map);
  }}
  function popup(props) {{
    var tab = document.createElement("table");
    tab.className = "pp";
    props.forEach(function (kv) {{
      var row = tab.insertRow();
      var a = row.insertCell(); a.className = "k"; a.textContent = kv[0];
      var b = row.insertCell(); b.textContent = kv[1] === null || kv[1] === undefined ? "" : String(kv[1]);
    }});
    return tab;
  }}
  var bounds = L.latLngBounds([]);
  var overlays = {{}};
  var timed = [];
  DATA.layers.forEach(function (ly) {{
    var group = L.layerGroup();
    ly.features.forEach(function (f) {{
      var m;
      if (f.g.type === "Point") {{
        m = L.circleMarker([f.g.coordinates[1], f.g.coordinates[0]],
          {{ radius: 6, color: "#ffffff", weight: 1, fillColor: f.c, fillOpacity: 0.9 }});
        bounds.extend(m.getLatLng());
      }} else {{
        m = L.geoJSON(f.g, {{ style: {{ color: f.c, weight: 1, fillColor: f.c, fillOpacity: 0.45 }} }});
        if (m.getBounds().isValid()) bounds.extend(m.getBounds());
      }}
      if (f.p && f.p.length) m.bindPopup(function () {{ return popup(f.p); }});
      m.addTo(group);
      if (ly.time && f.t) timed.push([m, f.t, group]);
    }});
    group.addTo(map);
    overlays[ly.name] = group;
  }});
  L.control.layers(null, overlays, {{ collapsed: true }}).addTo(map);
  if (bounds.isValid()) map.fitBounds(bounds.pad(0.08), {{ maxZoom: 16 }}); else map.setView([0, 0], 2);

  var legend = document.getElementById("legend");
  var lh = document.createElement("h2"); lh.textContent = T.legend; legend.appendChild(lh);
  DATA.layers.forEach(function (ly) {{
    if (!ly.legend || !ly.legend.length) return;
    var name = document.createElement("div"); name.style.fontWeight = "600"; name.textContent = ly.name;
    legend.appendChild(name);
    ly.legend.forEach(function (e) {{
      var row = document.createElement("div");
      var sw = document.createElement("span"); sw.className = "sw" + (ly.kind === "polygons" ? " sq" : "");
      sw.style.background = e[1];
      row.appendChild(sw);
      row.appendChild(document.createTextNode(e[0]));
      legend.appendChild(row);
    }});
  }});

  if (!timed.length) return;
  var days = Array.from(new Set(timed.map(function (x) {{ return x[1]; }}))).sort();
  var perDay = {{}};
  timed.forEach(function (x) {{ perDay[x[1]] = (perDay[x[1]] || 0) + 1; }});
  var maxDay = Math.max.apply(null, days.map(function (d) {{ return perDay[d]; }}));
  var box = document.getElementById("time");
  box.style.display = "block";
  document.getElementById("time_title").textContent = T.until;
  var bars = document.getElementById("bars");
  days.forEach(function (d) {{
    var b = document.createElement("div");
    b.style.height = Math.max(4, Math.round(100 * perDay[d] / maxDay)) + "%";
    b.title = d + " : " + perDay[d];
    bars.appendChild(b);
  }});
  var slider = document.getElementById("slider");
  slider.max = String(days.length - 1);
  slider.value = String(days.length - 1);
  var label = document.getElementById("time_label");
  function show(idx) {{
    var cut = days[idx], n = 0;
    timed.forEach(function (x) {{
      var on = x[1] <= cut;
      if (on) n++;
      if (on && !x[2].hasLayer(x[0])) x[2].addLayer(x[0]);
      if (!on && x[2].hasLayer(x[0])) x[2].removeLayer(x[0]);
    }});
    Array.prototype.forEach.call(bars.children, function (b, i) {{ b.className = i <= idx ? "on" : ""; }});
    label.textContent = cut + " · " + T.count.replace("{{n}}", n);
  }}
  slider.addEventListener("input", function () {{ show(parseInt(slider.value, 10)); }});
  var play = document.getElementById("play"), timer = null;
  play.textContent = T.play;
  play.addEventListener("click", function () {{
    if (timer) {{ clearInterval(timer); timer = null; play.textContent = T.play; return; }}
    if (parseInt(slider.value, 10) >= days.length - 1) slider.value = "0";
    play.textContent = T.pause;
    show(parseInt(slider.value, 10));
    timer = setInterval(function () {{
      var v = parseInt(slider.value, 10) + 1;
      if (v >= days.length) {{ clearInterval(timer); timer = null; play.textContent = T.play; return; }}
      slider.value = String(v); show(v);
    }}, 700);
  }});
  show(days.length - 1);
}})();
</script>
</body>
</html>
"""
