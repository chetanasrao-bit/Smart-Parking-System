# Smart Parking Management System (MySQL 8)

A complete, runnable **DBMS course project** focused on **time-based records**, **3NF relational schema design**, **stored procedures/functions/triggers**, **concurrency-safe slot allocation**, and **occupancy & revenue analytics** on **MySQL 8**.

---

## Project Structure & Run Order

| Order | File | Purpose |
| :--- | :--- | :--- |
| Optional | [`reset_db.sql`](reset_db.sql) | Explicit destructive reset (`DROP DATABASE IF EXISTS smart_parking_db`). Run **only** when wiping a demo DB. |
| 1 | [`schema.sql`](schema.sql) | Non-destructive setup (`CREATE DATABASE IF NOT EXISTS`), all 7 normalized 3NF tables, `rate` FKs, constraints, generated uniqueness columns, and indexes. |
| 2 | [`procedures_triggers.sql`](procedures_triggers.sql) | Creates `calculate_fee()`, `register_vehicle()`, `park_vehicle()`, `park_vehicle_in_slot()`, `exit_vehicle()`, `exit_vehicle_status()`, and 10 integrity/slot-sync triggers. |
| 3 | [`views.sql`](views.sql) | Creates reporting views: `v_vacant_slots`, `v_current_occupancy`, `v_daily_revenue`. |
| 4 | [`sample_data.sql`](sample_data.sql) | Seeds 4 rate cards, 3 lots (60 slots), 25 owners, 30 vehicles, 220 historical sessions (30 days), 6 active sessions, and payments. |
| 5 | [`queries.sql`](queries.sql) | Runs 14 SQL tasks covering reporting, DML (`INSERT`/`UPDATE`/`DELETE`), nested subqueries, `GROUP BY ... HAVING`, and `EXPLAIN` index checks. |
| 6 | [`test_scenarios.sql`](test_scenarios.sql) | Automated SQL verification suite covering 13 positive, negative, constraint, rollback, and view scenarios (leaves DB clean). |
| — | [`test_app.py`](test_app.py) | Python integration & multi-threaded concurrency test suite (auth, driver slot picking, unpaid exit, duplicate settlement `409`, maintenance guards, API CRUD, and `FOR UPDATE SKIP LOCKED` race test). |
| — | [`AUDIT.md`](AUDIT.md) | Complete technical audit of bugs, loopholes, security gaps, and database integrity fixes. |
| — | [`VIVA_GUIDE.md`](VIVA_GUIDE.md) | Simple 2nd-year CS viva explanation of every table, key, trigger, procedure, fee rule, and Python–MySQL flow. |
| — | [`normalization.md`](normalization.md) | Step-by-step UNF → 1NF → 2NF → 3NF normalization write-up with verified functional dependencies. |
| — | [`cli.py`](cli.py) | Optional thin Python CLI (`mysql-connector-python`) to demo register, park, exit, and reports. |
| — | [`web_app.py`](web_app.py) / [`dashboard.html`](dashboard.html) | Light SaaS web application with separate Driver & Worker dashboards, bay selection, maintenance toggles, unpaid contacts, vehicle CRUD, and revenue analytics. |
| — | [`diagrams/`](diagrams/) | Editable `.drawio` & `.svg` diagram sources and high-DPI `.png` exports (Architecture, Modules, DFD, Chen ER, Relational Schema). |
| — | [`report/`](report/) | Official BMSIT&M DBMS Mini Project Report (`.docx`) and generator script. |

---

## ER Diagram

