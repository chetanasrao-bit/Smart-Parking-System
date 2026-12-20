-- ============================================================================
-- Smart Parking Management System - Reporting & Analytics Queries
-- ============================================================================
-- Run Order: 5 of 5 (after sample_data.sql)
-- Note: Sample outputs shown in comments are captured from running the
--       sample_data.sql dataset on MySQL 8.4.
-- ============================================================================

USE smart_parking_db;

-- ============================================================================
-- TASK 1: Find vacant slots (overall, per lot, per slot type)
-- ============================================================================

-- 1A. Overall vacant slots summary
SELECT
    COUNT(*) AS total_slots,
    SUM(CASE WHEN status = 'Vacant'      THEN 1 ELSE 0 END) AS vacant_slots,
    SUM(CASE WHEN status = 'Occupied'    THEN 1 ELSE 0 END) AS occupied_slots,
    SUM(CASE WHEN status = 'Reserved'    THEN 1 ELSE 0 END) AS reserved_slots,
    SUM(CASE WHEN status = 'Maintenance' THEN 1 ELSE 0 END) AS maintenance_slots
FROM parking_slot;

-- 1B. Vacant slots per lot
SELECT
    pl.lot_id,
    pl.lot_name,
    pl.location,
    COUNT(ps.slot_id) AS total_slots,
    SUM(CASE WHEN ps.status = 'Vacant' THEN 1 ELSE 0 END) AS vacant_slots
FROM parking_lot pl
LEFT JOIN parking_slot ps ON ps.lot_id = pl.lot_id
GROUP BY pl.lot_id, pl.lot_name, pl.location
ORDER BY pl.lot_id;

-- 1C. Vacant slots per lot and slot type (with ROLLUP subtotals)
SELECT
    COALESCE(pl.lot_name, 'ALL LOTS')  AS lot_name,
    COALESCE(ps.slot_type, 'ALL TYPES') AS slot_type,
    COUNT(*) AS vacant_count
FROM parking_slot ps
JOIN parking_lot pl ON pl.lot_id = ps.lot_id
WHERE ps.status = 'Vacant'
GROUP BY pl.lot_name, ps.slot_type WITH ROLLUP;
/* Sample Output (1A & 1B):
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
*/


-- ============================================================================
-- TASK 2: Calculate daily parking revenue (and monthly as a bonus)
-- ============================================================================

-- 2A. Daily parking revenue (most recent 15 active days via v_daily_revenue)
SELECT
    revenue_date,
    completed_sessions,
    paid_sessions,
    pending_sessions,
    total_billed,
    collected_revenue,
    pending_amount,
    avg_duration_minutes
FROM v_daily_revenue
ORDER BY revenue_date DESC
LIMIT 15;

-- 2B. Bonus: Monthly parking revenue breakdown
SELECT
    DATE_FORMAT(pr.exit_time, '%Y-%m') AS revenue_month,
    COUNT(*) AS completed_sessions,
    ROUND(SUM(pr.fee), 2) AS total_billed,
    ROUND(SUM(CASE WHEN p.payment_status = 'Paid'    THEN p.amount ELSE 0 END), 2) AS collected_revenue,
    ROUND(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 2) AS pending_amount
FROM parking_record pr
LEFT JOIN payment p ON p.record_id = pr.record_id
WHERE pr.exit_time IS NOT NULL
GROUP BY DATE_FORMAT(pr.exit_time, '%Y-%m')
ORDER BY revenue_month DESC;
/* Sample Output (2B Monthly):
+---------------+--------------------+--------------+-------------------+----------------+
| revenue_month | completed_sessions | total_billed | collected_revenue | pending_amount |
+---------------+--------------------+--------------+-------------------+----------------+
| 2026-12       |                 73 |      8620.00 |           8190.00 |         430.00 |
| 2026-11       |                147 |     13830.00 |          13780.00 |          50.00 |
+---------------+--------------------+--------------+-------------------+----------------+
*/


