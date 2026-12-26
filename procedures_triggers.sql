-- ============================================================================
-- Smart Parking Management System - Functions, Procedures & Triggers
-- ============================================================================
-- Run Order: 2 of 5 (after schema.sql)
-- ============================================================================

USE smart_parking_db;

DROP FUNCTION  IF EXISTS calculate_fee;
DROP PROCEDURE IF EXISTS register_vehicle;
DROP PROCEDURE IF EXISTS park_vehicle;
DROP PROCEDURE IF EXISTS park_vehicle_in_slot;
DROP PROCEDURE IF EXISTS exit_vehicle;
DROP PROCEDURE IF EXISTS exit_vehicle_status;
DROP TRIGGER   IF EXISTS trg_parking_record_before_insert;
DROP TRIGGER   IF EXISTS trg_parking_record_before_update;
DROP TRIGGER   IF EXISTS trg_parking_record_after_insert;
DROP TRIGGER   IF EXISTS trg_parking_record_after_update;
DROP TRIGGER   IF EXISTS trg_parking_record_after_delete;
DROP TRIGGER   IF EXISTS trg_parking_slot_before_insert;
DROP TRIGGER   IF EXISTS trg_parking_slot_before_update;
DROP TRIGGER   IF EXISTS trg_parking_lot_before_update;
DROP TRIGGER   IF EXISTS trg_payment_before_insert;
DROP TRIGGER   IF EXISTS trg_payment_before_update;

DELIMITER $$

-- ============================================================================
-- STORED FUNCTION: calculate_fee
-- Rules:
--   1. <= 15 minutes (900 seconds): grace period = 0.00 (free).
--   2. First hour at first_hour_rate; each additional started hour (rounded up)
--      at extra_hour_rate.
--   3. Capped at daily_cap per 24-hour block:
--        - Within first 24h: LEAST(first_hour_rate + (hours - 1) * extra_hour_rate, daily_cap)
--        - Beyond 24h: full_days * daily_cap + LEAST(rem_hours * extra_hour_rate, daily_cap)
--   4. Rates fetched dynamically from Rate table by vehicle_type.
-- ============================================================================
CREATE FUNCTION calculate_fee(
    p_vehicle_type ENUM('Bike', 'Car', 'SUV', 'Truck'),
    p_entry_time   DATETIME,
    p_exit_time    DATETIME
)
RETURNS DECIMAL(10, 2)
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_total_seconds    BIGINT;
    DECLARE v_full_days        INT;
    DECLARE v_rem_seconds      BIGINT;
    DECLARE v_rem_hours        INT;
    DECLARE v_first_hour_rate  DECIMAL(8, 2);
    DECLARE v_extra_hour_rate  DECIMAL(8, 2);
    DECLARE v_daily_cap        DECIMAL(8, 2);
    DECLARE v_raw_fee          DECIMAL(10, 2);
    DECLARE v_rem_fee          DECIMAL(10, 2);

    IF p_entry_time IS NULL OR p_exit_time IS NULL OR p_exit_time <= p_entry_time THEN
        RETURN 0.00;
    END IF;

    SET v_total_seconds = TIMESTAMPDIFF(SECOND, p_entry_time, p_exit_time);

    -- 15-minute grace period (900 seconds)
    IF v_total_seconds <= 900 THEN
        RETURN 0.00;
    END IF;

    SELECT first_hour_rate, extra_hour_rate, daily_cap
      INTO v_first_hour_rate, v_extra_hour_rate, v_daily_cap
      FROM rate
     WHERE vehicle_type = p_vehicle_type
     LIMIT 1;

    IF v_first_hour_rate IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Rate configuration missing for vehicle type.';
    END IF;

    SET v_full_days   = FLOOR(v_total_seconds / 86400);
    SET v_rem_seconds = MOD(v_total_seconds, 86400);
    SET v_rem_hours   = CEIL(v_rem_seconds / 3600.0);

    IF v_full_days = 0 THEN
        SET v_raw_fee = v_first_hour_rate + GREATEST(v_rem_hours - 1, 0) * v_extra_hour_rate;
        RETURN ROUND(LEAST(v_raw_fee, v_daily_cap), 2);
    ELSE
        IF v_rem_hours = 0 THEN
            SET v_rem_fee = 0.00;
        ELSE
            SET v_rem_fee = LEAST(v_rem_hours * v_extra_hour_rate, v_daily_cap);
        END IF;
        RETURN ROUND((v_full_days * v_daily_cap) + v_rem_fee, 2);
    END IF;
