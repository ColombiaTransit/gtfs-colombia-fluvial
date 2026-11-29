"""Look for landing places in OpenStreetMap around candidate route endpoints that lack a good
registered landing site, using our own Overpass server.

Usage: OVERPASS_URL=... python scripts/osm_landings.py [--all]

OVERPASS_URL is the API base (https://example.org/api/overpass/) or the interpreter endpoint;
"interpreter" is appended when missing. The URL is never printed.

Selection: endpoints flagged in research/field/candidate_route_evidence.csv with no_site_within_1km,
site_beyond_250m or site_inactive (all endpoints with --all). Coordinates come from
research/generated/candidate_shapes.csv (geometry_start / geometry_end, lat|lon).

Outputs (research/osm/), data © OpenStreetMap contributors, ODbL:
  endpoint_osm_candidates.csv  every landing feature within 1.5 km and every place within 5 km
  endpoint_osm_summary.csv     one row per endpoint with the best landing feature, best ferry-route end,
                               best named place (snapped to the nearest riverbank) and a suggested point
                               (source, distance) for manual review

Ferry routes (route=ferry) count only with their terminal vertices (first/last vertex of each way) and rank
below piers, terminals, slipways and docks. A named place is moved to the nearest water edge
(natural=water polygon boundary, otherwise a river/canal centreline) in a second query per place.
"""
import csv
import difflib
import json
import math
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
GEN, FIELD, OUT = ROOT / "research" / "generated", ROOT / "research" / "field", ROOT / "research" / "osm"
R_LANDING, R_PLACE, BATCH = 1500, 5000, 8
UA = "gtfs-colombia-fluvial research (github.com/ColombiaTransit/gtfs-colombia-fluvial)"
FLAGS = ("no_site_within_1km", "site_beyond_250m", "site_inactive")
PLACE_RE = "^(city|town|village|hamlet|isolated_dwelling|neighbourhood|suburb|locality|farm)$"
GENERIC = {"puerto", "corregimiento", "vereda", "municipio", "muelle", "embarcadero", "rio", "de", "del", "la",
           "el", "los", "las", "san", "santa"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def name_score(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = set(a.split()) - GENERIC, set(b.split()) - GENERIC
    contain = 0.9 if ta and (ta <= tb or tb <= ta) else 0.0
    return round(max(contain, difflib.SequenceMatcher(None, a, b).ratio()), 2)


def dist(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(a))


def ferry_ends(el):
    """Terminal vertices of a ferry route: first/last vertex of the way or of each member way."""
    if el["type"] == "way":
        g = el.get("geometry") or []
        return [g[0], g[-1]] if g else []
    ends = []
    for m in el.get("members") or []:
        g = m.get("geometry") or []
        if g:
            ends += [g[0], g[-1]]
    return ends


def nearest_point(el, lat, lon):
    if el["type"] == "node":
        return el["lat"], el["lon"]
    if el.get("tags", {}).get("route") == "ferry":
        pts = ferry_ends(el)
        if not pts:
            return None
        best = min(pts, key=lambda g: dist(lat, lon, g["lat"], g["lon"]))
        return best["lat"], best["lon"]
    pts = el.get("geometry") or []
    if not pts and "center" in el:
        return el["center"]["lat"], el["center"]["lon"]
    if not pts and el.get("members"):
        pts = [g for m in el["members"] for g in (m.get("geometry") or [])]
    if not pts:
        return None
    best = min(pts, key=lambda g: dist(lat, lon, g["lat"], g["lon"]))
    return best["lat"], best["lon"]


def kind(tags):
    for k, v in (("amenity", "ferry_terminal"), ("man_made", "pier"), ("leisure", "slipway")):
        if tags.get(k) == v:
            return v
    if tags.get("route") == "ferry":
        return "ferry_route_end"
    if tags.get("waterway") in ("dock", "boatyard"):
        return "waterway_" + tags["waterway"]
    if tags.get("landuse") == "port" or "harbour" in tags or "harbour" in tags.get("seamark:type", ""):
        return "harbour"
    if "mooring" in tags or "mooring" in tags.get("seamark:type", ""):
        return "mooring"
    if "place" in tags:
        return "place_" + tags["place"]
    return "other"


KIND_RANK = {"ferry_terminal": 0, "pier": 1, "slipway": 2, "harbour": 3, "mooring": 4, "waterway_dock": 5,
             "waterway_boatyard": 6, "ferry_route_end": 9}


def query(points):
    parts = []
    for lat, lon in points:
        a, b = f"around:{R_LANDING},{lat:.6f},{lon:.6f}", f"around:{R_PLACE},{lat:.6f},{lon:.6f}"
        parts += [f'nwr({a})["amenity"="ferry_terminal"];', f'nwr({a})["man_made"="pier"];',
                  f'nwr({a})["leisure"="slipway"];', f'nwr({a})["waterway"~"^(dock|boatyard)$"];',
                  f'nwr({a})["mooring"];', f'nwr({a})["harbour"];', f'nwr({a})["landuse"="port"];',
                  f'nwr({a})["seamark:type"~"harbour|mooring"];', f'way({a})["route"="ferry"];',
                  f'relation({a})["route"="ferry"];', f'node({b})["place"~"{PLACE_RE}"]["name"];']
    return "[out:json][timeout:180];(" + "".join(parts) + ");out tags geom;"


def overpass_url():
    url = os.environ.get("OVERPASS_URL", "").strip()
    if not url:
        sys.exit("OVERPASS_URL is not set")
    return url if url.rstrip("/").endswith("/interpreter") else url.rstrip("/") + "/interpreter"


def run(url, q):
    for attempt in range(4):
        try:
            req = Request(url, data=urlencode({"data": q}).encode(), headers={"User-Agent": UA})
            with urlopen(req, timeout=300) as r:
                return json.load(r)["elements"]
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as e:
            code = getattr(e, "code", type(e).__name__)
            print(f"  Overpass attempt {attempt + 1} failed ({code}); retrying", flush=True)
            time.sleep(20 * (attempt + 1))
    raise RuntimeError("Overpass query failed after retries")


def water_query(lat, lon, r=2000, pad=0.03):
    bbox = f"{lat - pad:.6f},{lon - pad:.6f},{lat + pad:.6f},{lon + pad:.6f}"
    a = f"around:{r},{lat:.6f},{lon:.6f}"
    return (f'[out:json][timeout:120];(way({a})["natural"="water"];relation({a})["natural"="water"];'
            f'way({a})["waterway"="riverbank"];way({a})["waterway"~"^(river|canal)$"];);out tags geom({bbox});')


def seg_nearest(lat, lon, a, b):
    """Nearest point on segment ab (local equirectangular approximation)."""
    k = math.cos(math.radians(lat))
    ax, ay, bx, by = (a["lon"] - lon) * k, a["lat"] - lat, (b["lon"] - lon) * k, b["lat"] - lat
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
    return lat + ay + t * dy, lon + (ax + t * dx) / k


def snap_to_water(els, lat, lon):
    """Nearest point on a water polygon edge, else on a river/canal centreline."""
    best = {}
    for el in els:
        tags = el.get("tags", {})
        target = "water_edge" if tags.get("natural") == "water" or tags.get("waterway") == "riverbank" else "river_centreline"
        lines = [el.get("geometry") or []] + [m.get("geometry") or [] for m in el.get("members") or []]
        for g in lines:
            g = [p for p in g if p]
            for a, b in zip(g, g[1:]):
                q = seg_nearest(lat, lon, a, b)
                d = dist(lat, lon, *q)
                if target not in best or d < best[target][0]:
                    best[target] = (d, q)
    for target in ("water_edge", "river_centreline"):
        if target in best and best[target][0] <= 2000:
            d, q = best[target]
            return target, round(q[0], 6), round(q[1], 6), round(d)
    return "", "", "", ""


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def select_endpoints(all_endpoints=False):
    shapes = {s["route_id"]: s for s in read(GEN / "candidate_shapes.csv")}
    routes = read(FIELD / "candidate_route_evidence.csv")
    eps = []
    for r in routes:
        s = shapes.get(r["route_id"])
        if not s:
            continue
        for end, key in (("geometry_start", "start"), ("geometry_end", "end")):
            flags = [f for f in r["flags"].split("|") if f.startswith(key + "_") and f[len(key) + 1:] in FLAGS]
            if not (flags or all_endpoints) or not s.get(end):
                continue
            lat, lon = map(float, s[end].split("|"))
            eps.append(dict(route_id=r["route_id"], geometry_endpoint=end, lat=lat, lon=lon,
                            route_origin=r["origin"], route_destination=r["destination"],
                            network=r["network"], priority=r["priority"],
                            reason="|".join(f[len(key) + 1:] for f in flags)))
    return eps


def main():
    eps = select_endpoints("--all" in sys.argv)
    url = overpass_url()
    # unique coordinates (endpoints shared by several routes are queried once)
    uniq = sorted({(round(e["lat"], 5), round(e["lon"], 5)) for e in eps})
    print(f"{len(eps)} endpoints, {len(uniq)} unique points, {math.ceil(len(uniq) / BATCH)} queries", flush=True)
    found = {}
    for i in range(0, len(uniq), BATCH):
        batch = uniq[i:i + BATCH]
        els = run(url, query(batch))
        for pt in batch:
            found[pt] = []
            for el in els:
                tags = el.get("tags", {})
                k = kind(tags)
                p = nearest_point(el, *pt)
                if not p:
                    continue
                d = dist(pt[0], pt[1], *p)
                if d <= (R_PLACE if k.startswith("place_") else R_LANDING):
                    found[pt].append(dict(osm_type=el["type"], osm_id=el["id"], kind=k,
                                          name=tags.get("name", ""), lat=round(p[0], 6), lon=round(p[1], 6),
                                          distance_m=round(d)))
        print(f"  batch {i // BATCH + 1}: {sum(len(found[p]) for p in batch)} features", flush=True)
        time.sleep(2)

    cand_rows, summary, snaps = [], [], {}
    for e in eps:
        pt = (round(e["lat"], 5), round(e["lon"], 5))
        names = [e["route_origin"], e["route_destination"]]
        feats = []
        for f in found.get(pt, []):
            f = dict(f, name_score=max(name_score(f["name"], n) for n in names) if f["name"] else 0.0)
            feats.append(f)
            cand_rows.append(dict(e, **f))
        landing = sorted((f for f in feats if not f["kind"].startswith("place_")),
                         key=lambda f: (f["distance_m"], KIND_RANK.get(f["kind"], 9)))
        places = sorted((f for f in feats if f["kind"].startswith("place_")),
                        key=lambda f: (-f["name_score"], f["distance_m"]))
        ferries = [f for f in landing if f["kind"] == "ferry_route_end"]
        landing = [f for f in landing if f["kind"] != "ferry_route_end"]
        bl = landing[0] if landing else {}
        bf = ferries[0] if ferries else {}
        bp = places[0] if places else {}
        snap = ("", "", "", "")
        if bp and bp["name_score"] >= 0.8:
            key = (bp["osm_type"], bp["osm_id"])
            if key not in snaps:
                els = run(url, water_query(bp["lat"], bp["lon"]))
                snaps[key] = snap_to_water(els, bp["lat"], bp["lon"])
                time.sleep(1)
            snap = snaps[key]
        if bl and bl["distance_m"] <= 500:
            src, s_lat, s_lon = "osm_landing_within_500m", bl["lat"], bl["lon"]
        elif snap[0]:
            src, s_lat, s_lon = f"osm_named_place_{snap[0]}", snap[1], snap[2]
        elif bf and bf["distance_m"] <= 500:
            src, s_lat, s_lon = "osm_ferry_route_end_within_500m", bf["lat"], bf["lon"]
        elif bp and bp["name_score"] >= 0.8:
            src, s_lat, s_lon = "osm_named_place_centre", bp["lat"], bp["lon"]
        elif bl:
            src, s_lat, s_lon = "osm_landing_500_1500m", bl["lat"], bl["lon"]
        else:
            src, s_lat, s_lon = "none", "", ""
        summary.append(dict(e, landing_features=len(landing), best_landing_kind=bl.get("kind", ""),
                            best_landing_name=bl.get("name", ""), best_landing_osm=f"{bl['osm_type']}/{bl['osm_id']}" if bl else "",
                            best_landing_distance_m=bl.get("distance_m", ""),
                            best_place_name=bp.get("name", ""), best_place_kind=bp.get("kind", ""),
                            best_place_osm=f"{bp['osm_type']}/{bp['osm_id']}" if bp else "",
                            best_place_name_score=bp.get("name_score", ""), best_place_distance_m=bp.get("distance_m", ""),
                            best_ferry_name=bf.get("name", ""), best_ferry_osm=f"{bf['osm_type']}/{bf['osm_id']}" if bf else "",
                            best_ferry_end_distance_m=bf.get("distance_m", ""),
                            place_snap_target=snap[0], place_snap_distance_m=snap[3],
                            suggested_source=src, suggested_lat=s_lat, suggested_lon=s_lon))
    base = ["route_id", "geometry_endpoint", "network", "priority", "route_origin", "route_destination", "reason",
            "lat", "lon"]
    write(OUT / "endpoint_osm_candidates.csv", cand_rows,
          base + ["osm_type", "osm_id", "kind", "name", "name_score", "distance_m"])
    write(OUT / "endpoint_osm_summary.csv", summary,
          base + ["landing_features", "best_landing_kind", "best_landing_name", "best_landing_osm",
                  "best_landing_distance_m", "best_place_name", "best_place_kind", "best_place_osm",
                  "best_place_name_score", "best_place_distance_m", "best_ferry_name", "best_ferry_osm",
                  "best_ferry_end_distance_m", "place_snap_target", "place_snap_distance_m", "suggested_source", "suggested_lat",
                  "suggested_lon"])
    from collections import Counter
    print("suggested_source:", dict(Counter(s["suggested_source"] for s in summary)))


if __name__ == "__main__":
    main()