-- ============================================================================
-- TASK 3: Identify peak parking hours
-- Uses a recursive CTE (0..23 hours), interval-overlap concurrency across
-- active days, and RANK() window functions for entry & concurrency rankings.
-- ============================================================================
WITH RECURSIVE hours AS (
    SELECT 0 AS hour_of_day
    UNION ALL
    SELECT hour_of_day + 1
    FROM hours
    WHERE hour_of_day < 23
),
active_days AS (
    SELECT DISTINCT DATE(entry_time) AS cal_date
    FROM parking_record
),
hourly_entries AS (
    SELECT
        HOUR(entry_time) AS hour_of_day,
        COUNT(*)         AS total_entries
    FROM parking_record
    GROUP BY HOUR(entry_time)
),
hourly_concurrency AS (
    SELECT
        h.hour_of_day,
        d.cal_date,
        COUNT(pr.record_id) AS concurrent_count
    FROM hours h
    CROSS JOIN active_days d
    LEFT JOIN parking_record pr
        ON pr.entry_time < TIMESTAMP(d.cal_date, MAKETIME(h.hour_of_day, 59, 59)) + INTERVAL 1 SECOND
       AND (
           pr.exit_time IS NULL
           OR pr.exit_time >= TIMESTAMP(d.cal_date, MAKETIME(h.hour_of_day, 0, 0))
       )
    GROUP BY h.hour_of_day, d.cal_date
),
concurrency_summary AS (
    SELECT
        hour_of_day,
        ROUND(AVG(concurrent_count), 2) AS avg_concurrent_vehicles,
        MAX(concurrent_count)           AS peak_concurrent_vehicles
    FROM hourly_concurrency
    GROUP BY hour_of_day
)
SELECT
    CONCAT(LPAD(h.hour_of_day, 2, '0'), ':00-', LPAD(h.hour_of_day, 2, '0'), ':59') AS time_window,
    COALESCE(he.total_entries, 0) AS entry_count,
    cs.avg_concurrent_vehicles,
    cs.peak_concurrent_vehicles,
    RANK() OVER (ORDER BY COALESCE(he.total_entries, 0) DESC) AS entry_rank,
    RANK() OVER (ORDER BY cs.avg_concurrent_vehicles DESC)    AS concurrency_rank
FROM hours h
LEFT JOIN hourly_entries he ON he.hour_of_day = h.hour_of_day
JOIN concurrency_summary cs ON cs.hour_of_day = h.hour_of_day
ORDER BY h.hour_of_day;
/* Sample Output (Peak hours excerpt):
| time_window | entry_count | avg_concurrent_vehicles | peak_concurrent_vehicles | entry_rank | concurrency_rank |
| 09:00-09:59 |          32 |                    1.77 |                        5 |          2 |               13 |
| 10:00-10:59 |          38 |                    2.52 |                        5 |          1 |                5 |
| 17:00-17:59 |          27 |                    2.35 |                        7 |          3 |                7 |
| 18:00-18:59 |          22 |                    2.81 |                        6 |          5 |                3 |
| 19:00-19:59 |          25 |                    3.19 |                        6 |          4 |                1 |
*/


-- ============================================================================
-- TASK 4: Currently parked vehicles with running duration
-- ============================================================================
SELECT
    record_id,
    reg_number,
    vehicle_type,
    owner_name,
    lot_name,
    slot_number,
    entry_time,
    running_minutes,
    CONCAT(
        FLOOR(running_minutes / 60), 'h ',
        LPAD(MOD(running_minutes, 60), 2, '0'), 'm'
    ) AS running_duration_fmt,
    estimated_fee
FROM v_current_occupancy
ORDER BY running_minutes DESC;
/* Sample Output:
+-----------+------------+--------------+----------------+----------------------+-------------+---------------------+-----------------+----------------------+---------------+
| record_id | reg_number | vehicle_type | owner_name     | lot_name             | slot_number | entry_time          | running_minutes | running_duration_fmt | estimated_fee |
+-----------+------------+--------------+----------------+----------------------+-------------+---------------------+-----------------+----------------------+---------------+
|       226 | KA02ST1010 | Car          | Divya Krishnan | Airport Express Lot  | AE-C01      | 2026-12-10 19:54:08 |            1620 | 27h 00m              |        280.00 |
|       225 | KA05FF4019 | Truck        | Manish Tiwari  | Airport Express Lot  | AE-T01      | 2026-12-11 17:44:08 |             310 | 5h 10m               |        350.00 |
+-----------+------------+--------------+----------------+----------------------+-------------+---------------------+-----------------+----------------------+---------------+
*/


