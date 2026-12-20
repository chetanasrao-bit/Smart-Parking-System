-- ============================================================================
-- Smart Parking Management System - Sample Data Seed Script
-- ============================================================================
-- Populates:
--   * 4 Rate cards (Bike, Car, SUV, Truck)
--   * 3 Parking Lots (60 total slots across Bike/Car/SUV/Truck)
--   * 25 Owners & 30 Vehicles (5 owners have 2 vehicles)
--   * 220 historical completed Parking_Records over the past 30 days
--     with weekday morning (9-10 AM) & evening (5-7 PM) rush peaks,
--     weekend midday shift, grace-period exits, and >24h overstays
--   * 6 currently open Parking_Records (including 1 active >24h overstay)
--   * Payments (Paid via UPI/Card/Cash, plus 6 Pending payments)
--
-- Run Order: 4 of 5 (after views.sql)
-- ============================================================================

USE smart_parking_db;

-- Clean existing data in reverse FK order for idempotent re-runs on test DBs
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE payment;
TRUNCATE TABLE parking_record;
TRUNCATE TABLE parking_slot;
TRUNCATE TABLE parking_lot;
TRUNCATE TABLE vehicle;
TRUNCATE TABLE owner;
TRUNCATE TABLE rate;
SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- 1. RATE CARD
-- ============================================================================
INSERT INTO rate (vehicle_type, first_hour_rate, extra_hour_rate, daily_cap) VALUES
('Bike',   20.00, 10.00, 100.00),
('Car',    40.00, 20.00, 200.00),
('SUV',    60.00, 30.00, 300.00),
('Truck', 100.00, 50.00, 500.00);

-- ============================================================================
-- 2. PARKING LOTS (3 lots, 60 total capacity)
-- ============================================================================
INSERT INTO parking_lot (lot_id, lot_name, location, total_capacity) VALUES
(1, 'Central Plaza Garage', 'MG Road, Downtown',        22),
(2, 'Tech Park Basement',   'Whitefield IT Corridor',   20),
(3, 'Airport Express Lot',  'Terminal 1, Airport Road', 18);

-- ============================================================================
-- 3. PARKING SLOTS (60 slots: 15 Bike, 25 Car, 12 SUV, 8 Truck)
--    Initially Vacant; Maintenance/Reserved/Occupied updated after history load.
-- ============================================================================
INSERT INTO parking_slot (lot_id, slot_number, slot_type, status) VALUES
-- Lot 1: Central Plaza Garage (22 slots: 6 Bike, 10 Car, 4 SUV, 2 Truck)
(1, 'CP-B01', 'Bike',  'Vacant'), (1, 'CP-B02', 'Bike',  'Vacant'),
(1, 'CP-B03', 'Bike',  'Vacant'), (1, 'CP-B04', 'Bike',  'Vacant'),
(1, 'CP-B05', 'Bike',  'Vacant'), (1, 'CP-B06', 'Bike',  'Vacant'),
(1, 'CP-C01', 'Car',   'Vacant'), (1, 'CP-C02', 'Car',   'Vacant'),
(1, 'CP-C03', 'Car',   'Vacant'), (1, 'CP-C04', 'Car',   'Vacant'),
(1, 'CP-C05', 'Car',   'Vacant'), (1, 'CP-C06', 'Car',   'Vacant'),
(1, 'CP-C07', 'Car',   'Vacant'), (1, 'CP-C08', 'Car',   'Vacant'),
(1, 'CP-C09', 'Car',   'Vacant'), (1, 'CP-C10', 'Car',   'Vacant'),
(1, 'CP-S01', 'SUV',   'Vacant'), (1, 'CP-S02', 'SUV',   'Vacant'),
(1, 'CP-S03', 'SUV',   'Vacant'), (1, 'CP-S04', 'SUV',   'Vacant'),
(1, 'CP-T01', 'Truck', 'Vacant'), (1, 'CP-T02', 'Truck', 'Vacant'),

