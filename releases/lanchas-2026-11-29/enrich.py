"""Verrijk de drie ColombiaInfo lancha-feeds (2022) met actuele gegevens (nov 2026).

Gebruik: python3 -I enrich.py <feeds_dir> <out_dir>
"""
import csv, os, sys, shutil, zipfile
from datetime import date, timedelta

SRC, OUT = sys.argv[1], sys.argv[2]
START, END = "20261201", "20271231"
VERSION = "2026-11-29"


def read(feed, name):
    with open(os.path.join(SRC, feed, name), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write(dst, name, rows, fields):
    with open(os.path.join(dst, name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def calendar(service_id="FULLWEEK"):
    return [dict(service_id=service_id, **{d: 1 for d in
            "monday tuesday wednesday thursday friday saturday sunday".split()},
            start_date=START, end_date=END)]


def feed_info(feed_id, name):
    return [dict(feed_publisher_name="ColombiaInfo", feed_publisher_url="https://planner.colombiainfo.org",
                 feed_lang="es", feed_id=feed_id, feed_start_date=START, feed_end_date=END,
                 feed_version=VERSION)]


def reverse_shape(rows, src_id, new_id):
    pts = sorted([r for r in rows if r["shape_id"] == src_id], key=lambda r: int(r["shape_pt_sequence"]))
    pts.reverse()
    return [dict(shape_id=new_id, shape_pt_lat=p["shape_pt_lat"], shape_pt_lon=p["shape_pt_lon"],
                 shape_pt_sequence=i) for i, p in enumerate(pts)]


def strip_dist(rows):
    for r in rows:
        r["shape_dist_traveled"] = ""
    return rows


def st(trip, seq, stop, t, timepoint=1):
    t = t + ":00" if t and len(t) == 5 else t
    return dict(trip_id=trip, stop_sequence=seq, stop_id=stop, arrival_time=t, departure_time=t,
                pickup_type=0, drop_off_type=0, timepoint=timepoint if t else 0)


AGENCY_F = "agency_id agency_name agency_url agency_timezone agency_lang agency_phone".split()
STOP_F = "stop_id stop_name stop_desc stop_lat stop_lon location_type stop_timezone".split()
ROUTE_F = "route_id agency_id route_short_name route_long_name route_desc route_type route_color route_text_color".split()
TRIP_F = "route_id service_id trip_id trip_headsign direction_id shape_id".split()
ST_F = "trip_id arrival_time departure_time stop_id stop_sequence pickup_type drop_off_type timepoint".split()
SHAPE_F = "shape_id shape_pt_lat shape_pt_lon shape_pt_sequence".split()
CAL_F = "service_id monday tuesday wednesday thursday friday saturday sunday start_date end_date".split()
CD_F = "service_id date exception_type".split()
FI_F = "feed_publisher_name feed_publisher_url feed_lang feed_id feed_start_date feed_end_date feed_version".split()
FARE_F = "fare_id price currency_type payment_method transfers agency_id".split()
FR_F = "fare_id route_id".split()


def daterange(a, b):
    d = a
    while d <= b:
        yield d.strftime("%Y%m%d")
        d += timedelta(days=1)


def build(name, files):
    dst = os.path.join(OUT, name)
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    for fn, (rows, fields) in files.items():
        write(dst, fn, rows, fields)
    with zipfile.ZipFile(os.path.join(OUT, name + ".gtfs.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for fn in files:
            z.write(os.path.join(dst, fn), fn)


# ---------------------------------------------------------------- Taganga – Tayrona
F = "Lancha_Santa_Marta_"
shapes = read(F, "shapes.txt")
stops = [
    dict(stop_id="0obv", stop_name="Taganga – Playa / muelle de lanchas", stop_lat="11.266159", stop_lon="-74.191242",
         location_type=0, stop_timezone="America/Bogota"),
    dict(stop_id="ep4h", stop_name="Parque Tayrona – Cabo San Juan del Guía",
         stop_desc="Ingreso por vía marítima; requiere boleta de Parques Nacionales",
         stop_lat="11.329574", stop_lon="-73.964869", location_type=0, stop_timezone="America/Bogota"),
]
# Sluitingen 'Respira Tayrona': 2026 officieel; 2027 = vast patroon (nog niet aangekondigd)
closures = []
for a, b in [(date(2027, 2, 1), date(2027, 2, 15)), (date(2027, 6, 1), date(2027, 6, 15)),
             (date(2027, 10, 19), date(2027, 11, 2))]:
    closures += [dict(service_id="FULLWEEK", date=d, exception_type=2) for d in daterange(a, b)]
build("Lancha_Taganga_Tayrona", {
    "agency.txt": ([dict(agency_id="LANTaganga", agency_name="Lanchas Taganga – Tayrona",
                         agency_url="https://planner.colombiainfo.org", agency_timezone="America/Bogota",
                         agency_lang="es")], AGENCY_F),
    "stops.txt": (stops, STOP_F),
    "routes.txt": ([dict(route_id="LANTyrona", agency_id="LANTaganga", route_long_name="Lancha Taganga – Parque Tayrona (Cabo San Juan)",
                         route_desc="Lancha compartida; salida sujeta a cupo y estado del mar", route_type=4,
                         route_color="1B7F79", route_text_color="FFFFFF")], ROUTE_F),
    "trips.txt": ([dict(route_id="LANTyrona", service_id="FULLWEEK", trip_id="Tayrona", trip_headsign="Cabo San Juan",
                        direction_id=0, shape_id="TYRTAG"),
                   dict(route_id="LANTyrona", service_id="FULLWEEK", trip_id="Taganga", trip_headsign="Taganga",
                        direction_id=1, shape_id="TAGTYR")], TRIP_F),
    "stop_times.txt": ([st("Tayrona", 0, "0obv", "10:00"), st("Tayrona", 1, "ep4h", "11:00"),
                        st("Taganga", 0, "ep4h", "16:00"), st("Taganga", 1, "0obv", "17:00")], ST_F),
    "shapes.txt": (shapes, SHAPE_F),
    "calendar.txt": (calendar(), CAL_F),
    "calendar_dates.txt": (closures, CD_F),
    "feed_info.txt": (feed_info("LAN-Taganga", F), FI_F),
})

# ---------------------------------------------------------------- Cartagena – Isla Grande
F = "Lanchas"
shapes = [r for r in read(F, "shapes.txt") if r["shape_id"] != "hl0e"]  # ongebruikte shape weg
stops = read(F, "stops.txt")
for s in stops:
    s["stop_timezone"] = "America/Bogota"
    if s["stop_id"] == "ygyw":
        s["stop_name"] = "Cartagena – Muelle de la Bodeguita"
        s["stop_desc"] = "Tasa portuaria al salir (aprox. 29.000 COP, no incluida)"
    if s["stop_id"] == "7kph":
        s["stop_name"] = "Isla Grande – Muelle"
    if s["stop_id"] == "axe3":
        s["stop_name"] = "Isla Grande – Playa Libre"
trips, sts = [], []
trips.append(dict(route_id="anxv", service_id="FULLWEEK", trip_id="IG-0900", trip_headsign="Isla Grande",
                  direction_id=0, shape_id="shp_4_2"))
sts += [st("IG-0900", 0, "ygyw", "09:00"), st("IG-0900", 1, "7kph", "10:00"), st("IG-0900", 2, "axe3", "10:10")]
for dep in ["14:00", "15:00"]:
    h, m = map(int, dep.split(":"))
    tid = "CTG-" + dep.replace(":", "")
    trips.append(dict(route_id="anxv", service_id="FULLWEEK", trip_id=tid, trip_headsign="Cartagena",
                      direction_id=1, shape_id="shp_4_1"))
    sts += [st(tid, 0, "axe3", dep), st(tid, 1, "7kph", f"{h:02d}:{m+10:02d}"),
            st(tid, 2, "ygyw", f"{h+1:02d}:{m+10:02d}")]
build("Lancha_Cartagena_Isla_Grande", {
    "agency.txt": ([dict(agency_id="LAN-IslaGrande", agency_name="Lanchas Cartagena – Isla Grande",
                         agency_url="https://planner.colombiainfo.org", agency_timezone="America/Bogota",
                         agency_lang="es")], AGENCY_F),
    "stops.txt": (stops, STOP_F),
    "routes.txt": ([dict(route_id="anxv", agency_id="LAN-IslaGrande", route_long_name="Lancha Cartagena – Isla Grande (Islas del Rosario)",
                         route_desc="Varios operadores (Mary Cartagena Travel, Opitours, Cartagena y algo, Juan Ballena…); salida puede retrasarse hasta 1 h",
                         route_type=4, route_color="E9EB7C", route_text_color="000000")], ROUTE_F),
    "trips.txt": (trips, TRIP_F),
    "stop_times.txt": (sts, ST_F),
    "shapes.txt": (shapes, SHAPE_F),
    "calendar.txt": (calendar(), CAL_F),
    "fare_attributes.txt": ([dict(fare_id="IG-sencillo", price="65000", currency_type="COP", payment_method=1,
                                  transfers=0, agency_id="LAN-IslaGrande")], FARE_F),
    "fare_rules.txt": ([dict(fare_id="IG-sencillo", route_id="anxv")], FR_F),
    "feed_info.txt": (feed_info("LAN-IslaGrande", F), FI_F),
})

# ---------------------------------------------------------------- Tolú / Rincón del Mar – Isla Múcura
F = "Lancha_Santiago_de_Tol_"
shapes = read(F, "shapes.txt")
for r in shapes:
    r.pop("shape_dist_traveled", None)
shapes += reverse_shape(shapes, "shp_4_2", "shp_4_2r")   # Rincón -> Múcura
shapes += reverse_shape(shapes, "shp_4_3", "shp_4_3r")   # Tolú -> Múcura (direct)
stops = read(F, "stops.txt")
for s in stops:
    s["stop_timezone"] = "America/Bogota"
    s["stop_name"] = {"g1sb": "Santiago de Tolú – Muelles Carrera Primera", "pn0e": "Isla Salamanquilla",
                      "v3jm": "Isla Múcura", "onwh": "Rincón del Mar"}[s["stop_id"]]
    if s["stop_id"] == "v3jm":
        s["stop_desc"] = "PNN Corales del Rosario y San Bernardo, sector San Bernardo (tarifa aprox. 11.000 COP)"
trips = [
    # Tolú <-> Múcura (lanchas colectivas, salida mañana)
    dict(route_id="a553", service_id="FULLWEEK", trip_id="TOL-0830", trip_headsign="Isla Múcura", direction_id=0, shape_id="shp_4_1"),
    dict(route_id="a553", service_id="FULLWEEK", trip_id="MUC-1400-TOL", trip_headsign="Tolú", direction_id=1, shape_id="shp_4_3"),
    dict(route_id="a553", service_id="FULLWEEK", trip_id="MUC-1500-TOL", trip_headsign="Tolú", direction_id=1, shape_id="shp_4_3"),
    # Múcura Express (Hotel Isla Múcura)
    dict(route_id="mux", service_id="FULLWEEK", trip_id="MUX-1200", trip_headsign="Isla Múcura", direction_id=0, shape_id="shp_4_3r"),
    dict(route_id="mux", service_id="FULLWEEK", trip_id="MUX-1000", trip_headsign="Tolú", direction_id=1, shape_id="shp_4_3"),
    # Rincón del Mar <-> Múcura (richting hersteld: ochtend heen, middag terug)
    dict(route_id="x6q6", service_id="FULLWEEK", trip_id="RIN-0800", trip_headsign="Isla Múcura", direction_id=0, shape_id="shp_4_2r"),
    dict(route_id="x6q6", service_id="FULLWEEK", trip_id="MUC-1400-RIN", trip_headsign="Rincón del Mar", direction_id=1, shape_id="shp_4_2"),
]
sts = [st("TOL-0830", 0, "g1sb", "08:30"), st("TOL-0830", 1, "pn0e", ""), st("TOL-0830", 2, "v3jm", "09:45"),
       st("MUC-1400-TOL", 0, "v3jm", "14:00"), st("MUC-1400-TOL", 1, "g1sb", "15:00"),
       st("MUC-1500-TOL", 0, "v3jm", "15:00"), st("MUC-1500-TOL", 1, "g1sb", "16:00"),
       st("MUX-1200", 0, "g1sb", "12:00"), st("MUX-1200", 1, "v3jm", "13:00"),
       st("MUX-1000", 0, "v3jm", "10:00"), st("MUX-1000", 1, "g1sb", "11:00"),
       st("RIN-0800", 0, "onwh", "08:00"), st("RIN-0800", 1, "v3jm", "08:45"),
       st("MUC-1400-RIN", 0, "v3jm", "14:00"), st("MUC-1400-RIN", 1, "onwh", "14:45")]
build("Lancha_Tolu_Rincon_Mucura", {
    "agency.txt": ([dict(agency_id="LANCHAMucura", agency_name="Lanchas Golfo de Morrosquillo – San Bernardo",
                         agency_url="https://planner.colombiainfo.org", agency_timezone="America/Bogota", agency_lang="es"),
                    dict(agency_id="MUCX", agency_name="Múcura Express (Hotel Isla Múcura)",
                         agency_url="https://hotelislamucura.com", agency_timezone="America/Bogota", agency_lang="es")], AGENCY_F),
    "stops.txt": (stops, STOP_F),
    "routes.txt": ([dict(route_id="a553", agency_id="LANCHAMucura", route_short_name="Tolú", route_long_name="Tolú – Isla Múcura",
                         route_desc="Salidas entre 08:00 y 10:00; regreso según capitanía de puerto y estado del mar",
                         route_type=4, route_color="BC2F35", route_text_color="FFFFFF"),
                    dict(route_id="mux", agency_id="MUCX", route_short_name="Múcura Express", route_long_name="Tolú – Hotel Isla Múcura",
                         route_desc="Oficina: Avenida 1ra #11 esq. Calle Nueva, Tolú (frente Hotel Los Delfines)",
                         route_type=4, route_color="0B6E99", route_text_color="FFFFFF"),
                    dict(route_id="x6q6", agency_id="LANCHAMucura", route_short_name="Rincón", route_long_name="Rincón del Mar – Isla Múcura",
                         route_desc="Horario no verificado en 2026", route_type=4, route_color="D1347D", route_text_color="FFFFFF")], ROUTE_F),
    "trips.txt": (trips, TRIP_F),
    "stop_times.txt": (sts, ST_F),
    "shapes.txt": (shapes, SHAPE_F),
    "calendar.txt": (calendar(), CAL_F),
    "fare_attributes.txt": ([dict(fare_id="MUX-sencillo", price="22.00", currency_type="USD", payment_method=1,
                                  transfers=0, agency_id="MUCX")], FARE_F),
    "fare_rules.txt": ([dict(fare_id="MUX-sencillo", route_id="mux")], FR_F),
    "feed_info.txt": (feed_info("LAN-Mucura", F), FI_F),
})
print("ok")