END$$

-- ============================================================================
-- STORED PROCEDURE: register_vehicle
-- Registers an owner (reusing existing owner if phone matches) and a vehicle.
-- Rejects duplicate reg_number cleanly with SQLSTATE '45000'.
-- ============================================================================
CREATE PROCEDURE register_vehicle(
    IN p_owner_name    VARCHAR(100),
    IN p_phone         VARCHAR(20),
    IN p_email         VARCHAR(120),
    IN p_address       VARCHAR(255),
    IN p_reg_number    VARCHAR(20),
    IN p_vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck'),
    IN p_make          VARCHAR(50),
    IN p_model         VARCHAR(50),
    IN p_color         VARCHAR(30)
)
BEGIN
    DECLARE v_owner_id    INT;
    DECLARE v_vehicle_id  INT;
    DECLARE v_norm_reg    VARCHAR(20);
    DECLARE v_norm_phone  VARCHAR(20);
    DECLARE v_norm_email  VARCHAR(120);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_norm_reg   = UPPER(TRIM(p_reg_number));
    SET v_norm_phone = TRIM(p_phone);
    SET v_norm_email = NULLIF(TRIM(p_email), '');

    IF TRIM(IFNULL(p_owner_name, '')) = '' OR v_norm_phone = '' OR v_norm_reg = '' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Owner name, phone, and registration number are required.';
    END IF;

    -- Prevent duplicate vehicle registration
    IF EXISTS (SELECT 1 FROM vehicle WHERE reg_number = v_norm_reg) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Duplicate registration: a vehicle with this registration number already exists.';
    END IF;

    START TRANSACTION;

    -- Reuse existing owner if phone already exists
    SELECT owner_id INTO v_owner_id
      FROM owner
     WHERE phone = v_norm_phone
     LIMIT 1;

    IF v_owner_id IS NULL THEN
        IF v_norm_email IS NOT NULL AND EXISTS (SELECT 1 FROM owner WHERE LOWER(email) = LOWER(v_norm_email)) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Duplicate email: this email address is already registered to another owner.';
        END IF;
        INSERT INTO owner (name, phone, email, address)
        VALUES (TRIM(p_owner_name), v_norm_phone, v_norm_email, NULLIF(TRIM(p_address), ''));
        SET v_owner_id = LAST_INSERT_ID();
    END IF;

    INSERT INTO vehicle (owner_id, reg_number, vehicle_type, make, model, color)
    VALUES (
        v_owner_id,
        v_norm_reg,
        p_vehicle_type,
        NULLIF(TRIM(p_make), ''),
        NULLIF(TRIM(p_model), ''),
        NULLIF(TRIM(p_color), '')
    );
    SET v_vehicle_id = LAST_INSERT_ID();

    COMMIT;

    SELECT v_owner_id      AS owner_id,
           v_vehicle_id    AS vehicle_id,
           v_norm_reg      AS reg_number,
           p_vehicle_type  AS vehicle_type,
           'Registered'    AS status;
END$$

