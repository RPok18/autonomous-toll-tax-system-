from __future__ import annotations

import csv
from pathlib import Path

import cv2
import numpy as np
import pytest

from backend.scripts.prepare_ocr_annotations import prepare_annotations, validate_annotations


def create_yolo_dataset(root: Path) -> tuple[Path, Path]:
    images_dir = root / "images"
    labels_dir = root / "labels"
    for split in ("train", "val"):
        (images_dir / split).mkdir(parents=True)
        (labels_dir / split).mkdir(parents=True)
        image_path = images_dir / split / f"{split}_plate.jpg"
        assert cv2.imwrite(str(image_path), np.full((100, 200, 3), 255, dtype=np.uint8))
        (labels_dir / split / f"{split}_plate.txt").write_text(
            "0 0.5 0.5 0.5 0.4\n",
            encoding="utf-8",
        )
    return images_dir, labels_dir


def test_prepare_annotations_extracts_crops_and_blank_manifest(tmp_path: Path):
    images_dir, labels_dir = create_yolo_dataset(tmp_path)
    output_dir = tmp_path / "annotations"

    manifest_path = prepare_annotations(images_dir, labels_dir, output_dir)

    with manifest_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["split"] for row in rows] == ["train", "val"]
    assert [row["plate_text"] for row in rows] == ["", ""]
    crop = cv2.imread(str(output_dir / rows[0]["crop_path"]))
    assert crop.shape[:2] == (44, 108)


def test_prepare_annotations_does_not_overwrite_existing_transcriptions(tmp_path: Path):
    images_dir, labels_dir = create_yolo_dataset(tmp_path)
    output_dir = tmp_path / "annotations"
    output_dir.mkdir()
    manifest_path = output_dir / "annotations.csv"
    manifest_path.write_text("keep existing annotation\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="will not be overwritten"):
        prepare_annotations(images_dir, labels_dir, output_dir)

    assert manifest_path.read_text(encoding="utf-8") == "keep existing annotation\n"


@pytest.mark.parametrize("plate_text", ["", "MH1AB1234", "MH12ABCD1234"])
def test_validate_annotations_rejects_missing_or_invalid_transcriptions(
    tmp_path: Path,
    plate_text: str,
):
    crop_path = tmp_path / "crop.jpg"
    crop_path.write_bytes(b"crop")
    manifest_path = tmp_path / "annotations.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("crop_path", "split", "source_image", "plate_text"))
        writer.writeheader()
        writer.writerow(
            {
                "crop_path": crop_path.name,
                "split": "train",
                "source_image": "train/source.jpg",
                "plate_text": plate_text,
            }
        )

    with pytest.raises(ValueError, match="Annotation validation failed"):
        validate_annotations(manifest_path)


def test_validate_annotations_accepts_canonical_transcription(tmp_path: Path):
    crop_path = tmp_path / "crop.jpg"
    crop_path.write_bytes(b"crop")
    manifest_path = tmp_path / "annotations.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("crop_path", "split", "source_image", "plate_text"))
        writer.writeheader()
        writer.writerow(
            {
                "crop_path": crop_path.name,
                "split": "train",
                "source_image": "train/source.jpg",
                "plate_text": "MH12AB1234",
            }
        )

    assert validate_annotations(manifest_path) == 1
