-- ============================================================================
-- Smart Parking Management System - Automated Test Scenarios
-- ============================================================================
-- Tests all required functional & integrity scenarios cleanly top-to-bottom:
--   1. Normal park & exit (register -> park -> exit -> slot freed + payment)
--   2. Grace-period exit (<= 15 min -> fee = 0.00)
--   3. Overnight stay hitting daily cap (16h -> daily_cap; 30h -> cap + extra)
--   4. No vacant slot available (all Truck slots exhausted -> error raised)
--   5. Duplicate registration (existing reg_number -> error raised)
--   6. Double-parking attempt (park same vehicle twice -> error raised)
--   7. Maintenance slot protection (trigger blocks insert on Maintenance slot)
--   8. Schema-level CHECK constraint (exit_time <= entry_time -> rejected)
--   9. Vehicle & owner UPDATE operation persists cleanly
--  10. Foreign-key ON DELETE RESTRICT blocks deleting vehicle with history
--  11. Transaction ROLLBACK leaves database unchanged
--  12. Reporting views (v_vacant_slots, v_current_occupancy, v_daily_revenue)
--  13. Safe DELETE succeeds for an unreferenced vehicle (0 parking history)
--
-- Leaves the seeded database clean after running.
-- ============================================================================

USE smart_parking_db;

DROP PROCEDURE IF EXISTS sp_run_test_suite;
DELIMITER $$

