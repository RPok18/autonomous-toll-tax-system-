"""Python enums mirroring the Postgres ENUM types in db/schema.sql.
Kept in one place so model files and app code share a single definition."""
import enum


class VehicleClass(str, enum.Enum):
    TWO_WHEELER = "two_wheeler"
    CAR_JEEP_VAN = "car_jeep_van"
    LCV = "lcv"
    BUS_TRUCK = "bus_truck"
    THREE_AXLE = "three_axle"
    HCV_MAV = "hcv_mav"
    OVERSIZED = "oversized"
    EXEMPT_OTHER = "exempt_other"
    UNKNOWN = "unknown"


class ExemptionType(str, enum.Enum):
    PRESIDENT = "president"
    VICE_PRESIDENT = "vice_president"
    PRIME_MINISTER = "prime_minister"
    CHIEF_JUSTICE_OF_INDIA = "chief_justice_of_india"
    SUPREME_COURT_JUDGE = "supreme_court_judge"
    HIGH_COURT_JUDGE = "high_court_judge"
    GOVERNOR = "governor"
    LIEUTENANT_GOVERNOR = "lieutenant_governor"
    CHIEF_MINISTER = "chief_minister"
    UNION_MINISTER = "union_minister"
    MINISTER_OF_STATE = "minister_of_state"
    PARLIAMENT_SPEAKER_OR_CHAIRMAN = "parliament_speaker_or_chairman"
    STATE_LEGISLATURE_SPEAKER_OR_CHAIRMAN = "state_legislature_speaker_or_chairman"
    MP = "mp"
    MLA = "mla"
    MLC = "mlc"
    GALLANTRY_AWARDEE = "gallantry_awardee"
    FOREIGN_DIGNITARY = "foreign_dignitary"
    DIPLOMAT = "diplomat"
    DEFENCE = "defence"
    ARMED_FORCES = "armed_forces"
    PARAMILITARY = "paramilitary"
    POLICE = "police"
    EXECUTIVE_MAGISTRATE = "executive_magistrate"
    FIRE_FIGHTING = "fire_fighting"
    HIGHWAY_INSPECTION_OR_MAINTENANCE = "highway_inspection_or_maintenance"
    AMBULANCE = "ambulance"
    FUNERAL_VAN = "funeral_van"
    PHYSICAL_DISABILITY = "physical_disability"
    VIP_SECURITY_VEHICLE = "vip_security_vehicle"


class LegacyExemptionType(str, enum.Enum):
    GOVERNMENT = "government"
    EMERGENCY = "emergency"
    OTHER = "other"


class TollingType(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"


class IdentificationMethod(str, enum.Enum):
    ANPR_ONLY = "anpr_only"
    RFID_ONLY = "rfid_only"
    HYBRID_AGREED = "hybrid_agreed"
    HYBRID_RFID_PRIMARY = "hybrid_rfid_primary"
    HYBRID_ANPR_PRIMARY = "hybrid_anpr_primary"
    MANUAL = "manual"
    UNRESOLVED = "unresolved"


class PaymentStatus(str, enum.Enum):
    PAID = "paid"
    PENDING = "pending"
    FAILED = "failed"
    WAIVED = "waived"
    DISPUTED = "disputed"


class TripStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class ExceptionType(str, enum.Enum):
    LOW_CONFIDENCE_PLATE = "low_confidence_plate"
    TAG_MISMATCH = "tag_mismatch"
    NO_IDENTIFICATION = "no_identification"
    TAG_NOT_FOUND = "tag_not_found"
    POLICY_VIOLATION = "policy_violation"
    DEVICE_FAULT = "device_fault"


class DeviceType(str, enum.Enum):
    CAMERA_FRONT = "camera_front"
    CAMERA_REAR = "camera_rear"
    RFID_READER = "rfid_reader"
    BARRIER = "barrier"


class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    AUDITOR = "auditor"
    VIEWER = "viewer"