from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Sequence

import yaml
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[2]
PLATES_DIR = REPO_ROOT / "plates"


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = REPOSITORY_ROOT / "plates" / "yolo_dataset" / "data.yaml"
DEFAULT_PROJECT = REPOSITORY_ROOT / "plates" / "yolo_runs"


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def _non_negative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return parsed


def _batch_size(value: str) -> int:
    parsed = int(value)
    if parsed != -1 and parsed <= 0:
        raise argparse.ArgumentTypeError("must be -1 (automatic) or greater than zero")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train a toll-system YOLO detector from a dataset YAML.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Dataset YAML file.")
    parser.add_argument("--model", default="yolov8n.pt", help="Initial weights or model name.")
    parser.add_argument("--epochs", type=_positive_int, default=80)
    parser.add_argument("--imgsz", type=_positive_int, default=640)
    parser.add_argument("--batch", type=_batch_size, default=8)
    parser.add_argument("--patience", type=_non_negative_int, default=100)
    parser.add_argument("--workers", type=_non_negative_int, default=8)
    parser.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    parser.add_argument("--name", default="plate_detector")
    parser.add_argument("--device", help="Ultralytics device, e.g. '0', 'cpu', or '0,1'.")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--exist-ok", action="store_true", help="Allow reusing an existing run directory.")
    parser.add_argument("--resume", action="store_true", help="Resume from this run's last.pt checkpoint.")
    return parser


def _resolved_dataset_yaml(data_path: Path, destination: Path) -> Path:
    data_path = data_path.expanduser().resolve()
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")

    try:
        config = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid dataset YAML: {data_path}") from exc
    if not isinstance(config, dict):
        raise ValueError(f"Dataset YAML must contain a mapping: {data_path}")

    root_value = config.get("path", ".")
    if not isinstance(root_value, str):
        raise ValueError("Dataset YAML 'path' must be a string.")
    dataset_root = Path(root_value).expanduser()
    if not dataset_root.is_absolute():
        dataset_root = data_path.parent / dataset_root
    dataset_root = dataset_root.resolve()
    if not dataset_root.is_dir():
        raise FileNotFoundError(f"Dataset directory not found: {dataset_root}")

    for split in ("train", "val"):
        split_value = config.get(split)
        if isinstance(split_value, str) and split_value.strip():
            split_paths = [split_value]
        elif isinstance(split_value, list) and split_value and all(
            isinstance(item, str) and item.strip() for item in split_value
        ):
            split_paths = split_value
        else:
            raise ValueError(f"Dataset YAML must define '{split}' as a path or list of paths.")

        for split_path in split_paths:
            path = Path(split_path).expanduser()
            if not path.is_absolute():
                path = dataset_root / path
            if not path.exists():
                raise FileNotFoundError(f"{split} dataset path not found: {path}")

    config["path"] = str(dataset_root)
    destination.write_text(
        yaml.safe_dump(config, sort_keys=False),
        encoding="utf-8",
    )
    return destination


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    project = args.project.expanduser().resolve()
    run_directory = project / args.name

    model_path = args.model
    if args.resume:
        checkpoint = run_directory / "weights" / "last.pt"
        if not checkpoint.is_file():
            raise FileNotFoundError(f"Cannot resume; checkpoint not found: {checkpoint}")
        model_path = str(checkpoint)

    data_path = args.data.expanduser().resolve()
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")
    config_key = hashlib.sha256(
        str(data_path).encode("utf-8") + b"\0" + data_path.read_bytes()
    ).hexdigest()[:16]
    config_directory = project / ".training_configs"
    config_directory.mkdir(parents=True, exist_ok=True)
    dataset_yaml = _resolved_dataset_yaml(
        data_path,
        config_directory / f"{config_key}.yaml",
    )

    model = YOLO(model_path)
    train_args = {
        "data": str(dataset_yaml),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "patience": args.patience,
        "workers": args.workers,
        "project": str(project),
        "name": args.name,
        "exist_ok": args.exist_ok,
        "seed": args.seed,
        "deterministic": True,
        "resume": args.resume,
    }
    if args.device is not None:
        train_args["device"] = args.device
    model.train(**train_args)


if __name__ == "__main__":
    main()