CREATE PROCEDURE sp_run_test_suite()
BEGIN
    DECLARE v_err_msg        TEXT DEFAULT '';
    DECLARE v_caught         TINYINT DEFAULT 0;
    DECLARE v_test_veh_id    INT;
    DECLARE v_test_owner_id  INT;
    DECLARE v_slot_status    VARCHAR(20);
    DECLARE v_fee_grace      DECIMAL(10, 2);
    DECLARE v_fee_16h        DECIMAL(10, 2);
    DECLARE v_fee_30h        DECIMAL(10, 2);
    DECLARE v_maint_slot_id  INT;
    DECLARE v_vacant_slot_id INT;
    DECLARE v_rec_id         INT;
    DECLARE v_updated_color  VARCHAR(30);
    DECLARE v_rollback_cnt   INT;
    DECLARE v_views_ok       INT DEFAULT 0;
    DECLARE v_temp_veh_id    INT;
    DECLARE v_temp_owner_id  INT;
    DECLARE v_del_remaining  INT;

    CREATE TEMPORARY TABLE IF NOT EXISTS tmp_test_results (
        test_no      INT PRIMARY KEY,
        scenario     VARCHAR(80),
        expected     VARCHAR(80),
        actual       VARCHAR(160),
        result       VARCHAR(10)
    );
    TRUNCATE TABLE tmp_test_results;

    -- ------------------------------------------------------------------------
    -- TEST 1: Normal Register -> Park -> Paid Exit (2.5 hours Car = 80.00)
    -- ------------------------------------------------------------------------
    CALL register_vehicle(
        'Test Driver', '9999900001', 'test.driver@example.com', '10 Test Lane',
        'KA99TEST01', 'Car', 'Tata', 'Altroz', 'Blue'
    );
    SELECT vehicle_id, owner_id INTO v_test_veh_id, v_test_owner_id
      FROM vehicle WHERE reg_number = 'KA99TEST01';

    CALL park_vehicle('KA99TEST01');
    -- Backdate entry_time by 150 minutes (2.5h -> 3 started hours: 40 + 2*20 = 80.00)
    UPDATE parking_record
       SET entry_time = DATE_SUB(NOW(), INTERVAL 150 MINUTE)
     WHERE vehicle_id = v_test_veh_id AND exit_time IS NULL;

    CALL exit_vehicle('KA99TEST01', 'UPI');

    SELECT ps.status, pr.record_id
      INTO v_slot_status, v_rec_id
      FROM parking_record pr
      JOIN parking_slot ps ON ps.slot_id = pr.slot_id
     WHERE pr.vehicle_id = v_test_veh_id
     ORDER BY pr.record_id DESC LIMIT 1;

    INSERT INTO tmp_test_results VALUES (
        1,
        'Normal Register -> Park -> Exit (2.5h Car)',
        'Slot Vacant, fee=80.00, Paid',
        CONCAT('slot_status=', v_slot_status, ', fee=', (SELECT fee FROM parking_record WHERE record_id = v_rec_id)),
        IF(
            v_slot_status = 'Vacant'
            AND EXISTS(SELECT 1 FROM parking_record WHERE record_id = v_rec_id AND fee = 80.00)
            AND EXISTS(SELECT 1 FROM payment WHERE record_id = v_rec_id AND amount = 80.00 AND payment_status = 'Paid'),
            'PASS', 'FAIL'
        )
    );

    -- ------------------------------------------------------------------------
    -- TEST 2: Grace-period exit (<= 15 minutes -> fee = 0.00)
    -- ------------------------------------------------------------------------
    CALL park_vehicle('KA99TEST01');
    -- Backdate entry_time by 12 minutes so exit_vehicle calculates 12-min stay
    UPDATE parking_record
       SET entry_time = DATE_SUB(NOW(), INTERVAL 12 MINUTE)
     WHERE vehicle_id = v_test_veh_id AND exit_time IS NULL;

    CALL exit_vehicle('KA99TEST01', 'Cash');
    SELECT fee INTO v_fee_grace
      FROM parking_record
     WHERE vehicle_id = v_test_veh_id
     ORDER BY record_id DESC LIMIT 1;

    INSERT INTO tmp_test_results VALUES (
        2,
        'Grace-period exit (12 minutes)',
        'fee = 0.00',
        CONCAT('fee=', v_fee_grace),
        IF(v_fee_grace = 0.00, 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 3: Overnight stay hitting daily cap (16h Car = 200; 30h Car = 320)
    -- ------------------------------------------------------------------------
    SET v_fee_16h = calculate_fee('Car', '2026-11-01 20:00:00', '2026-11-02 12:00:00'); -- 16h -> capped at 200.00
    SET v_fee_30h = calculate_fee('Car', '2026-11-01 08:00:00', '2026-11-02 14:00:00'); -- 24h (200) + 6h*20 (120) = 320.00

    INSERT INTO tmp_test_results VALUES (
        3,
        'Overnight daily cap (16h & 30h Car)',
        '16h=200.00, 30h=320.00',
        CONCAT('16h=', v_fee_16h, ', 30h=', v_fee_30h),
        IF(v_fee_16h = 200.00 AND v_fee_30h = 320.00, 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 4: No vacant slot available (temporarily mark all Truck slots Occupied)
    -- ------------------------------------------------------------------------
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        -- Temporarily set vacant Truck slots to Reserved inside test, then restore
        CREATE TEMPORARY TABLE tmp_saved_truck_slots AS
        SELECT slot_id, status FROM parking_slot WHERE slot_type = 'Truck' AND status = 'Vacant';

        UPDATE parking_slot SET status = 'Reserved' WHERE slot_type = 'Truck' AND status = 'Vacant';

        SET v_caught = 0;
        SET v_err_msg = '';
        CALL park_vehicle('KA04HH4021'); -- Truck with no vacant slot

        -- Restore Truck slots immediately
        UPDATE parking_slot ps
        JOIN tmp_saved_truck_slots t ON t.slot_id = ps.slot_id
           SET ps.status = t.status;
        DROP TEMPORARY TABLE IF EXISTS tmp_saved_truck_slots;
    END;

    INSERT INTO tmp_test_results VALUES (
        4,
        'No vacant slot available (Truck)',
        'Error: No vacant parking slot',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%No vacant parking slot%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 5: Duplicate vehicle registration
    -- ------------------------------------------------------------------------
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        SET v_caught = 0;
        SET v_err_msg = '';
        CALL register_vehicle(
            'Another Person', '9999900002', 'dup@example.com', '20 Dup St',
            'KA99TEST01', 'Car', 'Tata', 'Altroz', 'Red'
        );
    END;

    INSERT INTO tmp_test_results VALUES (
        5,
        'Duplicate vehicle registration',
        'Error: Duplicate registration',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%Duplicate registration%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 6: Double-parking attempt (already parked vehicle)
    -- ------------------------------------------------------------------------
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        SET v_caught = 0;
        SET v_err_msg = '';
        -- KA01AB1001 already has an open session in sample_data.sql
        CALL park_vehicle('KA01AB1001');
    END;

    INSERT INTO tmp_test_results VALUES (
        6,
        'Double-parking attempt (KA01AB1001)',
        'Error: Double-parking blocked',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%Double-parking blocked%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 7: Trigger blocks direct INSERT into a Maintenance slot
    -- ------------------------------------------------------------------------
    SELECT slot_id INTO v_maint_slot_id
      FROM parking_slot
     WHERE status = 'Maintenance' AND slot_type = 'Car'
     LIMIT 1;

    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        SET v_caught = 0;
        SET v_err_msg = '';
        INSERT INTO parking_record (vehicle_id, slot_id, entry_time)
        VALUES (v_test_veh_id, v_maint_slot_id, NOW());
    END;

    INSERT INTO tmp_test_results VALUES (
        7,
        'Block parking in Maintenance slot',
        'Error: slot is under Maintenance',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%Maintenance%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 8: CHECK constraint rejects exit_time <= entry_time
    -- ------------------------------------------------------------------------
    SELECT slot_id INTO v_vacant_slot_id
      FROM parking_slot
     WHERE status = 'Vacant' AND slot_type = 'Car'
     LIMIT 1;

    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        SET v_caught = 0;
        SET v_err_msg = '';
        INSERT INTO parking_record (vehicle_id, slot_id, entry_time, exit_time, duration_minutes, fee)
        VALUES (v_test_veh_id, v_vacant_slot_id, '2026-11-10 12:00:00', '2026-11-10 11:00:00', 0, 0.00);
    END;

    INSERT INTO tmp_test_results VALUES (
        8,
        'CHECK constraint (exit_time > entry_time)',
        'Constraint violation error',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%chk_record_exit_after_entry%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 9: Vehicle & Owner UPDATE persists cleanly
    -- ------------------------------------------------------------------------
    UPDATE vehicle
       SET color = 'Crimson Red'
     WHERE vehicle_id = v_test_veh_id;

    UPDATE owner
       SET address = '99 Updated Avenue, Bengaluru'
     WHERE owner_id = v_test_owner_id;

    SELECT color INTO v_updated_color
      FROM vehicle
     WHERE vehicle_id = v_test_veh_id;

    INSERT INTO tmp_test_results VALUES (
        9,
        'Update vehicle & owner details',
        'color = Crimson Red',
        CONCAT('color=', IFNULL(v_updated_color, 'NULL')),
        IF(v_updated_color = 'Crimson Red', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 10: Foreign-key ON DELETE RESTRICT blocks deleting vehicle with history
    -- ------------------------------------------------------------------------
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_err_msg = MESSAGE_TEXT;
            SET v_caught = 1;
        END;

        SET v_caught = 0;
        SET v_err_msg = '';
        DELETE FROM vehicle WHERE vehicle_id = v_test_veh_id;
    END;

    INSERT INTO tmp_test_results VALUES (
        10,
        'FK ON DELETE RESTRICT blocks vehicle delete',
        'Error: foreign key constraint fails',
        LEFT(v_err_msg, 150),
        IF(v_caught = 1 AND v_err_msg LIKE '%foreign key constraint%', 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 11: Transaction ROLLBACK leaves database unchanged
    -- ------------------------------------------------------------------------
    START TRANSACTION;
    INSERT INTO owner (name, phone, email, address)
    VALUES ('Rollback Temp', '9999900099', 'rollback@example.com', 'Temp St');
    ROLLBACK;

    SELECT COUNT(*) INTO v_rollback_cnt
      FROM owner
     WHERE phone = '9999900099';

    INSERT INTO tmp_test_results VALUES (
        11,
        'Transaction ROLLBACK discards temp insert',
        'count = 0 after ROLLBACK',
        CONCAT('count=', v_rollback_cnt),
        IF(v_rollback_cnt = 0, 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 12: Reporting views return valid rows
    -- ------------------------------------------------------------------------
    IF (SELECT COUNT(*) FROM v_vacant_slots) > 0
       AND (SELECT COUNT(*) FROM v_current_occupancy) > 0
       AND (SELECT COUNT(*) FROM v_daily_revenue) > 0 THEN
        SET v_views_ok = 1;
    END IF;

    INSERT INTO tmp_test_results VALUES (
        12,
        'Reporting views return valid data',
        'All 3 views non-empty',
        CONCAT('views_ok=', v_views_ok),
        IF(v_views_ok = 1, 'PASS', 'FAIL')
    );

    -- ------------------------------------------------------------------------
    -- TEST 13: Safe DELETE succeeds when vehicle has 0 parking records
    -- ------------------------------------------------------------------------
    CALL register_vehicle(
        'Temp Owner', '9999900088', 'temp.del@example.com', 'Temp Rd',
        'KA99TEMP02', 'Bike', 'Honda', 'Shine', 'Black'
    );
    SELECT vehicle_id, owner_id INTO v_temp_veh_id, v_temp_owner_id
      FROM vehicle WHERE reg_number = 'KA99TEMP02';

    DELETE FROM vehicle WHERE vehicle_id = v_temp_veh_id;
    DELETE FROM owner   WHERE owner_id   = v_temp_owner_id;

    SELECT COUNT(*) INTO v_del_remaining
      FROM vehicle WHERE reg_number = 'KA99TEMP02';

    INSERT INTO tmp_test_results VALUES (
        13,
        'Safe DELETE of unreferenced vehicle',
        'remaining = 0',
        CONCAT('remaining=', v_del_remaining),
        IF(v_del_remaining = 0, 'PASS', 'FAIL')
    );

    -- Print full test results
    SELECT test_no, scenario, expected, actual, result
      FROM tmp_test_results
     ORDER BY test_no;

    -- Clean up synthetic test records/vehicle/owner so sample dataset stays pristine
    DELETE p FROM payment p
    JOIN parking_record pr ON pr.record_id = p.record_id
    WHERE pr.vehicle_id = v_test_veh_id;

    DELETE FROM parking_record WHERE vehicle_id = v_test_veh_id;
    DELETE FROM vehicle        WHERE vehicle_id = v_test_veh_id;
    DELETE FROM owner          WHERE owner_id   = v_test_owner_id;
    DROP TEMPORARY TABLE IF EXISTS tmp_test_results;
END$$

DELIMITER ;

CALL sp_run_test_suite();
DROP PROCEDURE IF EXISTS sp_run_test_suite;
