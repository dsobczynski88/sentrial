# Data model, files and regeneration

Every column of every table is described in the [data dictionary](../data_dictionary.md)
([CSV version](../data_dictionary.csv)).

## Data model

A star schema. Facts relate only to dimensions, so there are no ambiguous filter paths:

```
dim_country ─< dim_site ─< subjects, visits, protocol_deviations, adverse_events, queries,
                           enrollment_tracking, kri_site_monthly, site_risk_summary
dim_month   ─< the same record tables (by event month), enrollment_tracking, qtl_monthly, kri_site_monthly
dim_metric  ─< qtl_monthly, qtl_baseline, historical_qtl_monthly, kri_site_monthly, signal_detection
```

| Group      | Tables                                                                                                                             |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Dimensions | `dim_study`, `dim_country`, `dim_site`, `dim_month`, `dim_metric` (5 QTLs + 13 KRIs with numerator, denominator, method and rules) |
| Records    | `subjects`, `visits`, `protocol_deviations`, `adverse_events`, `queries`, `enrollment_tracking`                                    |
| Phase I    | `historical_qtl_monthly` (monthly x / n of the 3 prior studies), `qtl_baseline` (the frozen fit)                                   |
| Results    | `qtl_monthly` (Monthly and Cumulative series, limits, status, EWMA), `kri_site_monthly` (site × KRI × month), `site_risk_summary`  |
| Answer key | `signals_answer_key`, `signal_detection`                                                                                           |

## Contents

Paths are relative to the project root.

| Path                          | What it is                                                                                                                                       |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `data/*.csv`                  | 18 tables (UTF-8, ISO dates, `Y`/`N` flags, blank = not applicable or unknown at the data cut).                                                  |
| `data_dictionary.md` / `.csv` | Every column of every table, plus the metric definitions.                                                                                        |
| `manifest.json`               | Seed, data cut, row counts, SHA-256 of each CSV, headline results. `"synthetic": true`.                                                          |
| `case_studies/example/pbip/sentrial.pbip` | Power BI starter report: 7 pages over the CSVs (PBIP, TMDL + PBIR). `generate.py` writes it, and a later run replaces it. |
| `generate.py`                 | Simulator, QTL/KRI computation, CSV writer and `--check`.                                                                                        |
| `rbqm_stats.py`               | The QTL and KRI statistics (needs only numpy and scipy).                                                                                         |
| `schema.py`                   | Column definitions and relationships. The CSVs, the dictionary and the Power BI model all come from it.                                          |
| `pbip_writer.py`              | Writes the Power BI project.                                                                                                                     |
| `case_studies/shared/theme/CY24SU10.json` | Shared Power BI base theme. Each report keeps its own copy under `BaseThemes/`. `generate.py` rewrites the example copy; the warehouse copy stays until `scaffold_pbip.py` is run again. |
| `docs/dashboard-spec.md`      | Page-by-page dashboard specification for Power BI **and** Spotfire. See [dashboard-spec.md](dashboard-spec.md).                                  |
| `docs/sql_guide/`             | PostgreSQL practice guide (PDF): build the database from the CSVs, then joins, subqueries, CTEs, window functions and a practice exam. See [sql_guide/README.md](sql_guide/README.md). |

## Regenerate and check

Run from the project root:

```powershell
uv run --with numpy --with scipy python generate.py            # writes data/, dictionary, manifest, case_studies/example/pbip/
uv run --with numpy --with scipy python generate.py --check    # verifies the files on disk
```

- `--seed N` gives a different but equally consistent study. The default is 301, and the documented results are for seed 301.
- The same seed always gives byte-identical CSVs.
- `--check` rebuilds everything in memory and verifies:
  - **Determinism:** every CSV matches the fresh build.
  - **Keys:** unique primary keys and complete foreign keys.
  - **Dates:** nothing after the data cut, and events in order (onset ≤ awareness ≤ report; visit ≤ eCRF entry; query opened ≤ closed).
  - **Recounts:** independent recounts of QTL-SFR and KRI-02 from the record tables.
  - **Power BI:** the JSON parses, and every visual field and DAX reference exists in the model.
- A run takes about 10 seconds.

## Power BI

1. Open `case_studies/example/pbip/sentrial.pbip` in Power BI Desktop (PBIP enabled).
2. Set the `DataFolder` parameter (*Transform data → Edit parameters*) to the absolute path of the project's `data`
   folder. It ships with the placeholder `C:\path\to\sentrial\data`, so no machine-specific path is written.
3. Select **Refresh**.

The report follows the PBIR format but has not been opened in Power BI Desktop yet. Treat it as a starter.
