"""
Smart Parking Management System - Web Server & REST API
Connects dashboard.html to MySQL 8 using mysql-connector-python.

Security & Integrity Notes (Academic Demonstration):
  - Worker password is verified using salted PBKDF2-HMAC-SHA256 (override via
    WORKER_USERNAME / WORKER_PASSWORD env vars).
  - Driver login uses phone/email + registration number for demo simplicity;
    this is NOT production authentication (no OTP/password/HTTPS).
  - Sessions expire automatically after 8 hours and use HttpOnly; SameSite=Lax
    cookies (X-Auth-Token header is also accepted for automated API tests).
  - All SQL queries use parameterized placeholders (%s).
"""

import argparse
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import getpass
import hashlib
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse
import warnings
import webbrowser
import mysql.connector
from mysql.connector import Error, IntegrityError


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_HTML_PATH = os.path.join(BASE_DIR, "dashboard.html")
DB_CONFIG = {}

VALID_VEHICLE_TYPES = ("Bike", "Car", "SUV", "Truck")
VALID_PAYMENT_METHODS = ("Cash", "Card", "UPI")
VALID_PAYMENT_STATUSES = ("Paid", "Pending")
MAX_BODY_BYTES = 65536
SESSION_TTL_SECONDS = 8 * 60 * 60  # 8 hours
SESSION_COOKIE_NAME = "sp_session"

# Simple in-memory login rate limiting: ip -> list of failure timestamps
LOGIN_FAILURES = defaultdict(list)
RATE_LIMIT_MAX_ATTEMPTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LOCK = threading.Lock()

# Input validation patterns
PHONE_RE = re.compile(r"^[0-9+\-\s]{7,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REG_RE = re.compile(r"^[A-Z0-9\-]{4,20}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _hash_password(password, salt=None):
    salt_bytes = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 100_000)
    return salt_bytes, digest


def _verify_password(password, salt_bytes, expected_digest):
    _, candidate = _hash_password(password, salt=salt_bytes)
    return hmac.compare_digest(candidate, expected_digest)


# Single demo worker account (configurable via environment variables)
_WORKER_USER = os.getenv("WORKER_USERNAME", "worker@smartpark.com").strip().lower()
_WORKER_SALT, _WORKER_HASH = _hash_password(os.getenv("WORKER_PASSWORD", "worker123"))
WORKER_ACCOUNT = {
    "username": _WORKER_USER,
    "aliases": (_WORKER_USER, "worker"),
    "salt": _WORKER_SALT,
    "hash": _WORKER_HASH,
    "name": "Gate Worker",
}

# In-memory session store: token -> {"role": ..., "expires_at": float, ...}
SESSIONS = {}
SESSIONS_LOCK = threading.Lock()


def json_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.strftime("%Y-%m-%d %H:%M:%S") if isinstance(obj, datetime) else obj.strftime("%Y-%m-%d")
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def get_conn():
    return mysql.connector.connect(**DB_CONFIG)


def query_all(cursor, sql, params=None):
    cursor.execute(sql, params or ())
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def validate_date_str(value, field_name="date"):
    if not value:
        return None
    v = str(value).strip()
    if not DATE_RE.match(v):
        raise ValueError(f"Invalid {field_name}. Expected format YYYY-MM-DD.")
    datetime.strptime(v, "%Y-%m-%d")
    return v


