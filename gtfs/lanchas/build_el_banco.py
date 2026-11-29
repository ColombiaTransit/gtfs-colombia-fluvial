"""Bouw de feed voor de chalupa's van en naar El Banco (Magdalena, brazo de Loba).

Gebruik (vanuit de root van de repo): python3 -I gtfs/lanchas/build_el_banco.py <out_zip>

Zelfde werkwijze als build_barrancabermeja.py:
- Routes en tijden: Supertransporte-routelaag (rutas_fluvial_pasajeros), vergunde dienstregeling.
  Tijden zijn vertrektijden vanaf de eerste plaats van de vergunning (nodo_1); er zijn geen
  terugritten verzonnen.
- Haltes: geregistreerde aanlegplaatsen (Supertransporte), aanlegplaatsen uit OSM, of een
  plaatsnaam uit OSM aan de oever (research/osm/endpoint_osm_summary.csv). Eén halte voor
  El Banco: het muelle van Cootraflucap.
- Shape: de routelijn uit de laag, in rijrichting gezet en zo nodig verlengd tot de halte.
- Vaartijd: aangenomen 40 km/u over de routelijn, afgerond op 5 minuten, minimaal 10 minuten.
- Barrancabermeja – El Banco zit in Lancha_Barrancabermeja.gtfs.zip.
"""
import csv, io, json, math, sys, zipfile
from pathlib import Path

OUT = sys.argv[1]
ROOT = Path(__file__).resolve().parents[2]
SUPER = ROOT / "data/processed/supertransporte"
START, END, VERSION = "20261201", "20271231", "2026-11-29"
TZ = "America/Bogota"
SPEED_KMH = 40
MIN_MINUTES = 10

AGENCIES = [
    ("COOTRAFLUCAP", "Cootraflucap", "https://planner.colombiainfo.org"),
    ("ASTRAPACAPE", "Astrapacape", "https://planner.colombiainfo.org"),
    ("COOTRANSFLUTER", "Cootransfluter", "https://planner.colombiainfo.org"),
    ("COOTRAFLURMAG", "Cootraflurmag", "https://planner.colombiainfo.org"),
    ("COOTRAGAM", "Cootragam", "https://planner.colombiainfo.org"),
]

# stop_id: (naam, beschrijving, lat, lon)
STOPS = {
    "EBA-COOTRAFLUCAP": ("El Banco – Muelle Cootraflucap", "Wachtruimte en taquilla (Supertransporte site 155)", 8.991717, -73.969994),
    "BLO-MUELLE": ("Barranco de Loba – Muelle flotante", "Supertransporte site 150", 8.953900, -74.105011),
    "ARO-EMB": ("Altos del Rosario – Embarcadero", "OSM-aanlegplaats; ook vertrekpunt voor La Pacha", 8.794492, -74.160327),
    "PEN-PUERTO": ("El Peñón – Puerto fluvial", "OSM-aanlegplaats", 8.990874, -73.949426),
    "RVI-COOTRANSFLUTER": ("Río Viejo – Muelle Cootransfluter", "Supertransporte site 448", 8.586592, -73.838688),
    "MGA-NAVIERA": ("Magangué – Embarcadero Sector Naviera", "Terminal van Magangué sinds 2021 dicht; vertrek vanaf informele punten aan de oever (Supertransporte site 231)", 9.242420, -74.741255),
    "GAM-ACEITUNOS": ("Gamarra – Embarcadero Los Aceitunos", "Supertransporte site 297", 8.322150, -73.747200),
    "POZ-ORILLA": ("El Pozón – Orilla", "Positie bij benadering (plaatsnaam aan de oever, OSM)", 8.996468, -74.404925),
    "VIC-ORILLA": ("La Victoria – Orilla", "Positie bij benadering (plaatsnaam aan de oever, OSM)", 8.951466, -74.217631),
    "SUD-ORILLA": ("El Sudán – Orilla", "Positie bij benadering (plaatsnaam aan de oever, OSM)", 8.646207, -74.214596),
    "COC-ORILLA": ("Las Cochitas – Orilla", "Positie bij benadering: beginpunt van de routelijn (Supertransporte)", 8.863004, -74.276075),
}

# (route_id-nummer in research/generated/candidate_routes.csv, agency, van, naar, routenaam, kopnaam, tijden, dagen)
DAILY = "1111111"
ROUTES = [
    (96, "COOTRAFLUCAP", "EBA-COOTRAFLUCAP", "BLO-MUELLE", "El Banco – Barranco de Loba", "Barranco de Loba",
     "6:00 7:00 8:00 9:00 10:00 11:00 12:00 13:00 14:00 15:00 16:00 17:00", DAILY),
    (13, "COOTRAFLUCAP", "ARO-EMB", "EBA-COOTRAFLUCAP", "La Pacha – El Banco", "El Banco", "6:30", DAILY),
    (58, "COOTRAFLUCAP", "ARO-EMB", "EBA-COOTRAFLUCAP", "Altos del Rosario – El Banco", "El Banco", "6:30", DAILY),
    (70, "COOTRAFLUCAP", "BLO-MUELLE", "EBA-COOTRAFLUCAP", "Las Minas de Santa Cruz – El Banco", "El Banco", "10:00", "1010100"),
    (102, "COOTRAFLUCAP", "POZ-ORILLA", "EBA-COOTRAFLUCAP", "El Pozón – El Banco", "El Banco", "5:00", DAILY),
    (104, "COOTRAFLUCAP", "VIC-ORILLA", "EBA-COOTRAFLUCAP", "La Victoria – El Banco", "El Banco", "5:00", DAILY),
    (19, "COOTRAFLUCAP", "SUD-ORILLA", "EBA-COOTRAFLUCAP", "El Sudán – El Banco", "El Banco", "6:00", DAILY),
    (21, "COOTRAFLUCAP", "COC-ORILLA", "EBA-COOTRAFLUCAP", "Las Cochitas – El Banco", "El Banco", "5:00", DAILY),
    (95, "ASTRAPACAPE", "PEN-PUERTO", "EBA-COOTRAFLUCAP", "El Peñón – El Banco", "El Banco",
     "6:00 7:00 8:00 9:00 10:00 11:00 12:00 13:00 14:00 15:00 16:00", DAILY),
    (156, "COOTRANSFLUTER", "RVI-COOTRANSFLUTER", "EBA-COOTRAFLUCAP", "Río Viejo – El Banco", "El Banco", "7:30", DAILY),
    (105, "COOTRAFLURMAG", "EBA-COOTRAFLUCAP", "MGA-NAVIERA", "El Banco – Magangué", "Magangué", "7:00 9:00 11:00 13:00", DAILY),
    (143, "COOTRAGAM", "GAM-ACEITUNOS", "EBA-COOTRAFLUCAP", "Gamarra – El Banco", "El Banco", "7:00 15:15", DAILY),
]
COLOR = {"COOTRAFLUCAP": "0B5394", "ASTRAPACAPE": "741B47", "COOTRANSFLUTER": "B45F06",
         "COOTRAFLURMAG": "134F5C", "COOTRAGAM": "38761D"}


