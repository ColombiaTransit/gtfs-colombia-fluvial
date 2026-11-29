"""Parse Supertransporte field characterization reports (Caracterización de la Infraestructura,
la Operación Portuaria y el Transporte Fluvial en Colombia, 2022–2023) into research registers.

Usage:
  python scripts/field_reports.py discover            # find PDF URLs for reports without one
  python scripts/field_reports.py parse [PDF ...]     # download (temporary) and parse; or parse given PDFs

Outputs (research/field/): municipalities.csv, landings.csv, captions.csv, operators.csv,
authorized_routes.csv, landing_infra_matches.csv. PDFs are not stored in the repository.
No NIT or personal names are written (operator business names only, as in other registers).
"""
import csv
import difflib
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "research" / "field_reports.csv"
OUT = ROOT / "research" / "field"
INFRA = ROOT / "data" / "processed" / "supertransporte" / "infraestructura_no_concesionada.geojson"
BASE = "https://www.supertransporte.gov.co/documentos/"
FOLDERS = ["2022/Junio/Puertos_22", "2022/Julio/Puertos_05", "2022/Octubre/Puertos_11",
           "2023/Febrero/Puertos_10", "2023/Febrero/Puertos_15"]
UA = {"User-Agent": "Mozilla/5.0 (research; github.com/ColombiaTransit/gtfs-colombia-fluvial)"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def read_register():
    with open(REGISTER, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- discovery
def exists(url):
    try:
        with urlopen(Request(url, method="HEAD", headers=UA), timeout=30) as r:
            return r.status == 200 and "pdf" in r.headers.get("Content-Type", "pdf").lower()
    except (HTTPError, URLError, TimeoutError):
        return False


def discover():
    rows = read_register()
    for row in rows:
        if row["url"]:
            continue
        names = [n.strip() for n in row["name_variants"].split("|") if n.strip()]
        for folder in FOLDERS:
            hit = None
            for name in names:
                for sep in (".", ".-"):
                    url = f"{BASE}{folder}/{row['report_id']}{sep}{name}.pdf"
                    if exists(url):
                        hit = url
                        break
                if hit:
                    break
            if hit:
                row["url"], row["status"] = hit, "discovered"
                print("found", hit)
                break
        else:
            row["status"] = "not_found"
            print("not found", row["report_id"], row["department"])
    write_csv(REGISTER, rows, list(rows[0].keys()))


# ---------------------------------------------------------------- parsing helpers
MUNI_RE = re.compile(r"^\s*[IVXL]+\.\s*MUNICIPIOS?\s+(?:DE\s+)?(.+?)\s*$")
SUB_RE = re.compile(r"^\s*(\d+\.\d+\.\d+)\.?\s+(.+?)\s*$")
SEC_RE = re.compile(r"^\s*(\d+\.\d+)\.?\s+(.+?)\s*$")
CAP_RE = re.compile(r"^\s*Ilustraci[oó]n\s*(\d+)\s*\.?\s*(.+?)\s*$")
SUMMARY_KEYS = {
    "nombre de los rios": "water_bodies",
    "no de muelles": "landings_reported",
    "prestacion informal": "informal_observed",
    "debidamente habilitadas": "licensed_observed",
    "realizacion de operaciones portuarias": "port_operations",
    "se realizan en condiciones": "port_operations_safe",
    "pasajeros movilizados": "passengers_per_day",
    "carga movilizada": "cargo_per_day",
    "bioseguridad": "covid_protocols",
    "acompanamiento": "accompanying_authorities",
}
OPERATOR_RE = re.compile(
    r"empresas?\s+(?:de\s+transporte\s+fluvial\s+)?([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ\.&\- ]{2,60}?"
    r"(?:S\.?\s?A\.?\s?S\.?|S\.?\s?A\.?|LTDA\.?|Ltda\.?|E\.?U\.?))", re.U)


def clean_cell(c):
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def is_toc(line):
    return "...." in line or "____" in line or "¡Error!" in line


def classify(text):
    t = norm(text)
    flags = []
    if re.search(r"no se encuentran? habilitad|no estan? habilitad|sin habilitacion|no cuentan con habilitacion", t):
        flags.append("unlicensed")
    if "informal" in t:
        flags.append("informal")
    if re.search(r"vinculad[oa] a la empresa|por parte de la empresa|empresas? (debidamente )?habilitad|afiliad"
                 r"|(embarca|opera|presta)\w* (y desembarca )?(el servicio )?la empresa", t):
        flags.append("licensed_operator")
    if re.search(r"no se encontraba operando|no se encontraba en operacion|inactiv|abandonad", t):
        flags.append("not_operating_at_visit")
    if re.search(r"no operan empresas|no es utilizada para el atraque|uso privado|particulares", t):
        flags.append("no_public_passenger_service")
    if "planchon" in t:
        flags.append("planchon")
    if re.search(r"\bcarga\b", t):
        flags.append("cargo")
    if "turis" in t:
        flags.append("tourism")
    if "mixto" in t:
        flags.append("mixed")
    if "informal" in flags or "unlicensed" in flags:
        formality = "mixed" if "licensed_operator" in flags and "informal" in flags and "unlicensed" not in flags else "informal"
    elif "licensed_operator" in flags:
        formality = "licensed"
    else:
        formality = "unknown"
    return formality, flags


def location_snippet(text):
    for sent in re.split(r"(?<=\.)\s+", text):
        if re.search(r"ubicad|bordea|situad|localizad", sent, re.I):
            return sent[:300]
    return ""


def margin(s):
    s = norm(s)
    if "margen derech" in s or "ribera derech" in s:
        return "derecha"
    if "margen izquierd" in s or "ribera izquierd" in s:
        return "izquierda"
    return ""


LOWER = {"de", "del", "la", "las", "los", "el", "y", "e"}
BUSINESS = re.compile(r"\b(S\.?\s?A\.?S?|LTDA|E\.?U|SAS|COOP\w*|ASOC\w*|CORPORACI\w*|EMPRESA|FUNDACI\w*|"
                      r"TRANS\w*|SOCIEDAD|COMERCIALIZADORA|UNI[OÓ]N|CONSORCIO|INVERSIONES|SERVICIOS|TOURS?|TURISMO)\b", re.I)


def place_case(s):
    words = s.split()
    return " ".join(w.lower() if i and w.lower() in LOWER else w[:1].upper() + w[1:].lower() for i, w in enumerate(words))


def is_business(name):
    """Keep legal-entity names only; registered natural persons are not written to the public repo."""
    return bool(BUSINESS.search(name or ""))


# ---------------------------------------------------------------- parse one report
def parse_pdf(path, report):
    import pdfplumber

    rid, dept = report["report_id"], report["department"]
    munis, landings, captions, operators, routes = [], [], [], [], []
    muni = None
    sub = None          # current landing subsection
    in_ops = False      # inside "Operación fluvial" section
    pending_muni = None
    last_table_kind = None

    def close_sub():
        nonlocal sub
        if sub:
            text = re.sub(r"\s+", " ", " ".join(sub.pop("lines"))).strip()
            formality, flags = classify(sub["title"] + " " + text)
            ops = sorted({m.group(1).strip(" .") for m in OPERATOR_RE.finditer(text)})
            sub.update(formality=formality, flags="|".join(flags), operators_mentioned="|".join(ops),
                       location_text=location_snippet(text), text_chars=len(text))
            landings.append(sub)
        sub = None

    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            lines = (page.extract_text() or "").splitlines()
            for i, raw in enumerate(lines):
                line = raw.strip()
                if not line or is_toc(line) or re.fullmatch(r"\d{1,3}", line):
                    continue
                if pending_muni is not None:
                    if line.isupper() and not line.startswith("TABLA") and len(line) < 40:
                        pending_muni["municipality"] += " " + line
                        continue
                    pending_muni["municipality"] = place_case(pending_muni["municipality"])
                    pending_muni = None
                m = MUNI_RE.match(line)
                if m:
                    close_sub()
                    muni = dict(report_id=rid, department=dept, municipality=m.group(1), page=pno)
                    munis.append(muni)
                    pending_muni = muni
                    in_ops = False
                    continue
                if muni is None:
                    continue
                m = CAP_RE.match(line)
                if m:
                    cap = m.group(2).strip(" .")
                    captions.append(dict(report_id=rid, department=dept, municipality=muni["municipality"],
                                         landing_section=sub["section"] if sub else "", caption_no=m.group(1),
                                         caption=cap, margin=margin(cap),
                                         informal="1" if "informal" in norm(cap) else "", page=pno))
                    if sub:
                        sub["captions"] = (sub.get("captions", "") + " | " if sub.get("captions") else "") + cap
                    continue
                m = SUB_RE.match(line)
                if m and in_ops and not re.match(r"Tomado de", m.group(2)):
                    close_sub()
                    sub = dict(report_id=rid, department=dept, municipality=muni["municipality"],
                               section=m.group(1), title=m.group(2).strip(" ."), page=pno, captions="", lines=[])
                    continue
                m = SEC_RE.match(line)
                if m and not SUB_RE.match(line):
                    title = norm(m.group(2))
                    if title.startswith(("operacion fluvial", "operacion portuaria")):
                        close_sub()
                        in_ops = True
                        continue
                    if title.startswith(("conclusiones", "empresas de transporte", "rutas fluviales", "de supervision")):
                        close_sub()
                        in_ops = False
                        continue
                if re.match(r"^\d+\s+Tomado de", line) or line.startswith(("mayo de 2022", "empresas de transporte fluvial de pasajeros a")):
                    continue
                if sub is not None:
                    sub["lines"].append(line)

            # tables on this page
            for table in page.extract_tables():
                rows = [[clean_cell(c) for c in r] for r in table if any(clean_cell(c) for c in r)]
                if not rows or muni is None:
                    continue
                head = norm(" ".join(rows[0]))
                if "resumen" in head:
                    last_table_kind = "summary"
                    for r in rows[1:]:
                        key = norm(r[0])
                        for k, field in SUMMARY_KEYS.items():
                            if k in key and len(r) > 1:
                                muni[field] = r[-1]
                elif head.startswith("nit"):
                    last_table_kind = "vigia"
                    for r in rows[1:]:
                        name = r[-1] if is_business(r[-1]) else ("[persona natural]" if r[-1] else "")
                        if name:
                            operators.append(dict(report_id=rid, department=dept,
                                                  municipality=muni["municipality"], operator=name, page=pno))
                elif "nodo" in norm(" ".join(sum(rows[:2], []))) or "ruta autorizada" in head or \
                        (last_table_kind == "routes" and len(rows[0]) >= 3):
                    last_table_kind = "routes"
                    for r in rows:
                        joined = norm(" ".join(r))
                        if len(r) < 3 or any(h in joined for h in ("nodo", "ruta autorizada", "embarcaciones", "zona de operacion")):
                            continue
                        node1, node2 = r[0], r[1]
                        vessel = r[2] if len(r) > 3 else ""
                        zone = r[-1]
                        if node1 or node2:
                            # Some source tables list only one node (e.g. Istmina, Chocó). Keep the source as is;
                            # the report municipality is only suggested as the probable other end.
                            single = not (node1 and node2)
                            routes.append(dict(report_id=rid, department=dept, municipality=muni["municipality"],
                                               node_1=node1, node_2=node2, vessel=vessel, operating_zone=zone,
                                               single_node_in_source="1" if single else "",
                                               probable_other_node=muni["municipality"] if single else "", page=pno))
                else:
                    last_table_kind = "other"
    close_sub()
    for s in landings:
        s.pop("lines", None)
    return munis, landings, captions, operators, routes


# ---------------------------------------------------------------- matching with infrastructure layer
STOP = {"embarcadero", "embarcaderos", "muelle", "muelles", "del", "de", "la", "el", "los", "las", "y",
        "planchon", "planchones", "margen", "derecha", "izquierda", "derecho", "izquierdo", "rio", "punto",
        "embarque", "embarcacion", "desembarcadero", "puerto", "corregimiento", "barrio", "calle"}


def tokens(s):
    return {t for t in norm(s).split() if t not in STOP and len(t) > 1}


def match_infra(landings, captions):
    feats = json.load(open(INFRA, encoding="utf-8"))["features"]
    by_muni = {}
    for f in feats:
        p = f["properties"]
        by_muni.setdefault(norm(p.get("municipio")), []).append(f)
    out = []
    for s in landings:
        cands = by_muni.get(norm(s["municipality"]), [])
        names = [s["title"]] + [c["caption"] for c in captions
                                if c["report_id"] == s["report_id"] and c["municipality"] == s["municipality"]
                                and c["landing_section"] == s["section"]]
        best = []
        for f in cands:
            p = f["properties"]
            nt = tokens(p.get("nom_infra"))
            score = 0.0
            for n in names:
                st = tokens(n)
                if not st or not nt:
                    continue
                jacc = len(st & nt) / len(st | nt)
                ratio = difflib.SequenceMatcher(None, " ".join(sorted(st)), " ".join(sorted(nt))).ratio()
                score = max(score, 0.6 * jacc + 0.4 * ratio)
            if score >= 0.45:
                lon, lat = f["geometry"]["coordinates"] if f.get("geometry") else (None, None)
                best.append((round(score, 2), p.get("objectid"), p.get("nom_infra", "").strip(),
                             p.get("estado_actual_o_i"), margin(p.get("nom_infra")), lat, lon))
        best.sort(reverse=True)
        for score, oid, name, status, mg, lat, lon in best[:4]:
            out.append(dict(report_id=s["report_id"], municipality=s["municipality"], section=s["section"],
                            landing_title=s["title"], infra_objectid=oid, infra_name=name, infra_status=status,
                            infra_margin=mg, lat=lat, lon=lon, score=score))
        s["infra_matches"] = len(best)
    return out


# ---------------------------------------------------------------- main
def parse(paths=None):
    reports = read_register()
    jobs = []
    if paths:
        for p in paths:
            rid = Path(p).name.split(".")[0]
            rep = next(r for r in reports if r["report_id"] == rid)
            jobs.append((Path(p), rep))
    else:
        tmp = Path(tempfile.mkdtemp())
        for rep in reports:
            if not rep["url"]:
                continue
            dest = tmp / Path(rep["url"]).name
            try:
                with urlopen(Request(rep["url"], headers=UA), timeout=120) as r:
                    dest.write_bytes(r.read())
                jobs.append((dest, rep))
            except (HTTPError, URLError, TimeoutError) as e:
                print("download failed", rep["url"], e)
                rep["status"] = "download_failed"
    allm, alll, allc, allo, allr = [], [], [], [], []
    for path, rep in jobs:
        m, l, c, o, r = parse_pdf(path, rep)
        print(f"{rep['report_id']} {rep['department']}: {len(m)} municipalities, {len(l)} landing sections, "
              f"{len(c)} captions, {len(o)} operators, {len(r)} routes")
        rep["status"] = "parsed"
        rep["municipalities"], rep["landing_sections"] = len(m), len(l)
        allm += m; alll += l; allc += c; allo += o; allr += r
    matches = match_infra(alll, allc)
    write_csv(OUT / "municipalities.csv", allm, ["report_id", "department", "municipality", "page", "water_bodies",
              "landings_reported", "informal_observed", "licensed_observed", "port_operations", "port_operations_safe",
              "passengers_per_day", "cargo_per_day", "covid_protocols", "accompanying_authorities"])
    write_csv(OUT / "landings.csv", alll, ["report_id", "department", "municipality", "section", "title", "formality",
              "flags", "operators_mentioned", "location_text", "captions", "infra_matches", "page", "text_chars"])
    write_csv(OUT / "captions.csv", allc, ["report_id", "department", "municipality", "landing_section", "caption_no",
              "caption", "margin", "informal", "page"])
    write_csv(OUT / "operators.csv", allo, ["report_id", "department", "municipality", "operator", "page"])
    write_csv(OUT / "authorized_routes.csv", allr, ["report_id", "department", "municipality", "node_1", "node_2",
              "vessel", "operating_zone", "single_node_in_source", "probable_other_node", "page"])
    write_csv(OUT / "landing_infra_matches.csv", matches, ["report_id", "municipality", "section", "landing_title",
              "infra_objectid", "infra_name", "infra_status", "infra_margin", "lat", "lon", "score"])
    if not paths:
        write_csv(REGISTER, reports, list(reports[0].keys()))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "parse"
    if cmd == "discover":
        discover()
    else:
        parse(sys.argv[2:] or None)
