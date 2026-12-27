# 03 Toll and ANPR API Contract

## Purpose and intended reader

This contract describes the HTTP behavior used by the autonomous toll backend
for authentication, vehicles, toll charges, transactions, exceptions, and
operational devices. It is for lane-controller, dashboard, test, and
documentation developers.

## Context and prerequisites

The API is mounted in `backend/app/api/__init__.py`. Authentication uses a
Bearer JWT. Protected endpoints accept only the roles documented below.
All UTC timestamps in API requests must include timezone information.

Start the backend from `backend`:

```powershell
$env:PYTHONPATH="E:\autonomous toll tax system;E:\autonomous toll tax system\backend"
backend\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for the generated OpenAPI interface.

## Authentication

### POST /auth/login

Request:

```json
{
  "username": "operator",
  "password": "example-password"
}
```

Success response: `200 OK`

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "role": "operator"
}
```

Failure: `401 Unauthorized` with `Invalid username or password`.

Send the token on protected requests:

```text
Authorization: Bearer <jwt>
```

Missing or invalid credentials return `401`. An authenticated user with an
insufficient role returns `403`.

## Vehicle and toll charge contract

### POST /vehicles

Allowed roles: `operator`, `admin`.

`VehicleCreate` accepts the following fields:

| Field | Type | Default | Rules |
|---|---|---|---|
| `plate_number` | string or null | null | Uppercased and stripped of non-alphanumeric characters |
| `registration_state` | string or null | null | State code used by resident discount logic |
| `vehicle_class` | enum | `unknown` | Vehicle-class enum value |
| `balance` | decimal | `0.00` | Must be zero or greater |
| `fastag_id` | string or null | null | Optional FASTag identifier |
| `fastag_issuer_bank` | string or null | null | Optional issuer name |
| `is_commercial` | boolean | false | Commercial vehicle flag |
| `is_exempt` | boolean | false | Must have verified exemption enrollment details when true |
| `exemption_category` | enum or null | null | Category from the exemption table |
| `exemption_evidence_reference` | string or null | null | Operator-entered reference to supporting documents; documents themselves are not stored |
| `exemption_valid_from` / `exemption_valid_until` | date or null | null | Enrollment validity window |
| `exemption_scope_state` | 2-letter code or null | null | Restricts the exemption to a state |
| `exemption_beneficiary_id` | UUID or null | null | Required for MP/MLA/MLC FASTag enrollments |
| `is_blacklisted` | boolean | false | Blacklist flag |

An operator/admin creates an elected-representative beneficiary first using
`POST /vehicles/exemption-beneficiaries`:

```json
{
  "exemption_category": "mp",
  "state_code": "MH"
}
```

The response contains an opaque `exemption_beneficiary_id`. Then each exempt
vehicle is enrolled against that UUID.
MP beneficiaries may have two active FASTags, scoped to Delhi and their
constituency state. MLA/MLC beneficiaries may have one active FASTag scoped to
their state. An operator/admin records the evidence reference; the system
records the authenticated verifier and timestamp. Never put identity documents
or sensitive document contents in the reference field.

Exempt registrations for other categories require an evidence reference and
category. Legacy exempt vehicle rows without verified enrollment are held for
review and do not receive an automatic waiver. Classifying a vehicle as
`exempt_other` is not sufficient to waive a toll. Public carriers, ex-servicemen,
and media are not exemption categories; local discounts and monthly passes
remain separate policy features and are not implemented as exemptions here.

This policy reflects the exemption table supplied for this implementation.
Confirm it against current official notifications before production use.
Apply the database migration with `alembic upgrade head` before deploying this
API version.

Success response: `201 Created` with `VehicleRead`.

### GET /vehicles/by-plate/{plate_number}

Allowed roles: `operator`, `admin`, `auditor`, `viewer`.

The route normalizes the supplied plate before lookup. For example,
`mh 12-ab 1234` is looked up as `MH12AB1234`.

Success: `200 OK` with `VehicleRead`.  
Missing vehicle: `404 Not Found` with `Vehicle not found`.

### POST /vehicles/charge

Allowed roles: `operator`, `admin`.

Request:

```json
{
  "plate_number": "mh 12-ab 1234",
  "plaza_code": "plz-a",
  "lane_id": "LANE-1"
}
```

Contract behavior:

- `plate_number` must contain at least one letter or digit.
- `plate_number` is uppercased and stripped of non-alphanumeric characters.
- `plaza_code` is stripped and uppercased.
- `lane_id` defaults to `AUTO`.
- `exemption_context_confirmed` defaults to `false`; pass-context categories
  such as protected-person transport and official-use vehicles are held for
  review unless an operator explicitly confirms the qualifying context.
- The lane is charged using the existing manual identification method.
- A successful payment creates a paid transaction and returns the balance.
- A confirmed eligible exemption creates a `waived` transaction and does not
  debit the vehicle balance.

Success response: `201 Created`

```json
{
  "transaction": {},
  "balance_after": "35.00"
}
```

Failure cases:

