"""Helpers for working with Indian tolling vehicle classes.

The labels describe the toll classes used by the registry and tariffs.
Vehicle detection can supply a class, while operators can still override it."""
from __future__ import annotations

from app.models.enums import VehicleClass

VEHICLE_CLASS_LABELS: dict[VehicleClass, str] = {
    VehicleClass.TWO_WHEELER: "Two-Wheeler (exempt)",
    VehicleClass.CAR_JEEP_VAN: "Car / Jeep / Van",
    VehicleClass.LCV: "LCV / Mini Bus",
    VehicleClass.BUS_TRUCK: "2-Axle Truck / Bus",
    VehicleClass.THREE_AXLE: "3-Axle Vehicle",
    VehicleClass.HCV_MAV: "Multi-Axle Truck",
    VehicleClass.OVERSIZED: "Oversized / Special",
    VehicleClass.EXEMPT_OTHER: "Exempt (Govt./Emergency/etc.)",
    VehicleClass.UNKNOWN: "Unclassified",
}


def is_exempt(vehicle_class: VehicleClass) -> bool:
    return vehicle_class in (VehicleClass.TWO_WHEELER, VehicleClass.EXEMPT_OTHER)