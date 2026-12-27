from __future__ import annotations

from app.models.enums import ExemptionType


PASS_CONTEXT_REQUIRED = frozenset(
    {
        ExemptionType.PRESIDENT,
        ExemptionType.VICE_PRESIDENT,
        ExemptionType.PRIME_MINISTER,
        ExemptionType.CHIEF_JUSTICE_OF_INDIA,
        ExemptionType.SUPREME_COURT_JUDGE,
        ExemptionType.HIGH_COURT_JUDGE,
        ExemptionType.GOVERNOR,
        ExemptionType.LIEUTENANT_GOVERNOR,
        ExemptionType.CHIEF_MINISTER,
        ExemptionType.UNION_MINISTER,
        ExemptionType.MINISTER_OF_STATE,
        ExemptionType.PARLIAMENT_SPEAKER_OR_CHAIRMAN,
        ExemptionType.STATE_LEGISLATURE_SPEAKER_OR_CHAIRMAN,
        ExemptionType.MP,
        ExemptionType.MLA,
        ExemptionType.MLC,
        ExemptionType.GALLANTRY_AWARDEE,
        ExemptionType.FOREIGN_DIGNITARY,
        ExemptionType.DEFENCE,
        ExemptionType.ARMED_FORCES,
        ExemptionType.PARAMILITARY,
        ExemptionType.POLICE,
        ExemptionType.EXECUTIVE_MAGISTRATE,
        ExemptionType.FIRE_FIGHTING,
        ExemptionType.HIGHWAY_INSPECTION_OR_MAINTENANCE,
        ExemptionType.PHYSICAL_DISABILITY,
        ExemptionType.VIP_SECURITY_VEHICLE,
    }
)

BENEFICIARY_LIMITED = frozenset(
    {ExemptionType.MP, ExemptionType.MLA, ExemptionType.MLC}
)


def exemption_type(value: ExemptionType | str | None) -> ExemptionType | None:
    if value is None:
        return None
    try:
        return value if isinstance(value, ExemptionType) else ExemptionType(value)
    except ValueError:
        return None
