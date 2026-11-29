"""Valideer alle GTFS-zips in een map met de MobilityData GTFS-validator.

Gebruik: python scripts/validate_gtfs.py <validator.jar> <feeds_dir> <out_dir>

Per feed komt het rapport in <out_dir>/<feed>/ (report.html, report.json). In <out_dir>/summary.md
staat een tabel met het aantal fouten, waarschuwingen en meldingen per feed. Exitcode 1 als een
feed een ERROR heeft of de validator niet kon draaien.
"""
import json, subprocess, sys
from pathlib import Path

JAR, FEEDS, OUT = map(Path, sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)
rows, failed = [], False
for zf in sorted(FEEDS.glob("*.zip")):
    name = zf.name.removesuffix(".zip").removesuffix(".gtfs")
    out = OUT / name
    proc = subprocess.run(["java", "-jar", str(JAR), "-i", str(zf), "-o", str(out), "-c", "co"],
                          capture_output=True, text=True)
    report = out / "report.json"
    if proc.returncode != 0 or not report.exists():
        failed = True
        rows.append((zf.name, "validator faalde", "", "", ""))
        print(proc.stdout[-2000:], proc.stderr[-2000:], file=sys.stderr)
        continue
    notices = json.loads(report.read_text(encoding="utf-8")).get("notices", [])
    count = {"ERROR": 0, "WARNING": 0, "INFO": 0}
    codes = {"ERROR": [], "WARNING": []}
    for n in notices:
        sev = n.get("severity", "INFO")
        count[sev] = count.get(sev, 0) + n.get("totalNotices", 1)
        if sev in codes:
            codes[sev].append(f"{n.get('code')} ({n.get('totalNotices', 1)})")
    if count["ERROR"]:
        failed = True
    rows.append((zf.name, "❌" if count["ERROR"] else "✅", count["ERROR"], count["WARNING"],
                 "; ".join(codes["ERROR"] + codes["WARNING"])))
    print(zf.name, count)

lines = ["| Feed | Resultaat | Fouten | Waarschuwingen | Meldingen |", "|---|---|---:|---:|---|"]
lines += [f"| `{a}` | {b} | {c} | {d} | {e} |" for a, b, c, d, e in rows]
(OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
sys.exit(1 if failed or not rows else 0)