-- Lot 2: Tech Park Basement (20 slots: 6 Bike, 9 Car, 4 SUV, 1 Truck)
(2, 'TP-B01', 'Bike',  'Vacant'), (2, 'TP-B02', 'Bike',  'Vacant'),
(2, 'TP-B03', 'Bike',  'Vacant'), (2, 'TP-B04', 'Bike',  'Vacant'),
(2, 'TP-B05', 'Bike',  'Vacant'), (2, 'TP-B06', 'Bike',  'Vacant'),
(2, 'TP-C01', 'Car',   'Vacant'), (2, 'TP-C02', 'Car',   'Vacant'),
(2, 'TP-C03', 'Car',   'Vacant'), (2, 'TP-C04', 'Car',   'Vacant'),
(2, 'TP-C05', 'Car',   'Vacant'), (2, 'TP-C06', 'Car',   'Vacant'),
(2, 'TP-C07', 'Car',   'Vacant'), (2, 'TP-C08', 'Car',   'Vacant'),
(2, 'TP-C09', 'Car',   'Vacant'),
(2, 'TP-S01', 'SUV',   'Vacant'), (2, 'TP-S02', 'SUV',   'Vacant'),
(2, 'TP-S03', 'SUV',   'Vacant'), (2, 'TP-S04', 'SUV',   'Vacant'),
(2, 'TP-T01', 'Truck', 'Vacant'),

-- Lot 3: Airport Express Lot (18 slots: 3 Bike, 6 Car, 4 SUV, 5 Truck)
(3, 'AE-B01', 'Bike',  'Vacant'), (3, 'AE-B02', 'Bike',  'Vacant'),
(3, 'AE-B03', 'Bike',  'Vacant'),
(3, 'AE-C01', 'Car',   'Vacant'), (3, 'AE-C02', 'Car',   'Vacant'),
(3, 'AE-C03', 'Car',   'Vacant'), (3, 'AE-C04', 'Car',   'Vacant'),
(3, 'AE-C05', 'Car',   'Vacant'), (3, 'AE-C06', 'Car',   'Vacant'),
(3, 'AE-S01', 'SUV',   'Vacant'), (3, 'AE-S02', 'SUV',   'Vacant'),
(3, 'AE-S03', 'SUV',   'Vacant'), (3, 'AE-S04', 'SUV',   'Vacant'),
(3, 'AE-T01', 'Truck', 'Vacant'), (3, 'AE-T02', 'Truck', 'Vacant'),
(3, 'AE-T03', 'Truck', 'Vacant'), (3, 'AE-T04', 'Truck', 'Vacant'),
(3, 'AE-T05', 'Truck', 'Vacant');

