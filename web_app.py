"""
Smart Parking Management System - Interactive Web Dashboard Server
Serves dashboard.html and exposes JSON API endpoints backed by MySQL 8
stored procedures, triggers, views, and analytics queries.

Roles:
  - Driver: Logs in with phone/email + vehicle reg_number, views available slots
    matching their vehicle type, and chooses where to park.
  - Worker: Logs in with the single worker account (worker@smartpark.com / worker123),
    decides exit & payment status (Paid or Pending/Unpaid), views Gmail & phone of
    unpaid exits, tracks day-by-day collected revenue, and manages vehicle CRUD.
"""

import argparse
from datetime import date, datetime
from decimal import Decimal
import getpass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import sys
import threading
from urllib.parse import parse_qs, urlparse
import warnings
import webbrowser
import mysql.connector
from mysql.connector import Error, IntegrityError


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_HTML_PATH = os.path.join(BASE_DIR, "dashboard.html")
DB_CONFIG = {}
VALID_VEHICLE_TYPES = ("Bike", "Car", "SUV", "Truck")

# Single fixed Worker login account
WORKER_ACCOUNT = {
    "username": "worker@smartpark.com",
    "aliases": ("worker@smartpark.com", "worker"),
    "password": "worker123",
    "name": "Gate Worker",
}

# In-memory session store: token -> session dict
SESSIONS = {}
SESSIONS_LOCK = threading.Lock()