-- ============================================================================
-- TASK 5: Occupancy percentage per lot
-- ============================================================================
SELECT
    pl.lot_id,
    pl.lot_name,
    pl.total_capacity,
    SUM(CASE WHEN ps.status = 'Occupied'    THEN 1 ELSE 0 END) AS occupied,
    SUM(CASE WHEN ps.status = 'Vacant'      THEN 1 ELSE 0 END) AS vacant,
    SUM(CASE WHEN ps.status = 'Reserved'    THEN 1 ELSE 0 END) AS reserved,
    SUM(CASE WHEN ps.status = 'Maintenance' THEN 1 ELSE 0 END) AS maintenance,
    ROUND(
        100.0 * SUM(CASE WHEN ps.status = 'Occupied' THEN 1 ELSE 0 END) / pl.total_capacity,
        2
    ) AS occupancy_pct_of_capacity,
    ROUND(
        100.0 * SUM(CASE WHEN ps.status = 'Occupied' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN ps.status <> 'Maintenance' THEN 1 ELSE 0 END), 0),
        2
    ) AS occupancy_pct_operational
FROM parking_lot pl
JOIN parking_slot ps ON ps.lot_id = pl.lot_id
GROUP BY pl.lot_id, pl.lot_name, pl.total_capacity
ORDER BY occupancy_pct_of_capacity DESC;
/* Sample Output:
+--------+----------------------+----------------+----------+--------+----------+-------------+---------------------------+---------------------------+
| lot_id | lot_name             | total_capacity | occupied | vacant | reserved | maintenance | occupancy_pct_of_capacity | occupancy_pct_operational |
+--------+----------------------+----------------+----------+--------+----------+-------------+---------------------------+---------------------------+
|      3 | Airport Express Lot  |             18 |        2 |     15 |        1 |           0 |                     11.11 |                     11.11 |
|      2 | Tech Park Basement   |             20 |        2 |     17 |        0 |           1 |                     10.00 |                     10.53 |
|      1 | Central Plaza Garage |             22 |        2 |     18 |        1 |           1 |                      9.09 |                      9.52 |
+--------+----------------------+----------------+----------+--------+----------+-------------+---------------------------+---------------------------+
*/


-- ============================================================================
-- TASK 6: Average parking duration by vehicle type
-- ============================================================================
SELECT
    v.vehicle_type,
    COUNT(pr.record_id)                     AS completed_sessions,
    ROUND(AVG(pr.duration_minutes), 1)      AS avg_duration_minutes,
    ROUND(AVG(pr.duration_minutes) / 60, 2) AS avg_duration_hours,
    MIN(pr.duration_minutes)                AS min_duration_minutes,
    MAX(pr.duration_minutes)                AS max_duration_minutes,
    ROUND(AVG(pr.fee), 2)                   AS avg_fee
FROM parking_record pr
JOIN vehicle v ON v.vehicle_id = pr.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY v.vehicle_type
ORDER BY avg_duration_minutes DESC;
/* Sample Output:
+--------------+--------------------+----------------------+--------------------+----------------------+----------------------+---------+
| vehicle_type | completed_sessions | avg_duration_minutes | avg_duration_hours | min_duration_minutes | max_duration_minutes | avg_fee |
+--------------+--------------------+----------------------+--------------------+----------------------+----------------------+---------+
| Car          |                 96 |                317.8 |               5.30 |                    5 |                 2165 |  105.21 |
| Bike         |                 65 |                274.2 |               4.57 |                    5 |                 2335 |   48.77 |
| Truck        |                 22 |                172.9 |               2.88 |                    9 |                  299 |  218.18 |
| SUV          |                 37 |                169.6 |               2.83 |                   63 |                 1665 |  118.38 |
+--------------+--------------------+----------------------+--------------------+----------------------+----------------------+---------+
*/


