# Backend

## Importing India toll-plaza reference data

The importer reads `data/latest.json` from the repository's
`india-toll-plazas-main.zip` and stages the source records in the separate
`plaza_references` table. This table is for review only; it does not create or
update operational plazas or tariffs and is not used by toll calculation.

Run from this directory to validate the archive without changing the database:

```powershell
python scripts\import_plaza_reference.py
```

After reviewing the report and configuring the intended PostgreSQL database,
apply the migration and explicitly import the records:

```powershell
alembic upgrade head
python scripts\import_plaza_reference.py --apply
```

Use `--archive <path>` if the ZIP is stored elsewhere. The import is keyed by
source name and external plaza ID, so rerunning it updates the same reference
records. Review `quality_issues` and the preserved `source_record` before
mapping any record into operational plaza or tariff tables.

The initial migration creates the PostgreSQL enum types required by the
application. It is therefore valid to run `alembic upgrade head` directly on a
new database; `db/init_enums.sql` is optional for databases that predate the
migration repair.
