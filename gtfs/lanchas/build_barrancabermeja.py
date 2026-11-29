"""Bouw de feed voor de chalupa's vanuit Barrancabermeja (Magdalena Medio).

Gebruik (vanuit de root van de repo): python3 -I gtfs/lanchas/build_barrancabermeja.py <out_zip>

- Routes en tijden: Supertransporte-routelaag (rutas_fluvial_pasajeros), vergunde dienstregeling
  per route. De tijden zijn vertrektijden vanaf de eerste plaats van de vergunning (nodo_1).
- De laag geeft voor heen-en-terugroutes ("Redondo") maar één reeks tijden. Een terugrit is
  alleen opgenomen waar de laag een eigen route met tijden in die richting heeft.
- Haltes: geregistreerde aanlegplaatsen (Supertransporte, infraestructura no concesionada) of
  aanlegplaatsen uit OSM (research/osm/endpoint_osm_summary.csv).
- Shape: de routelijn uit de laag, in rijrichting gezet en zo nodig verlengd tot de halte.
- Vaartijd: aangenomen 40 km/u over de lengte van de routelijn, afgerond op 5 minuten.
"""
import csv, io, json, math, sys, zipfile
from pathlib import Path

OUT = sys.argv[1]
ROOT = Path(__file__).resolve().parents[2]
SUPER = ROOT / "data/processed/supertransporte"
START, END, VERSION = "20261201", "20271231", "2026-11-29"
TZ = "America/Bogota"
SPEED_KMH = 40

AGENCIES = [
    ("COOTRANSFLUVIALES", "Cootransfluviales", "https://cootransfluviales.com/"),
    ("SANPABLO", "Transportadora San Pablo Ltda.", "https://planner.colombiainfo.org"),
    ("COOTRAGAM", "Cootragam", "https://planner.colombiainfo.org"),
]

# stop_id: (naam, beschrijving, lat, lon, bron)
STOPS = {
    "BCA-YUMA": ("Barrancabermeja – Terminal fluvial Yuma", "Muelle flotante (2024)", 7.060310, -73.876486, "Supertransporte site 239"),
    "PBE-SANBARTOLO": ("Puerto Berrío – Embarcadero San Bartolo", "", 6.492787, -74.398397, "Supertransporte site 664"),
    "SPB-EMB": ("San Pablo – Embarcadero", "", 7.478382, -73.918870, "OSM-aanlegplaats (ferry San Pablo)"),
    "PWI-ARENERO": ("Puerto Wilches – Sector El Arenero", "Puerto arena", 7.353607, -73.903078, "Supertransporte site 807"),
    "CBU-PUERTO": ("Cerro de Burgos – Puerto (Simití)", "Aanlegplaats voor Simití", 7.978274, -73.899486, "Supertransporte site 680"),
    "EBA-PUERTO": ("El Banco – Puerto", "", 8.991587, -73.970083, "OSM-aanlegplaats"),
    "GAM-MUELLE": ("Gamarra – Muelle", "", 8.318450, -73.745421, "Supertransporte site 190"),
    "GAM-ACEITUNOS": ("Gamarra – Embarcadero Los Aceitunos", "", 8.322150, -73.747200, "Supertransporte site 297"),
    "CAN-PIER": ("Cantagallo – Embarcadero", "", 7.385215, -73.912628, "OSM-aanlegplaats"),
    "MGA-CANDELARIA": ("Magangué – Puerto Plaza La Candelaria", "Terminal van Magangué sinds 2021 dicht; vertrek vanaf informele punten aan de oever",
                       9.227930, -74.743050, "Supertransporte site 229"),
    "SRC-ORILLA": ("San Rafael de Chucurí – Orilla", "Positie bij benadering (plaatsnaam op de rivier)", 6.879941, -74.035314, "OSM-plaatsnaam, op rivier gelegd"),
}

# (route_id-nummer in research/generated/candidate_routes.csv, agency, van, naar, kopnaam, tijden)
ROUTES = [
    (184, "COOTRANSFLUVIALES", "BCA-YUMA", "PBE-SANBARTOLO", "Puerto Berrío", "6:30 9:00 10:00 12:00 12:30 14:30 15:00 17:00"),
    (185, "COOTRANSFLUVIALES", "BCA-YUMA", "SPB-EMB", "San Pablo", "7:00 12:00 13:00 15:30 16:30"),
    (189, "COOTRANSFLUVIALES", "PWI-ARENERO", "SPB-EMB", "San Pablo", "7:00 9:00 11:00 15:00 17:00"),
    (168, "COOTRANSFLUVIALES", "BCA-YUMA", "CBU-PUERTO", "Cerro de Burgos", "14:00"),
    (186, "COOTRANSFLUVIALES", "BCA-YUMA", "CBU-PUERTO", "Simití (Cerro de Burgos)", "15:00"),
    (182, "COOTRANSFLUVIALES", "BCA-YUMA", "EBA-PUERTO", "El Banco", "8:45"),
    (183, "COOTRANSFLUVIALES", "BCA-YUMA", "GAM-MUELLE", "Gamarra", "7:00"),
    (187, "COOTRANSFLUVIALES", "BCA-YUMA", "CAN-PIER", "Cantagallo", "6:00"),
    (188, "COOTRANSFLUVIALES", "BCA-YUMA", "SRC-ORILLA", "San Rafael de Chucurí", "16:00"),
    (1, "SANPABLO", "BCA-YUMA", "SPB-EMB", "San Pablo", "6:00 6:30 8:00 9:30 11:00 13:00 13:30 16:00 17:00"),
    (244, "SANPABLO", "CAN-PIER", "BCA-YUMA", "Barrancabermeja", "12:00"),
    (243, "SANPABLO", "PWI-ARENERO", "BCA-YUMA", "Barrancabermeja", "7:30 17:00"),
    (246, "SANPABLO", "BCA-YUMA", "MGA-CANDELARIA", "Magangué", "6:00"),
    (144, "COOTRAGAM", "CBU-PUERTO", "BCA-YUMA", "Barrancabermeja", "6:30 8:00"),
    (160, "COOTRAGAM", "GAM-ACEITUNOS", "BCA-YUMA", "Barrancabermeja", "9:00 12:00"),
]
SLUG = {"BCA": "barrancabermeja", "PBE": "puerto-berrio", "SPB": "san-pablo", "PWI": "puerto-wilches",
        "CBU": "cerro-burgos", "EBA": "el-banco", "GAM": "gamarra", "CAN": "cantagallo", "MGA": "magangue",
        "SRC": "san-rafael-chucuri"}
