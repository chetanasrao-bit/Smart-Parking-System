-- ============================================================================
-- Smart Parking Management System - Explicit Database Reset Script
-- ============================================================================
-- WARNING: This script DELETES all existing data in smart_parking_db.
-- Run this ONLY when you want a completely fresh demonstration database,
-- then run: schema.sql -> procedures_triggers.sql -> views.sql -> sample_data.sql
-- ============================================================================

DROP DATABASE IF EXISTS smart_parking_db;
CREATE DATABASE smart_parking_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
