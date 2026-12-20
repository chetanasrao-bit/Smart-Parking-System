# Database Normalization Write-Up (UNF → 1NF → 2NF → 3NF)

This document traces the normalization of the **Smart Parking Management System** from a single unnormalized table down to **Third Normal Form (3NF)**, eliminating update, insertion, and deletion anomalies while preserving all functional dependencies.

---

## 1. Unnormalized Form (UNF) — "Single Big Table"

Suppose a naive initial spreadsheet or flat table stores everything about a parking event in one relation:

```text
Parking_Unnormalized(
    record_id,
    owner_name, owner_phone, owner_email, owner_address,
    vehicles_list { (reg_number, vehicle_type, make, model, color) },
    lot_name, lot_location, total_capacity,
    slot_number, slot_type, slot_status,
    first_hour_rate, extra_hour_rate, daily_cap,
    entry_time, exit_time, duration_minutes, fee,
    payment_id, amount, payment_method, payment_time, payment_status
)
```

### Problems in UNF
- **Repeating groups**: `vehicles_list` can contain multiple vehicles for a single owner, or multiple sessions per vehicle/slot.
- **Insertion anomaly**: Cannot record a new parking lot, slot, or rate card unless a parking session occurs.
- **Update anomaly**: Changing an owner's phone number or a lot's `daily_cap` requires updating dozens of historical rows; partial updates cause inconsistency.
- **Deletion anomaly**: Deleting a parking record removes the only copy of an owner's contact details or vehicle metadata.

---

## 2. First Normal Form (1NF)

**Rules for 1NF:**
1. Every attribute holds only atomic (single, indivisible) values—no repeating groups or nested lists.
2. Each row is uniquely identifiable by a primary key.

Flattening the repeating groups yields a single 1NF relation where each row represents one parking session of one vehicle in one slot:

```text
Parking_1NF(
    record_id (PK),
    owner_id, owner_name, owner_phone, owner_email, owner_address,
    vehicle_id, reg_number, vehicle_type, make, model, color,
    lot_id, lot_name, lot_location, total_capacity,
    slot_id, slot_number, slot_type, slot_status,
    first_hour_rate, extra_hour_rate, daily_cap,
    entry_time, exit_time, duration_minutes, fee,
    payment_id, amount, payment_method, payment_time, payment_status
)
```

> **Note:** Even if a composite candidate key `(reg_number, slot_number, entry_time)` or surrogate `record_id` is used, 1NF still suffers from severe redundancy because owner, vehicle, lot, slot, and rate attributes repeat in every session row.

---

## 3. Second Normal Form (2NF)

**Rules for 2NF:**
1. Must be in **1NF**.
2. No **partial functional dependencies** — every non-prime attribute must be functionally dependent on the *entire* primary key (relevant whenever a composite key exists, e.g., `(vehicle_id, slot_id, entry_time)`).

If we examine natural composite keys such as `(vehicle_id, slot_id, entry_time)`:
- `owner_id, owner_name, owner_phone, reg_number, vehicle_type, make, model, color` depend **only on `vehicle_id`** (partial dependency).
- `lot_id, lot_name, lot_location, total_capacity, slot_number, slot_type, slot_status` depend **only on `slot_id`** (partial dependency).
- `entry_time, exit_time, duration_minutes, fee, payment_*` depend on the full session `(vehicle_id, slot_id, entry_time)` (or `record_id`).

Decomposing out partial dependencies produces entity-level relations:
- `Vehicle_Owner_2NF(vehicle_id PK, reg_number, vehicle_type, make, model, color, owner_id, owner_name, owner_phone, owner_email, owner_address, first_hour_rate, extra_hour_rate, daily_cap)`
- `Slot_Lot_2NF(slot_id PK, slot_number, slot_type, slot_status, lot_id, lot_name, lot_location, total_capacity)`
- `Session_Payment_2NF(record_id PK, vehicle_id FK, slot_id FK, entry_time, exit_time, duration_minutes, fee, payment_id, amount, payment_method, payment_time, payment_status)`

**Remaining problem in 2NF:** Transitive dependencies still exist inside `Vehicle_Owner_2NF`, `Slot_Lot_2NF`, and `Session_Payment_2NF`!

---

## 4. Third Normal Form (3NF)

**Rules for 3NF:**
1. Must be in **2NF**.
2. No **transitive functional dependencies** — no non-prime attribute depends on another non-prime attribute (`A -> B -> C` where `A` is PK and `B` is non-prime).

### Transitive Dependencies Removed

1. **In `Vehicle_Owner_2NF`:**
   - `vehicle_id -> owner_id -> {owner_name, owner_phone, owner_email, owner_address}`
     → Extract **`Owner`**.
   - `vehicle_id -> vehicle_type -> {first_hour_rate, extra_hour_rate, daily_cap}`
     → Extract **`Rate`**.
   - Remaining attributes stay in **`Vehicle`**.

2. **In `Slot_Lot_2NF`:**
   - `slot_id -> lot_id -> {lot_name, lot_location, total_capacity}`
     → Extract **`Parking_Lot`**, leaving **`Parking_Slot`**.

