# SQL practice guide: RBQM dataset in PostgreSQL

**Synthetic data only.** Every study, site, subject and event comes from `../../generate.py`.

`rbqm_sql_practice_guide.pdf` teaches PostgreSQL on the mock RBQM dataset. It covers:

- building the database;
- foundations;
- joins, subqueries, CTEs and window functions (theory, toy examples, then dataset examples);
- two end-to-end KRI rebuilds;
- query performance;
- a style checklist based on the *SQL Best Practices & Style Guide*;
- a 30-question practice exam with an answer key.

Every query and every result in the PDF was run on PostgreSQL 16.

## Files

| Path | What it is |
|---|---|
| `rbqm_sql_practice_guide.pdf` | The guide. |
| `sql/01_schema.sql` | Schema `rbqm`: 19 tables, named constraints, indexes on every foreign key. |
| `sql/02_load.sql` | Loads `../../data/*.csv` through a TEXT staging schema, then casts types and maps business codes to keys. |
| `sql/03_toy_tables.sql` | Schema `toy`: the small tables used by the theory examples and some exam questions. |
| `sql/04_examples.sql` | Every example in the guide, in order (generated). |
| `sql/05_practice_exam.sql` | The exam questions as comments, with space for your answers (generated). |
| `sql/06_exam_answers.sql` | The answer key (generated). |
| `guide_content.py` | The guide's text, examples and questions. |
| `build_guide.py` | Runs every query on a temporary PostgreSQL, checks the expected row counts, and writes the PDF and files 04–06. |

## Set up the database

You need PostgreSQL 13 or later and `psql`. Chapter 3 of the guide explains each step.

1. As a superuser, create the roles and the database:

   ```sql
   CREATE ROLE rbqm_owner LOGIN PASSWORD 'choose-a-strong-password';
   CREATE DATABASE rbqm OWNER rbqm_owner ENCODING 'UTF8';
   ALTER DATABASE rbqm SET search_path = rbqm, toy, public;
   ```

2. Run the scripts from the project root. The `\copy` paths are relative to it.

   ```powershell
   psql -U rbqm_owner -d rbqm -f docs/sql_guide/sql/01_schema.sql
   psql -U rbqm_owner -d rbqm -f docs/sql_guide/sql/02_load.sql
   psql -U rbqm_owner -d rbqm -f docs/sql_guide/sql/03_toy_tables.sql
   ```

`01_schema.sql` drops and recreates the schema, so you can rerun the whole sequence at any time.

## Rebuild the PDF

To rebuild, you need [uv](https://docs.astral.sh/uv/) and Microsoft Edge; no installed PostgreSQL is needed.
`pgserver` starts a throw-away PostgreSQL for the build. Run from this folder:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
uv run --with pgserver --with "psycopg[binary]" --with pygments python build_guide.py
```

The build stops with a list of errors if any query fails or returns a different number of rows than expected. If
you regenerate the data with a different seed, review the narrative text: it quotes results for seed 301.
