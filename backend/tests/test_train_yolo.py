from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend.scripts import train_yolo


def test_dataset_paths_resolve_from_yaml_directory(tmp_path: Path):
    dataset_root = tmp_path / "dataset"
    (dataset_root / "images" / "train").mkdir(parents=True)
    (dataset_root / "images" / "val").mkdir(parents=True)
    data_yaml = dataset_root / "data.yaml"
    data_yaml.write_text(
        "path: .\ntrain: images/train\nval: images/val\nnames:\n  0: plate\n",
        encoding="utf-8",
    )
    output_yaml = tmp_path / "normalized.yaml"

    result = train_yolo._resolved_dataset_yaml(data_yaml, output_yaml)

    config = yaml.safe_load(result.read_text(encoding="utf-8"))
    assert config["path"] == str(dataset_root.resolve())
    assert (Path(config["path"]) / config["train"]).is_dir()
    assert (Path(config["path"]) / config["val"]).is_dir()


def test_dataset_config_fails_early_when_split_is_missing(tmp_path: Path):
    dataset_root = tmp_path / "dataset"
    dataset_root.mkdir()
    data_yaml = dataset_root / "data.yaml"
    data_yaml.write_text("path: .\ntrain: images/train\nval: images/val\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="train dataset path not found"):
        train_yolo._resolved_dataset_yaml(data_yaml, tmp_path / "normalized.yaml")


def test_training_options_keep_existing_defaults_and_validate_positive_values():
    args = train_yolo.build_parser().parse_args([])
    automatic_batch = train_yolo.build_parser().parse_args(["--batch", "-1"])

    assert args.epochs == 80
    assert args.imgsz == 640
    assert args.batch == 8
    assert automatic_batch.batch == -1
    assert args.resume is False

    with pytest.raises(SystemExit):
        train_yolo.build_parser().parse_args(["--epochs", "0"])


def test_dataset_config_rejects_empty_split_path(tmp_path: Path):
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("train: ' '\nval: images/val\n", encoding="utf-8")

    with pytest.raises(ValueError, match="must define 'train'"):
        train_yolo._resolved_dataset_yaml(data_yaml, tmp_path / "normalized.yaml")


def test_main_passes_normalized_dataset_and_cli_options(tmp_path: Path, monkeypatch):
    dataset_root = tmp_path / "dataset"
    (dataset_root / "images" / "train").mkdir(parents=True)
    (dataset_root / "images" / "val").mkdir(parents=True)
    data_yaml = dataset_root / "data.yaml"
    data_yaml.write_text("path: .\ntrain: images/train\nval: images/val\n", encoding="utf-8")
    captured = {}

    class FakeYOLO:
        def __init__(self, model_path):
            captured["model_path"] = model_path

        def train(self, **kwargs):
            config = yaml.safe_load(Path(kwargs["data"]).read_text(encoding="utf-8"))
            captured["config_root"] = config["path"]
            captured["data_path"] = Path(kwargs["data"])
            captured["kwargs"] = kwargs

    monkeypatch.setattr(train_yolo, "YOLO", FakeYOLO)
    train_yolo.main(
        [
            "--data",
            str(data_yaml),
            "--model",
            "custom.pt",
            "--epochs",
            "12",
            "--batch",
            "-1",
            "--project",
            str(tmp_path / "runs"),
            "--name",
            "test-run",
            "--device",
            "cpu",
        ]
    )

    assert captured["model_path"] == "custom.pt"
    assert captured["config_root"] == str(dataset_root.resolve())
    assert captured["data_path"].is_file()
    assert ".training_configs" in captured["data_path"].parts
    assert captured["kwargs"]["epochs"] == 12
    assert captured["kwargs"]["batch"] == -1
    assert captured["kwargs"]["device"] == "cpu"

    checkpoint = tmp_path / "runs" / "test-run" / "weights" / "last.pt"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"checkpoint")
    captured.clear()
    train_yolo.main(
        [
            "--data",
            str(data_yaml),
            "--project",
            str(tmp_path / "runs"),
            "--name",
            "test-run",
            "--resume",
        ]
    )

    assert captured["model_path"] == str(checkpoint)
    assert captured["kwargs"]["resume"] is True
