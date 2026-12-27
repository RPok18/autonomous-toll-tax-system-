"""Helpers for working with Indian tolling vehicle classes.

The labels describe the toll classes used by the registry and tariffs.
Vehicle detection can supply a class, while operators can still override it."""
from __future__ import annotations

from app.models.enums import VehicleClass

VEHICLE_CLASS_LABELS: dict[VehicleClass, str] = {
    VehicleClass.TWO_WHEELER: "Two-Wheeler (plaza policy)",
    VehicleClass.CAR_JEEP_VAN: "Car / Jeep / Van",
    VehicleClass.LCV: "LCV / Mini Bus",
    VehicleClass.BUS_TRUCK: "2-Axle Truck / Bus",
    VehicleClass.THREE_AXLE: "3-Axle Vehicle",
    VehicleClass.HCV_MAV: "Multi-Axle Truck",
    VehicleClass.OVERSIZED: "Oversized / Special",
    VehicleClass.EXEMPT_OTHER: "Exemption candidate (verified enrollment required)",
    VehicleClass.UNKNOWN: "Unclassified",
}


def is_exempt(vehicle_class: VehicleClass, *, verified_enrollment: bool = False) -> bool:
    """A vehicle class alone never establishes an exemption."""
    return verified_enrollment