-- ============================================================================
-- STORED PROCEDURE: park_vehicle
-- Auto-assigns the first vacant slot matching vehicle_type, creates an open
-- Parking_Record, and relies on trigger/sync to mark the slot Occupied.
-- ============================================================================
CREATE PROCEDURE park_vehicle(
    IN p_reg_number VARCHAR(20)
)
BEGIN
    DECLARE v_vehicle_id    INT;
    DECLARE v_vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_slot_id       INT;
    DECLARE v_lot_id        INT;
    DECLARE v_slot_number   VARCHAR(20);
    DECLARE v_lot_name      VARCHAR(100);
    DECLARE v_record_id     INT;
    DECLARE v_entry_time    DATETIME;
    DECLARE v_norm_reg      VARCHAR(20);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_norm_reg = UPPER(TRIM(p_reg_number));

    SELECT vehicle_id, vehicle_type
      INTO v_vehicle_id, v_vehicle_type
      FROM vehicle
     WHERE reg_number = v_norm_reg
     LIMIT 1;

    IF v_vehicle_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Vehicle not found. Please register the vehicle before parking.';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM parking_record
         WHERE vehicle_id = v_vehicle_id
           AND exit_time IS NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Double-parking blocked: vehicle already has an active parking session.';
    END IF;

    START TRANSACTION;

    -- Lock a single vacant matching slot safely under concurrent requests
    SELECT ps.slot_id, ps.lot_id, ps.slot_number, pl.lot_name
      INTO v_slot_id, v_lot_id, v_slot_number, v_lot_name
      FROM parking_slot ps
      JOIN parking_lot pl ON pl.lot_id = ps.lot_id
     WHERE ps.slot_type = v_vehicle_type
       AND ps.status = 'Vacant'
     ORDER BY ps.lot_id, ps.slot_id
     LIMIT 1
     FOR UPDATE SKIP LOCKED;

    IF v_slot_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No vacant parking slot available for this vehicle type.';
    END IF;

    SET v_entry_time = NOW();

    INSERT INTO parking_record (vehicle_id, slot_id, entry_time)
    VALUES (v_vehicle_id, v_slot_id, v_entry_time);

    SET v_record_id = LAST_INSERT_ID();

    COMMIT;

    SELECT v_record_id    AS record_id,
           v_norm_reg     AS reg_number,
           v_vehicle_type AS vehicle_type,
           v_lot_name     AS lot_name,
           v_slot_number  AS slot_number,
           v_entry_time   AS entry_time,
           'Occupied'     AS slot_status;
END$$

-- ============================================================================
-- STORED PROCEDURE: park_vehicle_in_slot
-- Allows a logged-in driver to choose a specific vacant slot matching their
-- vehicle type, locked safely with FOR UPDATE SKIP LOCKED.
-- ============================================================================
CREATE PROCEDURE park_vehicle_in_slot(
    IN p_reg_number VARCHAR(20),
    IN p_slot_id    INT
)
BEGIN
    DECLARE v_vehicle_id    INT;
    DECLARE v_vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_slot_id       INT;
    DECLARE v_slot_type     ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_slot_status   ENUM('Vacant', 'Occupied', 'Reserved', 'Maintenance');
    DECLARE v_slot_number   VARCHAR(20);
    DECLARE v_lot_name      VARCHAR(100);
    DECLARE v_record_id     INT;
    DECLARE v_entry_time    DATETIME;
    DECLARE v_norm_reg      VARCHAR(20);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_norm_reg = UPPER(TRIM(p_reg_number));

    SELECT vehicle_id, vehicle_type
      INTO v_vehicle_id, v_vehicle_type
      FROM vehicle
     WHERE reg_number = v_norm_reg
     LIMIT 1;

    IF v_vehicle_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Vehicle not found. Please register the vehicle before parking.';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM parking_record
         WHERE vehicle_id = v_vehicle_id
           AND exit_time IS NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Double-parking blocked: vehicle already has an active parking session.';
    END IF;

    START TRANSACTION;

    SELECT ps.slot_id, ps.slot_type, ps.status, ps.slot_number, pl.lot_name
      INTO v_slot_id, v_slot_type, v_slot_status, v_slot_number, v_lot_name
      FROM parking_slot ps
      JOIN parking_lot pl ON pl.lot_id = ps.lot_id
     WHERE ps.slot_id = p_slot_id
     LIMIT 1
     FOR UPDATE SKIP LOCKED;

    IF v_slot_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Selected parking slot is unavailable or currently locked.';
    END IF;

    IF v_slot_status <> 'Vacant' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Selected parking slot is not vacant.';
    END IF;

    IF v_slot_type <> v_vehicle_type THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Selected slot type does not match your vehicle type.';
    END IF;

    SET v_entry_time = NOW();

    INSERT INTO parking_record (vehicle_id, slot_id, entry_time)
    VALUES (v_vehicle_id, v_slot_id, v_entry_time);

    SET v_record_id = LAST_INSERT_ID();

    COMMIT;

    SELECT v_record_id    AS record_id,
           v_norm_reg     AS reg_number,
           v_vehicle_type AS vehicle_type,
           v_lot_name     AS lot_name,
           v_slot_number  AS slot_number,
           v_entry_time   AS entry_time,
           'Occupied'     AS slot_status;
END$$