def validate_vehicle_payload(data, require_vehicle_id=False):
    owner_name = (data.get("owner_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip() or None
    address = (data.get("address") or "").strip() or None
    reg_number = (data.get("reg_number") or "").strip().upper()
    vehicle_type = (data.get("vehicle_type") or "").strip()
    make = (data.get("make") or "").strip() or None
    model = (data.get("model") or "").strip() or None
    color = (data.get("color") or "").strip() or None

    if not owner_name or len(owner_name) > 100:
        raise ValueError("Owner name is required (max 100 characters).")
    if not PHONE_RE.match(phone):
        raise ValueError("Enter a valid phone number (7 to 20 digits).")
    if email and (len(email) > 120 or not EMAIL_RE.match(email)):
        raise ValueError("Enter a valid email address.")
    if address and len(address) > 255:
        raise ValueError("Address must be 255 characters or fewer.")
    if not REG_RE.match(reg_number):
        raise ValueError("Enter a valid registration number (4-20 letters/digits, e.g. KA01XY9988).")
    if vehicle_type not in VALID_VEHICLE_TYPES:
        raise ValueError("Vehicle type must be Bike, Car, SUV, or Truck.")
    if make and len(make) > 50:
        raise ValueError("Make must be 50 characters or fewer.")
    if model and len(model) > 50:
        raise ValueError("Model must be 50 characters or fewer.")
    if color and len(color) > 30:
        raise ValueError("Color must be 30 characters or fewer.")

    cleaned = {
        "owner_name": owner_name,
        "phone": phone,
        "email": email,
        "address": address,
        "reg_number": reg_number,
        "vehicle_type": vehicle_type,
        "make": make,
        "model": model,
        "color": color,
    }
    if require_vehicle_id:
        cleaned["vehicle_id"] = int(data["vehicle_id"])
    return cleaned


def format_mysql_error(err):
    msg = getattr(err, "msg", str(err))
    errno = getattr(err, "errno", None)
    if errno == 1062:
        if "uq_vehicle_reg_number" in msg or "reg_number" in msg:
            return "Duplicate registration: a vehicle with this registration number already exists."
        if "uq_owner_phone" in msg or "phone" in msg:
            return "Duplicate phone number: another owner is already using this phone number."
        if "uq_owner_email" in msg or "email" in msg:
            return "Duplicate email: another owner is already using this email address."
        return "Duplicate entry: a unique field already exists."
    if errno == 1451:
        return "Cannot delete record because it is referenced by existing parking history (foreign-key restriction)."
    if errno == 1452:
        return "Invalid reference: related record or rate configuration does not exist."
    # User-defined SIGNAL SQLSTATE '45000' messages are safe to display directly
    if getattr(err, "sqlstate", None) == "45000":
        return msg
    return "Database operation failed. Please check your input and try again."


def call_proc_one(proc_name, params):
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.callproc(proc_name, params)
            row_dict = {}
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                results = cur.stored_results() if callable(cur.stored_results) else cur.stored_results
                for res in results:
                    if not row_dict and res.description:
                        cols = [d[0] for d in res.description]
                        row = res.fetchone()
                        if row:
                            row_dict = dict(zip(cols, row))
            conn.commit()
            return row_dict
        finally:
            cur.close()
    finally:
        conn.close()


def _is_rate_limited(client_ip):
    now = time.time()
    with RATE_LOCK:
        LOGIN_FAILURES[client_ip] = [
            ts for ts in LOGIN_FAILURES[client_ip] if now - ts < RATE_LIMIT_WINDOW_SECONDS
        ]
        return len(LOGIN_FAILURES[client_ip]) >= RATE_LIMIT_MAX_ATTEMPTS


def _record_login_failure(client_ip):
    with RATE_LOCK:
        LOGIN_FAILURES[client_ip].append(time.time())


def _clear_login_failures(client_ip):
    with RATE_LOCK:
        LOGIN_FAILURES.pop(client_ip, None)


def _prune_expired_sessions():
    now = time.time()
    with SESSIONS_LOCK:
        expired = [k for k, v in SESSIONS.items() if v.get("expires_at", 0) <= now]
        for k in expired:
            SESSIONS.pop(k, None)


def fetch_vehicles(cursor, search_text="", vehicle_type=""):
    conditions = []
    params = []

    search_text = (search_text or "").strip()
    if search_text:
        like_pat = f"%{search_text}%"
        conditions.append(
            "(v.reg_number LIKE %s OR o.name LIKE %s OR o.phone LIKE %s OR v.make LIKE %s OR v.model LIKE %s)"
        )
        params.extend([like_pat, like_pat, like_pat, like_pat, like_pat])

    vehicle_type = (vehicle_type or "").strip()
    if vehicle_type in VALID_VEHICLE_TYPES:
        conditions.append("v.vehicle_type = %s")
        params.append(vehicle_type)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sql = f"""
        SELECT
            v.vehicle_id,
            v.owner_id,
            v.reg_number,
            v.vehicle_type,
            v.make,
            v.model,
            v.color,
            v.created_at,
            o.name    AS owner_name,
            o.phone   AS owner_phone,
            o.email   AS owner_email,
            o.address AS owner_address,
            COUNT(pr.record_id) AS total_sessions,
            SUM(CASE WHEN pr.record_id IS NOT NULL AND pr.exit_time IS NULL THEN 1 ELSE 0 END) AS active_sessions
        FROM vehicle v
        JOIN owner o ON o.owner_id = v.owner_id
        LEFT JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
        {where_sql}
        GROUP BY
            v.vehicle_id, v.owner_id, v.reg_number, v.vehicle_type,
            v.make, v.model, v.color, v.created_at,
            o.name, o.phone, o.email, o.address
        ORDER BY v.vehicle_id DESC
    """
    return query_all(cursor, sql, params)


def fetch_driver_history(cursor, owner_id, filter_date=None, payment_status=None):
    conditions = ["v.owner_id = %s", "pr.exit_time IS NOT NULL"]
    params = [owner_id]

    if filter_date:
        conditions.append("DATE(pr.exit_time) = %s")
        params.append(filter_date)

    if payment_status in VALID_PAYMENT_STATUSES:
        conditions.append("p.payment_status = %s")
        params.append(payment_status)

    where_sql = " AND ".join(conditions)
    return query_all(
        cursor,
        f"""
        SELECT
            pr.record_id,
            v.reg_number,
            v.vehicle_type,
            pl.lot_name,
            ps.slot_number,
            pr.entry_time,
            pr.exit_time,
            pr.duration_minutes,
            pr.fee,
            COALESCE(p.payment_method, '-') AS payment_method,
            COALESCE(p.payment_status, 'Pending') AS payment_status,
            p.payment_time
        FROM parking_record pr
        JOIN vehicle v       ON v.vehicle_id = pr.vehicle_id
        JOIN parking_slot ps ON ps.slot_id   = pr.slot_id
        JOIN parking_lot pl  ON pl.lot_id    = ps.lot_id
        LEFT JOIN payment p  ON p.record_id  = pr.record_id
        WHERE {where_sql}
        ORDER BY pr.exit_time DESC
        LIMIT 100
        """,
        params,
    )


def update_vehicle_and_owner(data):
    v = validate_vehicle_payload(data, require_vehicle_id=True)
    vehicle_id = v["vehicle_id"]

    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT vehicle_id, owner_id, vehicle_type FROM vehicle WHERE vehicle_id = %s FOR UPDATE",
                (vehicle_id,),
            )
            existing = cur.fetchone()
            if not existing:
                conn.rollback()
                return None, "Vehicle not found."

            if existing["vehicle_type"] != v["vehicle_type"]:
                cur.execute(
                    "SELECT 1 FROM parking_record WHERE vehicle_id = %s AND exit_time IS NULL LIMIT 1",
                    (vehicle_id,),
                )
                if cur.fetchone():
                    raise ValueError("Cannot change vehicle type while the vehicle has an active parking session.")

            cur.execute(
                """
                UPDATE owner
                   SET name = %s, phone = %s, email = %s, address = %s
                 WHERE owner_id = %s
                """,
                (v["owner_name"], v["phone"], v["email"], v["address"], existing["owner_id"]),
            )
            cur.execute(
                """
                UPDATE vehicle
                   SET reg_number = %s, vehicle_type = %s, make = %s, model = %s, color = %s
                 WHERE vehicle_id = %s
                """,
                (v["reg_number"], v["vehicle_type"], v["make"], v["model"], v["color"], vehicle_id),
            )
            conn.commit()

            cur.execute(
                """
                SELECT v.vehicle_id, v.owner_id, v.reg_number, v.vehicle_type,
                       v.make, v.model, v.color, o.name AS owner_name,
                       o.phone AS owner_phone, o.email AS owner_email, o.address AS owner_address
                FROM vehicle v
                JOIN owner o ON o.owner_id = v.owner_id
                WHERE v.vehicle_id = %s
                """,
                (vehicle_id,),
            )
            return cur.fetchone(), None
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def delete_vehicle_by_id(vehicle_id):
    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        row = None
        try:
            cur.execute("SELECT vehicle_id, reg_number FROM vehicle WHERE vehicle_id = %s FOR UPDATE", (vehicle_id,))
            row = cur.fetchone()
            if not row:
                conn.rollback()
                return None, "Vehicle not found."

            cur.execute("DELETE FROM vehicle WHERE vehicle_id = %s", (vehicle_id,))
            conn.commit()
            return row, None
        except IntegrityError as err:
            if conn.in_transaction:
                conn.rollback()
            if err.errno == 1451:
                plate = row["reg_number"] if row else f"ID {vehicle_id}"
                raise ValueError(
                    f"Cannot delete {plate}: vehicle has existing parking history records (foreign-key constraint)."
                )
            raise
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def update_slot_maintenance_status(slot_id, new_status):
    if new_status not in ("Vacant", "Maintenance"):
        raise ValueError("Workers can only toggle slots between Vacant and Maintenance.")

    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT slot_id, slot_number, status FROM parking_slot WHERE slot_id = %s FOR UPDATE",
                (slot_id,),
            )
            slot = cur.fetchone()
            if not slot:
                conn.rollback()
                return None, "Parking slot not found."

            if slot["status"] == "Occupied":
                raise ValueError(
                    f"Slot {slot['slot_number']} is currently Occupied. Exit the vehicle before changing slot status."
                )

            if slot["status"] == "Reserved" and new_status == "Maintenance":
                raise ValueError(
                    f"Slot {slot['slot_number']} is Reserved and cannot be placed under Maintenance."
                )

            cur.execute("UPDATE parking_slot SET status = %s WHERE slot_id = %s", (new_status, slot_id))
            conn.commit()
            return {"slot_id": slot_id, "slot_number": slot["slot_number"], "status": new_status}, None
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def fetch_revenue_for_date(cursor, target_date):
    totals = query_all(
        cursor,
        """
        SELECT
            %s AS collection_date,
            COUNT(*) AS paid_count,
            COALESCE(SUM(p.amount), 0.00) AS total_collected,
            COALESCE(SUM(CASE WHEN p.payment_method = 'UPI'  THEN p.amount ELSE 0 END), 0.00) AS upi_collected,
            COALESCE(SUM(CASE WHEN p.payment_method = 'Card' THEN p.amount ELSE 0 END), 0.00) AS card_collected,
            COALESCE(SUM(CASE WHEN p.payment_method = 'Cash' THEN p.amount ELSE 0 END), 0.00) AS cash_collected
        FROM payment p
        WHERE p.payment_status = 'Paid'
          AND DATE(p.payment_time) = %s
        """,
        (target_date, target_date),
    )[0]

    transactions = query_all(
        cursor,
        """
        SELECT
            p.payment_id,
            v.reg_number,
            v.vehicle_type,
            o.name AS owner_name,
            o.phone AS owner_phone,
            p.payment_method,
            p.amount,
            p.payment_time,
            pr.duration_minutes
        FROM payment p
        JOIN parking_record pr ON pr.record_id = p.record_id
        JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
        JOIN owner o           ON o.owner_id   = v.owner_id
        WHERE p.payment_status = 'Paid'
          AND DATE(p.payment_time) = %s
        ORDER BY p.payment_time DESC
        """,
        (target_date,),
    )
    return {"summary": totals, "transactions": transactions}