| Status | Condition |
|---|---|
| `404` | Vehicle not found |
| `404` | Active toll plaza not found |
| `404` | No applicable tariff found |
| `402` | Insufficient vehicle balance |
| `409` | An exemption requires manual review; no toll is charged |

The `409` response includes the created exception ID. Review and resolve that
exception through `/exceptions/{exception_id}/resolve`; only after confirming
the qualifying context should an operator retry with
`exemption_context_confirmed: true`.

Insufficient balance must not debit or create a successful toll charge.

## Transaction contract

### POST /transactions

Allowed roles: `operator`, `admin`.

The request contains lane, optional trip/vehicle/tariff IDs, point-in-time
plate/tag readings, identification method, vehicle class, amounts, payment
status, applied rules, exception flag, and latency.

Defaults:

- `identification_method`: `unresolved`
- `discount_amount`: `0`
- `surcharge_amount`: `0`
- `amount_charged`: `0`
- `currency`: `INR`
- `payment_status`: `pending`
- `applied_rules`: `[]`
- `is_exception`: `false`

Success: `201 Created` with `TransactionRead`.

### GET /transactions/{transaction_id}

Allowed roles: `operator`, `admin`, `auditor`.

Success: `200 OK` with `TransactionRead`.  
Missing transaction: `404 Not Found` with `Transaction not found`.

### GET /transactions/by-vehicle/{vehicle_id}

Allowed roles: `operator`, `admin`, `auditor`.

Optional filters:

| Parameter | Contract |
|---|---|
| `plaza_id` | Exact UUID |
| `payment_status` | Paid, pending, failed, waived, or disputed |
| `is_exception` | Boolean |
| `start_time` | Inclusive timezone-aware ISO 8601 timestamp |
| `end_time` | Inclusive timezone-aware ISO 8601 timestamp |
| `limit` | Integer from 1 through 100; default 50 |
| `offset` | Integer zero or greater; default 0 |

### GET /transactions

Allowed roles: `operator`, `admin`, `auditor`.

Supports the same filters plus `vehicle_id` and `plate_number`.

Time rules:

- `start_time` and `end_time` must include timezone information.
- When both are present, `start_time` must be less than or equal to `end_time`.
- Plate filters are normalized by removing non-alphanumeric characters.
- Empty plate input is not allowed.
- Reversed ranges and timezone-naive values return `422`.

## Exception contract

### POST /exceptions

Allowed roles: `operator`, `admin`.

Required: `exception_type`. Optional: transaction, plaza, lane, details, and
resolved state.

Supported exception types:

- `low_confidence_plate`
- `tag_mismatch`
- `no_identification`
- `tag_not_found`
- `policy_violation`
- `device_fault`

Success: `201 Created` with `ExceptionRead`.

### GET /exceptions/{exception_id}

Allowed roles: `operator`, `admin`, `auditor`.

Success: `200 OK`; missing exception: `404 Not Found`.

### GET /exceptions

Allowed roles: `operator`, `admin`, `auditor`.

Optional filters: `resolved` and `plaza_id`. Results are ordered newest first.

### PATCH /exceptions/{exception_id}/resolve

Allowed roles: `operator`, `admin`.

Sets `resolved=true` and writes an audit action. Missing exception: `404`.

## Concrete validation cases

The following cases must remain reproducible:

1. `MH 12-AB 1234` normalizes to `MH12AB1234`.
2. Empty or punctuation-only plate input is rejected with `422`.
3. Unknown vehicle and unknown plaza return `404`.
4. Missing tariff returns `404` and no successful charge.
5. Insufficient balance returns `402` and leaves balance unchanged.
6. A timezone-naive time range returns `422`.
7. A reversed time range returns `422`.
8. Transaction history limits are bounded at 1–100.
9. Viewer access can read vehicles but cannot write toll charges.
10. Auditor access can read transactions and exceptions but cannot write them.

## Verification and evidence

Run focused contract tests from the repository root:

```powershell
$env:PYTHONPATH="E:\autonomous toll tax system;E:\autonomous toll tax system\backend"
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_api_contract.py -q
backend\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Verified behavior should include schemas, status codes, role boundaries,
normalization rules, and meaningful validation failures.

## Known limitations

- The generated response examples for nested transaction objects may not
  contain representative business data.
- Transaction creation accepts caller-supplied amounts and does not itself
  prove that toll pricing rules were applied.
- ANPR confidence, fusion, and lane-event contracts are not yet integrated
  into this document; follow-up work is required in the ANPR task.
- This article describes implemented HTTP behavior, not a future API design.

## Related tasks and code

- [transactions.py](../backend/app/api/transactions.py)
- [vehicles.py](../backend/app/api/vehicles.py)
- [exceptions.py](../backend/app/api/exceptions.py)
- [vehicle.py](../backend/app/schemas/vehicle.py)
- [transaction.py](../backend/app/schemas/transaction.py)
- [exception.py](../backend/app/schemas/exception.py)
- [enums.py](../backend/app/models/enums.py)
- [rbac.py](../backend/app/core/rbac.py)
