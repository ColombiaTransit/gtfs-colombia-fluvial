"""Bouw de verrijkte planchón-feed voor Montería.

Gebruik: python3 -I build_planchones.py <oude_feed_dir> <landings.json> <out_zip>

- 14 planchones op het malecón uit Supertransporte, Caracterización Córdoba (bezoeken 2020–2022),
  met straatverwijzingen ("calle N con avenida primera / carrera 1W").
- Rechteroever: kruising Calle N x Avenida 1 in OSM, geprojecteerd op de rivieroever.
- Linkeroever: loodrecht over de rivier vanaf de rechteroever (kabelpont).
- "El Sinú" staat niet in de Supertransporte-lijst; overgenomen uit de ColombiaInfo-feed (2022).
"""
import csv, io, json, os, sys, zipfile

OLD, LAND, OUT = sys.argv[1:4]
START, END, VERSION = "20261201", "20271231", "2026-11-29"
TZ = "America/Bogota"


def read(name):
    with open(os.path.join(OLD, name), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


old_stops = {s["stop_id"]: s for s in read("stops.txt")}
old_trips = read("trips.txt")
old_freq = {f["trip_id"]: f for f in read("frequencies.txt")}
old_st = {}
for r in read("stop_times.txt"):
    old_st.setdefault(r["trip_id"], []).append(r)

# Bedrijfstijden uit de oude feed per planchón (route) en dienst; ruimste venster over beide richtingen
OLD_ROUTE = {"euyu": "la-esmeralda", "nsyy": "estrella-del-sinu", "tw74": "el-sinu"}
OLD_SHORT = {"la-esmeralda": "287", "estrella-del-sinu": "222", "el-sinu": "183"}
windows = {}
for t in old_trips:
    pid = OLD_ROUTE[t["route_id"]]
    f = old_freq[t["trip_id"]]
    w = windows.setdefault((pid, t["service_id"]), [f["start_time"], f["end_time"]])
    w[0] = min(w[0], f["start_time"]); w[1] = max(w[1], f["end_time"])
DEFAULT = {"WORKWEEK": ["05:00:00", "22:00:00"], "SUNDAY": ["06:00:00", "21:00:00"]}

land = json.load(open(LAND, encoding="utf-8"))
planchones = []
for p in land:
    planchones.append(dict(id=p["id"], name=p["name"], operator=p["operator"],
                           der=p["der"][:2], izq=p["izq_perp"][:2],
                           ref="calle " + " y ".join(str(c) for c in p["calles"])))
# El Sinú: coördinaten uit de oude feed (t0j0 rechteroever, ifxq linkeroever)
planchones.append(dict(id="el-sinu", name="El Sinú", operator="Informal",
                       der=(float(old_stops["t0j0"]["stop_lat"]), float(old_stops["t0j0"]["stop_lon"])),
                       izq=(float(old_stops["ifxq"]["stop_lat"]), float(old_stops["ifxq"]["stop_lon"])),
                       ref="calle 23 (ColombiaInfo 2022)"))

agency = [dict(agency_id="TSINU", agency_name="Transbordamos Sinú S.A.S.", agency_url="https://planner.colombiainfo.org",
               agency_timezone=TZ, agency_lang="es"),
          dict(agency_id="PLANINF", agency_name="Planchoneros independientes del río Sinú",
               agency_url="https://planner.colombiainfo.org", agency_timezone=TZ, agency_lang="es")]
stops, routes, trips, st, freq, shapes = [], [], [], [], [], []
for p in planchones:
    ag = "TSINU" if p["operator"].startswith("Transbordamos") else "PLANINF"
    sd, si = f"{p['id']}-der", f"{p['id']}-izq"
    stops += [dict(stop_id=sd, stop_name=f"Planchón {p['name']} – margen derecha (Ronda del Sinú)",
                   stop_desc=f"{p['ref']} con Avenida Primera", stop_lat=f"{p['der'][0]:.6f}", stop_lon=f"{p['der'][1]:.6f}",
                   location_type=0, stop_timezone=TZ),
              dict(stop_id=si, stop_name=f"Planchón {p['name']} – margen izquierda",
                   stop_desc=f"{p['ref']} con Carrera 1W", stop_lat=f"{p['izq'][0]:.6f}", stop_lon=f"{p['izq'][1]:.6f}",
                   location_type=0, stop_timezone=TZ)]
    routes.append(dict(route_id=p["id"], agency_id=ag, route_short_name=OLD_SHORT.get(p["id"], ""),
                       route_long_name=f"Planchón {p['name']}",
                       route_desc="Planchón de cable sobre el río Sinú; cruza cuando hay pasajeros. Suspendido con creciente del río.",
                       route_type=4, route_color="8B5A2B", route_text_color="FFFFFF"))
    for d, (a, b) in enumerate([(sd, si), (si, sd)]):
        shp = f"{p['id']}-{d}"
        A = p["der"] if d == 0 else p["izq"]; B = p["izq"] if d == 0 else p["der"]
        shapes += [dict(shape_id=shp, shape_pt_lat=f"{A[0]:.6f}", shape_pt_lon=f"{A[1]:.6f}", shape_pt_sequence=0),
                   dict(shape_id=shp, shape_pt_lat=f"{B[0]:.6f}", shape_pt_lon=f"{B[1]:.6f}", shape_pt_sequence=1)]
        for svc in ("WORKWEEK", "SUNDAY"):
            tid = f"{p['id']}-{svc}-{d}"
            trips.append(dict(route_id=p["id"], service_id=svc, trip_id=tid,
                              trip_headsign="Margen izquierda" if d == 0 else "Ronda del Sinú",
                              direction_id=d, shape_id=shp))
            st += [dict(trip_id=tid, arrival_time="00:00:00", departure_time="00:00:00", stop_id=a, stop_sequence=0,
                        timepoint=0),
                   dict(trip_id=tid, arrival_time="00:05:00", departure_time="00:05:00", stop_id=b, stop_sequence=1,
                        timepoint=0)]
            w = windows.get((p["id"], svc), DEFAULT[svc])
            freq.append(dict(trip_id=tid, start_time=w[0], end_time=w[1], headway_secs=300, exact_times=0))

cal = [dict(service_id="WORKWEEK", monday=1, tuesday=1, wednesday=1, thursday=1, friday=1, saturday=1, sunday=0,
            start_date=START, end_date=END),
       dict(service_id="SUNDAY", monday=0, tuesday=0, wednesday=0, thursday=0, friday=0, saturday=0, sunday=1,
            start_date=START, end_date=END)]
# Colombiaanse feestdagen 1-12-2026 t/m 31-12-2027 -> zondagsdienst (Ley Emiliani toegepast)
HOL = ["20261208", "20261225", "20270101", "20270111", "20270322", "20270325", "20270326", "20270501", "20270510",
       "20270531", "20270607", "20270705", "20270720", "20270807", "20270816", "20271018", "20271101", "20271115",
       "20271208", "20271225"]
cd = []
for h in HOL:
    cd += [dict(service_id="WORKWEEK", date=h, exception_type=2), dict(service_id="SUNDAY", date=h, exception_type=1)]
info = [dict(feed_publisher_name="ColombiaInfo", feed_publisher_url="https://planner.colombiainfo.org", feed_lang="es",
             feed_id="PLANCHON-MTR", feed_start_date=START, feed_end_date=END, feed_version=VERSION)]

FILES = {
    "agency.txt": (agency, "agency_id agency_name agency_url agency_timezone agency_lang"),
    "stops.txt": (stops, "stop_id stop_name stop_desc stop_lat stop_lon location_type stop_timezone"),
    "routes.txt": (routes, "route_id agency_id route_short_name route_long_name route_desc route_type route_color route_text_color"),
    "trips.txt": (trips, "route_id service_id trip_id trip_headsign direction_id shape_id"),
    "stop_times.txt": (st, "trip_id arrival_time departure_time stop_id stop_sequence timepoint"),
    "frequencies.txt": (freq, "trip_id start_time end_time headway_secs exact_times"),
    "shapes.txt": (shapes, "shape_id shape_pt_lat shape_pt_lon shape_pt_sequence"),
    "calendar.txt": (cal, "service_id monday tuesday wednesday thursday friday saturday sunday start_date end_date"),
    "calendar_dates.txt": (cd, "service_id date exception_type"),
    "feed_info.txt": (info, "feed_publisher_name feed_publisher_url feed_lang feed_id feed_start_date feed_end_date feed_version"),
}
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for fn, (rows, fields) in FILES.items():
        buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields.split(), extrasaction="ignore")
        w.writeheader(); w.writerows(rows); z.writestr(fn, buf.getvalue())
print(len(planchones), "planchones,", len(trips), "trips")