def fetch_worker_analytics(cursor):
    """Real MySQL revenue & duration analytics; never counts Pending as collected."""
    overview = query_all(
        cursor,
        """
        SELECT
            COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' AND DATE(p.payment_time) = CURDATE()
                              THEN p.amount ELSE 0 END), 0.00) AS today_collected,
            COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' AND DATE_FORMAT(p.payment_time, '%Y-%m') = DATE_FORMAT(CURDATE(), '%Y-%m')
                              THEN p.amount ELSE 0 END), 0.00) AS monthly_collected,
            COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END), 0.00) AS total_collected,
            COALESCE(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 0.00) AS total_pending,
            COUNT(pr.record_id) AS completed_sessions,
            ROUND(COALESCE(AVG(pr.duration_minutes), 0), 1) AS avg_duration_minutes
        FROM parking_record pr
        LEFT JOIN payment p ON p.record_id = pr.record_id
        WHERE pr.exit_time IS NOT NULL
        """,
    )[0]

    by_method = query_all(
        cursor,
        """
        SELECT
            p.payment_method,
            SUM(CASE WHEN p.payment_status = 'Paid' THEN 1 ELSE 0 END) AS paid_count,
            COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END), 0.00) AS collected_amount,
            COALESCE(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 0.00) AS pending_amount
        FROM payment p
        GROUP BY p.payment_method
        ORDER BY collected_amount DESC
        """,
    )

    last_14_days = query_all(
        cursor,
        """
        SELECT
            DATE(p.payment_time) AS collection_date,
            COUNT(*) AS paid_count,
            ROUND(SUM(p.amount), 2) AS collected_amount
        FROM payment p
        WHERE p.payment_status = 'Paid'
          AND p.payment_time IS NOT NULL
        GROUP BY DATE(p.payment_time)
        ORDER BY collection_date DESC
        LIMIT 14
        """,
    )
    last_14_days.reverse()

    by_type = query_all(
        cursor,
        """
        SELECT
            v.vehicle_type,
            COUNT(pr.record_id) AS completed_sessions,
            ROUND(COALESCE(AVG(pr.duration_minutes), 0), 1) AS avg_duration_minutes,
            ROUND(COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END), 0), 2) AS collected_amount
        FROM parking_record pr
        JOIN vehicle v ON v.vehicle_id = pr.vehicle_id
        LEFT JOIN payment p ON p.record_id = pr.record_id
        WHERE pr.exit_time IS NOT NULL
        GROUP BY v.vehicle_type
        ORDER BY collected_amount DESC
        """,
    )

    return {
        "overview": overview,
        "by_method": by_method,
        "last_14_days": last_14_days,
        "by_type": by_type,
    }


