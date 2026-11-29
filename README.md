# Colombia Fluvial Transit

Research, source inventories and future GTFS generation for inland waterway passenger transport in Colombia.

## Scope

Nationwide research, organized by river basin and operational network. Cartagena Lanchas remains a separate maritime project. Shared source inventories may support both projects.

## Repository structure

- `data/raw/`: immutable source snapshots, subject to redistribution and privacy review.
- `data/processed/`: normalized and deduplicated datasets.
- `research/`: source, route, operator, landing site, timetable, fare and evidence registers.
- `research/field/`: registers extracted from the Supertransporte department field reports (landings incl. informal ones, authorized routes, operators); see its README.
- `research/operation_evidence.csv`: dated web evidence on current operation (permits, suspensions, low water, landings), joined into the readiness tables.
- `research/mintransporte_notices.csv`: MinTransporte river transport notices (habilitación / permiso de operación, 2022–2026) with direct links; `relevance` marks passenger operators linked to this research, `download_status` and `local_copy` track manual downloads (the documents sit behind a captcha and a geoblock). Natural persons are masked.
- `scripts/validate_gtfs.py` and `.github/workflows/gtfs-validate-release.yml`: validate every zip in `gtfs/lanchas/` with the MobilityData GTFS validator; on main, publish a release with all feeds when none has an error.
- `research/operator_channels.csv`: websites, ticket offices and brokers found per operator (or none found), with check date.
- `research/readiness/`: departures per route next to the landing evidence, with a GTFS readiness tier (T1–T4) per route and network.
- `research/osm/`: OpenStreetMap landing and place candidates around route endpoints without a good registered landing (own Overpass server; ODbL).
- `docs/`: methodology and quality documentation.
- `scripts/`, `tests/`: reproducible processing and validation.
- `gtfs/lanchas/`: static GTFS for three maritime lancha services and the Montería planchones (updated ColombiaInfo feeds, provisional; see its README).

## Principles

Official registrations are evidence, not proof of current operation. Small operators need not have websites; local observations and official authorities are valid evidence. Distinguish scheduled departures, operating windows, demand-responsive service and service days. Avoid double counting shared operations. Preserve original identifiers and source wording. Do not invent missing travel times or stops.

No validated GTFS feed is published yet; `gtfs/lanchas/` holds provisional feeds (three maritime lancha services and the Montería planchones), not yet run through the validator. Regional feeds will follow data validation with the MobilityData GTFS validator.

See `research/sources.csv` and `research/worklist.csv` for progress.
