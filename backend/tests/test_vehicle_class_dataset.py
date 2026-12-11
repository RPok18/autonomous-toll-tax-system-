from pathlib import Path

import yaml

from app.models.enums import VehicleClass


def test_vehicle_dataset_classes_match_tariff_vehicle_classes():
    dataset_config = Path(__file__).resolve().parents[2] / "vehicles" / "yolo_dataset" / "data.yaml"
    config = yaml.safe_load(dataset_config.read_text(encoding="utf-8"))

    assert list(config["names"].values()) == [
        VehicleClass.CAR_JEEP_VAN.value,
        VehicleClass.LCV.value,
        VehicleClass.BUS_TRUCK.value,
        VehicleClass.THREE_AXLE.value,
        VehicleClass.HCV_MAV.value,
    ]