3. **In `Session_Payment_2NF`:**
   - `record_id -> payment_id -> {amount, payment_method, payment_time, payment_status}` (optional/nullable 1:1 billing event)
     → Extract **`Payment`** with `record_id UNIQUE FK`, leaving **`Parking_Record`** focused purely on time-based session tracking.

---

## 5. Final 3NF Tables & Functional Dependencies (FDs)

### 1. `owner`
`owner(owner_id PK, name, phone UNIQUE, email UNIQUE, address, created_at)`
- **Candidate Keys:** `owner_id`, `phone` (`NOT NULL UNIQUE`). *(Note: `email` also has a `UNIQUE` constraint, but because it is nullable in the schema, it acts as a unique alternate key when non-null rather than a strict candidate key.)*
- **FDs:**
  - `owner_id -> name, phone, email, address, created_at`
  - `phone -> owner_id, name, email, address, created_at`
  - `email -> owner_id, name, phone, address, created_at` *(when `email IS NOT NULL`)*

### 2. `rate`
`rate(rate_id PK, vehicle_type UNIQUE, first_hour_rate, extra_hour_rate, daily_cap)`
- **Candidate Keys:** `rate_id`, `vehicle_type` (`NOT NULL UNIQUE`).
- **FDs:**
  - `rate_id -> vehicle_type, first_hour_rate, extra_hour_rate, daily_cap`
  - `vehicle_type -> rate_id, first_hour_rate, extra_hour_rate, daily_cap`

### 3. `vehicle`
`vehicle(vehicle_id PK, owner_id FK, reg_number UNIQUE, vehicle_type, make, model, color, created_at)`
- **Candidate Keys:** `vehicle_id`, `reg_number` (`NOT NULL UNIQUE`).
- **FDs:**
  - `vehicle_id -> owner_id, reg_number, vehicle_type, make, model, color, created_at`
  - `reg_number -> vehicle_id, owner_id, vehicle_type, make, model, color, created_at`
- *(Note: `vehicle_type` is validated via `ENUM('Bike', 'Car', 'SUV', 'Truck')` and linked logically to `rate.vehicle_type` inside `calculate_fee()`.)*

### 4. `parking_lot`
`parking_lot(lot_id PK, lot_name UNIQUE, location, total_capacity)`
- **Candidate Keys:** `lot_id`, `lot_name` (`NOT NULL UNIQUE`).
- **FDs:**
  - `lot_id -> lot_name, location, total_capacity`
  - `lot_name -> lot_id, location, total_capacity`

### 5. `parking_slot`
`parking_slot(slot_id PK, lot_id FK, slot_number, slot_type, status)` with `UNIQUE(lot_id, slot_number)`
- **Candidate Keys:** `slot_id`, `(lot_id, slot_number)`.
- **FDs:**
  - `slot_id -> lot_id, slot_number, slot_type, status`
  - `(lot_id, slot_number) -> slot_id, slot_type, status`

### 6. `parking_record`
`parking_record(record_id PK, vehicle_id FK, slot_id FK, entry_time, exit_time, duration_minutes, fee, active_vehicle_id, active_slot_id)`
- **Primary Key:** `record_id`
- **Unique Active-Session Constraints:** `active_vehicle_id` (`UNIQUE`), `active_slot_id` (`UNIQUE`).
- **FDs:**
  - `record_id -> vehicle_id, slot_id, entry_time, exit_time, duration_minutes, fee`
  - Domain-level natural rule: `(vehicle_id, entry_time)` uniquely identifies a session in practice since a vehicle cannot start two simultaneous sessions, enforced for open sessions by `UNIQUE(active_vehicle_id)`.
  - **Controlled Derived / Snapshot Attributes:**
    - `duration_minutes` is computed from `(entry_time, exit_time)` at exit time (`TIMESTAMPDIFF(MINUTE, entry_time, exit_time)`).
    - `fee` is computed via `calculate_fee()` and snapshotted at exit time so historical billing totals remain auditable even if `rate` table prices change later.
    - `active_vehicle_id` and `active_slot_id` are MySQL `STORED` generated columns (`IF(exit_time IS NULL, id, NULL)`) used strictly to enforce active-session uniqueness at the schema level.

### 7. `payment`
`payment(payment_id PK, record_id FK UNIQUE, amount, payment_method, payment_time, payment_status)`
- **Candidate Keys:** `payment_id`, `record_id` (`NOT NULL UNIQUE`).
- **FDs:**
  - `payment_id -> record_id, amount, payment_method, payment_time, payment_status`
  - `record_id -> payment_id, amount, payment_method, payment_time, payment_status`

All 7 base tables satisfy **3NF** (with `owner`, `rate`, `vehicle`, `parking_lot`, `parking_slot`, and `payment` also satisfying **BCNF**, and `parking_record` storing `duration_minutes`, `fee`, and generated guard columns intentionally for historical billing auditability and active-session uniqueness).