def dist(a, b):  # (lat, lon) in m
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def fmt(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


def slug(text):
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return "-".join("".join(c if c.isalnum() else " " for c in t).split())


layer = {f["properties"]["id"]: f for f in
         json.load(open(SUPER / "rutas_fluvial_pasajeros.geojson", encoding="utf-8"))["features"]}
with open(ROOT / "research/generated/candidate_routes.csv", encoding="utf-8") as fh:
    SOURCE = {int(r["route_id"].split(":")[1]): int(r["source_id"]) for r in csv.DictReader(fh)
              if r["route_id"].startswith("rutas_fluvial_pasajeros:")}

services = sorted({d for *_, d in ROUTES})
SERVICE_ID = {d: ("DAILY" if d == DAILY else "LMV") for d in services}
tables = {
    "agency.txt": [["agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"]]
                  + [[a, n, u, TZ, "es"] for a, n, u in AGENCIES],
    "stops.txt": [["stop_id", "stop_name", "stop_desc", "stop_lat", "stop_lon", "location_type", "stop_timezone"]]
                 + [[k, v[0], v[1], f"{v[2]:.6f}", f"{v[3]:.6f}", "0", TZ] for k, v in STOPS.items()],
    "routes.txt": [["route_id", "agency_id", "route_short_name", "route_long_name", "route_desc", "route_type",
                    "route_color", "route_text_color"]],
    "calendar.txt": [["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                      "start_date", "end_date"]]
                    + [[SERVICE_ID[d], *d, START, END] for d in services],
    "trips.txt": [["route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "shape_id"]],
    "stop_times.txt": [["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "timepoint"]],
    "shapes.txt": [["shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence", "shape_dist_traveled"]],
}
report = []
for lid, agency, a, b, name, head, times, days in ROUTES:
    g = layer[SOURCE[lid]]["geometry"]
    lines = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
    pts = [(lat, lon) for line in lines for lon, lat in line]
    pa, pb = STOPS[a][2:4], STOPS[b][2:4]
    if dist(pts[0], pb) + dist(pts[-1], pa) < dist(pts[0], pa) + dist(pts[-1], pb):
        pts = pts[::-1]
    if dist(pts[0], pa) > 50:
        pts.insert(0, pa)
    if dist(pts[-1], pb) > 50:
        pts.append(pb)
    cum = [0.0]
    for p, q in zip(pts, pts[1:]):
        cum.append(cum[-1] + dist(p, q))
    km = cum[-1] / 1000
    dur = max(MIN_MINUTES, 5 * round(km / SPEED_KMH * 60 / 5))
    rid = f"{agency.lower()}-{slug(name)}"
    tables["routes.txt"].append([rid, agency, "", name,
                                 f"Chalupa op de Magdalena, ~{km:.0f} km. Vergunde tijden (Supertransporte); "
                                 "vaartijd geschat.", "4", COLOR[agency], "FFFFFF"])
    shape_id = f"s{lid}"
    for i, ((lat, lon), c) in enumerate(zip(pts, cum)):
        tables["shapes.txt"].append([shape_id, f"{lat:.6f}", f"{lon:.6f}", str(i), f"{c:.0f}"])
    direction = "0" if a == "EBA-COOTRAFLUCAP" else "1"
    for t in times.split():
        h, m = map(int, t.split(":"))
        dep = h * 60 + m
        tid = f"{rid}-{h:02d}{m:02d}"
        tables["trips.txt"].append([rid, SERVICE_ID[days], tid, head, direction, shape_id])
        tables["stop_times.txt"].append([tid, fmt(dep), fmt(dep), a, "0", "1"])
        tables["stop_times.txt"].append([tid, fmt(dep + dur), fmt(dep + dur), b, "1", "0"])
    report.append((rid, round(km, 1), dur, len(times.split())))
tables["feed_info.txt"] = [["feed_publisher_name", "feed_publisher_url", "feed_lang", "feed_id", "feed_start_date",
                            "feed_end_date", "feed_version"],
                           ["ColombiaInfo", "https://planner.colombiainfo.org", "es", "LANCHA-ELBANCO", START, END, VERSION]]

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name, rows in tables.items():
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        z.writestr(name, buf.getvalue())
for r in report:
    print(*r)
print(OUT, {k: len(v) - 1 for k, v in tables.items()})