def fetch_dashboard_payload(session=None, selected_date=None):
    role = session["role"] if session else "guest"
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            slot_summary = query_all(
                cur,
                """
                SELECT
                    COUNT(*) AS total_slots,
                    SUM(CASE WHEN status = 'Vacant'      THEN 1 ELSE 0 END) AS vacant_slots,
                    SUM(CASE WHEN status = 'Occupied'    THEN 1 ELSE 0 END) AS occupied_slots,
                    SUM(CASE WHEN status = 'Reserved'    THEN 1 ELSE 0 END) AS reserved_slots,
                    SUM(CASE WHEN status = 'Maintenance' THEN 1 ELSE 0 END) AS maintenance_slots
                FROM parking_slot
                """,
            )[0]

            lots = query_all(
                cur,
                """
                SELECT
                    pl.lot_id,
                    pl.lot_name,
                    pl.location,
                    pl.total_capacity,
                    COUNT(ps.slot_id) AS actual_slots,
                    SUM(CASE WHEN ps.status = 'Occupied'    THEN 1 ELSE 0 END) AS occupied,
                    SUM(CASE WHEN ps.status = 'Vacant'      THEN 1 ELSE 0 END) AS vacant,
                    SUM(CASE WHEN ps.status = 'Reserved'    THEN 1 ELSE 0 END) AS reserved,
                    SUM(CASE WHEN ps.status = 'Maintenance' THEN 1 ELSE 0 END) AS maintenance,
                    ROUND(
                        100.0 * SUM(CASE WHEN ps.status = 'Occupied' THEN 1 ELSE 0 END) / pl.total_capacity,
                        2
                    ) AS occupancy_pct_of_capacity
                FROM parking_lot pl
                LEFT JOIN parking_slot ps ON ps.lot_id = pl.lot_id
                GROUP BY pl.lot_id, pl.lot_name, pl.location, pl.total_capacity
                ORDER BY pl.lot_id
                """,
            )

            rates = query_all(
                cur,
                "SELECT vehicle_type, first_hour_rate, extra_hour_rate, daily_cap FROM rate ORDER BY rate_id",
            )

            if role == "worker":
                slots = query_all(
                    cur,
                    """
                    SELECT
                        ps.slot_id,
                        ps.lot_id,
                        ps.slot_number,
                        ps.slot_type,
                        ps.status,
                        v.reg_number,
                        TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) AS running_minutes
                    FROM parking_slot ps
                    LEFT JOIN parking_record pr
                           ON pr.slot_id = ps.slot_id AND pr.exit_time IS NULL
                    LEFT JOIN vehicle v
                           ON v.vehicle_id = pr.vehicle_id
                    ORDER BY ps.lot_id, ps.slot_id
                    """,
                )

                analytics = fetch_worker_analytics(cur)

                occupancy = query_all(
                    cur,
                    """
                    SELECT
                        record_id, reg_number, vehicle_type, owner_name, owner_phone,
                        lot_name, slot_number, entry_time, running_minutes, estimated_fee
                    FROM v_current_occupancy
                    ORDER BY running_minutes DESC
                    """,
                )

                parkable_vehicles = query_all(
                    cur,
                    """
                    SELECT v.vehicle_id, v.reg_number, v.vehicle_type, v.make, v.model
                    FROM vehicle v
                    WHERE NOT EXISTS (
                        SELECT 1 FROM parking_record pr
                        WHERE pr.vehicle_id = v.vehicle_id AND pr.exit_time IS NULL
                    )
                    ORDER BY v.reg_number
                    """,
                )

                pending_payments = query_all(
                    cur,
                    """
                    SELECT
                        p.payment_id,
                        pr.record_id,
                        v.reg_number,
                        v.vehicle_type,
                        o.name  AS owner_name,
                        o.phone AS owner_phone,
                        COALESCE(o.email, 'Not provided') AS owner_email,
                        pl.lot_name,
                        ps.slot_number,
                        pr.entry_time,
                        pr.exit_time,
                        pr.duration_minutes,
                        p.payment_method,
                        p.amount AS amount_due,
                        p.payment_status
                    FROM payment p
                    JOIN parking_record pr ON pr.record_id = p.record_id
                    JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
                    JOIN owner o           ON o.owner_id   = v.owner_id
                    JOIN parking_slot ps   ON ps.slot_id   = pr.slot_id
                    JOIN parking_lot pl    ON pl.lot_id    = ps.lot_id
                    WHERE p.payment_status = 'Pending'
                    ORDER BY pr.exit_time DESC
                    """,
                )

                daily_collection = query_all(
                    cur,
                    """
                    SELECT
                        DATE(p.payment_time) AS collection_date,
                        COUNT(*) AS paid_transactions,
                        ROUND(SUM(p.amount), 2) AS total_collected,
                        ROUND(SUM(CASE WHEN p.payment_method = 'UPI'  THEN p.amount ELSE 0 END), 2) AS upi_collected,
                        ROUND(SUM(CASE WHEN p.payment_method = 'Card' THEN p.amount ELSE 0 END), 2) AS card_collected,
                        ROUND(SUM(CASE WHEN p.payment_method = 'Cash' THEN p.amount ELSE 0 END), 2) AS cash_collected
                    FROM payment p
                    WHERE p.payment_status = 'Paid'
                      AND p.payment_time IS NOT NULL
                    GROUP BY DATE(p.payment_time)
                    ORDER BY collection_date DESC
                    LIMIT 45
                    """,
                )

                target_date = selected_date or date.today().strftime("%Y-%m-%d")
                date_details = fetch_revenue_for_date(cur, target_date)
                vehicles = fetch_vehicles(cur)

                return {
                    "role": "worker",
                    "user": {"name": session["name"], "username": session["username"]},
                    "today_date": date.today().strftime("%Y-%m-%d"),
                    "summary": {
                        **slot_summary,
                        **analytics["overview"],
                        "collected_revenue": analytics["overview"]["total_collected"],
                        "pending_revenue": analytics["overview"]["total_pending"],
                    },
                    "lots": lots,
                    "slots": slots,
                    "rates": rates,
                    "occupancy": occupancy,
                    "parkable_vehicles": parkable_vehicles,
                    "vehicles": vehicles,
                    "pending_payments": pending_payments,
                    "daily_collection": daily_collection,
                    "selected_date_details": date_details,
                    "analytics": analytics,
                }

            if role == "driver":
                owner_id = session["owner_id"]
                slots = query_all(
                    cur,
                    """
                    SELECT
                        ps.slot_id,
                        ps.lot_id,
                        ps.slot_number,
                        ps.slot_type,
                        ps.status,
                        CASE WHEN v.owner_id = %s THEN v.reg_number ELSE NULL END AS reg_number
                    FROM parking_slot ps
                    LEFT JOIN parking_record pr
                           ON pr.slot_id = ps.slot_id AND pr.exit_time IS NULL
                    LEFT JOIN vehicle v
                           ON v.vehicle_id = pr.vehicle_id
                    ORDER BY ps.lot_id, ps.slot_id
                    """,
                    (owner_id,),
                )

                driver_vehicles = query_all(
                    cur,
                    """
                    SELECT
                        v.vehicle_id,
                        v.reg_number,
                        v.vehicle_type,
                        v.make,
                        v.model,
                        v.color,
                        pr.record_id AS active_record_id,
                        ps.slot_number AS active_slot_number,
                        pl.lot_name AS active_lot_name,
                        pr.entry_time AS active_entry_time,
                        TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) AS running_minutes,
                        CASE WHEN pr.record_id IS NOT NULL
                             THEN calculate_fee(v.vehicle_type, pr.entry_time, NOW())
                             ELSE NULL END AS estimated_fee
                    FROM vehicle v
                    LEFT JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id AND pr.exit_time IS NULL
                    LEFT JOIN parking_slot ps   ON ps.slot_id = pr.slot_id
                    LEFT JOIN parking_lot pl    ON pl.lot_id  = ps.lot_id
                    WHERE v.owner_id = %s
                    ORDER BY v.vehicle_id
                    """,
                    (owner_id,),
                )

                driver_unpaid = query_all(
                    cur,
                    """
                    SELECT p.payment_id, v.reg_number, pr.exit_time, p.amount AS amount_due, p.payment_method
                    FROM payment p
                    JOIN parking_record pr ON pr.record_id = p.record_id
                    JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
                    WHERE v.owner_id = %s AND p.payment_status = 'Pending'
                    ORDER BY pr.exit_time DESC
                    """,
                    (owner_id,),
                )

                driver_history = fetch_driver_history(cur, owner_id)

                return {
                    "role": "driver",
                    "user": {
                        "owner_id": owner_id,
                        "name": session["name"],
                        "phone": session["phone"],
                        "email": session["email"],
                        "reg_number": session["reg_number"],
                    },
                    "summary": slot_summary,
                    "lots": lots,
                    "slots": slots,
                    "rates": rates,
                    "driver_vehicles": driver_vehicles,
                    "driver_unpaid": driver_unpaid,
                    "driver_history": driver_history,
                }

            slots = query_all(
                cur,
                "SELECT slot_id, lot_id, slot_number, slot_type, status FROM parking_slot ORDER BY lot_id, slot_id",
            )
            return {
                "role": "guest",
                "user": None,
                "summary": slot_summary,
                "lots": lots,
                "slots": slots,
                "rates": rates,
            }
        finally:
            cur.close()
    finally:
        conn.close()