-- ============================================================================
-- 4. OWNERS (25 owners)
-- ============================================================================
INSERT INTO owner (owner_id, name, phone, email, address) VALUES
( 1, 'Aarav Sharma',      '9810100001', 'aarav.sharma@example.com',      '12 Indiranagar, Bengaluru'),
( 2, 'Priya Nair',        '9810100002', 'priya.nair@example.com',        '45 Koramangala, Bengaluru'),
( 3, 'Rohan Verma',       '9810100003', 'rohan.verma@example.com',       '78 Whitefield, Bengaluru'),
( 4, 'Ananya Iyer',       '9810100004', 'ananya.iyer@example.com',       '23 Jayanagar, Bengaluru'),
( 5, 'Vikram Patel',      '9810100005', 'vikram.patel@example.com',      '89 Malleswaram, Bengaluru'),
( 6, 'Sneha Kulkarni',    '9810100006', 'sneha.kulkarni@example.com',    '34 HSR Layout, Bengaluru'),
( 7, 'Karthik Reddy',     '9810100007', 'karthik.reddy@example.com',     '56 Bellandur, Bengaluru'),
( 8, 'Meera Menon',       '9810100008', 'meera.menon@example.com',       '19 Sadashivanagar, Bengaluru'),
( 9, 'Arjun Deshmukh',    '9810100009', 'arjun.deshmukh@example.com',    '61 JP Nagar, Bengaluru'),
(10, 'Divya Krishnan',    '9810100010', 'divya.krishnan@example.com',    '14 Ulsoor, Bengaluru'),
(11, 'Siddharth Joshi',   '9810100011', 'siddharth.joshi@example.com',   '92 Banashankari, Bengaluru'),
(12, 'Neha Gupta',        '9810100012', 'neha.gupta@example.com',        '27 Marathahalli, Bengaluru'),
(13, 'Rahul Bose',        '9810100013', 'rahul.bose@example.com',        '50 Richmond Town, Bengaluru'),
(14, 'Kavya Rao',         '9810100014', 'kavya.rao@example.com',         '83 Yelahanka, Bengaluru'),
(15, 'Nikhil Malhotra',   '9810100015', 'nikhil.malhotra@example.com',   '16 Hebbal, Bengaluru'),
(16, 'Pooja Bhat',        '9810100016', 'pooja.bhat@example.com',        '71 Basavanagudi, Bengaluru'),
(17, 'Aditya Chatterjee', '9810100017', 'aditya.chatterjee@example.com', '39 Benson Town, Bengaluru'),
(18, 'Ritu Kapoor',       '9810100018', 'ritu.kapoor@example.com',       '64 Cunningham Rd, Bengaluru'),
(19, 'Manish Tiwari',     '9810100019', 'manish.tiwari@example.com',     '11 Peenya Industrial, Bengaluru'),
(20, 'Swati Hegde',       '9810100020', 'swati.hegde@example.com',       '28 Rajajinagar, Bengaluru'),
(21, 'Deepak Choudhary',  '9810100021', 'deepak.choudhary@example.com',  '95 Electronic City, Bengaluru'),
(22, 'Shreya Sen',        '9810100022', 'shreya.sen@example.com',        '42 Cooke Town, Bengaluru'),
(23, 'Gaurav Saxena',     '9810100023', 'gaurav.saxena@example.com',     '67 Frazer Town, Bengaluru'),
(24, 'Nandini Pillai',    '9810100024', 'nandini.pillai@example.com',    '18 Domlur, Bengaluru'),
(25, 'Varun Shetty',      '9810100025', 'varun.shetty@example.com',      '53 MG Road, Bengaluru');

-- ============================================================================
-- 5. VEHICLES (30 vehicles across 25 owners: 8 Bike, 12 Car, 6 SUV, 4 Truck)
-- ============================================================================
INSERT INTO vehicle (vehicle_id, owner_id, reg_number, vehicle_type, make, model, color) VALUES
-- Frequent commuter vehicles (1..6)
( 1,  1, 'KA01AB1001', 'Car',   'Hyundai',       'i20',         'White'),
( 2,  2, 'KA01AB1002', 'Car',   'Honda',         'City',        'Silver'),
( 3,  3, 'KA03CD2003', 'Bike',  'Royal Enfield', 'Classic 350', 'Black'),
( 4,  4, 'KA05EF3004', 'SUV',   'Mahindra',      'XUV700',      'Midnight Blue'),
( 5,  5, 'KA02GH4005', 'Car',   'Maruti',        'Baleno',      'Red'),
( 6,  6, 'KA04JK5006', 'Bike',  'Honda',         'Activa 6G',   'Grey'),