-- ============================================================================
-- TASK 7: Top 5 frequent parkers
-- ============================================================================
SELECT
    o.owner_id,
    o.name                                  AS owner_name,
    o.phone,
    COUNT(DISTINCT v.vehicle_id)            AS vehicles_owned,
    COUNT(pr.record_id)                     AS total_visits,
    ROUND(SUM(COALESCE(pr.duration_minutes, TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()))) / 60.0, 1) AS total_hours_parked,
    ROUND(COALESCE(SUM(pr.fee), 0), 2)      AS total_fee_billed
FROM owner o
JOIN vehicle v         ON v.owner_id    = o.owner_id
JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
GROUP BY o.owner_id, o.name, o.phone
ORDER BY total_visits DESC, total_fee_billed DESC
LIMIT 5;
/* Sample Output:
+----------+---------------+------------+----------------+--------------+--------------------+------------------+
| owner_id | owner_name    | phone      | vehicles_owned | total_visits | total_hours_parked | total_fee_billed |
+----------+---------------+------------+----------------+--------------+--------------------+------------------+
|        2 | Priya Nair    | 9810100002 |              2 |           30 |              168.0 |          3510.00 |
|        4 | Ananya Iyer   | 9810100004 |              1 |           23 |               68.3 |          2670.00 |
|        5 | Vikram Patel  | 9810100005 |              1 |           23 |               93.2 |          2260.00 |
|       19 | Manish Tiwari | 9810100019 |              2 |           16 |               44.2 |          3150.00 |
|        1 | Aarav Sharma  | 9810100001 |              1 |           16 |              141.4 |          2100.00 |
+----------+---------------+------------+----------------+--------------+--------------------+------------------+
*/


-- ============================================================================
-- TASK 8: Overstay vehicles (> 24 hrs / 1440 minutes)
-- ============================================================================
SELECT
    pr.record_id,
    v.reg_number,
    v.vehicle_type,
    o.name  AS owner_name,
    o.phone AS owner_phone,
    pl.lot_name,
    ps.slot_number,
    pr.entry_time,
    pr.exit_time,
    CASE
        WHEN pr.exit_time IS NULL THEN TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW())
        ELSE pr.duration_minutes
    END AS duration_minutes,
    ROUND(
        (CASE
            WHEN pr.exit_time IS NULL THEN TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW())
            ELSE pr.duration_minutes
        END) / 60.0,
        2
    ) AS duration_hours,
    CASE
        WHEN pr.exit_time IS NULL THEN 'Active Overstay'
        ELSE 'Completed Overstay'
    END AS overstay_status,
    COALESCE(pr.fee, calculate_fee(v.vehicle_type, pr.entry_time, NOW())) AS fee_or_estimate
FROM parking_record pr
JOIN vehicle v       ON v.vehicle_id = pr.vehicle_id
JOIN owner o         ON o.owner_id   = v.owner_id
JOIN parking_slot ps ON ps.slot_id   = pr.slot_id
JOIN parking_lot pl  ON pl.lot_id    = ps.lot_id
WHERE (
    pr.exit_time IS NULL
    AND TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) > 1440
) OR (
    pr.exit_time IS NOT NULL
    AND pr.duration_minutes > 1440
)
ORDER BY duration_minutes DESC;
/* Sample Output (9 rows: 8 Completed Overstays + 1 Active Overstay):
| record_id=125 | KA04JK5006 | Bike | 2335 min (38.92h) | Completed Overstay | 200.00 |
| record_id=226 | KA02ST1010 | Car  | 1620 min (27.00h) | Active Overstay    | 280.00 |
*/


-- ============================================================================
-- TASK 9: Pending payments
-- ============================================================================
SELECT
    p.payment_id,
    pr.record_id,
    v.reg_number,
    v.vehicle_type,
    o.name  AS owner_name,
    o.phone AS owner_phone,
    pr.entry_time,
    pr.exit_time,
    pr.duration_minutes,
    p.amount        AS amount_due,
    p.payment_method,
    p.payment_status