-- ============================================================================
-- STORED PROCEDURE: exit_vehicle
-- Closes the active session, computes duration & fee via calculate_fee(),
-- inserts the Payment record, and frees the slot (via trigger).
-- ============================================================================
CREATE PROCEDURE exit_vehicle(
    IN p_reg_number      VARCHAR(20),
    IN p_payment_method  ENUM('Cash', 'Card', 'UPI')
)
BEGIN
    DECLARE v_vehicle_id      INT;
    DECLARE v_vehicle_type    ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_record_id       INT;
    DECLARE v_slot_id         INT;
    DECLARE v_entry_time      DATETIME;
    DECLARE v_exit_time       DATETIME;
    DECLARE v_duration_min    INT;
    DECLARE v_fee             DECIMAL(10, 2);
    DECLARE v_norm_reg        VARCHAR(20);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_norm_reg = UPPER(TRIM(p_reg_number));

    SELECT vehicle_id, vehicle_type
      INTO v_vehicle_id, v_vehicle_type
      FROM vehicle
     WHERE reg_number = v_norm_reg
     LIMIT 1;

    IF v_vehicle_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Vehicle not found.';
    END IF;

    START TRANSACTION;

    SELECT record_id, slot_id, entry_time
      INTO v_record_id, v_slot_id, v_entry_time
      FROM parking_record
     WHERE vehicle_id = v_vehicle_id
       AND exit_time IS NULL
     LIMIT 1
     FOR UPDATE;

    IF v_record_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No active parking session found for this vehicle.';
    END IF;

    SET v_exit_time    = NOW();
    SET v_duration_min = TIMESTAMPDIFF(MINUTE, v_entry_time, v_exit_time);
    SET v_fee          = calculate_fee(v_vehicle_type, v_entry_time, v_exit_time);

    UPDATE parking_record
       SET exit_time        = v_exit_time,
           duration_minutes = v_duration_min,
           fee              = v_fee
     WHERE record_id = v_record_id;

    INSERT INTO payment (record_id, amount, payment_method, payment_time, payment_status)
    VALUES (v_record_id, v_fee, p_payment_method, v_exit_time, 'Paid');

    COMMIT;

    SELECT v_record_id     AS record_id,
           v_norm_reg      AS reg_number,
           v_slot_id       AS slot_id,
           v_entry_time    AS entry_time,
           v_exit_time     AS exit_time,
           v_duration_min  AS duration_minutes,
           v_fee           AS fee,
           p_payment_method AS payment_method,
           'Paid'          AS payment_status;
END$$

-- ============================================================================
-- STORED PROCEDURE: exit_vehicle_status
-- Used by the Worker to close a session as either Paid or Pending (unpaid).
-- ============================================================================
CREATE PROCEDURE exit_vehicle_status(
    IN p_reg_number      VARCHAR(20),
    IN p_payment_method  ENUM('Cash', 'Card', 'UPI'),
    IN p_payment_status  ENUM('Paid', 'Pending')
)
BEGIN
    DECLARE v_vehicle_id      INT;
    DECLARE v_vehicle_type    ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_record_id       INT;
    DECLARE v_slot_id         INT;
    DECLARE v_entry_time      DATETIME;
    DECLARE v_exit_time       DATETIME;
    DECLARE v_duration_min    INT;
    DECLARE v_fee             DECIMAL(10, 2);
    DECLARE v_norm_reg        VARCHAR(20);
    DECLARE v_pay_time        DATETIME;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_norm_reg = UPPER(TRIM(p_reg_number));

    SELECT vehicle_id, vehicle_type
      INTO v_vehicle_id, v_vehicle_type
      FROM vehicle
     WHERE reg_number = v_norm_reg
     LIMIT 1;

    IF v_vehicle_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Vehicle not found.';
    END IF;

    START TRANSACTION;

    SELECT record_id, slot_id, entry_time
      INTO v_record_id, v_slot_id, v_entry_time
      FROM parking_record
     WHERE vehicle_id = v_vehicle_id
       AND exit_time IS NULL
     LIMIT 1
     FOR UPDATE;

    IF v_record_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No active parking session found for this vehicle.';
    END IF;

    SET v_exit_time    = NOW();
    SET v_duration_min = TIMESTAMPDIFF(MINUTE, v_entry_time, v_exit_time);
    SET v_fee          = calculate_fee(v_vehicle_type, v_entry_time, v_exit_time);
    SET v_pay_time     = IF(p_payment_status = 'Paid', v_exit_time, NULL);

    UPDATE parking_record
       SET exit_time        = v_exit_time,
           duration_minutes = v_duration_min,
           fee              = v_fee
     WHERE record_id = v_record_id;

    INSERT INTO payment (record_id, amount, payment_method, payment_time, payment_status)
    VALUES (v_record_id, v_fee, p_payment_method, v_pay_time, p_payment_status);

    COMMIT;

    SELECT v_record_id      AS record_id,
           v_norm_reg       AS reg_number,
           v_slot_id        AS slot_id,
           v_entry_time     AS entry_time,
           v_exit_time      AS exit_time,
           v_duration_min   AS duration_minutes,
           v_fee            AS fee,
           p_payment_method AS payment_method,
           p_payment_status AS payment_status;
