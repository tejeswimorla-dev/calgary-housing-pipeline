# calgary-housing-pipeline

[![Tests](https://github.com/tejeswimorla-dev/calgary-housing-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/tejeswimorla-dev/calgary-housing-pipeline/actions/workflows/tests.yml)

A Python ETL pipeline that combines **City of Calgary building permits** with
**Bank of Canada interest rates**, loads them **incrementally** into SQLite, and
produces a monthly summary of permit activity by community alongside rate trends.
It runs on a schedule with GitHub Actions.

## Architecture

```
 City of Calgary API ─┐                                     ┌─> reports/monthly_summary.md
 (building permits)   │   extract  ->  transform  ->  load  │   reports/monthly_summary.csv
                      ├─> (paged,      (types, NA,    (upsert│   reports/community_monthly.csv
 Bank of Canada API ──┘    incremental) dedupe,       + water-
 (3 rate series)                        rejects)       mark) ──> data/housing.db (SQLite)
```

| Stage | Module | What it does |
|---|---|---|
| Extract | `extract.py` | Pages through the Socrata API (`$limit`/`$offset`, stable `$order=:id`). After the first run it requests only rows whose `:updated_at` is at or after the stored watermark. |
| Transform | `transform.py` | Trims text, turns blanks into NULL, parses dates and numbers, de-duplicates on permit number (latest update wins) and returns rejected rows with a reason. |
| Load | `load.py` | `INSERT ... ON CONFLICT DO UPDATE` upserts, so reruns are idempotent. Data and the new watermark are committed in **one transaction**. |
| Report | `report.py` | SQL aggregates (monthly totals, per-community counts) joined to monthly average rates. Only complete months are included. |
| Orchestrate | `pipeline.py` | Runs the stages and exposes the CLI. |

## Data sources

| Source | Dataset | API |
|---|---|---|
| City of Calgary Open Data | Building Permits (`c2es-76ed`) | `https://data.calgary.ca/resource/c2es-76ed.json` (Socrata SODA) |
| Bank of Canada Valet | Overnight target rate (`V39079`), prime rate (`V80691311`), 5-year conventional mortgage (`V80691335`) | `https://www.bankofcanada.ca/valet/observations/<series>/json` |

Both are public and need no API key. Applicant and contractor names are deliberately **not** extracted.

## Getting started

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

pytest                               # 22 tests, no network needed
python -m calgary_housing run        # first run: backfill from 2024-01-01 (~74k permits, ~40 s)
python -m calgary_housing run        # later runs: only new/changed rows
python -m calgary_housing report --month 2026-10   # rebuild a report from the DB
```

Options: `--db PATH`, `--report-dir DIR`, `--month YYYY-MM`, `run --start-date YYYY-MM-DD`.

See [`docs/sample_report.md`](docs/sample_report.md) for example output.

## Incremental loading

| Source | Watermark | Next run asks for |
|---|---|---|
| Permits | max `:updated_at` (Socrata's row-change timestamp) | `:updated_at >= watermark`, which also picks up **status changes** to old permits, not just new ones |
| Rates | max observation date | the watermark minus 30 days, to catch weekly series that are published late |

Overlap is intentional. Upserts make re-reading a row harmless, while a gap would lose data silently.

## Scheduling (GitHub Actions)

- **`tests.yml`** runs pytest on Python 3.11 / 3.12 / 3.13 for every push and pull request.
- **`pipeline.yml`** runs on the 2nd of each month (or on demand). Runners are stateless, so the
  SQLite file is saved as a workflow artifact and restored by the next run. The report appears in
  the run's summary page and is also attached as an artifact.

## Tests

`tests/` covers extract (paging and query building, using a fake HTTP session), transform (types,
blanks, duplicates, rejects), load (idempotency, updates, watermark, rollback on failure) and
end-to-end runs (a first run followed by an incremental run, plus the report numbers).

## Roadmap

- [x] Extract, transform, load and report with incremental loads
- [x] pytest suite and GitHub Actions (CI + monthly schedule)
- [ ] Optional: BigQuery free-tier loader
- [ ] Optional: data-quality thresholds (fail the run if the reject rate spikes)