FROM payment p
JOIN parking_record pr ON pr.record_id  = p.record_id
JOIN vehicle v         ON v.vehicle_id  = pr.vehicle_id
JOIN owner o           ON o.owner_id    = v.owner_id
WHERE p.payment_status = 'Pending'
ORDER BY pr.exit_time DESC;
/* Sample Output (6 Pending records totaling 480.00):
| payment_id=214 | KA05FF9019 | Truck | 200.00 | Card | Pending |
| payment_id=210 | KA01AB1001 | Car   |  40.00 | Cash | Pending |
| payment_id=206 | KA03CD2003 | Bike  |  40.00 | UPI  | Pending |
| payment_id=219 | KA02GH4005 | Car   | 120.00 | UPI  | Pending |
| payment_id=202 | KA05LL2024 | Bike  |  30.00 | Card | Pending |
| payment_id=217 | KA05QR2009 | Bike  |  50.00 | UPI  | Pending |
*/


-- ============================================================================
-- TASK 10: Revenue by payment method
-- ============================================================================
SELECT
    p.payment_method,
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN p.payment_status = 'Paid'    THEN 1 ELSE 0 END) AS paid_count,
    SUM(CASE WHEN p.payment_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    ROUND(SUM(CASE WHEN p.payment_status = 'Paid'    THEN p.amount ELSE 0 END), 2) AS collected_revenue,
    ROUND(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 2) AS pending_revenue,
    ROUND(
        100.0 * SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END)
        / NULLIF(SUM(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END)) OVER (), 0),
        2
    ) AS share_of_collected_pct
FROM payment p
GROUP BY p.payment_method
ORDER BY collected_revenue DESC;
/* Sample Output:
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
| payment_method | total_transactions | paid_count | pending_count | collected_revenue | pending_revenue | share_of_collected_pct |
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
| UPI            |                110 |        107 |             3 |          12510.00 |          210.00 |                  56.94 |
| Card           |                 66 |         64 |             2 |           6060.00 |          230.00 |                  27.58 |
| Cash           |                 44 |         43 |             1 |           3400.00 |           40.00 |                  15.48 |
+----------------+--------------------+------------+---------------+-------------------+-----------------+------------------------+
*/


-- ============================================================================
-- TASK 11: Data Manipulation Queries (INSERT, UPDATE, DELETE)
-- Demonstrates standard DML operations directly on owner and vehicle tables,
-- verifying each change and cleaning up the demo row at the end.
-- ============================================================================

-- 11A. INSERT: Add a new owner and register a new vehicle
INSERT INTO owner (name, phone, email, address)
VALUES ('Kiran Kumar', '9845099988', 'kiran.demo@example.com', 'Yelahanka, Bengaluru');

INSERT INTO vehicle (owner_id, reg_number, vehicle_type, make, model, color)
VALUES (LAST_INSERT_ID(), 'KA04DEMO99', 'Car', 'Tata', 'Tiago', 'Silver');

SELECT v.vehicle_id, v.reg_number, v.vehicle_type, v.color, o.name AS owner_name, o.phone
FROM vehicle v
JOIN owner o ON o.owner_id = v.owner_id
WHERE v.reg_number = 'KA04DEMO99';

-- 11B. UPDATE: Modify vehicle color and owner address
UPDATE vehicle
SET color = 'Midnight Blue'
WHERE reg_number = 'KA04DEMO99';

UPDATE owner o
JOIN vehicle v ON v.owner_id = o.owner_id
SET o.address = 'Sahakara Nagar, Bengaluru'
WHERE v.reg_number = 'KA04DEMO99';

SELECT v.reg_number, v.color, o.address
FROM vehicle v
JOIN owner o ON o.owner_id = v.owner_id
WHERE v.reg_number = 'KA04DEMO99';

-- 11C. DELETE: Remove the unreferenced demo vehicle and its owner
-- (Note: Deleting a vehicle with parking_record rows is blocked by ON DELETE RESTRICT)
DELETE FROM vehicle WHERE reg_number = 'KA04DEMO99';
DELETE FROM owner   WHERE phone = '9845099988';


-- ============================================================================
-- TASK 12: Nested Subqueries
-- ============================================================================

-- 12A. Vehicles whose total billed parking fee exceeds the average total fee per vehicle
SELECT
    v.reg_number,
    v.vehicle_type,
    o.name AS owner_name,
    COUNT(pr.record_id) AS completed_trips,
    ROUND(SUM(pr.fee), 2) AS total_fee_paid