END$$

-- ============================================================================
-- TRIGGERS: Keep slot status synchronized & enforce business rules
-- ============================================================================

-- 1. BEFORE INSERT: Block Maintenance/Reserved/Occupied slots, type mismatches,
--    and duplicate open sessions even for direct SQL INSERTs.
CREATE TRIGGER trg_parking_record_before_insert
BEFORE INSERT ON parking_record
FOR EACH ROW
BEGIN
    DECLARE v_slot_status   ENUM('Vacant', 'Occupied', 'Reserved', 'Maintenance');
    DECLARE v_slot_type     ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck');

    SELECT status, slot_type
      INTO v_slot_status, v_slot_type
      FROM parking_slot
     WHERE slot_id = NEW.slot_id;

    SELECT vehicle_type
      INTO v_vehicle_type
      FROM vehicle
     WHERE vehicle_id = NEW.vehicle_id;

    IF v_slot_status = 'Maintenance' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot park: selected slot is under Maintenance.';
    END IF;

    IF v_slot_status = 'Reserved' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot park: selected slot is Reserved.';
    END IF;

    IF NEW.exit_time IS NULL AND v_slot_status = 'Occupied' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot park: selected slot is already Occupied.';
    END IF;

    IF v_vehicle_type <> v_slot_type THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Vehicle type does not match parking slot type.';
    END IF;
END$$

-- 2. AFTER INSERT: Mark slot Occupied when an open session is created.
CREATE TRIGGER trg_parking_record_after_insert
AFTER INSERT ON parking_record
FOR EACH ROW
BEGIN
    IF NEW.exit_time IS NULL THEN
        UPDATE parking_slot
           SET status = 'Occupied'
         WHERE slot_id = NEW.slot_id;
    END IF;
END$$

-- 3. AFTER UPDATE: Free slot when an open session is closed (exit_time set).
CREATE TRIGGER trg_parking_record_after_update
AFTER UPDATE ON parking_record
FOR EACH ROW
BEGIN
    IF OLD.exit_time IS NULL AND NEW.exit_time IS NOT NULL THEN
        UPDATE parking_slot
           SET status = 'Vacant'
         WHERE slot_id = NEW.slot_id
           AND status = 'Occupied';
    ELSEIF OLD.slot_id <> NEW.slot_id AND NEW.exit_time IS NULL THEN
        UPDATE parking_slot
           SET status = 'Vacant'
         WHERE slot_id = OLD.slot_id
           AND status = 'Occupied';
        UPDATE parking_slot
           SET status = 'Occupied'
         WHERE slot_id = NEW.slot_id;
    END IF;
END$$

-- 4. AFTER DELETE: Ensure slot returns to Vacant if an open record is removed.
CREATE TRIGGER trg_parking_record_after_delete
AFTER DELETE ON parking_record
FOR EACH ROW
BEGIN
    IF OLD.exit_time IS NULL THEN
        UPDATE parking_slot
           SET status = 'Vacant'
         WHERE slot_id = OLD.slot_id
           AND status = 'Occupied';
    END IF;
END$$