```mermaid
erDiagram
    OWNER ||--o{ VEHICLE : owns
    RATE ||--o{ VEHICLE : prices
    PARKING_LOT ||--o{ PARKING_SLOT : contains
    VEHICLE ||--o{ PARKING_RECORD : logs
    PARKING_SLOT ||--o{ PARKING_RECORD : hosts
    PARKING_RECORD ||--o| PAYMENT : settles

    OWNER {
        int owner_id PK
        varchar name
        varchar phone UK
        varchar email UK
        varchar address
        datetime created_at
    }

    RATE {
        int rate_id PK
        enum vehicle_type UK
        decimal first_hour_rate
        decimal extra_hour_rate
        decimal daily_cap
    }

    VEHICLE {
        int vehicle_id PK
        int owner_id FK
        varchar reg_number UK
        enum vehicle_type
        varchar make
        varchar model
        varchar color
        datetime created_at
    }

    PARKING_LOT {
        int lot_id PK
        varchar lot_name UK
        varchar location
        int total_capacity
    }

    PARKING_SLOT {
        int slot_id PK
        int lot_id FK
        varchar slot_number
        enum slot_type
        enum status
    }

    PARKING_RECORD {
        int record_id PK
        int vehicle_id FK
        int slot_id FK
        datetime entry_time
        datetime exit_time
        int duration_minutes
        decimal fee
        int active_vehicle_id UK
        int active_slot_id UK
    }

    PAYMENT {
        int payment_id PK
        int record_id FK
        decimal amount
        enum payment_method
        datetime payment_time
        enum payment_status
    }
```

---

## Setup & Execution Steps

### 1. Run SQL Scripts on MySQL 8
Execute the scripts strictly in order:

```bash
mysql -u root -p < schema.sql
mysql -u root -p < procedures_triggers.sql
mysql -u root -p < views.sql
mysql -u root -p < sample_data.sql
mysql -u root -p < test_scenarios.sql
mysql -u root -p --table < queries.sql
```

*(On Windows PowerShell, use `Get-Content <file.sql> -Raw | mysql -u root -p`.)*

### 2. Optional Python CLI Demo
Install the connector and run either interactive mode or direct subcommands:

```bash
pip install mysql-connector-python

# Interactive menu
python cli.py --host 127.0.0.1 --port 3306 --user root --password ""

# Direct subcommands
python cli.py register --owner-name "Asha Rao" --phone "9845001122" --reg-number "KA01ZZ9999" --vehicle-type Car --make Tata --model Punch --color White
python cli.py park --reg-number KA01ZZ9999
python cli.py exit --reg-number KA01ZZ9999 --method UPI
python cli.py report --kind all
```

### 3. Interactive Web Dashboard (Driver & Worker Login)
Start the local web server (auto-loads missing procedures/views and opens `http://127.0.0.1:8080`, or falls back to an available port if 8080 is occupied):

```bash
python web_app.py --host 127.0.0.1 --port 3306 --user root --reset-db
```
*(After the initial reset, you can run `python web_app.py --user root` without `--reset-db`. It will prompt for your MySQL password if omitted.)*

**Web Logins (Right Side of Header):**
- **Worker Login (1 fixed account):** `worker@smartpark.com` / `worker123`
  - Decides exit & payment (`Paid` vs `Left Unpaid / Pending`).
  - Views **Gmail/Email & Phone Number** of drivers who exited without paying and settles dues.
  - Tracks **Today's Collected** revenue and selects any past date in **Daily Revenue History** to view itemized collections.
  - Manages full **Vehicle CRUD** (Create, Read/Search, Update, FK-safe Delete).
- **Driver Login:** Phone Number (or Email) + Registered Number Plate (e.g., `9810100007` + `KA01LM1007`).
  - Shows available parking bays matching that specific vehicle's type (`Bike`, `Car`, `SUV`, `Truck`) across the 3 parking lots and lets the driver pick their exact spot (`park_vehicle_in_slot`).
  - Drivers cannot exit or mark payments paid (Worker-only).

### 4. Python Integration & Concurrency Tests
```bash
python test_app.py --host 127.0.0.1 --port 3306 --user root --password "<your_password>"
```

---

## Table Descriptions & Integrity Rules