FROM vehicle v
JOIN owner o ON o.owner_id = v.owner_id
JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY v.vehicle_id, v.reg_number, v.vehicle_type, o.name
HAVING SUM(pr.fee) > (
    SELECT AVG(vehicle_total)
    FROM (
        SELECT SUM(fee) AS vehicle_total
        FROM parking_record
        WHERE exit_time IS NOT NULL
        GROUP BY vehicle_id
    ) AS per_vehicle_totals
)
ORDER BY total_fee_paid DESC;

-- 12B. Owners who own more than one registered vehicle (IN nested subquery)
SELECT
    o.owner_id,
    o.name,
    o.phone,
    o.email
FROM owner o
WHERE o.owner_id IN (
    SELECT v.owner_id
    FROM vehicle v
    GROUP BY v.owner_id
    HAVING COUNT(*) > 1
)
ORDER BY o.owner_id;

-- 12C. Parking slots that have not been assigned to any currently active session (NOT EXISTS)
SELECT
    pl.lot_name,
    ps.slot_number,
    ps.slot_type,
    ps.status
FROM parking_slot ps
JOIN parking_lot pl ON pl.lot_id = ps.lot_id
WHERE ps.status = 'Vacant'
  AND NOT EXISTS (
      SELECT 1
      FROM parking_record pr
      WHERE pr.slot_id = ps.slot_id
        AND pr.exit_time IS NULL
  )
ORDER BY pl.lot_id, ps.slot_number
LIMIT 10;


-- ============================================================================
-- TASK 13: Aggregate Queries with GROUP BY and HAVING
-- ============================================================================

-- 13A. Frequent parkers with at least 15 visits and total billed >= 1500
SELECT
    o.owner_id,
    o.name AS owner_name,
    COUNT(pr.record_id) AS total_visits,
    ROUND(AVG(pr.duration_minutes), 1) AS avg_minutes,
    ROUND(SUM(pr.fee), 2) AS total_billed
FROM owner o
JOIN vehicle v ON v.owner_id = o.owner_id
JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY o.owner_id, o.name
HAVING COUNT(pr.record_id) >= 15
   AND SUM(pr.fee) >= 1500.00
ORDER BY total_billed DESC;

-- 13B. Lot and vehicle-type combinations generating more than 1000 in revenue
SELECT
    pl.lot_name,
    v.vehicle_type,
    COUNT(pr.record_id) AS completed_sessions,
    ROUND(SUM(pr.fee), 2) AS total_revenue,
    ROUND(AVG(pr.fee), 2) AS avg_fee
FROM parking_record pr
JOIN vehicle v       ON v.vehicle_id = pr.vehicle_id
JOIN parking_slot ps ON ps.slot_id   = pr.slot_id
JOIN parking_lot pl  ON pl.lot_id    = ps.lot_id
WHERE pr.exit_time IS NOT NULL
GROUP BY pl.lot_name, v.vehicle_type
HAVING SUM(pr.fee) > 1000.00
ORDER BY total_revenue DESC;


-- ============================================================================
-- TASK 14: Query Optimisation using Indexes and EXPLAIN
-- Verifies that MySQL uses the indexes defined in schema.sql instead of full
-- table scans for time-window filtering, slot allocation, and payment lookup.
-- ============================================================================

-- 14A. Time-range query using idx_parking_record_entry_time
EXPLAIN
SELECT record_id, vehicle_id, slot_id, entry_time, fee
FROM parking_record
WHERE entry_time >= DATE_SUB(NOW(), INTERVAL 7 DAY);

-- 14B. Slot allocation lookup using composite index idx_parking_slot_lookup
EXPLAIN
SELECT slot_id, lot_id, slot_number
FROM parking_slot
WHERE slot_type = 'Car'
  AND status = 'Vacant'
ORDER BY lot_id, slot_id
LIMIT 1;

-- 14C. Pending payment report using composite index idx_payment_status_time
EXPLAIN
SELECT payment_id, record_id, amount, payment_method
FROM payment
WHERE payment_status = 'Pending';
