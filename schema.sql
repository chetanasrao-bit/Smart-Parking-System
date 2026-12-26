-- ============================================================================
-- Smart Parking Management System - Database Schema (MySQL 8.0+)
-- ============================================================================
-- Design: 3NF normalized schema for time-based parking records, slot
--         allocation, rate management, and payment tracking.
-- Safe Setup: Uses CREATE DATABASE IF NOT EXISTS so existing data is NOT
--             accidentally dropped. To wipe & reset a demo database, run
--             reset_db.sql explicitly first.
-- Run Order: 1 of 5 (schema.sql -> procedures_triggers.sql -> views.sql ->
--                    sample_data.sql -> queries.sql)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS smart_parking_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE smart_parking_db;

-- ============================================================================
-- 1. OWNER TABLE
-- Stores vehicle owner contact information. Separated from Vehicle (3NF)
-- so one owner can own multiple vehicles without repeating personal details.
-- ============================================================================
CREATE TABLE owner (
    owner_id    INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    phone       VARCHAR(20)  NOT NULL,
    email       VARCHAR(120) NULL,
    address     VARCHAR(255) NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_owner_phone UNIQUE (phone),
    CONSTRAINT uq_owner_email UNIQUE (email)
) ENGINE=InnoDB;

-- ============================================================================
-- 2. RATE TABLE
-- Stores pricing rules per vehicle_type independently (3NF).
-- Prevents transitive dependency of pricing on vehicle or parking records.
-- ============================================================================
CREATE TABLE rate (
    rate_id          INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_type     ENUM('Bike', 'Car', 'SUV', 'Truck') NOT NULL,
    first_hour_rate  DECIMAL(8, 2) NOT NULL,
    extra_hour_rate  DECIMAL(8, 2) NOT NULL,
    daily_cap        DECIMAL(8, 2) NOT NULL,

    CONSTRAINT uq_rate_vehicle_type UNIQUE (vehicle_type),
    CONSTRAINT chk_rate_non_negative CHECK (
        first_hour_rate >= 0
        AND extra_hour_rate >= 0
        AND daily_cap >= first_hour_rate
    )
) ENGINE=InnoDB;

