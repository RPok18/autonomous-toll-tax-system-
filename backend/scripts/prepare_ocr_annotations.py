from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.anpr.ocr_engine import PLATE_PATTERN

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_IMAGES = REPOSITORY_ROOT / "plates" / "yolo_dataset" / "images"
DEFAULT_LABELS = REPOSITORY_ROOT / "plates" / "yolo_dataset" / "labels"
DEFAULT_OUTPUT = REPOSITORY_ROOT / "plates" / "ocr_annotations"
SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
PADDING_FRACTION = 0.04


def read_plate_boxes(label_path: Path) -> list[tuple[float, float, float, float]]:
    boxes = []
    for line_number, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 5:
            raise ValueError(f"{label_path}:{line_number}: expected 5 YOLO fields")

        try:
            class_id = int(fields[0])
            x_center, y_center, box_width, box_height = map(float, fields[1:])
        except ValueError as exc:
            raise ValueError(f"{label_path}:{line_number}: invalid YOLO values") from exc

        if class_id != 0:
            raise ValueError(f"{label_path}:{line_number}: expected plate class 0, got {class_id}")
        if not all(math.isfinite(value) for value in (x_center, y_center, box_width, box_height)):
            raise ValueError(f"{label_path}:{line_number}: YOLO coordinates must be finite")
        if not (0 <= x_center <= 1 and 0 <= y_center <= 1 and 0 < box_width <= 1 and 0 < box_height <= 1):
            raise ValueError(f"{label_path}:{line_number}: YOLO coordinates are outside valid bounds")

        boxes.append((x_center, y_center, box_width, box_height))
    return boxes


def crop_bounds(
    box: tuple[float, float, float, float],
    image_width: int,
    image_height: int,
) -> tuple[int, int, int, int]:
    x_center, y_center, box_width, box_height = box
    width = box_width * image_width
    height = box_height * image_height
    pad_x = max(2, round(width * PADDING_FRACTION))
    pad_y = max(2, round(height * PADDING_FRACTION))
    x0 = max(0, math.floor(x_center * image_width - width / 2 - pad_x))
    y0 = max(0, math.floor(y_center * image_height - height / 2 - pad_y))
    x1 = min(image_width, math.ceil(x_center * image_width + width / 2 + pad_x))
    y1 = min(image_height, math.ceil(y_center * image_height + height / 2 + pad_y))
    if x0 >= x1 or y0 >= y1:
        raise ValueError("YOLO box has no area inside the source image")
    return x0, y0, x1, y1


def prepare_annotations(
    images_dir: Path = DEFAULT_IMAGES,
    labels_dir: Path = DEFAULT_LABELS,
    output_dir: Path = DEFAULT_OUTPUT,
) -> Path:
    manifest_path = output_dir / "annotations.csv"
    if manifest_path.exists():
        raise FileExistsError(
            f"Annotation manifest already exists and will not be overwritten: {manifest_path}"
        )

    planned: list[tuple[str, Path, int, tuple[float, float, float, float]]] = []
    for split in ("train", "val"):
        split_images = images_dir / split
        split_labels = labels_dir / split
        if not split_images.is_dir():
            raise FileNotFoundError(f"Image split directory not found: {split_images}")
        if not split_labels.is_dir():
            raise FileNotFoundError(f"Label split directory not found: {split_labels}")

        image_paths = sorted(
            path for path in split_images.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        )
        for image_path in image_paths:
            label_path = split_labels / f"{image_path.stem}.txt"
            if not label_path.is_file():
                raise FileNotFoundError(f"YOLO label file not found for image: {image_path}")
            boxes = read_plate_boxes(label_path)
            for box_index, box in enumerate(boxes, start=1):
                planned.append((split, image_path, box_index, box))

    if not planned:
        raise ValueError("No plate boxes found in the YOLO dataset")

    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for split, image_path, box_index, box in planned:
        image = cv2.imread(str(image_path))
        if image is None:
            raise ValueError(f"Could not read source image: {image_path}")
        image_height, image_width = image.shape[:2]
        x0, y0, x1, y1 = crop_bounds(box, image_width, image_height)

        crop_relative_path = Path("crops") / split / f"{image_path.stem}_{box_index:03}.jpg"
        crop_path = output_dir / crop_relative_path
        crop_path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(crop_path), image[y0:y1, x0:x1]):
            raise OSError(f"Could not write plate crop: {crop_path}")

        rows.append(
            {
                "crop_path": crop_relative_path.as_posix(),
                "split": split,
                "source_image": image_path.relative_to(images_dir).as_posix(),
                "plate_text": "",
            }
        )

    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("crop_path", "split", "source_image", "plate_text"))
        writer.writeheader()
        writer.writerows(rows)
    return manifest_path


def validate_annotations(manifest_path: Path) -> int:
    errors = []
    with manifest_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        expected_fields = {"crop_path", "split", "source_image", "plate_text"}
        if set(reader.fieldnames or ()) != expected_fields:
            raise ValueError(f"Manifest must contain these columns: {', '.join(sorted(expected_fields))}")

        rows = list(reader)
    if not rows:
        raise ValueError(f"Manifest contains no annotation rows: {manifest_path}")

    for row_number, row in enumerate(rows, start=2):
        crop_path = manifest_path.parent / row["crop_path"]
        if not crop_path.is_file():
            errors.append(f"row {row_number}: crop file not found: {row['crop_path']}")
        plate_text = row["plate_text"].strip()
        if not plate_text:
            errors.append(f"row {row_number}: plate_text is blank")
        elif not PLATE_PATTERN.fullmatch(plate_text):
            errors.append(f"row {row_number}: invalid Indian plate format: {plate_text}")

    if errors:
        details = "\n".join(errors[:20])
        remaining = len(errors) - 20
        if remaining > 0:
            details += f"\n... and {remaining} more issue(s)"
        raise ValueError(f"Annotation validation failed ({len(errors)} issue(s)):\n{details}")
    return len(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract YOLO-labeled plate crops and create or validate an OCR annotation CSV."
    )
    parser.add_argument("--images", type=Path, default=DEFAULT_IMAGES, help="YOLO image directory.")
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS, help="YOLO label directory.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT, help="Annotation workspace.")
    parser.add_argument("--check", action="store_true", help="Validate completed transcriptions instead of extracting crops.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.check:
        count = validate_annotations(args.output_dir / "annotations.csv")
        print(f"Validated {count} OCR annotations.")
        return

    manifest_path = prepare_annotations(args.images, args.labels, args.output_dir)
    print(f"Created OCR annotation manifest: {manifest_path}")


if __name__ == "__main__":
    main()