COLOR = {"COOTRANSFLUVIALES": "0B5394", "SANPABLO": "B45F06", "COOTRAGAM": "38761D"}


def dist(a, b):  # (lat, lon) in m
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def fmt(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


layer = {f["properties"]["id"]: f for f in
         json.load(open(SUPER / "rutas_fluvial_pasajeros.geojson", encoding="utf-8"))["features"]}
with open(ROOT / "research/generated/candidate_routes.csv", encoding="utf-8") as fh:
    SOURCE = {int(r["route_id"].split(":")[1]): int(r["source_id"]) for r in csv.DictReader(fh)
              if r["route_id"].startswith("rutas_fluvial_pasajeros:")}

tables = {
    "agency.txt": [["agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"]]
                  + [[a, n, u, TZ, "es"] for a, n, u in AGENCIES],
    "stops.txt": [["stop_id", "stop_name", "stop_desc", "stop_lat", "stop_lon", "location_type", "stop_timezone"]]
                 + [[k, v[0], v[1], f"{v[2]:.6f}", f"{v[3]:.6f}", "0", TZ] for k, v in STOPS.items()],
    "routes.txt": [["route_id", "agency_id", "route_short_name", "route_long_name", "route_desc", "route_type",
                    "route_color", "route_text_color"]],
    "calendar.txt": [["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                      "start_date", "end_date"], ["DAILY", "1", "1", "1", "1", "1", "1", "1", START, END]],
    "trips.txt": [["route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "shape_id"]],
    "stop_times.txt": [["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "timepoint"]],
    "shapes.txt": [["shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence", "shape_dist_traveled"]],
}
report = []
for lid, agency, a, b, head, times in ROUTES:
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
    dur = max(15, 5 * round(km / SPEED_KMH * 60 / 5))
    rid = f"{agency.lower()}-{SLUG[a[:3]]}-{SLUG[b[:3]]}"
    if any(r[0] == rid for r in tables["routes.txt"]):
        rid += f"-{lid}"
    name_a, name_b = STOPS[a][0].split(" – ")[0], STOPS[b][0].split(" – ")[0]
    long_name = f"{name_a} – {name_b}" if head.startswith(name_b) or head == name_b else f"{name_a} – {head}"
    tables["routes.txt"].append([rid, agency, "", long_name,
                                 f"Chalupa op de Magdalena, ~{km:.0f} km. Vergunde tijden (Supertransporte); "
                                 "vaartijd geschat.", "4", COLOR[agency], "FFFFFF"])
    shape_id = f"s{lid}"
    for i, ((lat, lon), c) in enumerate(zip(pts, cum)):
        tables["shapes.txt"].append([shape_id, f"{lat:.6f}", f"{lon:.6f}", str(i), f"{c:.0f}"])
    direction = "0" if a == "BCA-YUMA" or b != "BCA-YUMA" else "1"
    for t in times.split():
        h, m = map(int, t.split(":"))
        dep = h * 60 + m
        tid = f"{rid}-{h:02d}{m:02d}"
        tables["trips.txt"].append([rid, "DAILY", tid, head, direction, shape_id])
        tables["stop_times.txt"].append([tid, fmt(dep), fmt(dep), a, "0", "1"])
        tables["stop_times.txt"].append([tid, fmt(dep + dur), fmt(dep + dur), b, "1", "0"])
    report.append((rid, round(km), dur, len(times.split())))
tables["feed_info.txt"] = [["feed_publisher_name", "feed_publisher_url", "feed_lang", "feed_id", "feed_start_date",
                            "feed_end_date", "feed_version"],
                           ["ColombiaInfo", "https://planner.colombiainfo.org", "es", "LANCHA-BARRANCA", START, END, VERSION]]

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name, rows in tables.items():
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        z.writestr(name, buf.getvalue())
for r in report:
    print(*r)
print(OUT, {k: len(v) - 1 for k, v in tables.items()})
