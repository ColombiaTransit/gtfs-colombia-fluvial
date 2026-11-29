"""Bouw de feed Leticia – Puerto Nariño (expreso fluvial op de Amazone).

Gebruik (vanuit de root van de repo): python3 -I gtfs/lanchas/build_leticia.py <out_zip>

- Haltes: Supertransporte, infraestructura no concesionada, objectid 497 (Malecón turístico
  de Leticia) en 496 (Muelle flotante de pasajeros, Puerto Nariño).
- Shape: Supertransporte, rutas_fluvial_pasajeros id 487 (Transportes Amazónicos, 13 punten).
  Grof: de lijn volgt de rivier niet precies.
- Tijden: makelaar getmyboat (aanbod 2026): Leticia 09:00, 12:00, 14:00; Puerto Nariño 10:00,
  13:30, 15:30; vaartijd 1 u 45 (ook voor de terugweg aangenomen).
- Eén agency voor de drie vervoerders die in 2026 de route bedienen (Supertransporte, 22 juli
  2026); welk bedrijf welke afvaart vaart is niet bekend.
"""
import csv, io, json, sys, zipfile
from pathlib import Path

OUT = sys.argv[1]
ROOT = Path(__file__).resolve().parents[2]
SUPER = ROOT / "data/processed/supertransporte"
START, END, VERSION = "20261201", "20271231", "2026-11-29"
TZ = "America/Bogota"
DURATION = 105  # minuten

infra = {f["properties"]["objectid"]: f for f in
         json.load(open(SUPER / "infraestructura_no_concesionada.geojson", encoding="utf-8"))["features"]}
route = next(f for f in json.load(open(SUPER / "rutas_fluvial_pasajeros.geojson", encoding="utf-8"))["features"]
             if f["properties"]["id"] == 487)
line = route["geometry"]["coordinates"]

STOPS = [("LET-MALECON", "Leticia – Malecón turístico", "Balsas aan de malecón; kaartverkoop Malecón Plaza", 497),
         ("PNA-MUELLE", "Puerto Nariño – Muelle flotante", "Drijvende pier, brug naar het centrum", 496)]


def hm(t):
    h, m = map(int, t.split(":"))
    return h * 60 + m


def fmt(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


tables = {}
tables["agency.txt"] = [["agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"],
                        ["LETPN", "Transfluviam / Expresos Unidos Tres Fronteras / Líneas Amazonas",
                         "https://planner.colombiainfo.org", TZ, "es"]]
tables["stops.txt"] = [["stop_id", "stop_name", "stop_desc", "stop_lat", "stop_lon", "location_type", "stop_timezone"]]
for sid, name, desc, oid in STOPS:
    lon, lat = infra[oid]["geometry"]["coordinates"]
    tables["stops.txt"].append([sid, name, desc, f"{lat:.6f}", f"{lon:.6f}", "0", TZ])
tables["routes.txt"] = [["route_id", "agency_id", "route_short_name", "route_long_name", "route_desc", "route_type",
                         "route_color", "route_text_color"],
                        ["leticia-puerto-narino", "LETPN", "", "Leticia – Puerto Nariño",
                         "Expreso fluvial (chalupa) op de Amazone en de Loretoyacu; ~1 u 45. Drie vervoerders; "
                         "kaartje aan de malecón van Leticia. Toeristenbelasting Puerto Nariño apart.",
                         "4", "1B6E3A", "FFFFFF"]]
tables["calendar.txt"] = [["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                           "start_date", "end_date"], ["DAILY", "1", "1", "1", "1", "1", "1", "1", START, END]]
tables["trips.txt"] = [["route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "shape_id"]]
tables["stop_times.txt"] = [["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "timepoint"]]
for direction, (times, a, b, head) in enumerate([(["09:00", "12:00", "14:00"], "LET-MALECON", "PNA-MUELLE", "Puerto Nariño"),
                                                 (["10:00", "13:30", "15:30"], "PNA-MUELLE", "LET-MALECON", "Leticia")]):
    for t in times:
        tid = f"{a.split('-')[0]}-{t.replace(':', '')}"
        tables["trips.txt"].append(["leticia-puerto-narino", "DAILY", tid, head, str(direction), f"lp-{direction}"])
        dep = hm(t)
        tables["stop_times.txt"].append([tid, fmt(dep), fmt(dep), a, "0", "1"])
        tables["stop_times.txt"].append([tid, fmt(dep + DURATION), fmt(dep + DURATION), b, "1", "0"])
tables["shapes.txt"] = [["shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence"]]
for sid, pts in (("lp-0", line), ("lp-1", line[::-1])):
    for i, (lon, lat) in enumerate(pts):
        tables["shapes.txt"].append([sid, f"{lat:.6f}", f"{lon:.6f}", str(i)])
tables["feed_info.txt"] = [["feed_publisher_name", "feed_publisher_url", "feed_lang", "feed_id", "feed_start_date",
                            "feed_end_date", "feed_version"],
                           ["ColombiaInfo", "https://planner.colombiainfo.org", "es", "LANCHA-LET-PNA", START, END, VERSION]]

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name, rows in tables.items():
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        z.writestr(name, buf.getvalue())
print(OUT, {k: len(v) - 1 for k, v in tables.items()})
