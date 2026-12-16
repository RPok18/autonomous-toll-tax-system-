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