def authenticate_user(data):
    _prune_expired_sessions()
    mode = (data.get("mode") or "driver").strip().lower()
    now = time.time()

    if mode == "worker":
        username = (data.get("username") or "").strip().lower()
        password = data.get("password") or ""
        if username in WORKER_ACCOUNT["aliases"] and _verify_password(password, WORKER_ACCOUNT["salt"], WORKER_ACCOUNT["hash"]):
            token = secrets.token_hex(24)
            sess = {
                "role": "worker",
                "username": WORKER_ACCOUNT["username"],
                "name": WORKER_ACCOUNT["name"],
                "expires_at": now + SESSION_TTL_SECONDS,
            }
            with SESSIONS_LOCK:
                SESSIONS[token] = sess
            return token, sess
        raise ValueError("Invalid worker email/username or password.")

    if mode == "driver":
        identifier = (data.get("identifier") or "").strip()
        reg_number = (data.get("reg_number") or "").strip().upper()
        if not identifier or not reg_number:
            raise ValueError("Phone/Email and Vehicle Number Plate are required.")
        if not REG_RE.match(reg_number):
            raise ValueError("Enter a valid vehicle registration number.")

        conn = get_conn()
        try:
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute(
                    """
                    SELECT
                        o.owner_id,
                        o.name,
                        o.phone,
                        COALESCE(o.email, '') AS email,
                        v.vehicle_id,
                        v.reg_number,
                        v.vehicle_type
                    FROM owner o
                    JOIN vehicle v ON v.owner_id = o.owner_id
                    WHERE (o.phone = %s OR LOWER(o.email) = LOWER(%s))
                      AND UPPER(v.reg_number) = %s
                    LIMIT 1
                    """,
                    (identifier, identifier, reg_number),
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError("No matching driver and vehicle found. Check phone/email and registration number.")

                token = secrets.token_hex(24)
                sess = {
                    "role": "driver",
                    "owner_id": row["owner_id"],
                    "name": row["name"],
                    "phone": row["phone"],
                    "email": row["email"],
                    "reg_number": row["reg_number"],
                    "expires_at": now + SESSION_TTL_SECONDS,
                }
                with SESSIONS_LOCK:
                    SESSIONS[token] = sess
                return token, sess
            finally:
                cur.close()
        finally:
            conn.close()

    raise ValueError("Invalid login mode.")


class DashboardHandler(BaseHTTPRequestHandler):
    def get_session(self):
        _prune_expired_sessions()
        token = self.headers.get("X-Auth-Token", "").strip()
        if not token:
            cookie_hdr = self.headers.get("Cookie", "")
            if cookie_hdr:
                jar = SimpleCookie()
                jar.load(cookie_hdr)
                if SESSION_COOKIE_NAME in jar:
                    token = jar[SESSION_COOKIE_NAME].value.strip()
        if not token:
            return None, None
        with SESSIONS_LOCK:
            sess = SESSIONS.get(token)
        if not sess:
            return None, None
        return token, sess

    def send_json(self, status_code, payload, set_cookie=None, clear_cookie=False):
        body = json.dumps(payload, default=json_default).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if set_cookie:
            self.send_header(
                "Set-Cookie",
                f"{SESSION_COOKIE_NAME}={set_cookie}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_TTL_SECONDS}",
            )
        elif clear_cookie:
            self.send_header(
                "Set-Cookie",
                f"{SESSION_COOKIE_NAME}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0",
            )
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            raise ValueError("Invalid Content-Length header.")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request payload is too large.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object.")
        return parsed

    def log_message(self, format, *args):
        pass

    def require_role(self, allowed_roles):
        _, sess = self.get_session()
        if not sess:
            self.send_json(401, {"error": "Please log in to continue."})
            return None
        if sess["role"] not in allowed_roles:
            self.send_json(403, {"error": f"Access denied. Allowed for {', '.join(allowed_roles)} only."})
            return None
        return sess

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        if path in ("/", "/index.html"):
            with open(DASHBOARD_HTML_PATH, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/me":
            _, sess = self.get_session()
            safe = {k: v for k, v in sess.items() if k != "expires_at"} if sess else None
            self.send_json(200, {"session": safe})
            return

        if path == "/api/dashboard":
            _, sess = self.get_session()
            qs = parse_qs(parsed.query)
            try:
                selected_date = validate_date_str(qs.get("date", [None])[0])
                self.send_json(200, fetch_dashboard_payload(sess, selected_date=selected_date))
            except ValueError as ve:
                self.send_json(400, {"error": str(ve)})
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            return

        if path == "/api/driver/history":
            sess = self.require_role(("driver",))
            if not sess:
                return
            qs = parse_qs(parsed.query)
            try:
                f_date = validate_date_str(qs.get("date", [None])[0])
                f_status = (qs.get("status", [""])[0] or "").strip()
                if f_status and f_status not in VALID_PAYMENT_STATUSES:
                    raise ValueError("Invalid payment status filter.")
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    try:
                        rows = fetch_driver_history(cur, sess["owner_id"], filter_date=f_date, payment_status=f_status or None)
                        self.send_json(200, {"history": rows})
                    finally:
                        cur.close()
                finally:
                    conn.close()
            except ValueError as ve:
                self.send_json(400, {"error": str(ve)})
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            return

        if path == "/api/revenue-by-date":
            if not self.require_role(("worker",)):
                return
            qs = parse_qs(parsed.query)
            try:
                target_date = validate_date_str(qs.get("date", [""])[0]) or date.today().strftime("%Y-%m-%d")
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    try:
                        self.send_json(200, fetch_revenue_for_date(cur, target_date))
                    finally:
                        cur.close()
                finally:
                    conn.close()
            except ValueError as ve:
                self.send_json(400, {"error": str(ve)})
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            return

        if path == "/api/worker/analytics":
            if not self.require_role(("worker",)):
                return
            conn = get_conn()
            try:
                cur = conn.cursor()
                try:
                    self.send_json(200, fetch_worker_analytics(cur))
                finally:
                    cur.close()
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            finally:
                conn.close()
            return

        if path == "/api/vehicles":
            if not self.require_role(("worker",)):
                return
            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0]
            vtype = qs.get("type", [""])[0]
            conn = get_conn()
            try:
                cur = conn.cursor()
                try:
                    rows = fetch_vehicles(cur, search_text=q, vehicle_type=vtype)
                    self.send_json(200, {"vehicles": rows})
                finally:
                    cur.close()
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            finally:
                conn.close()
            return

        self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        try:
            data = self.read_json()

            if self.path == "/api/login":
                client_ip = self.client_address[0]
                if _is_rate_limited(client_ip):
                    self.send_json(429, {"error": "Too many failed login attempts. Please wait a minute and try again."})
                    return
                try:
                    token, sess = authenticate_user(data)
                except ValueError as ve:
                    _record_login_failure(client_ip)
                    self.send_json(401, {"error": str(ve)})
                    return
                _clear_login_failures(client_ip)
                safe = {k: v for k, v in sess.items() if k != "expires_at"}
                self.send_json(200, {"token": token, "session": safe}, set_cookie=token)
                return

            if self.path == "/api/logout":
                token, _ = self.get_session()
                if token:
                    with SESSIONS_LOCK:
                        SESSIONS.pop(token, None)
                self.send_json(200, {"ok": True}, clear_cookie=True)
                return

            if self.path == "/api/register":
                v = validate_vehicle_payload(data, require_vehicle_id=False)
                res = call_proc_one(
                    "register_vehicle",
                    [
                        v["owner_name"],
                        v["phone"],
                        v["email"] or "",
                        v["address"] or "",
                        v["reg_number"],
                        v["vehicle_type"],
                        v["make"] or "",
                        v["model"] or "",
                        v["color"] or "",
                    ],
                )
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/driver/park":
                sess = self.require_role(("driver",))
                if not sess:
                    return
                reg_number = (data.get("reg_number") or "").strip().upper()
                slot_id = int(data["slot_id"])
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    try:
                        cur.execute(
                            "SELECT 1 FROM vehicle WHERE reg_number = %s AND owner_id = %s LIMIT 1",
                            (reg_number, sess["owner_id"]),
                        )
                        if not cur.fetchone():
                            self.send_json(403, {"error": "You can only park vehicles registered under your account."})
                            return
                    finally:
                        cur.close()
                finally:
                    conn.close()

                res = call_proc_one("park_vehicle_in_slot", [reg_number, slot_id])
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/slots/status":
                if not self.require_role(("worker",)):
                    return
                slot_id = int(data["slot_id"])
                new_status = (data.get("status") or "").strip()
                res, err_msg = update_slot_maintenance_status(slot_id, new_status)
                if err_msg:
                    self.send_json(404, {"error": err_msg})
                    return
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/vehicles/update":
                if not self.require_role(("worker",)):
                    return
                updated, err_msg = update_vehicle_and_owner(data)
                if err_msg:
                    self.send_json(404, {"error": err_msg})
                    return
                self.send_json(200, {"result": updated})
                return

            if self.path == "/api/vehicles/delete":
                if not self.require_role(("worker",)):
                    return
                vehicle_id = int(data["vehicle_id"])
                deleted, err_msg = delete_vehicle_by_id(vehicle_id)
                if err_msg:
                    self.send_json(404, {"error": err_msg})
                    return
                self.send_json(200, {"ok": True, "deleted": deleted})
                return

            if self.path == "/api/park":
                if not self.require_role(("worker",)):
                    return
                reg_number = (data.get("reg_number") or "").strip().upper()
                if not REG_RE.match(reg_number):
                    raise ValueError("Enter a valid registration number.")
                slot_id = data.get("slot_id")
                if slot_id is not None and str(slot_id).strip() != "":
                    res = call_proc_one("park_vehicle_in_slot", [reg_number, int(slot_id)])
                else:
                    res = call_proc_one("park_vehicle", [reg_number])
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/exit":
                if not self.require_role(("worker",)):
                    return
                reg_number = (data.get("reg_number") or "").strip().upper()
                if not REG_RE.match(reg_number):
                    raise ValueError("Enter a valid registration number.")
                payment_status = (data.get("payment_status") or "Paid").strip()
                if payment_status not in VALID_PAYMENT_STATUSES:
                    raise ValueError("payment_status must be Paid or Pending.")
                payment_method = (data.get("payment_method") or "UPI").strip()
                if payment_method not in VALID_PAYMENT_METHODS:
                    raise ValueError("payment_method must be Cash, Card, or UPI.")
                res = call_proc_one("exit_vehicle_status", [reg_number, payment_method, payment_status])
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/settle-payment":
                if not self.require_role(("worker",)):
                    return
                payment_id = int(data["payment_id"])
                payment_method = (data.get("payment_method") or "").strip()
                if payment_method and payment_method not in VALID_PAYMENT_METHODS:
                    raise ValueError("payment_method must be Cash, Card, or UPI.")
                conn = get_conn()
                try:
                    conn.start_transaction()
                    cur = conn.cursor(dictionary=True)
                    try:
                        cur.execute(
                            "SELECT payment_id, payment_status FROM payment WHERE payment_id = %s FOR UPDATE",
                            (payment_id,),
                        )
                        existing = cur.fetchone()
                        if not existing:
                            conn.rollback()
                            self.send_json(404, {"error": "Payment record not found."})
                            return
                        if existing["payment_status"] == "Paid":
                            conn.rollback()
                            self.send_json(409, {"error": "Payment is already settled (duplicate collection blocked)."})
                            return
                        if payment_method:
                            cur.execute(
                                """
                                UPDATE payment
                                   SET payment_status = 'Paid',
                                       payment_method = %s,
                                       payment_time   = NOW()
                                 WHERE payment_id = %s
                                """,
                                (payment_method, payment_id),
                            )
                        else:
                            cur.execute(
                                """
                                UPDATE payment
                                   SET payment_status = 'Paid',
                                       payment_time   = NOW()
                                 WHERE payment_id = %s
                                """,
                                (payment_id,),
                            )
                        conn.commit()
                    finally:
                        cur.close()
                finally:
                    conn.close()
                self.send_json(200, {"ok": True, "payment_id": payment_id})
                return

            self.send_json(404, {"error": "Unknown endpoint"})
        except json.JSONDecodeError:
            self.send_json(400, {"error": "Invalid JSON payload."})
        except KeyError as ke:
            self.send_json(400, {"error": f"Missing required field: {ke}"})
        except ValueError as ve:
            self.send_json(400, {"error": str(ve)})
        except Error as err:
            self.send_json(400, {"error": format_mysql_error(err)})
        except Exception as exc:
            print(f"[Server Error] {self.path}: {exc}", file=sys.stderr)
            self.send_json(500, {"error": "An unexpected server error occurred."})


def run_sql_file(conn, filename):
    path = os.path.join(BASE_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        sql_text = f.read()

    delimiter = ";"
    buf = []
    cur = conn.cursor()
    try:
        for raw_line in sql_text.splitlines():
            stripped = raw_line.strip()
            if not buf and (not stripped or stripped.startswith("--")):
                continue
            if stripped.upper().startswith("DELIMITER "):
                delimiter = stripped.split(None, 1)[1].strip()
                continue
            if stripped.startswith("--"):
                continue
            buf.append(raw_line)
            joined = "\n".join(buf).rstrip()
            if joined.endswith(delimiter):
                stmt = joined[:-len(delimiter)].strip()
                if stmt:
                    cur.execute(stmt)
                buf = []
        leftover = "\n".join(buf).strip()
        if leftover:
            cur.execute(leftover)
        conn.commit()
    finally:
        cur.close()


def ensure_database_ready(reset_db=False):
    db_name = DB_CONFIG["database"]
    server_cfg = {k: v for k, v in DB_CONFIG.items() if k != "database"}
    conn = mysql.connector.connect(**server_cfg)
    try:
        cur = conn.cursor()
        try:
            if reset_db:
                print("Resetting database using reset_db.sql + setup scripts...")
                for fn in ("reset_db.sql", "schema.sql", "procedures_triggers.sql", "views.sql", "sample_data.sql"):
                    run_sql_file(conn, fn)
                print("Database reset complete.")
                return

            cur.execute("SHOW DATABASES LIKE %s", (db_name,))
            if cur.fetchone() is None:
                print(f"Database '{db_name}' not found. Creating fresh schema and sample data...")
                for fn in ("schema.sql", "procedures_triggers.sql", "views.sql", "sample_data.sql"):
                    run_sql_file(conn, fn)
                return

            cur.execute(f"USE `{db_name}`")
            cur.execute("SHOW TABLES LIKE 'parking_slot'")
            if cur.fetchone() is None:
                for fn in ("schema.sql", "procedures_triggers.sql", "views.sql", "sample_data.sql"):
                    run_sql_file(conn, fn)
                return

            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.ROUTINES
                 WHERE ROUTINE_SCHEMA = %s
                   AND ROUTINE_NAME IN ('park_vehicle_in_slot', 'exit_vehicle_status', 'calculate_fee')
                """,
                (db_name,),
            )
            if cur.fetchone()[0] < 3:
                print("Loading updated stored procedures & triggers...")
                run_sql_file(conn, "procedures_triggers.sql")

            cur.execute(
                """
                SELECT 1 FROM information_schema.VIEWS
                 WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'v_current_occupancy'
                """,
                (db_name,),
            )
            if cur.fetchone() is None:
                print("Loading views.sql...")
                run_sql_file(conn, "views.sql")

            cur.execute("SELECT COUNT(*) FROM parking_lot")
            if cur.fetchone()[0] == 0:
                print("Loading sample_data.sql...")
                run_sql_file(conn, "sample_data.sql")
        finally:
            cur.close()
    finally:
        conn.close()


def bind_http_server(preferred_port):
    candidates = [preferred_port, 8081, 8082, 5050, 8000, 0]
    seen = set()
    for port in candidates:
        if port in seen:
            continue
        seen.add(port)
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
            return server, server.server_address[1]
        except OSError:
            if port == 0:
                raise
            continue
    raise OSError("Could not bind HTTP server on any local port.")


def main():
    parser = argparse.ArgumentParser(description="Smart Parking Management System Server")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "smart_parking_db"))
    parser.add_argument("--web-port", type=int, default=8080)
    parser.add_argument("--reset-db", action="store_true", help="Explicitly wipe and reload demo database")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    DB_CONFIG.update(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
    )

    try:
        ensure_database_ready(reset_db=args.reset_db)
        conn = get_conn()
        conn.close()
    except Error as err:
        if err.errno == 1045 and not args.password and sys.stdin.isatty():
            DB_CONFIG["password"] = getpass.getpass(f"Enter MySQL password for {args.user}@{args.host}: ")
            try:
                ensure_database_ready(reset_db=args.reset_db)
                conn = get_conn()
                conn.close()
            except Error as err2:
                print(f"Cannot connect to MySQL at {args.host}:{args.port} ({err2.msg})", file=sys.stderr)
                sys.exit(1)
        else:
            print(f"Cannot connect to MySQL at {args.host}:{args.port} ({err.msg})", file=sys.stderr)
            sys.exit(1)

    server, actual_port = bind_http_server(args.web_port)
    url = f"http://127.0.0.1:{actual_port}"
    if actual_port != args.web_port:
        print(f"Port {args.web_port} was unavailable on Windows; using port {actual_port} instead.")
    print(f"Smart Parking System running at {url} (Ctrl+C to stop)")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