-- ============================================================================
-- 3. VEHICLE TABLE
-- Each vehicle belongs to one owner and has a unique registration number.
-- ============================================================================
CREATE TABLE vehicle (
    vehicle_id    INT AUTO_INCREMENT PRIMARY KEY,
    owner_id      INT NOT NULL,
    reg_number    VARCHAR(20) NOT NULL,
    vehicle_type  ENUM('Bike', 'Car', 'SUV', 'Truck') NOT NULL,
    make          VARCHAR(50) NULL,
    model         VARCHAR(50) NULL,
    color         VARCHAR(30) NULL,
    created_at    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_vehicle_reg_number UNIQUE (reg_number),
    CONSTRAINT fk_vehicle_owner
        FOREIGN KEY (owner_id) REFERENCES owner(owner_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    -- Ensures every registered vehicle_type has a corresponding rate card
    CONSTRAINT fk_vehicle_rate
        FOREIGN KEY (vehicle_type) REFERENCES rate(vehicle_type)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ============================================================================
-- 4. PARKING_LOT TABLE
-- Represents physical parking facilities/zones.
-- ============================================================================
CREATE TABLE parking_lot (
    lot_id          INT AUTO_INCREMENT PRIMARY KEY,
    lot_name        VARCHAR(100) NOT NULL,
    location        VARCHAR(150) NOT NULL,
    total_capacity  INT NOT NULL,

    CONSTRAINT uq_parking_lot_name UNIQUE (lot_name),
    CONSTRAINT chk_lot_capacity_positive CHECK (total_capacity > 0)
) ENGINE=InnoDB;

-- ============================================================================
-- 5. PARKING_SLOT TABLE
-- Individual parking bays within a lot, typed to match vehicle categories.
-- ============================================================================
CREATE TABLE parking_slot (
    slot_id      INT AUTO_INCREMENT PRIMARY KEY,
    lot_id       INT NOT NULL,
    slot_number  VARCHAR(20) NOT NULL,
    slot_type    ENUM('Bike', 'Car', 'SUV', 'Truck') NOT NULL,
    status       ENUM('Vacant', 'Occupied', 'Reserved', 'Maintenance')
                 NOT NULL DEFAULT 'Vacant',

    CONSTRAINT uq_lot_slot_number UNIQUE (lot_id, slot_number),
    CONSTRAINT fk_slot_lot
        FOREIGN KEY (lot_id) REFERENCES parking_lot(lot_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    -- Ensures every parking slot category matches a configured rate card
    CONSTRAINT fk_slot_rate
        FOREIGN KEY (slot_type) REFERENCES rate(vehicle_type)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ============================================================================
-- 6. PARKING_RECORD TABLE
-- Time-based parking session log.
--
-- Integrity Highlights:
--   * CHECK (exit_time > entry_time): enforces valid session interval when
--     exit_time is populated (evaluates to UNKNOWN/pass when exit_time IS NULL).
--   * Generated columns active_vehicle_id & active_slot_id:
--     MySQL UNIQUE indexes allow multiple NULLs but reject duplicate non-NULL
--     values. When exit_time IS NULL, active_vehicle_id = vehicle_id and
--     active_slot_id = slot_id, guaranteeing at the schema level that:
--       1. A vehicle cannot have two simultaneous open sessions.
--       2. A slot cannot be assigned to two simultaneous open sessions.
-- ============================================================================
CREATE TABLE parking_record (
    record_id          INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_id         INT NOT NULL,
    slot_id            INT NOT NULL,
    entry_time         DATETIME NOT NULL,
    exit_time          DATETIME NULL,
    duration_minutes   INT NULL,
    fee                DECIMAL(10, 2) NULL,

    -- Stored generated columns for active-session uniqueness enforcement
    active_vehicle_id  INT GENERATED ALWAYS AS (
                           IF(exit_time IS NULL, vehicle_id, NULL)
                       ) STORED,
    active_slot_id     INT GENERATED ALWAYS AS (
                           IF(exit_time IS NULL, slot_id, NULL)
                       ) STORED,

    CONSTRAINT uq_active_vehicle_session UNIQUE (active_vehicle_id),
    CONSTRAINT uq_active_slot_session    UNIQUE (active_slot_id),

    CONSTRAINT chk_record_exit_after_entry CHECK (exit_time > entry_time),
    CONSTRAINT chk_record_duration_non_neg CHECK (duration_minutes IS NULL OR duration_minutes >= 0),
    CONSTRAINT chk_record_fee_non_neg      CHECK (fee IS NULL OR fee >= 0),

    CONSTRAINT fk_record_vehicle
        FOREIGN KEY (vehicle_id) REFERENCES vehicle(vehicle_id)
        ON UPDATE RESTRICT
        ON DELETE RESTRICT,
    CONSTRAINT fk_record_slot
        FOREIGN KEY (slot_id) REFERENCES parking_slot(slot_id)
        ON UPDATE RESTRICT
        ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ============================================================================
-- 7. PAYMENT TABLE
-- One-to-one billing record linked to a completed Parking_Record.
-- ============================================================================
CREATE TABLE payment (
    payment_id      INT AUTO_INCREMENT PRIMARY KEY,
    record_id       INT NOT NULL,
    amount          DECIMAL(10, 2) NOT NULL,
    payment_method  ENUM('Cash', 'Card', 'UPI') NOT NULL,
    payment_time    DATETIME NULL,
    payment_status  ENUM('Paid', 'Pending') NOT NULL DEFAULT 'Paid',

    CONSTRAINT uq_payment_record UNIQUE (record_id),
    CONSTRAINT chk_payment_amount_non_neg CHECK (amount >= 0),
    CONSTRAINT fk_payment_record
        FOREIGN KEY (record_id) REFERENCES parking_record(record_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ============================================================================
-- PERFORMANCE INDEXES
-- Required indexes on time-series and foreign-key lookup columns.
-- ============================================================================
CREATE INDEX idx_parking_record_entry_time ON parking_record (entry_time);
CREATE INDEX idx_parking_record_exit_time  ON parking_record (exit_time);
CREATE INDEX idx_parking_record_vehicle_id ON parking_record (vehicle_id);
CREATE INDEX idx_parking_record_slot_id    ON parking_record (slot_id);

-- Supporting composite indexes for slot allocation & vehicle lookup
CREATE INDEX idx_parking_slot_lookup       ON parking_slot (slot_type, status, lot_id);
CREATE INDEX idx_payment_status_time       ON payment (payment_status, payment_time);