def json_default(obj):
    """Serialize Decimal and date/datetime objects cleanly to JSON."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.strftime("%Y-%m-%d %H:%M:%S") if isinstance(obj, datetime) else obj.strftime("%Y-%m-%d")
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def get_conn():
    """Open a fresh MySQL connection for the current request thread."""
    return mysql.connector.connect(**DB_CONFIG)


def query_all(cursor, sql, params=None):
    """Execute a SELECT query and return rows as a list of dicts."""
    cursor.execute(sql, params or ())
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def format_mysql_error(err):
    """Convert common MySQL constraint errors into clear messages for the UI."""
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
    return msg


def call_proc_one(proc_name, params):
    """Call a MySQL stored procedure and return its first result row."""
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


def fetch_vehicles(cursor, search_text="", vehicle_type=""):
    """Fetch registered vehicles joined with owner details and parking history counts."""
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
    if vehicle_type and vehicle_type in VALID_VEHICLE_TYPES:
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


def update_vehicle_and_owner(data):
    """Update vehicle and owner details inside a transaction."""
    vehicle_id = int(data["vehicle_id"])
    owner_name = (data.get("owner_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip() or None
    address = (data.get("address") or "").strip() or None
    reg_number = (data.get("reg_number") or "").strip().upper()
    vehicle_type = (data.get("vehicle_type") or "").strip()
    make = (data.get("make") or "").strip() or None
    model = (data.get("model") or "").strip() or None
    color = (data.get("color") or "").strip() or None

    if not owner_name or not phone or not reg_number:
        raise ValueError("Owner name, phone, and registration number are required.")
    if vehicle_type not in VALID_VEHICLE_TYPES:
        raise ValueError("Invalid vehicle type. Must be Bike, Car, SUV, or Truck.")

    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT vehicle_id, owner_id, vehicle_type FROM vehicle WHERE vehicle_id = %s",
                (vehicle_id,),
            )
            existing = cur.fetchone()
            if not existing:
                conn.rollback()
                return None, "Vehicle not found."

            if existing["vehicle_type"] != vehicle_type:
                cur.execute(
                    "SELECT 1 FROM parking_record WHERE vehicle_id = %s AND exit_time IS NULL LIMIT 1",
                    (vehicle_id,),
                )
                if cur.fetchone():
                    raise ValueError(
                        "Cannot change vehicle type while the vehicle has an active parking session."
                    )

            cur.execute(
                """
                UPDATE owner
                   SET name = %s,
                       phone = %s,
                       email = %s,
                       address = %s
                 WHERE owner_id = %s
                """,
                (owner_name, phone, email, address, existing["owner_id"]),
            )
            cur.execute(
                """
                UPDATE vehicle
                   SET reg_number = %s,
                       vehicle_type = %s,
                       make = %s,
                       model = %s,
                       color = %s
                 WHERE vehicle_id = %s
                """,
                (reg_number, vehicle_type, make, model, color, vehicle_id),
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
    """Delete a vehicle only if MySQL foreign-key constraints permit it."""
    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        row = None
        try:
            cur.execute(
                "SELECT vehicle_id, reg_number FROM vehicle WHERE vehicle_id = %s",
                (vehicle_id,),
            )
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
                    f"Cannot delete {plate}: vehicle has existing parking history records (foreign-key constraint fk_record_vehicle)."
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


def fetch_revenue_for_date(cursor, target_date):
    """Return day-by-day summary + itemized paid payments for a specific YYYY-MM-DD date."""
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


def fetch_dashboard_payload(session=None, selected_date=None):
    """Return role-scoped dashboard data from MySQL."""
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
                    SUM(CASE WHEN ps.status = 'Occupied' THEN 1 ELSE 0 END) AS occupied,
                    SUM(CASE WHEN ps.status = 'Vacant'   THEN 1 ELSE 0 END) AS vacant,
                    ROUND(
                        100.0 * SUM(CASE WHEN ps.status = 'Occupied' THEN 1 ELSE 0 END) / pl.total_capacity,
                        2
                    ) AS occupancy_pct_of_capacity
                FROM parking_lot pl
                JOIN parking_slot ps ON ps.lot_id = pl.lot_id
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

                rev_summary = query_all(
                    cur,
                    """
                    SELECT
                        COUNT(pr.record_id) AS completed_sessions,
                        COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END), 0) AS collected_revenue,
                        COALESCE(SUM(CASE WHEN p.payment_status = 'Paid' AND DATE(p.payment_time) = CURDATE() THEN p.amount ELSE 0 END), 0) AS today_collected,
                        COALESCE(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 0) AS pending_revenue
                    FROM parking_record pr
                    LEFT JOIN payment p ON p.record_id = pr.record_id
                    WHERE pr.exit_time IS NOT NULL
                    """,
                )[0]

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
                    SELECT v.reg_number, v.vehicle_type, v.make, v.model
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
                        p.amount AS amount_due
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
                    "summary": {**slot_summary, **rev_summary},
                    "lots": lots,
                    "slots": slots,
                    "rates": rates,
                    "occupancy": occupancy,
                    "parkable_vehicles": parkable_vehicles,
                    "vehicles": vehicles,
                    "pending_payments": pending_payments,
                    "daily_collection": daily_collection,
                    "selected_date_details": date_details,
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
                    SELECT
                        p.payment_id, v.reg_number, pr.exit_time, p.amount AS amount_due
                    FROM payment p
                    JOIN parking_record pr ON pr.record_id = p.record_id
                    JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
                    WHERE v.owner_id = %s AND p.payment_status = 'Pending'
                    ORDER BY pr.exit_time DESC
                    """,
                    (owner_id,),
                )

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
                }

            # Guest view (not logged in)
            slots = query_all(
                cur,
                """
                SELECT slot_id, lot_id, slot_number, slot_type, status
                FROM parking_slot
                ORDER BY lot_id, slot_id
                """,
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
    """Authenticate either the single Worker account or a registered Driver."""
    mode = (data.get("mode") or "driver").strip().lower()

    if mode == "worker":
        username = (data.get("username") or "").strip().lower()
        password = data.get("password") or ""
        if username in WORKER_ACCOUNT["aliases"] and password == WORKER_ACCOUNT["password"]:
            token = secrets.token_hex(24)
            sess = {
                "role": "worker",
                "username": WORKER_ACCOUNT["username"],
                "name": WORKER_ACCOUNT["name"],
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
                    raise ValueError("No matching driver & vehicle found. Check phone/email and number plate, or register below.")

                token = secrets.token_hex(24)
                sess = {
                    "role": "driver",
                    "owner_id": row["owner_id"],
                    "name": row["name"],
                    "phone": row["phone"],
                    "email": row["email"],
                    "reg_number": row["reg_number"],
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
    """HTTP handler serving the dashboard UI and role-secured JSON APIs."""

    def get_session(self):
        token = self.headers.get("X-Auth-Token", "").strip()
        if not token:
            return None, None
        with SESSIONS_LOCK:
            return token, SESSIONS.get(token)

    def send_json(self, status_code, payload):
        body = json.dumps(payload, default=json_default).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def log_message(self, format, *args):
        pass

    def require_role(self, allowed_roles):
        _, sess = self.get_session()
        if not sess:
            self.send_json(401, {"error": "Please log in to perform this action."})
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
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/me":
            _, sess = self.get_session()
            self.send_json(200, {"session": sess})
            return

        if path == "/api/dashboard":
            _, sess = self.get_session()
            qs = parse_qs(parsed.query)
            selected_date = qs.get("date", [None])[0]
            try:
                self.send_json(200, fetch_dashboard_payload(sess, selected_date=selected_date))
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            return

        if path == "/api/revenue-by-date":
            sess = self.require_role(("worker",))
            if not sess:
                return
            qs = parse_qs(parsed.query)
            target_date = (qs.get("date", [""])[0] or date.today().strftime("%Y-%m-%d")).strip()
            conn = get_conn()
            try:
                cur = conn.cursor()
                try:
                    self.send_json(200, fetch_revenue_for_date(cur, target_date))
                finally:
                    cur.close()
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            finally:
                conn.close()
            return

        if path == "/api/vehicles":
            sess = self.require_role(("worker",))
            if not sess:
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
                token, sess = authenticate_user(data)
                self.send_json(200, {"token": token, "session": sess})
                return

            if self.path == "/api/logout":
                token, _ = self.get_session()
                if token:
                    with SESSIONS_LOCK:
                        SESSIONS.pop(token, None)
                self.send_json(200, {"ok": True})
                return

            if self.path == "/api/register":
                res = call_proc_one(
                    "register_vehicle",
                    [
                        data.get("owner_name", ""),
                        data.get("phone", ""),
                        data.get("email", ""),
                        data.get("address", ""),
                        data.get("reg_number", ""),
                        data.get("vehicle_type", "Car"),
                        data.get("make", ""),
                        data.get("model", ""),
                        data.get("color", ""),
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
                slot_id = data.get("slot_id")
                if slot_id is not None and str(slot_id).strip() != "":
                    res = call_proc_one("park_vehicle_in_slot", [data.get("reg_number", ""), int(slot_id)])
                else:
                    res = call_proc_one("park_vehicle", [data.get("reg_number", "")])
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/exit":
                if not self.require_role(("worker",)):
                    return
                payment_status = (data.get("payment_status") or "Paid").strip()
                if payment_status not in ("Paid", "Pending"):
                    raise ValueError("payment_status must be Paid or Pending.")
                payment_method = (data.get("payment_method") or "UPI").strip()
                if payment_method not in ("Cash", "Card", "UPI"):
                    raise ValueError("payment_method must be Cash, Card, or UPI.")
                res = call_proc_one(
                    "exit_vehicle_status",
                    [data.get("reg_number", ""), payment_method, payment_status],
                )
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/settle-payment":
                if not self.require_role(("worker",)):
                    return
                payment_id = int(data["payment_id"])
                payment_method = (data.get("payment_method") or "").strip()
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    try:
                        if payment_method in ("Cash", "Card", "UPI"):
                            cur.execute(
                                """
                                UPDATE payment
                                   SET payment_status = 'Paid',
                                       payment_method = %s,
                                       payment_time   = NOW()
                                 WHERE payment_id = %s AND payment_status = 'Pending'
                                """,
                                (payment_method, payment_id),
                            )
                        else:
                            cur.execute(
                                """
                                UPDATE payment
                                   SET payment_status = 'Paid',
                                       payment_time   = NOW()
                                 WHERE payment_id = %s AND payment_status = 'Pending'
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
        except Error as err:
            self.send_json(400, {"error": format_mysql_error(err)})
        except Exception as exc:
            self.send_json(400, {"error": str(exc)})


def run_sql_file(conn, filename):
    """Execute a .sql script file (supports DELIMITER changes)."""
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
    """Ensure smart_parking_db, tables, procedures, views, and sample data exist."""
    db_name = DB_CONFIG["database"]
    server_cfg = {k: v for k, v in DB_CONFIG.items() if k != "database"}
    conn = mysql.connector.connect(**server_cfg)
    try:
        cur = conn.cursor()
        try:
            if reset_db:
                print("Resetting database from SQL scripts...")
                for fn in ("schema.sql", "procedures_triggers.sql", "views.sql", "sample_data.sql"):
                    run_sql_file(conn, fn)
                print("Database reset complete.")
                return

            cur.execute("SHOW DATABASES LIKE %s", (db_name,))
            if cur.fetchone() is None:
                print(f"Database '{db_name}' not found. Initializing from SQL scripts...")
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
                "SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = %s AND ROUTINE_NAME IN ('park_vehicle_in_slot', 'exit_vehicle_status', 'calculate_fee')",
                (db_name,),
            )
            if cur.fetchone()[0] < 3:
                print("Updating stored procedures in MySQL...")
                run_sql_file(conn, "procedures_triggers.sql")

            cur.execute(
                "SELECT 1 FROM information_schema.VIEWS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'v_current_occupancy'",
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
    """Bind ThreadingHTTPServer, falling back cleanly if preferred_port is busy/excluded."""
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
    parser = argparse.ArgumentParser(description="Smart Parking Interactive Web Dashboard")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "smart_parking_db"))
    parser.add_argument("--web-port", type=int, default=8080)
    parser.add_argument("--reset-db", action="store_true", help="Reload schema and sample_data.sql")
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
                print(f"Cannot connect to MySQL at {args.host}:{args.port} ({err2})", file=sys.stderr)
                sys.exit(1)
        else:
            print(f"Cannot connect to MySQL at {args.host}:{args.port} ({err})", file=sys.stderr)
            sys.exit(1)

    server, actual_port = bind_http_server(args.web_port)
    url = f"http://127.0.0.1:{actual_port}"
    if actual_port != args.web_port:
        print(f"Port {args.web_port} was unavailable on Windows; using port {actual_port} instead.")
    print(f"Smart Parking Dashboard running at {url} (Ctrl+C to stop)")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down dashboard server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
