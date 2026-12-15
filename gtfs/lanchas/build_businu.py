"""Build a provisional Businú GTFS and geometry review from the organization's Overpass.

Run from repository root: OVERPASS_URL=... python gtfs/lanchas/build_businu.py out/businu
Dependencies: shapely, holidays. Optional --osm-json for reproducible offline rebuild.
Published via the main fluvial workflow after validation; geometry and times remain provisional.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import unicodedata
import zipfile
from pathlib import Path
from datetime import date
from calendar import monthrange
from zoneinfo import ZoneInfo
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import holidays
from shapely.geometry import LineString, Point, mapping
from shapely.ops import linemerge, nearest_points, substring, unary_union, polygonize

ROOT = Path(__file__).resolve().parents[2]
def validity():
    start = max(date(2026, 12, 14), datetime.now(ZoneInfo("America/Bogota")).date())
    year, month = divmod(start.year * 12 + start.month - 1 + 3, 12)
    month += 1
    end = date(year, month, min(start.day, monthrange(year, month)[1]))
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")

START, END = validity()
LAT0, LON0 = 8.76, -75.89
SX = 111320 * math.cos(math.radians(LAT0))
SY = 110574
BBOX = "8.69,-75.97,8.82,-75.84"
STATIONS = [
    ("BUSINU-CV", "Centro Verde", "Carrera 1W con Calle 35", ("carrera1w",), ("calle35",), "left"),
    ("BUSINU-C22", "Calle 22", "Avenida Primera con Calle 22", ("avenida1", "avenidaprimera", "carrera1"), ("calle22",), "right"),
    ("BUSINU-RG", "Rancho Grande", "Carrera 3W con Calles 8 y 9", ("carrera3w",), ("calle8", "calle9"), "left"),
]
DEPS = range(360, 961, 120)
DURATION = 55  # estimated one-way minutes; 110 minutes round trip leaves 10 for turnarounds
DWELL = 2


def norm(name):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode())


def xy(lon, lat):
    return ((lon-LON0)*SX, (lat-LAT0)*SY)


def ll(p):
    return (round(LON0+p[0]/SX, 7), round(LAT0+p[1]/SY, 7))


def line(geom):
    return LineString([xy(p["lon"], p["lat"]) for p in geom])


def query():
    url = os.environ.get("OVERPASS_URL", "").strip()
    if not url:
        raise SystemExit("OVERPASS_URL is not set")
    url = url.rstrip("/")
    if not url.endswith("/interpreter"):
        url += "/interpreter"
    q = f'''[out:json][timeout:180];(
      way["highway"]["name"]({BBOX});
      way["waterway"="river"]({BBOX});
      way["natural"="water"]["water"="river"]({BBOX});
      relation["natural"="water"]["water"="river"]({BBOX});
      way["waterway"="riverbank"]({BBOX});
      relation["waterway"="riverbank"]({BBOX});
    );out tags geom;'''
    req = Request(url, data=urlencode({"data": q}).encode(),
                  headers={"User-Agent": "ColombiaTransit-Businu/1.0"})
    try:
        with urlopen(req, timeout=240) as r:
            return json.load(r)
    except Exception as exc:
        # Do not expose private URL or credentials in logs.
        raise SystemExit(f"Overpass request failed: {type(exc).__name__}") from None


def lines_of(g):
    if g.geom_type == "LineString":
        return [g]
    return [l for part in getattr(g, "geoms", []) for l in lines_of(part)]


def geometry(osm):
    roads, centers, banks = {}, [], []
    for e in osm["elements"]:
        tags = e.get("tags", {})
        name = norm(tags.get("name", ""))
        if e["type"] == "way" and len(e.get("geometry", [])) >= 2:
            l = line(e["geometry"])
            if "highway" in tags and name:
                roads.setdefault(name, []).append(l)
            if tags.get("waterway") == "river" and ("sinu" in name or not name):
                centers.append(l)
            if tags.get("waterway") == "riverbank" or (tags.get("natural") == "water" and tags.get("water") == "river"):
                banks.append(l)
        if e["type"] == "relation" and (tags.get("waterway") == "riverbank" or tags.get("water") == "river"):
            for m in e.get("members", []):
                if m.get("role") in ("outer", "") and len(m.get("geometry", [])) >= 2:
                    banks.append(line(m["geometry"]))
    if not centers or not banks:
        raise ValueError("Missing OSM river centerline or banks")
    merged = unary_union(centers)
    if merged.geom_type != "LineString":
        merged = linemerge(merged)
    candidates = lines_of(merged)
    # Derive address intersections first; rank ambiguous matches by distance to the river.
    river_union = unary_union(candidates)
    address = []
    for sid, name, desc, avenues, streets, bank_side in STATIONS:
        av = [l for n in avenues for l in roads.get(n, [])]
        if not av:
            raise ValueError(f"{name}: no matching avenue")
        pts = []
        for street in streets:
            opts = []
            for a in av:
                for s in roads.get(street, []):
                    p, q = nearest_points(a, s)
                    gap = p.distance(q)
                    mid = Point((p.x+q.x)/2, (p.y+q.y)/2)
                    dist = mid.distance(river_union)
                    if gap <= 60 and dist <= 400:
                        opts.append((gap*3 + dist, mid))
            if not opts:
                raise ValueError(f"{name}: no plausible intersection for {street}")
            pts.append(min(opts, key=lambda x:x[0])[1])
        address.append(Point(sum(p.x for p in pts)/len(pts), sum(p.y for p in pts)/len(pts)))
    eligible = [l for l in candidates if all(p.distance(l) <= 400 for p in address)]
    if not eligible:
        raise ValueError("No continuous river centerline near all three addresses")
    river = min(eligible, key=lambda l: sum(p.distance(l) for p in address))
    # Orient downstream (northward through this urban section), then test side.
    if river.coords[0][1] > river.coords[-1][1]:
        river = LineString(list(river.coords)[::-1])
    bank_union = unary_union(banks)
    stops, positions = [], []
    for st, p in zip(STATIONS, address):
        sid, name, desc, _, _, side = st
        dock = nearest_points(p, bank_union)[1]
        d = river.project(dock)
        c = river.interpolate(d)
        a = river.interpolate(max(0,d-15))
        b = river.interpolate(min(river.length,d+15))
        cross = (b.x-a.x)*(dock.y-c.y)-(b.y-a.y)*(dock.x-c.x)
        if p.distance(dock)>200 or dock.distance(c)>200 or dock.distance(c)<5:
            raise ValueError(f"{name}: implausible bank projection")
        if (cross>0) != (side=="left"):
            raise ValueError(f"{name}: bank side does not match municipal address")
        stops.append({"id":sid,"name":name,"address":desc,"coordinates":ll(dock.coords[0]),
                      "address_coordinates":ll(p.coords[0]),"bank":side,
                      "address_to_bank_m":round(p.distance(dock),1),
                      "bank_to_center_m":round(dock.distance(c),1),
                      "method":"OSM address projected onto bank; provisional"})
        positions.append(d)
    if not (positions[0]>positions[1]>positions[2]):
        raise ValueError("Unexpected north-to-south stop order")
    legs, lengths = [], []
    for i in range(2):
        section = substring(river,positions[i],positions[i+1])
        coords = [xy(*stops[i]["coordinates"]), *section.coords, xy(*stops[i+1]["coordinates"])]
        legs.append([ll(p) for p in coords])
        lengths.append(LineString(coords).length)
    if not all(100 < d < 6000 for d in lengths) or sum(lengths)>10000:
        raise ValueError("Unexpected route lengths")
    # Supertransporte reference is the old planchón, not the new dock.
    infra = json.loads((ROOT/"data/processed/supertransporte/infraestructura_no_concesionada.geojson").read_text())
    ref = next(f for f in infra["features"] if f["properties"]["objectid"]==426)
    stops[1]["distance_to_old_planchon_426_m"] = round(Point(xy(*stops[1]["coordinates"])).distance(Point(xy(*ref["geometry"]["coordinates"]))),1)
    if stops[1]["distance_to_old_planchon_426_m"]>250:
        raise ValueError("Calle 22 too far from Supertransporte reference")
    return stops, legs, lengths


def fmt(m):
    return f"{m//60:02d}:{m%60:02d}:00"


def build(out, stops, legs, lengths):
    tables = {
      "agency.txt":[["agency_id","agency_name","agency_url","agency_timezone","agency_lang"],
                    ["BUSINU","Businú","https://www.monteria.gov.co/","America/Bogota","es"]],
      "stops.txt":[["stop_id","stop_name","stop_desc","stop_lat","stop_lon"]],
      "routes.txt":[["route_id","agency_id","route_short_name","route_long_name","route_type","route_desc"],
                    ["BUSINU-1","BUSINU","Businú","Centro Verde – Rancho Grande",4,"Servicio gratuito inicialmente. Pase de abordar requerido. Tiempos intermedios estimados."]],
      "trips.txt":[["route_id","service_id","trip_id","trip_headsign","direction_id","shape_id","bikes_allowed"]],
      "stop_times.txt":[["trip_id","arrival_time","departure_time","stop_id","stop_sequence","timepoint"]],
      "shapes.txt":[["shape_id","shape_pt_lat","shape_pt_lon","shape_pt_sequence"]],
      "calendar.txt":[["service_id","monday","tuesday","wednesday","thursday","friday","saturday","sunday","start_date","end_date"],
                      ["WK",1,1,1,1,1,0,0,START,END]],
      "calendar_dates.txt":[["service_id","date","exception_type"]],
      "fare_attributes.txt":[["fare_id","price","currency_type","payment_method","transfers","agency_id"],
                             ["FREE",0,"COP",0,"","BUSINU"]],
      "feed_info.txt":[["feed_publisher_name","feed_publisher_url","feed_lang","feed_start_date","feed_end_date","feed_version","feed_contact_url"],
                       ["ColombiaTransit","https://colombiatransit.co/","es",START,END,START+"-provisional","https://github.com/ColombiaTransit/gtfs-colombia-fluvial/issues"]],
    }
    for s in stops:
        lon,lat=s["coordinates"]
        tables["stops.txt"].append([s["id"],s["name"],s["address"],lat,lon])
    # Holiday closure is a conservative assumption until confirmed.
    for day in sorted(holidays.country_holidays("CO",years=range(int(START[:4]),int(END[:4])+1))):
        ds=day.strftime("%Y%m%d")
        if START<=ds<=END and day.weekday()<5:
            tables["calendar_dates.txt"].append(["WK",ds,2])
    shape=legs[0]+legs[1][1:]
    for direction in (0,1):
        ordered=stops if direction==0 else stops[::-1]
        pts=shape if direction==0 else shape[::-1]
        first=lengths[direction]
        offset=max(5,min(DURATION-DWELL-5,round((DURATION-DWELL)*first/sum(lengths))))
        for seq,(lon,lat) in enumerate(pts,1):
            tables["shapes.txt"].append([f"BUSINU-{direction}",lat,lon,seq])
        for dep in DEPS:
            tid=f"BUSINU-{direction}-{fmt(dep)[:5].replace(':','')}"
            tables["trips.txt"].append(["BUSINU-1","WK",tid,ordered[-1]["name"],direction,f"BUSINU-{direction}",1])
            for i,(arr,leave) in enumerate([(dep,dep),(dep+offset,dep+offset+DWELL),(dep+DURATION,dep+DURATION)]):
                tables["stop_times.txt"].append([tid,fmt(arr),fmt(leave),ordered[i]["id"],i+1,1 if i==0 else 0])
    assert len(tables["trips.txt"])==13 and len(tables["stop_times.txt"])==37
    with zipfile.ZipFile(out/"Businu_Monteria.gtfs.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name,rows in tables.items():
            b=io.StringIO()
            csv.writer(b,lineterminator="\n").writerows(rows)
            z.writestr(name,b.getvalue())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--osm-json",type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    osm=json.loads(args.osm_json.read_text()) if args.osm_json else query()
    (args.out/"osm_snapshot.json").write_text(json.dumps(osm,ensure_ascii=False))
    stops,legs,lengths=geometry(osm)
    (args.out/"geometry_review.json").write_text(json.dumps({"stops":stops,"leg_lengths_m":lengths,"one_way_minutes_estimated":DURATION},ensure_ascii=False,indent=2))
    features=[{"type":"Feature","properties":s,"geometry":{"type":"Point","coordinates":s["coordinates"]}} for s in stops]
    features.append({"type":"Feature","properties":{"name":"Businú – provisional OSM geometry"},"geometry":{"type":"LineString","coordinates":legs[0]+legs[1][1:]}})
    (args.out/"businu.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features},ensure_ascii=False,indent=2))
    build(args.out,stops,legs,lengths)
    print("Businu: 3 stops, 1 route, 12 trips; provisional geometry and travel times.")
    print((args.out/"geometry_review.json").read_text())


if __name__=="__main__":
    main()