-- 5. BEFORE UPDATE on parking_record: Validate slot reassignment on active sessions.
CREATE TRIGGER trg_parking_record_before_update
BEFORE UPDATE ON parking_record
FOR EACH ROW
BEGIN
    DECLARE v_slot_status   ENUM('Vacant', 'Occupied', 'Reserved', 'Maintenance');
    DECLARE v_slot_type     ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck');

    IF NEW.slot_id <> OLD.slot_id AND NEW.exit_time IS NULL THEN
        SELECT status, slot_type
          INTO v_slot_status, v_slot_type
          FROM parking_slot
         WHERE slot_id = NEW.slot_id;

        SELECT vehicle_type
          INTO v_vehicle_type
          FROM vehicle
         WHERE vehicle_id = NEW.vehicle_id;

        IF v_slot_status <> 'Vacant' THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Cannot reassign: target slot is not Vacant.';
        END IF;

        IF v_vehicle_type <> v_slot_type THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Cannot reassign: vehicle type does not match target slot type.';
        END IF;
    END IF;
END$$

-- 6. BEFORE INSERT on parking_slot: Enforce parking_lot.total_capacity.
CREATE TRIGGER trg_parking_slot_before_insert
BEFORE INSERT ON parking_slot
FOR EACH ROW
BEGIN
    DECLARE v_capacity       INT;
    DECLARE v_current_slots  INT;

    SELECT total_capacity INTO v_capacity
      FROM parking_lot
     WHERE lot_id = NEW.lot_id;

    SELECT COUNT(*) INTO v_current_slots
      FROM parking_slot
     WHERE lot_id = NEW.lot_id;

    IF v_current_slots >= v_capacity THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Capacity exceeded: cannot add more slots than parking_lot.total_capacity.';
    END IF;
END$$

-- 7. BEFORE UPDATE on parking_slot: Block freeing/maintenance on an occupied bay.
CREATE TRIGGER trg_parking_slot_before_update
BEFORE UPDATE ON parking_slot
FOR EACH ROW
BEGIN
    IF OLD.status = 'Occupied' AND NEW.status <> 'Occupied' THEN
        IF EXISTS (
            SELECT 1
              FROM parking_record
             WHERE slot_id = NEW.slot_id
               AND exit_time IS NULL
        ) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Cannot change status: this slot currently has an active parked vehicle.';
        END IF;
    END IF;
END$$

-- 8. BEFORE UPDATE on parking_lot: Block shrinking capacity below existing slot count.
CREATE TRIGGER trg_parking_lot_before_update
BEFORE UPDATE ON parking_lot
FOR EACH ROW
BEGIN
    DECLARE v_current_slots INT;

    SELECT COUNT(*) INTO v_current_slots
      FROM parking_slot
     WHERE lot_id = NEW.lot_id;

    IF NEW.total_capacity < v_current_slots THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot reduce total_capacity below the existing number of parking slots.';
    END IF;
END$$

-- 9. BEFORE INSERT on payment: Enforce completed session, matching fee, and paid timestamp.
CREATE TRIGGER trg_payment_before_insert
BEFORE INSERT ON payment
FOR EACH ROW
BEGIN
    DECLARE v_exit_time DATETIME;
    DECLARE v_fee       DECIMAL(10, 2);

    SELECT exit_time, fee
      INTO v_exit_time, v_fee
      FROM parking_record
     WHERE record_id = NEW.record_id;

    IF v_exit_time IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot record payment: parking session is not yet completed.';
    END IF;

    IF v_fee IS NOT NULL AND NEW.amount <> v_fee THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Payment amount must match the parking record fee.';
    END IF;

    IF NEW.payment_status = 'Paid' AND NEW.payment_time IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Payment time is required when payment_status is Paid.';
    END IF;
END$$

-- 10. BEFORE UPDATE on payment: Prevent Paid -> Pending rollback and mismatched amount.
CREATE TRIGGER trg_payment_before_update
BEFORE UPDATE ON payment
FOR EACH ROW
BEGIN
    DECLARE v_fee DECIMAL(10, 2);

    IF OLD.payment_status = 'Paid' AND NEW.payment_status = 'Pending' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot revert a Paid payment back to Pending.';
    END IF;

    SELECT fee INTO v_fee
      FROM parking_record
     WHERE record_id = NEW.record_id;

    IF v_fee IS NOT NULL AND NEW.amount <> v_fee THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Payment amount must match the parking record fee.';
    END IF;

    IF NEW.payment_status = 'Paid' AND NEW.payment_time IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Payment time is required when payment_status is Paid.';
    END IF;
END$$

DELIMITER ;
