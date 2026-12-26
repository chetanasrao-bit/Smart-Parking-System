# Smart Parking Management System — Viva & Technical Guide

This guide explains the database design, SQL logic, and Python-MySQL workflow in simple language for a 2nd-year Computer Science DBMS viva.

---

## 1. Why Do We Have 7 Tables?

| Table | Why It Exists |
| :--- | :--- |
| `owner` | Stores owner details (name, phone, email, address) once. If an owner registers 2 or 3 vehicles, we reuse the same `owner_id` instead of repeating contact details. |
| `rate` | Stores pricing rules (`first_hour_rate`, `extra_hour_rate`, `daily_cap`) for each `vehicle_type`. Changing Car rates updates one row instead of thousands of parking records. |
| `vehicle` | Stores each registered vehicle (`reg_number`, `vehicle_type`, make, model, colour) linked to `owner` and `rate`. |
| `parking_lot` | Stores physical parking facilities (`lot_name`, `location`, `total_capacity`). |
| `parking_slot` | Stores individual bays (`slot_number`, `slot_type`, `status`) inside a lot. |
| `parking_record` | Logs every parking visit (`entry_time`, `exit_time`, `duration_minutes`, `fee`). |
| `payment` | Tracks billing separately in a 1:1 relationship with `parking_record` (`amount`, `payment_method`, `payment_time`, `payment_status`). |

---

## 2. Normalization (1NF → 2NF → 3NF)
- **1NF:** Every column holds a single atomic value; no repeating lists of vehicles or sessions in one cell.
- **2NF:** Every non-key column depends on the entire primary key (no partial dependencies on composite keys like `(lot_id, slot_number)`).
- **3NF:** No transitive dependencies — for example, owner phone/email depend on `owner_id` (not `vehicle_id`), and pricing rates depend on `vehicle_type` (not `record_id`).

---

## 3. Primary Keys, Foreign Keys & Constraints
- Every table has an `AUTO_INCREMENT` surrogate `PRIMARY KEY`.
- Foreign keys use `ON DELETE RESTRICT` so historical records cannot be deleted accidentally (for example, deleting a vehicle that already has parking history is blocked by MySQL).
- `vehicle.vehicle_type` and `parking_slot.slot_type` reference `rate(vehicle_type)` so every vehicle and bay always has a matching rate card.
- `CHECK` constraints enforce non-negative prices, `total_capacity > 0`, and `exit_time > entry_time`.
- **Stored generated columns (`active_vehicle_id`, `active_slot_id`):** When `exit_time IS NULL`, these columns equal `vehicle_id` / `slot_id`; when closed, they become `NULL`. Because MySQL `UNIQUE` indexes ignore multiple `NULL`s, the database itself guarantees that a vehicle cannot be parked twice and a slot cannot hold two vehicles at the same time.

---

## 4. What Each Trigger Does
- **`trg_parking_record_before_insert`**: Blocks parking into `Maintenance`, `Reserved`, or `Occupied` bays and rejects `vehicle_type != slot_type`.
- **`trg_parking_record_after_insert`**: Automatically sets `parking_slot.status = 'Occupied'` when an open session starts.
- **`trg_parking_record_after_update`**: Automatically frees the bay back to `Vacant` when `exit_time` is recorded.
- **`trg_parking_record_after_delete`**: Frees the bay if an open session row is deleted.
- **`trg_parking_record_before_update`**: Validates slot reassignment on active sessions (target must be `Vacant` and match `vehicle_type`).
- **`trg_parking_slot_before_insert` / `trg_parking_lot_before_update`**: Enforce `parking_lot.total_capacity` so slot counts never exceed declared capacity.
- **`trg_parking_slot_before_update`**: Blocks manually marking an `Occupied` slot as `Vacant` or `Maintenance` while a vehicle is still parked.
- **`trg_payment_before_insert` / `trg_payment_before_update`**: Ensure payments only exist for completed sessions (`exit_time IS NOT NULL`), match `parking_record.fee`, require `payment_time` when `Paid`, and cannot revert `Paid` back to `Pending`.

---

## 5. Stored Procedures & Fee Function
- **`calculate_fee(vehicle_type, entry_time, exit_time)`**:
  - `<= 15 minutes` (900 seconds): **₹0.00 (free grace period)**.
  - First hour: `first_hour_rate`. Each extra started hour (rounded up with `CEIL`): `extra_hour_rate`.
  - Capped at `daily_cap` per 24-hour block (`full_days * daily_cap + LEAST(rem_hours * extra_hour_rate, daily_cap)`).
- **`register_vehicle(...)`**: Validates inputs, reuses an existing owner if the phone matches, rejects duplicate registration numbers and duplicate emails, and commits atomically.
- **`park_vehicle(reg_number)`**: Automatically locks and assigns the first vacant compatible slot using `FOR UPDATE SKIP LOCKED`.
- **`park_vehicle_in_slot(reg_number, slot_id)`**: Used when a driver chooses a specific vacant compatible bay; also uses `FOR UPDATE SKIP LOCKED`.
- **`exit_vehicle` / `exit_vehicle_status`**: Closes the active session, computes `duration_minutes` and `fee`, inserts the `payment` row (`Paid` or `Pending`), and frees the slot via trigger inside one transaction.

---

## 6. How Python Connects to MySQL
- `web_app.py` runs Python's built-in `ThreadingHTTPServer` and serves `dashboard.html`.
- Every API call opens a MySQL connection with `mysql-connector-python`, runs parameterized queries (`%s`) or `cursor.callproc()`, commits on success, and rolls back on any error.
- Worker passwords are checked with salted **PBKDF2-HMAC-SHA256** (`hashlib.pbkdf2_hmac`), sessions expire after 8 hours, and browser logins use `HttpOnly; SameSite=Lax` cookies.
- **Demo limitation to mention honestly in viva:** Driver login uses phone/email + number plate (no password/OTP) and runs over local HTTP without TLS — suitable for a college lab demo, not a production deployment.
