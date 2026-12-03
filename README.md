# calgary-housing-pipeline

A Python ETL pipeline that combines **City of Calgary building permits** with
**Bank of Canada interest rates**, loads them incrementally into a database, and
produces a monthly summary of permit activity by community alongside rate trends.

> 🚧 Work in progress — built step by step as a portfolio project.

## Data sources

| Source | Dataset | API |
|---|---|---|
| City of Calgary Open Data | Building Permits (`c2es-76ed`) | `https://data.calgary.ca/resource/c2es-76ed.json` (Socrata SODA) |
| Bank of Canada Valet | Overnight target rate (`V39079`), prime rate (`V80691311`), 5-year conventional mortgage (`V80691335`) | `https://www.bankofcanada.ca/valet/observations/<series>/json` |

Both are public and need no API key.

## Roadmap

- [x] Project skeleton
- [ ] Extract: Calgary building permits (incremental, paginated)
- [ ] Extract: Bank of Canada rates
- [ ] Transform: clean and validate (types, missing values, duplicates)
- [ ] Load: SQLite with upserts and a high-water-mark table
- [ ] Report: monthly permits by community vs. interest rates
- [ ] Schedule: GitHub Actions (tests on push, monthly pipeline run)
- [ ] Optional: BigQuery free-tier loader

## Getting started

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Project layout

```
src/calgary_housing/   pipeline code
tests/                 pytest tests
pyproject.toml         dependencies and tool config
```
