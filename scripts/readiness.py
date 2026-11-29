"""Combine departure data with landing evidence per candidate route and assign a GTFS readiness tier.

Inputs: research/generated/candidate_routes.csv, research/field/candidate_stop_evidence.csv,
research/field/candidate_route_evidence.csv, research/osm/endpoint_osm_summary.csv.
Outputs (research/readiness/):
  route_readiness.csv    one row per candidate route
  network_readiness.csv  routes and weekly departures per network and tier

Endpoint location (best available, in this order):
  registered_site      nearest registered infrastructure point within 250 m and active
  osm_landing          OSM pier / terminal / slipway / dock / harbour / mooring within 500 m
  osm_place_on_bank    name-matched OSM place moved to the nearest water edge or river centreline
  registered_site_weak registered point within 1 km but beyond 250 m or not active
  osm_landing_weak     OSM landing feature 500–1500 m away
  none
Departures:
  clean   single time or clean list of times, daily or explicit days
  review  two-token rows (departures or window?), operational text, ordering or day text to interpret
Tiers (research priorities, not publication approval):
  T1 clean departures and both endpoints registered_site / osm_landing
  T2 clean departures, both endpoints located, at least one only as osm_place_on_bank
  T3 review departures with both endpoints located, or clean departures with a weak endpoint
  T4 an endpoint without location, or review departures with a weak endpoint
All tiers still need: current operation, sailing durations, direction/return trips and intermediate stops.
"""
import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN, FIELD, OSM, OUT = (ROOT / "research" / d for d in ("generated", "field", "osm", "readiness"))
EVIDENCE = ROOT / "research" / "operation_evidence.csv"
STRONG = {"registered_site", "osm_landing"}
# most severe first; used for operation_hint. Low water is listed last: it is seasonal and
# not taken as a reason that a route is not running.
EFFECT_ORDER = ["suspended", "landing_disrupted", "landing_informal", "informal_history",
                "landing_planned", "operating_2026", "permit_activity_2026", "schedule_2026", "operating_2025",
                "schedule_historical", "disrupted_low_water"]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def evidence_for(route, evidence):
    """Evidence rows matching a route: operator substring and/or place in origin/destination.
    Places match as whole words; "a|b" means any of them, "a&b" means all of them. When both are given, both must match. National-scope rows are not
    attached to routes. Low-confidence rows are listed in operation_evidence but not used for operation_hint."""
    op, places = norm(route["operator"]), norm(route["origin"] + " | " + route["destination"])
    hits = []
    for e in evidence:
        if e["scope"] == "national":
            continue
        mo = norm(e["match_operator"])
        need_all = "&" in e["match_place"]
        mp = [norm(x) for x in re.split(r"[|&]", e["match_place"]) if x.strip()]
        ok_op = bool(mo) and mo in op
        hits_pl = [bool(re.search(rf"\b{re.escape(x)}\b", places)) for x in mp]
        ok_pl = bool(mp) and (all(hits_pl) if need_all else any(hits_pl))
        if (mo and mp and ok_op and ok_pl) or (mo and not mp and ok_op) or (mp and not mo and ok_pl):
            hits.append(e)
    return hits
LOCATED = STRONG | {"osm_place_on_bank"}