- **`owner`**: Stores owner contact info (`phone` and `email` are `UNIQUE`).
- **`rate`**: Independent rate card per `vehicle_type` (`Bike`, `Car`, `SUV`, `Truck`), preventing pricing duplication.
- **`vehicle`**: Links each vehicle (`reg_number` `UNIQUE`) to an `owner_id` (`ON DELETE RESTRICT`).
- **`parking_lot`**: Facility metadata (`lot_name`, `location`, `total_capacity > 0`).
- **`parking_slot`**: Individual slots (`UNIQUE(lot_id, slot_number)`) with `slot_type` and `status` (`Vacant`, `Occupied`, `Reserved`, `Maintenance`).
- **`parking_record`**: Time-based sessions with:
  - `CHECK (exit_time > entry_time)` and `CHECK (fee >= 0)`
  - Indexes on `entry_time`, `exit_time`, `vehicle_id`, and `slot_id`
  - **Schema-level double-parking & double-slot prevention** via MySQL 8 `STORED` generated columns:
    - `active_vehicle_id = IF(exit_time IS NULL, vehicle_id, NULL)` with `UNIQUE` index
    - `active_slot_id = IF(exit_time IS NULL, slot_id, NULL)` with `UNIQUE` index
- **`payment`**: 1:1 payment ledger (`record_id` `UNIQUE FK`) tracking `Cash`/`Card`/`UPI` and `Paid`/`Pending` status.

---

## Fee Rules & Design Assumptions

1. **Rate Table (`rate`)**:
   - **Bike**: ₹20 first hour, ₹10 extra hour, ₹100 daily cap (per 24h)
   - **Car**: ₹40 first hour, ₹20 extra hour, ₹200 daily cap (per 24h)
   - **SUV**: ₹60 first hour, ₹30 extra hour, ₹300 daily cap (per 24h)
   - **Truck**: ₹100 first hour, ₹50 extra hour, ₹500 daily cap (per 24h)
2. **Grace Period**: Stays `<= 15 minutes` (900 seconds) are **free (`0.00`)**.
3. **Hourly Rounding**: Partial hours are rounded **up** (`CEIL(seconds / 3600.0)`).
4. **24-Hour Cap Rule**:
   - Within the first 24 hours: `LEAST(first_hour_rate + (hours - 1) * extra_hour_rate, daily_cap)`
   - Beyond 24 hours: `full_days * daily_cap + LEAST(rem_hours * extra_hour_rate, daily_cap)`
5. **Naming & Portability**: All schema objects use lowercase `snake_case` so scripts behave identically across Linux and Windows MySQL 8 installations.
6. **Sample Dates**: `sample_data.sql` anchors all 220 historical records and 6 active sessions relative to `CURDATE()` / `NOW()`, keeping reports realistic regardless of when the scripts are executed.

---

## Automated Test Scenarios (`test_scenarios.sql` & `test_app.py`)

Scenarios 1–8 below were previously verified on **MySQL 8.4.3**; scenarios 9–13 and `test_app.py` (API CRUD + multi-threaded concurrency) are added in the updated suite and should be executed against your MySQL 8 instance after setup:

