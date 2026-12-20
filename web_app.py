"""
Smart Parking Management System - Interactive Web Dashboard Server
Serves dashboard.html and exposes JSON API endpoints backed by MySQL 8
stored procedures, views, and analytics queries.
"""

import argparse
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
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


VALID_VEHICLE_TYPES = ("Bike", "Car", "SUV", "Truck")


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
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT vehicle_id, owner_id, vehicle_type FROM vehicle WHERE vehicle_id = %s",
                (vehicle_id,),
            )
            existing = cur.fetchone()
            if not existing:
                return None, "Vehicle not found."

            # Block changing vehicle_type while parked so slot_type integrity stays valid
            if existing["vehicle_type"] != vehicle_type:
                cur.execute(
                    "SELECT 1 FROM parking_record WHERE vehicle_id = %s AND exit_time IS NULL LIMIT 1",
                    (vehicle_id,),
                )
                if cur.fetchone():
                    raise ValueError(
                        "Cannot change vehicle type while the vehicle has an active parking session."
                    )

            conn.start_transaction()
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
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT vehicle_id, reg_number FROM vehicle WHERE vehicle_id = %s",
                (vehicle_id,),
            )
            row = cur.fetchone()
            if not row:
                return None, "Vehicle not found."

            conn.start_transaction()
            cur.execute("DELETE FROM vehicle WHERE vehicle_id = %s", (vehicle_id,))
            conn.commit()
            return row, None
        except IntegrityError as err:
            if conn.in_transaction:
                conn.rollback()
            if err.errno == 1451:
                raise ValueError(
                    f"Cannot delete {row['reg_number']}: vehicle has existing parking history records (foreign-key constraint fk_record_vehicle)."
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


def call_proc_one(proc_name, params):
    """Call a MySQL stored procedure and return its first result row."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.callproc(proc_name, params)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                results = cur.stored_results() if callable(cur.stored_results) else cur.stored_results
                for res in results:
                    cols = [d[0] for d in res.description]
                    row = res.fetchone()
                    return dict(zip(cols, row)) if row else {}
            return {}
        finally:
            cur.close()
    finally:
        conn.close()


def fetch_dashboard_payload():
    """Gather live slot map, KPIs, and all analytical reports from MySQL."""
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

            rev_summary = query_all(
                cur,
                """
                SELECT
                    COUNT(pr.record_id) AS completed_sessions,
                    COALESCE(SUM(CASE WHEN p.payment_status = 'Paid'    THEN p.amount ELSE 0 END), 0) AS collected_revenue,
                    COALESCE(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 0) AS pending_revenue
                FROM parking_record pr
                LEFT JOIN payment p ON p.record_id = pr.record_id
                WHERE pr.exit_time IS NOT NULL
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

            peak_hours = query_all(
                cur,
                """
                WITH RECURSIVE hours AS (
                    SELECT 0 AS hour_of_day
                    UNION ALL
                    SELECT hour_of_day + 1 FROM hours WHERE hour_of_day < 23
                ),
                active_days AS (
                    SELECT DISTINCT DATE(entry_time) AS cal_date FROM parking_record
                ),
                hourly_entries AS (
                    SELECT HOUR(entry_time) AS hour_of_day, COUNT(*) AS total_entries
                    FROM parking_record GROUP BY HOUR(entry_time)
                ),
                hourly_concurrency AS (
                    SELECT h.hour_of_day, d.cal_date, COUNT(pr.record_id) AS concurrent_count
                    FROM hours h
                    CROSS JOIN active_days d
                    LEFT JOIN parking_record pr
                        ON pr.entry_time < TIMESTAMP(d.cal_date, MAKETIME(h.hour_of_day, 59, 59)) + INTERVAL 1 SECOND
                       AND (pr.exit_time IS NULL OR pr.exit_time >= TIMESTAMP(d.cal_date, MAKETIME(h.hour_of_day, 0, 0)))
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
                ORDER BY h.hour_of_day
                """,
            )

            daily_revenue = query_all(
                cur,
                """
                SELECT revenue_date, completed_sessions, total_billed, collected_revenue, pending_amount
                FROM v_daily_revenue
                ORDER BY revenue_date DESC
                LIMIT 12
                """,
            )

            payment_methods = query_all(
                cur,
                """
                SELECT
                    p.payment_method,
                    COUNT(*) AS total_transactions,
                    ROUND(SUM(CASE WHEN p.payment_status = 'Paid'    THEN p.amount ELSE 0 END), 2) AS collected_revenue,
                    ROUND(SUM(CASE WHEN p.payment_status = 'Pending' THEN p.amount ELSE 0 END), 2) AS pending_revenue,
                    ROUND(
                        100.0 * SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END)
                        / NULLIF(SUM(SUM(CASE WHEN p.payment_status = 'Paid' THEN p.amount ELSE 0 END)) OVER (), 0),
                        2
                    ) AS share_of_collected_pct
                FROM payment p
                GROUP BY p.payment_method
                ORDER BY collected_revenue DESC
                """,
            )

            overstays = query_all(
                cur,
                """
                SELECT
                    pr.record_id, v.reg_number, v.vehicle_type, pl.lot_name, ps.slot_number,
                    ROUND(
                        (CASE WHEN pr.exit_time IS NULL THEN TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW())
                              ELSE pr.duration_minutes END) / 60.0,
                        2
                    ) AS duration_hours,
                    CASE WHEN pr.exit_time IS NULL THEN 'Active Overstay' ELSE 'Completed Overstay' END AS overstay_status,
                    COALESCE(pr.fee, calculate_fee(v.vehicle_type, pr.entry_time, NOW())) AS fee_or_estimate
                FROM parking_record pr
                JOIN vehicle v       ON v.vehicle_id = pr.vehicle_id
                JOIN parking_slot ps ON ps.slot_id   = pr.slot_id
                JOIN parking_lot pl  ON pl.lot_id    = ps.lot_id
                WHERE (pr.exit_time IS NULL AND TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()) > 1440)
                   OR (pr.exit_time IS NOT NULL AND pr.duration_minutes > 1440)
                ORDER BY duration_hours DESC
                """,
            )

            pending_payments = query_all(
                cur,
                """
                SELECT
                    p.payment_id, v.reg_number, o.name AS owner_name,
                    p.payment_method, p.amount AS amount_due
                FROM payment p
                JOIN parking_record pr ON pr.record_id = p.record_id
                JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
                JOIN owner o           ON o.owner_id   = v.owner_id
                WHERE p.payment_status = 'Pending'
                ORDER BY pr.exit_time DESC
                """,
            )

            top_parkers = query_all(
                cur,
                """
                SELECT
                    o.name AS owner_name, o.phone,
                    COUNT(DISTINCT v.vehicle_id) AS vehicles_owned,
                    COUNT(pr.record_id)          AS total_visits,
                    ROUND(SUM(COALESCE(pr.duration_minutes, TIMESTAMPDIFF(MINUTE, pr.entry_time, NOW()))) / 60.0, 1) AS total_hours_parked,
                    ROUND(COALESCE(SUM(pr.fee), 0), 2) AS total_fee_billed
                FROM owner o
                JOIN vehicle v         ON v.owner_id    = o.owner_id
                JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
                GROUP BY o.owner_id, o.name, o.phone
                ORDER BY total_visits DESC, total_fee_billed DESC
                LIMIT 5
                """,
            )

            avg_by_type = query_all(
                cur,
                """
                SELECT
                    v.vehicle_type,
                    COUNT(pr.record_id) AS completed_sessions,
                    ROUND(AVG(pr.duration_minutes), 1)      AS avg_duration_minutes,
                    ROUND(AVG(pr.duration_minutes) / 60, 2) AS avg_duration_hours,
                    ROUND(AVG(pr.fee), 2)                   AS avg_fee
                FROM parking_record pr
                JOIN vehicle v ON v.vehicle_id = pr.vehicle_id
                WHERE pr.exit_time IS NOT NULL
                GROUP BY v.vehicle_type
                ORDER BY avg_duration_minutes DESC
                """,
            )

            vehicles = fetch_vehicles(cur)

            return {
                "summary": {**slot_summary, **rev_summary},
                "lots": lots,
                "slots": slots,
                "occupancy": occupancy,
                "parkable_vehicles": parkable_vehicles,
                "vehicles": vehicles,
                "peak_hours": peak_hours,
                "daily_revenue": daily_revenue,
                "payment_methods": payment_methods,
                "overstays": overstays,
                "pending_payments": pending_payments,
                "top_parkers": top_parkers,
                "avg_by_type": avg_by_type,
            }
        finally:
            cur.close()
    finally:
        conn.close()


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler serving the dashboard UI and JSON API endpoints."""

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
        pass  # Keep console clean

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            with open(DASHBOARD_HTML_PATH, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/dashboard":
            try:
                self.send_json(200, fetch_dashboard_payload())
            except Error as err:
                self.send_json(500, {"error": format_mysql_error(err)})
            return

        if path == "/api/vehicles":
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

            if self.path == "/api/vehicles/update":
                updated, err_msg = update_vehicle_and_owner(data)
                if err_msg:
                    self.send_json(404, {"error": err_msg})
                    return
                self.send_json(200, {"result": updated})
                return

            if self.path == "/api/vehicles/delete":
                vehicle_id = int(data["vehicle_id"])
                deleted, err_msg = delete_vehicle_by_id(vehicle_id)
                if err_msg:
                    self.send_json(404, {"error": err_msg})
                    return
                self.send_json(200, {"ok": True, "deleted": deleted})
                return

            if self.path == "/api/park":
                res = call_proc_one("park_vehicle", [data.get("reg_number", "")])
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/exit":
                res = call_proc_one(
                    "exit_vehicle",
                    [data.get("reg_number", ""), data.get("payment_method", "UPI")],
                )
                self.send_json(200, {"result": res})
                return

            if self.path == "/api/settle-payment":
                payment_id = int(data["payment_id"])
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    try:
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


def main():
    parser = argparse.ArgumentParser(description="Smart Parking Interactive Web Dashboard")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "smart_parking_db"))
    parser.add_argument("--web-port", type=int, default=8080)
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
        conn = get_conn()
        conn.close()
    except Error as err:
        print(f"Cannot connect to MySQL at {args.host}:{args.port} ({err})", file=sys.stderr)
        sys.exit(1)

    url = f"http://127.0.0.1:{args.web_port}"
    server = ThreadingHTTPServer(("127.0.0.1", args.web_port), DashboardHandler)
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
