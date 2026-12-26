# Smart Parking Management System — Technical Audit

This audit documents the state of the existing project (`schema.sql`, `procedures_triggers.sql`, `views.sql`, `sample_data.sql`, `web_app.py`, `dashboard.html`, `test_scenarios.sql`, and `test_app.py`) prior to Stage 2–7 improvements.

---

## 1. Existing Functionality (Preserved)
- **7-table 3NF MySQL 8 schema:** `owner`, `rate`, `vehicle`, `parking_lot`, `parking_slot`, `parking_record`, `payment` (all InnoDB).
- **Schema-level active-session uniqueness:** Stored generated columns `active_vehicle_id` and `active_slot_id` with `UNIQUE` constraints prevent double-parking and double-slot assignment.
- **Stored routines:** `calculate_fee()` (15-min grace period, hourly ceiling rounding, 24-hour daily cap), `register_vehicle()`, `park_vehicle()`, `park_vehicle_in_slot()`, `exit_vehicle()`, and `exit_vehicle_status()`.
- **Concurrency control:** `SELECT ... FOR UPDATE SKIP LOCKED` inside transactions.
- **Triggers & Views:** 4 triggers on `parking_record` and 3 views (`v_vacant_slots`, `v_current_occupancy`, `v_daily_revenue`).
- **Role-based web app:** Separate Guest, Driver, and Worker experiences over Python `ThreadingHTTPServer` + `mysql-connector-python`.

---

## 2. Database Integrity Issues & Loopholes Found
1. **Missing FK between `vehicle`/`parking_slot` and `rate`:**
   - `vehicle.vehicle_type` and `parking_slot.slot_type` are `ENUM` columns with no foreign-key reference to `rate.vehicle_type`, so referential integrity between vehicle/slot categories and rate cards is not enforced by InnoDB.
2. **Missing parking lot capacity enforcement:**
   - No trigger prevents inserting more `parking_slot` rows than `parking_lot.total_capacity` or shrinking `total_capacity` below the current slot count.
3. **Missing `parking_slot` status guard and `parking_record` update validation:**
   - Direct SQL updates can mark an `Occupied` slot as `Vacant` or `Maintenance` even while an open `parking_record` exists.
   - `parking_record` has no `BEFORE UPDATE` trigger to reject changing `slot_id` on an active session to a non-vacant or type-mismatched slot.
4. **Missing `payment` integrity triggers:**
   - Nothing at the database level blocks creating a `payment` for an uncompleted session (`exit_time IS NULL`), inserting an `amount` that disagrees with `parking_record.fee`, marking a `Paid` row without `payment_time`, or reverting a `Paid` payment back to `Pending`.
5. **Destructive `DROP DATABASE IF EXISTS` in `schema.sql`:**
   - Running `schema.sql` drops existing data unconditionally instead of separating fresh creation from an explicit reset script.
6. **Index note:**
   - Existing indexes on `parking_record(entry_time, exit_time, vehicle_id, slot_id)`, `parking_slot(slot_type, status, lot_id)`, and `payment(payment_status, payment_time)` are useful and non-redundant; keep and verify with `EXPLAIN`.

---

## 3. Backend Security & Reliability Issues Found
1. **Hardcoded plaintext worker password** (`worker123`) in `web_app.py`.
2. **No session expiration** — tokens stay in `SESSIONS` indefinitely.
3. **Session token stored in browser `localStorage`** — move to `HttpOnly; SameSite=Lax` cookie for browser sessions (still accepting `X-Auth-Token` header for automated API tests).
4. **No login rate limiting** — vulnerable to rapid repeated guesses.
5. **No request body size limit** — unbounded `self.rfile.read(length)`.
6. **Incomplete server-side input validation:**
   - Missing regex validation for phone, email, and registration number on `/api/register` and `/api/vehicles/update`.
   - Missing `YYYY-MM-DD` validation on `/api/revenue-by-date` and `/api/dashboard?date=`.
   - Missing `vehicle_type` allowlist validation on `/api/register`.
7. **Duplicate payment settlement silently succeeds:**
   - `/api/settle-payment` does not check `cur.rowcount`, so calling it twice on an already-`Paid` payment returns `200 OK` instead of `409 Conflict`.
8. **Internal exception messages leaked** in generic `except Exception` responses (returns raw `str(exc)`).
9. **Academic authentication limitation (documented):**
   - Driver login uses `phone`/`email` + `reg_number` without a password or OTP. This is intentional for the 2nd-year college demonstration and is **not** production authentication.

---

## 4. Missing Features & UI/UX Issues Found
1. **Driver Parking History:** No history view with date and payment-status filters.
2. **Driver Slot Confirmation & Auto-Refresh:** Needs an explicit confirmation step before parking and periodic refresh of the active session duration/estimated fee.
3. **Worker Lot Management:** Missing ability to mark a `Vacant` slot as `Maintenance` and restore a `Maintenance` slot to `Vacant` (with protection for `Occupied` slots).
4. **Worker Vehicle Entry Slot Picker:** Worker can only auto-assign a slot; prompt requests choosing a compatible vacant slot as well.
5. **Worker Revenue Analytics:** Needs monthly revenue, payment-method breakdown, completed sessions, average duration, and simple clear charts without counting `Pending` payments as collected revenue.
6. **Visual Redesign:** Existing UI uses a dark charcoal + neon lime theme. Needs a clean, minimal, light commercial SaaS design (light background, dark navy typography, green=vacant, red=occupied, amber=pending/reserved, grey=maintenance, rounded cards, subtle shadows, responsive layout).

---

## 5. Recommended Stage Plan
- **Stage 2:** Update `schema.sql` (rate FKs, non-destructive option), add `reset_db.sql`, and add DB integrity triggers in `procedures_triggers.sql` (lot capacity, slot status guard, `parking_record` `BEFORE UPDATE`, `payment` integrity).
- **Stage 3:** Harden `web_app.py` (hashed worker password + env overrides, session TTL, `HttpOnly` cookie, rate limiting, body size cap, strict validation, duplicate-settlement `409` check, new APIs for driver history, slot maintenance toggle, and worker analytics).
- **Stage 4 & 5:** Redesign `dashboard.html` into a polished light SaaS parking platform with distinct Driver and Worker dashboards.
- **Stage 6:** Expand and execute `test_scenarios.sql` and `test_app.py` covering all 25 scenarios.
- **Stage 7:** Update `README.md` and create `VIVA_GUIDE.md` in simple academic English for 2nd-year CS viva preparation.
