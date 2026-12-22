# Backend

## Local PostgreSQL and API setup

From the repository root, copy the example environment file and start the
services. The values in the example are for local development only.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
docker compose ps
```

Compose reports which required variable is missing if `.env` is absent or
incomplete. For anything beyond local development, replace `SECRET_KEY` with a
unique value (for example, generate one with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`), and use a
strong URL-safe PostgreSQL password because it is included in `DATABASE_URL`.
Keep `.env` out of version control. The database
is published on `localhost:5432`; stop any other local PostgreSQL service using
that port before starting Compose.

The backend container waits for PostgreSQL's readiness check, runs
`alembic upgrade head`, then starts the API. Startup verifies the database
connection, and `GET http://localhost:8000/health` returns success only when
PostgreSQL responds to a query. Migrations are the only production schema
initializer; `create_all()` is reserved for isolated tests.

Check the applied Alembic revision and run a smoke test:

```powershell
docker compose exec backend alembic current
Invoke-RestMethod http://localhost:8000/health
```

The expected current revision is `f1a6c2d8e904 (head)` and the health response
is `{"status":"ok"}`. To smoke-test database access directly:

```powershell
docker compose exec postgres psql -U toll_app -d toll_system -c "SELECT 1;"
```

Use the configured `POSTGRES_USER` and `POSTGRES_DB` if you changed the example
values. Do not print or paste `.env` contents when troubleshooting.

### Migration rollback

Back up the database before applying migrations to data you need. A one-revision
rollback can be performed with:

```powershell
docker compose exec backend alembic downgrade -1
docker compose exec backend alembic upgrade head
```

`downgrade -1` reverts the latest migration and drops its unique constraint;
re-applying `head` restores it. To discard a fresh development database and
recreate it from scratch, stop the stack and remove only its named database
volume:

```powershell
docker compose down
docker volume ls --filter label=com.docker.compose.volume=toll_pgdata
docker volume rm <the-toll_pgdata-volume-name>
docker compose up --build -d
```

Compose prefixes volume names with the project name; use the exact `toll_pgdata`
volume name shown by the listing above. Removing the volume irreversibly deletes
all database data. Do not use this as a production rollback. To roll the schema
all the way back to an empty database (destructive):

```powershell
docker compose exec backend alembic downgrade base
```

For production, restore a verified backup or deploy the previously tested
application version and use a migration-specific downgrade only when its
data-loss impact is understood. The `three_axle` PostgreSQL enum addition is
intentionally not reversed by its individual downgrade; a full rollback to
`base` drops the initial schema and its enum types.

### Common failures

- **A required variable is missing:** copy `.env.example` to `.env` and set
  `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, and `SECRET_KEY`.
- **Port 5432 is already allocated:** stop the other PostgreSQL service or
  adjust the published port in `docker-compose.yml`.
- **The backend cannot connect to PostgreSQL:** check `docker compose ps` and
  `docker compose logs postgres`; ensure PostgreSQL is healthy and the
  container was recreated after changing `.env`.
- **The migration fails:** inspect `docker compose logs backend`. Do not
  manually edit `alembic_version`; resolve the schema conflict or restore a
  backup before retrying.
- **Changes to `.env` appear ignored:** recreate the affected containers with
  `docker compose up -d --force-recreate`.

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
new database. `db/init_enums.sql` is an idempotent types-only helper for legacy
databases; do not run it as a substitute for Alembic migrations.

## Preparing OCR annotations

The YOLO dataset has plate bounding boxes but no plate-text labels. Create
cropped plate images and a transcription manifest from those boxes:

```powershell
python scripts\prepare_ocr_annotations.py
```

Open `plates\ocr_annotations\annotations.csv` and fill `plate_text` with the
verified, uppercase registration number for each crop, without spaces or
punctuation. Check every crop manually; YOLO boxes and OCR guesses are not
ground truth. Preserve the existing train/validation split, and keep images
from the same vehicle or capture sequence in a single split to avoid leakage.

Validate the completed manifest before using it for OCR training:

```powershell
python scripts\prepare_ocr_annotations.py --check
```

The check requires every crop to exist and every transcription to match the
Indian plate format. The generated workspace is ignored by Git because it
contains derived images and manually entered plate text.