| # | Scenario | Expected Behavior | Status |
| :---: | :--- | :--- | :---: |
| 1 | Normal `register_vehicle` → `park_vehicle` → `exit_vehicle` (2.5h Car) | Slot returns to `Vacant`, `fee = 80.00`, Payment `Paid` | **PASS** (MySQL 8.4.3) |
| 2 | Grace-period exit (12 minutes) | `fee = 0.00`, slot freed | **PASS** (MySQL 8.4.3) |
| 3 | Overnight stay hitting daily cap (16h & 30h Car) | `16h = 200.00` (capped), `30h = 320.00` (`200 + 6*20`) | **PASS** (MySQL 8.4.3) |
| 4 | No vacant slot available (all `Truck` slots occupied/reserved) | Raises `No vacant parking slot available` | **PASS** (MySQL 8.4.3) |
| 5 | Duplicate vehicle registration | Raises `Duplicate registration` error | **PASS** (MySQL 8.4.3) |
| 6 | Double-parking attempt (`KA01AB1001` already parked) | Raises `Double-parking blocked` error | **PASS** (MySQL 8.4.3) |
| 7 | Direct `INSERT` into a `Maintenance` slot | Trigger blocks with `under Maintenance` error | **PASS** (MySQL 8.4.3) |
| 8 | `CHECK` constraint (`exit_time <= entry_time`) | Rejects with `chk_record_exit_after_entry` error | **PASS** (MySQL 8.4.3) |
| 9 | Update vehicle & owner details | Updated attributes persist cleanly | Pending live MySQL run |
| 10 | Foreign-key `ON DELETE RESTRICT` check | Deleting vehicle with history fails with FK error | Pending live MySQL run |
| 11 | Transaction `ROLLBACK` integrity | Rolled-back `INSERT` leaves 0 rows | Pending live MySQL run |
| 12 | Reporting views (`v_vacant_slots`, `v_current_occupancy`, `v_daily_revenue`) | All 3 views execute and return valid rows | Pending live MySQL run |
| 13 | Safe `DELETE` of unreferenced vehicle | Vehicle with 0 parking history deletes cleanly | Pending live MySQL run |
| 14 | `test_app.py`: API CRUD + 2-thread `park_vehicle` race | 1 thread parks, 1 fails cleanly (`FOR UPDATE SKIP LOCKED`) | Pending live MySQL run |

---

## Sample Query Outputs (Captured on MySQL 8.4.3)

### Vacant Slots Summary (Task 1)
```text
+-------------+--------------+----------------+----------------+-------------------+
| total_slots | vacant_slots | occupied_slots | reserved_slots | maintenance_slots |
+-------------+--------------+----------------+----------------+-------------------+
|          60 |           50 |              6 |              2 |                 2 |
+-------------+--------------+----------------+----------------+-------------------+

+--------+----------------------+--------------------------+-------------+--------------+
| lot_id | lot_name             | location                 | total_slots | vacant_slots |
+--------+----------------------+--------------------------+-------------+--------------+
|      1 | Central Plaza Garage | MG Road, Downtown        |          22 |           18 |
|      2 | Tech Park Basement   | Whitefield IT Corridor   |          20 |           17 |
|      3 | Airport Express Lot  | Terminal 1, Airport Road |          18 |           15 |
+--------+----------------------+--------------------------+-------------+--------------+
```

### Peak Parking Hours (Task 3 — Recursive CTE + `RANK()`)
```text
+-------------+-------------+-------------------------+--------------------------+------------+------------------+
| time_window | entry_count | avg_concurrent_vehicles | peak_concurrent_vehicles | entry_rank | concurrency_rank |
+-------------+-------------+-------------------------+--------------------------+------------+------------------+
| 09:00-09:59 |          32 |                    1.77 |                        5 |          2 |               13 |
| 10:00-10:59 |          38 |                    2.52 |                        5 |          1 |                5 |
| 17:00-17:59 |          27 |                    2.35 |                        7 |          3 |                7 |
| 18:00-18:59 |          22 |                    2.81 |                        6 |          5 |                3 |
| 19:00-19:59 |          25 |                    3.19 |                        6 |          4 |                1 |
+-------------+-------------+-------------------------+--------------------------+------------+------------------+
```

### Revenue by Payment Method (Task 10)
```text
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
| payment_method | total_transactions | paid_count | pending_count | collected_revenue | pending_revenue | share_of_collected_pct |
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
| UPI            |                110 |        107 |             3 |          12510.00 |          210.00 |                  56.94 |
| Card           |                 66 |         64 |             2 |           6060.00 |          230.00 |                  27.58 |
| Cash           |                 44 |         43 |             1 |           3400.00 |           40.00 |                  15.48 |
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
```