def read(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def endpoint_location(stop, osm):
    src = (osm or {}).get("suggested_source", "")
    if stop and stop["within_250m"] == "True" and stop["site_status"].lower().startswith("activ"):
        return "registered_site", stop["site_name"]
    if src == "osm_landing_within_500m":
        return "osm_landing", osm.get("best_landing_name") or osm.get("best_landing_kind")
    if src.startswith("osm_named_place_") and src != "osm_named_place_centre":
        return "osm_place_on_bank", osm.get("best_place_name")
    if stop:
        return "registered_site_weak", stop["site_name"]
    if src == "osm_landing_500_1500m":
        return "osm_landing_weak", osm.get("best_landing_name") or osm.get("best_landing_kind")
    return "none", ""


def main():
    routes = read(GEN / "candidate_routes.csv")
    stops = {(s["route_id"], s["geometry_endpoint"]): s for s in read(FIELD / "candidate_stop_evidence.csv")
             if s["rank"] == "1"}
    field = {r["route_id"]: r for r in read(FIELD / "candidate_route_evidence.csv")}
    osm = {(o["route_id"], o["geometry_endpoint"]): o for o in read(OSM / "endpoint_osm_summary.csv")}
    evidence = read(EVIDENCE)

    rows = []
    for r in routes:
        rid = r["route_id"]
        tokens = [t for t in r["departure_tokens"].split("|") if t]
        days = [d for d in r["service_days"].split("|") if d]
        clean = r["time_status"] in ("single_time", "time_list") and r["day_status"] in ("daily", "explicit_days")
        locs = {}
        for end, key in (("geometry_start", "start"), ("geometry_end", "end")):
            locs[key] = endpoint_location(stops.get((rid, end)), osm.get((rid, end)))
        classes = {locs["start"][0], locs["end"][0]}
        if classes <= STRONG:
            location = "both_located"
        elif classes <= LOCATED:
            location = "approximate"
        elif "none" in classes:
            location = "missing"
        else:
            location = "weak"
        if clean and location == "both_located":
            tier = "T1"
        elif clean and location == "approximate":
            tier = "T2"
        elif (not clean and location in ("both_located", "approximate")) or (clean and location == "weak"):
            tier = "T3"
        else:
            tier = "T4"
        fflags = field.get(rid, {}).get("flags", "")
        ev = evidence_for(r, evidence)
        effects = [e["effect"] for e in ev]
        strong = [e["effect"] for e in ev if e.get("confidence") != "low"]
        hint = next((x for x in EFFECT_ORDER if x in strong), "")
        rows.append(dict(
            route_id=rid, network=r["network"], operator=r["operator"], origin=r["origin"],
            destination=r["destination"], priority=r["priority"], timetable=r["timetable"],
            departures=len(tokens), first_departure=min(tokens) if tokens else "",
            last_departure=max(tokens) if tokens else "", service_days="|".join(days),
            departures_per_week=len(tokens) * len(days) if days else "",
            departure_quality="clean" if clean else "review", time_status=r["time_status"],
            day_status=r["day_status"],
            start_location=locs["start"][0], start_place=locs["start"][1],
            end_location=locs["end"][0], end_place=locs["end"][1], location=location,
            field_informal_endpoint="1" if "field_informal" in fflags else "",
            municipality_informal="1" if "municipality_informal" in fflags else "",
            operation_evidence="|".join(f'{e["evidence_id"]}:{e["effect"]}' for e in ev),
            operation_hint=hint, tier=tier))
    rows.sort(key=lambda x: (x["tier"], x["network"], -int(x["departures_per_week"] or 0)))
    write(OUT / "route_readiness.csv", rows, list(rows[0].keys()))

    agg = defaultdict(lambda: defaultdict(int))
    for x in rows:
        a = agg[x["network"]]
        a["routes"] += 1
        a[x["tier"] + "_routes"] += 1
        a[x["tier"] + "_departures_per_week"] += int(x["departures_per_week"] or 0)
        a["departures_per_week"] += int(x["departures_per_week"] or 0)
    tiers = ["T1", "T2", "T3", "T4"]
    net = [dict(network=n, **{k: a.get(k, 0) for k in ["routes", "departures_per_week"]
                              + [f"{t}_routes" for t in tiers] + [f"{t}_departures_per_week" for t in tiers]})
           for n, a in agg.items()]
    net.sort(key=lambda x: (-(x["T1_departures_per_week"] + x["T2_departures_per_week"]), -x["routes"]))
    write(OUT / "network_readiness.csv", net, list(net[0].keys()))
    print({t: sum(1 for x in rows if x["tier"] == t) for t in tiers})


if __name__ == "__main__":
    main()