-- Remaining vehicles (7..30)
( 7,  7, 'KA01LM1007', 'Car',   'Tata',          'Nexon',       'Blue'),
( 8,  8, 'KA03NP1008', 'SUV',   'Toyota',        'Fortuner',    'White'),
( 9,  9, 'KA05QR2009', 'Bike',  'Yamaha',        'MT-15',       'Cyan'),
(10, 10, 'KA02ST1010', 'Car',   'Volkswagen',    'Virtus',      'Yellow'),
(11, 11, 'KA04UV1011', 'Car',   'Skoda',         'Slavia',      'Silver'),
(12, 12, 'KA01WX2012', 'Bike',  'TVS',           'Apache RTR',  'Red'),
(13, 13, 'KA03YZ3013', 'SUV',   'Hyundai',       'Tucson',      'Black'),
(14, 14, 'KA05AA1014', 'Car',   'Kia',           'Seltos',      'Grey'),
(15, 15, 'KA02BB2015', 'Bike',  'Bajaj',         'Pulsar 220',  'Blue'),
(16, 16, 'KA04CC1016', 'Car',   'Maruti',        'Swift',       'White'),
(17, 17, 'KA01DD3017', 'SUV',   'Tata',          'Safari',      'Gold'),
(18, 18, 'KA03EE1018', 'Car',   'Honda',         'Elevate',     'Orange'),
(19, 19, 'KA05FF4019', 'Truck', 'Tata',          'Prima',       'Yellow'),
(20, 20, 'KA02GG2020', 'Bike',  'Suzuki',        'Access 125',  'White'),
(21, 21, 'KA04HH4021', 'Truck', 'Ashok Leyland', 'Dost',        'White'),
(22, 22, 'KA01JJ1022', 'Car',   'MG',            'Astor',       'Red'),
(23, 23, 'KA03KK3023', 'SUV',   'Jeep',          'Compass',     'Green'),
(24, 24, 'KA05LL2024', 'Bike',  'KTM',           'Duke 250',    'Orange'),
(25, 25, 'KA02MM4025', 'Truck', 'Mahindra',      'Blazo X',     'Blue'),

-- Second vehicles for Owners 1, 2, 4, 7, 19
(26,  1, 'KA01AB9001', 'Bike',  'Ather',         '450X',        'Green'),
(27,  2, 'KA01AB9002', 'SUV',   'Kia',           'Carens',      'Grey'),
(28,  4, 'KA05EF9004', 'Car',   'Toyota',        'Glanza',      'Red'),
(29,  7, 'KA01LM9007', 'Car',   'Hyundai',       'Verna',       'Black'),
(30, 19, 'KA05FF9019', 'Truck', 'Eicher',        'Pro 2049',    'White');

-- ============================================================================
-- 6. HISTORICAL PARKING RECORDS (220 completed sessions over past 30 days)
--    Deterministic generator ensures:
--      * Weekday peaks at 09:00-10:59 and 17:00-19:59
--      * Weekend shift toward 11:00-16:59 leisure stays
--      * Grace period exits, daily-cap stays, and >24h completed overstays
--      * Slot types always match vehicle types
--      * Fees computed directly via calculate_fee()
-- ============================================================================
DROP PROCEDURE IF EXISTS sp_seed_parking_data;
DELIMITER $$

