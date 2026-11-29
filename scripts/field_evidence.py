"""Join candidate route endpoints with evidence from the Supertransporte field reports.

Inputs: research/generated/candidate_routes.csv, research/generated/candidate_stops.csv,
research/field/landings.csv, research/field/landing_infra_matches.csv, research/field/municipalities.csv.
Outputs (research/field/):
  candidate_stop_evidence.csv   one row per candidate landing site of a route endpoint
  candidate_route_evidence.csv  one row per candidate route with a summary per endpoint

Matching is indirect: a field-report landing is linked to an infrastructure point by name similarity
(landing_infra_matches.csv); the candidate stop is linked to the same point by distance. Both steps are
candidates, not confirmed stops. Field reports describe the inspection date (2020–2022).
"""
import csv
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN, FIELD = ROOT / "research" / "generated", ROOT / "research" / "field"
STRONG = 0.6  # name-match score from which a field landing is treated as a strong match


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def yes(v):
    return norm(v).startswith("si")


def main():
    routes = {r["route_id"]: r for r in read(GEN / "candidate_routes.csv")}
    stops = read(GEN / "candidate_stops.csv")
    landings = {(l["report_id"], l["municipality"], l["section"]): l for l in read(FIELD / "landings.csv")}
    munis = {}
    for m in read(FIELD / "municipalities.csv"):
        munis.setdefault(norm(m["municipality"]), m)
    # best field landing per infrastructure point
    by_site = {}
    for x in read(FIELD / "landing_infra_matches.csv"):
        score = float(x["score"] or 0)
        cur = by_site.get(x["infra_objectid"])
        if cur is None or score > cur[0]:
            by_site[x["infra_objectid"]] = (score, x)

    rows = []
    for s in stops:
        row = dict(route_id=s["route_id"], geometry_endpoint=s["geometry_endpoint"], rank=s["rank"],
                   site_id=s["site_id"], site_name=s["site_name"], site_municipality=s["site_municipality"],
                   site_status=s["site_status"], distance_m=s["distance_m"], within_250m=s["within_250m"])
        hit = by_site.get(s["site_id"])
        if hit:
            score, x = hit
            l = landings.get((x["report_id"], x["municipality"], x["section"]), {})
            row.update(field_report_id=x["report_id"], field_municipality=x["municipality"],
                       field_section=x["section"], field_title=x["landing_title"],
                       field_formality=l.get("formality", ""), field_flags=l.get("flags", ""),
                       field_operators=l.get("operators_mentioned", ""), match_score=score,
                       match_strength="strong" if score >= STRONG else "weak")
        m = munis.get(norm(s["site_municipality"]))
        if m:
            row.update(muni_informal_observed=m["informal_observed"], muni_licensed_observed=m["licensed_observed"],
                       muni_report_id=m["report_id"])
        rows.append(row)
    write(FIELD / "candidate_stop_evidence.csv", rows,
          ["route_id", "geometry_endpoint", "rank", "site_id", "site_name", "site_municipality", "site_status",
           "distance_m", "within_250m", "field_report_id", "field_municipality", "field_section", "field_title",
           "field_formality", "field_flags", "field_operators", "match_score", "match_strength",
           "muni_report_id", "muni_informal_observed", "muni_licensed_observed"])

    # route summary: nearest candidate (rank 1) per endpoint
    out = []
    for rid, r in routes.items():
        rec = dict(route_id=rid, operator=r["operator"], network=r["network"], priority=r["priority"],
                   origin=r["origin"], destination=r["destination"], timetable=r["timetable"])
        flags = []
        for end, key in (("geometry_start", "start"), ("geometry_end", "end")):
            e = next((x for x in rows if x["route_id"] == rid and x["geometry_endpoint"] == end and x["rank"] == "1"), None)
            if not e:
                rec[f"{key}_site"] = ""
                flags.append(f"{key}_no_site_within_1km")
                continue
            rec.update({f"{key}_site": e["site_name"], f"{key}_site_status": e["site_status"],
                        f"{key}_distance_m": e["distance_m"], f"{key}_field_formality": e.get("field_formality", ""),
                        f"{key}_match_strength": e.get("match_strength", ""),
                        f"{key}_muni_informal": e.get("muni_informal_observed", "")})
            if e["within_250m"] != "True":
                flags.append(f"{key}_site_beyond_250m")
            if e["site_status"] and norm(e["site_status"]) != "activa":
                flags.append(f"{key}_site_inactive")
            if e.get("field_formality") in ("informal", "mixed"):
                flags.append(f"{key}_field_informal")
            if not e.get("field_report_id"):
                flags.append(f"{key}_no_field_landing")
            if yes(e.get("muni_informal_observed", "")):
                flags.append(f"{key}_municipality_informal")
        rec["flags"] = "|".join(flags)
        out.append(rec)
    write(FIELD / "candidate_route_evidence.csv", out,
          ["route_id", "operator", "network", "priority", "origin", "destination", "timetable",
           "start_site", "start_site_status", "start_distance_m", "start_field_formality", "start_match_strength",
           "start_muni_informal", "end_site", "end_site_status", "end_distance_m", "end_field_formality",
           "end_match_strength", "end_muni_informal", "flags"])
    print(f"{len(rows)} candidate stops, {sum(1 for x in rows if x.get('field_report_id'))} with a field landing; "
          f"{len(out)} routes")


if __name__ == "__main__":
    main()
