-- ============================================================================
-- Smart Parking Management System - Views
-- ============================================================================
-- Run Order: 3 of 5 (after procedures_triggers.sql)
-- ============================================================================

USE smart_parking_db;

DROP VIEW IF EXISTS v_vacant_slots;
DROP VIEW IF EXISTS v_current_occupancy;
DROP VIEW IF EXISTS v_daily_revenue;

-- ============================================================================
-- 1. v_vacant_slots
-- Lists all currently vacant slots with lot details and applicable rate card.
-- ============================================================================
CREATE VIEW v_vacant_slots AS
SELECT
    ps.slot_id,
    pl.lot_id,
    pl.lot_name,
    pl.location,
    ps.slot_number,
    ps.slot_type,
    r.first_hour_rate,
    r.extra_hour_rate,
    r.daily_cap
FROM parking_slot ps
JOIN parking_lot pl ON pl.lot_id = ps.lot_id
JOIN rate r         ON r.vehicle_type = ps.slot_type
WHERE ps.status = 'Vacant'
ORDER BY pl.lot_id, ps.slot_type, ps.slot_number;

-- ============================================================================
-- 2. v_current_occupancy
-- Shows all vehicles currently parked (exit_time IS NULL), running duration,
-- and estimated fee accrued so far using calculate_fee().
-- ============================================================================
CREATE VIEW v_current_occupancy AS
SELECT
    pr.record_id,
    v.reg_number,
    v.vehicle_type,
    CONCAT_WS(' ', v.make, v.model) AS vehicle_model,
    o.name                          AS owner_name,
    o.phone                         AS owner_phone,
    pl.lot_name,
    ps.slot_number,
    pr.entry_time,
    TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) AS running_minutes,
    ROUND(TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) / 60.0, 2) AS running_hours,
    calculate_fee(v.vehicle_type, pr.entry_time, NOW()) AS estimated_fee
FROM parking_record pr
JOIN vehicle v       ON v.vehicle_id = pr.vehicle_id
JOIN owner o         ON o.owner_id   = v.owner_id
JOIN parking_slot ps ON ps.slot_id   = pr.slot_id
JOIN parking_lot pl  ON pl.lot_id    = ps.lot_id
WHERE pr.exit_time IS NULL
ORDER BY pr.entry_time ASC;

-- ============================================================================
-- 3. v_daily_revenue
-- Aggregates daily completed sessions, billed totals, collected vs pending
-- amounts, and average parking duration by exit date.
-- ============================================================================
CREATE VIEW v_daily_revenue AS
SELECT
    DATE(pr.exit_time) AS revenue_date,
    COUNT(*)           AS completed_sessions,
    SUM(CASE WHEN p.payment_status = 'Paid' THEN 1 ELSE 0 END)    AS paid_sessions,
    SUM(CASE WHEN p.payment_status = 'Pending' THEN 1 ELSE 0 END) AS pending_sessions,
    ROUND(SUM(pr.fee), 2) AS total_billed,
    ROUND(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END), 2)    AS collected_revenue,
    ROUND(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 2) AS pending_amount,
    ROUND(AVG(pr.duration_minutes), 1) AS avg_duration_minutes
FROM parking_record pr
LEFT JOIN payment p ON p.record_id = pr.record_id
WHERE pr.exit_time IS NOT NULL
GROUP BY DATE(pr.exit_time)
ORDER BY revenue_date DESC;