CREATE PROCEDURE sp_seed_parking_data()
BEGIN
    DECLARE v_i            INT DEFAULT 1;
    DECLARE v_days_ago     INT;
    DECLARE v_base_date    DATE;
    DECLARE v_dow          INT;
    DECLARE v_bucket       INT;
    DECLARE v_hour         INT;
    DECLARE v_minute       INT;
    DECLARE v_duration_min INT;
    DECLARE v_vehicle_id   INT;
    DECLARE v_vehicle_type ENUM('Bike', 'Car', 'SUV', 'Truck');
    DECLARE v_slot_id      INT;
    DECLARE v_slot_offset  INT;
    DECLARE v_slot_count   INT;
    DECLARE v_entry_time   DATETIME;
    DECLARE v_exit_time    DATETIME;
    DECLARE v_fee          DECIMAL(10, 2);
    DECLARE v_record_id    INT;
    DECLARE v_pay_method   ENUM('Cash', 'Card', 'UPI');
    DECLARE v_pay_status   ENUM('Paid', 'Pending');

    WHILE v_i <= 220 DO
        -- Spread across 1..30 days ago (never today's future hours)
        SET v_days_ago  = 1 + MOD(v_i * 7 + 3, 30);
        SET v_base_date = DATE_SUB(CURDATE(), INTERVAL v_days_ago DAY);
        SET v_dow       = DAYOFWEEK(v_base_date); -- 1=Sun, 7=Sat
        SET v_bucket    = MOD(v_i * 17 + v_days_ago * 5, 100);

        -- Realistic hourly distribution with weekday peaks & weekend variation
        IF v_dow IN (1, 7) THEN
            -- Weekend: lighter morning commute, heavier midday & afternoon
            IF v_bucket < 15 THEN
                SET v_hour = 9 + MOD(v_i, 2);       -- 09-10 AM (15%)
            ELSEIF v_bucket < 68 THEN
                SET v_hour = 11 + MOD(v_i, 6);      -- 11 AM - 4 PM (53%)
            ELSEIF v_bucket < 92 THEN
                SET v_hour = 17 + MOD(v_i, 3);      -- 5-7 PM (24%)
            ELSE
                SET v_hour = 20 + MOD(v_i, 2);      -- 8-9 PM (8%)
            END IF;
        ELSE
            -- Weekday: strong 9-10 AM and 5-7 PM commuter peaks
            IF v_bucket < 36 THEN
                SET v_hour = 9 + MOD(v_i, 2);       -- 09-10 AM peak (36%)
            ELSEIF v_bucket < 72 THEN
                SET v_hour = 17 + MOD(v_i, 3);      -- 5-7 PM peak (36%)
            ELSEIF v_bucket < 88 THEN
                SET v_hour = 11 + MOD(v_i, 6);      -- 11 AM - 4 PM (16%)
            ELSEIF v_bucket < 95 THEN
                SET v_hour = 7 + MOD(v_i, 2);       -- 7-8 AM early (7%)
            ELSE
                SET v_hour = 20 + MOD(v_i, 2);      -- 8-9 PM late (5%)
            END IF;
        END IF;

        SET v_minute = MOD(v_i * 11, 60);
        SET v_entry_time = TIMESTAMP(v_base_date, MAKETIME(v_hour, v_minute, 0));

        -- Skew vehicle selection so top 5 frequent parkers (vehicles 1..5) stand out
        IF MOD(v_i, 5) IN (0, 1) THEN
            SET v_vehicle_id = 1 + MOD(v_i, 6);
        ELSE
            SET v_vehicle_id = 1 + MOD(v_i * 13 + 7, 30);
        END IF;

        SELECT vehicle_type INTO v_vehicle_type
          FROM vehicle
         WHERE vehicle_id = v_vehicle_id;

        -- Pick a matching slot deterministically
        SELECT COUNT(*) INTO v_slot_count
          FROM parking_slot
         WHERE slot_type = v_vehicle_type;

        SET v_slot_offset = MOD(v_i + v_vehicle_id, v_slot_count);

        SELECT slot_id INTO v_slot_id
          FROM parking_slot
         WHERE slot_type = v_vehicle_type
         ORDER BY slot_id
         LIMIT 1 OFFSET v_slot_offset;

        -- Duration mix: grace period, regular stays, daily-cap stays, and >24h overstays
        IF MOD(v_i, 25) = 0 AND v_days_ago >= 3 THEN
            -- 8 completed overstay sessions (25 to 39 hours)
            SET v_duration_min = 1500 + MOD(v_i * 47, 840);
        ELSEIF MOD(v_i, 22) = 0 THEN
            -- 10 grace-period exits (5 to 14 minutes -> free)
            SET v_duration_min = 5 + MOD(v_i, 10);
        ELSEIF MOD(v_i, 12) = 0 THEN
            -- Long daily-cap stays (10 to 16 hours)
            SET v_duration_min = 600 + MOD(v_i * 29, 360);
        ELSEIF v_dow IN (1, 7) THEN
            -- Weekend stays (90 to 300 minutes)
            SET v_duration_min = 90 + MOD(v_i * 31, 210);
        ELSE
            -- Regular weekday stays (40 to 270 minutes)
            SET v_duration_min = 40 + MOD(v_i * 23, 230);
        END IF;

        SET v_exit_time = DATE_ADD(v_entry_time, INTERVAL v_duration_min MINUTE);

        -- Safety guard: never exceed NOW() - 10 minutes for historical completed records
        IF v_exit_time >= DATE_SUB(NOW(), INTERVAL 10 MINUTE) THEN
            SET v_entry_time = DATE_SUB(v_entry_time, INTERVAL 2 DAY);
            SET v_exit_time  = DATE_ADD(v_entry_time, INTERVAL v_duration_min MINUTE);
        END IF;

        SET v_fee = calculate_fee(v_vehicle_type, v_entry_time, v_exit_time);

        INSERT INTO parking_record (vehicle_id, slot_id, entry_time, exit_time, duration_minutes, fee)
        VALUES (v_vehicle_id, v_slot_id, v_entry_time, v_exit_time, v_duration_min, v_fee);

        SET v_record_id = LAST_INSERT_ID();

        -- Payment method mix: ~50% UPI, ~30% Card, ~20% Cash
        SET v_pay_method = CASE MOD(v_i, 10)
            WHEN 0 THEN 'Cash'
            WHEN 1 THEN 'Cash'
            WHEN 2 THEN 'Card'
            WHEN 3 THEN 'Card'
            WHEN 4 THEN 'Card'
            ELSE 'UPI'
        END;

        -- Make 6 non-zero recent sessions Pending for reporting
        IF v_fee > 0 AND v_i IN (202, 206, 210, 214, 217, 219) THEN
            SET v_pay_status = 'Pending';
            INSERT INTO payment (record_id, amount, payment_method, payment_time, payment_status)
            VALUES (v_record_id, v_fee, v_pay_method, NULL, v_pay_status);
        ELSE
            SET v_pay_status = 'Paid';
            INSERT INTO payment (record_id, amount, payment_method, payment_time, payment_status)
            VALUES (v_record_id, v_fee, v_pay_method, v_exit_time, v_pay_status);
        END IF;

        SET v_i = v_i + 1;
    END WHILE;
END$$

DELIMITER ;

CALL sp_seed_parking_data();
DROP PROCEDURE IF EXISTS sp_seed_parking_data;

-- ============================================================================
-- 7. SET MAINTENANCE & RESERVED SLOTS (after historical seeding)
-- ============================================================================
UPDATE parking_slot SET status = 'Maintenance' WHERE slot_number IN ('CP-C10', 'TP-B06');
UPDATE parking_slot SET status = 'Reserved'    WHERE slot_number IN ('CP-S04', 'AE-C06');

-- ============================================================================
-- 8. INSERT 6 CURRENTLY OPEN PARKING SESSIONS (exit_time IS NULL)
--    Trigger trg_parking_record_after_insert automatically marks slots Occupied.
--    Includes 1 active overstay (> 24 hours) for reporting.
-- ============================================================================
DROP PROCEDURE IF EXISTS sp_seed_open_session;
DELIMITER $$
CREATE PROCEDURE sp_seed_open_session(
    IN p_reg_number   VARCHAR(20),
    IN p_slot_number  VARCHAR(20),
    IN p_minutes_ago  INT
)
BEGIN
    DECLARE v_veh_id  INT;
    DECLARE v_slot_id INT;
    SELECT vehicle_id INTO v_veh_id  FROM vehicle      WHERE reg_number  = p_reg_number;
    SELECT slot_id    INTO v_slot_id FROM parking_slot WHERE slot_number = p_slot_number;
    INSERT INTO parking_record (vehicle_id, slot_id, entry_time)
    VALUES (v_veh_id, v_slot_id, DATE_SUB(NOW(), INTERVAL p_minutes_ago MINUTE));
END$$
DELIMITER ;

CALL sp_seed_open_session('KA01AB1001', 'CP-C01',  135);
CALL sp_seed_open_session('KA03CD2003', 'TP-B01',   85);
CALL sp_seed_open_session('KA01AB1002', 'TP-C01',  210);
CALL sp_seed_open_session('KA05EF3004', 'CP-S01',   45);
CALL sp_seed_open_session('KA05FF4019', 'AE-T01',  310);
-- Active overstay vehicle (> 24 hours parked in Airport Express Lot)
CALL sp_seed_open_session('KA02ST1010', 'AE-C01', 1620);

DROP PROCEDURE IF EXISTS sp_seed_open_session;
