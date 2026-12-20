"""
Smart Parking Management System - Thin Python CLI
Demonstrates vehicle registration, parking, exit/billing, and live reports
using MySQL 8 stored procedures and views via mysql-connector-python.
"""

import argparse
import os
import sys
import warnings
import mysql.connector
from mysql.connector import Error


def get_connection(args):
    """Create a MySQL connection using CLI args or environment defaults."""
    return mysql.connector.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
    )


def print_table(columns, rows):
    """Pretty-print query result rows as an aligned ASCII table."""
    if not rows:
        print("(0 rows)")
        return
    str_rows = [[("" if val is None else str(val)) for val in row] for row in rows]
    widths = [
        max(len(col), max((len(r[i]) for r in str_rows), default=0))
        for i, col in enumerate(columns)
    ]
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    header = "| " + " | ".join(col.ljust(widths[i]) for i, col in enumerate(columns)) + " |"
    print(sep)
    print(header)
    print(sep)
    for r in str_rows:
        print("| " + " | ".join(r[i].ljust(widths[i]) for i in range(len(columns))) + " |")
    print(sep)
    print(f"({len(rows)} row{'s' if len(rows) != 1 else ''})")


def call_proc(conn, proc_name, params):
    """Execute a stored procedure and print its result set."""
    cursor = conn.cursor()
    try:
        cursor.callproc(proc_name, params)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            results = cursor.stored_results() if callable(cursor.stored_results) else cursor.stored_results
            for result in results:
                cols = [desc[0] for desc in result.description]
                rows = result.fetchall()
                print_table(cols, rows)
    finally:
        cursor.close()


def cmd_register(conn, args):
    call_proc(
        conn,
        "register_vehicle",
        [
            args.owner_name,
            args.phone,
            args.email or "",
            args.address or "",
            args.reg_number,
            args.vehicle_type,
            args.make or "",
            args.model or "",
            args.color or "",
        ],
    )


def cmd_park(conn, args):
    call_proc(conn, "park_vehicle", [args.reg_number])


def cmd_exit(conn, args):
    call_proc(conn, "exit_vehicle", [args.reg_number, args.method])


def cmd_report(conn, args):
    queries = {
        "vacant": (
            "Vacant Slots per Lot & Type",
            """
            SELECT lot_name, slot_type, COUNT(*) AS vacant_slots
            FROM v_vacant_slots
            GROUP BY lot_name, slot_type
            ORDER BY lot_name, slot_type
            """,
        ),
        "occupancy": (
            "Currently Parked Vehicles",
            """
            SELECT reg_number, vehicle_type, lot_name, slot_number,
                   entry_time, running_minutes, estimated_fee
            FROM v_current_occupancy
            """,
        ),
        "revenue": (
            "Daily Revenue (Last 10 Active Days)",
            """
            SELECT revenue_date, completed_sessions, paid_sessions,
                   pending_sessions, total_billed, collected_revenue
            FROM v_daily_revenue
            LIMIT 10
            """,
        ),
    }

    targets = queries.keys() if args.kind == "all" else [args.kind]
    cursor = conn.cursor()
    try:
        for key in targets:
            title, sql = queries[key]
            print(f"\n=== {title} ===")
            cursor.execute(sql)
            cols = [desc[0] for desc in cursor.description]
            print_table(cols, cursor.fetchall())
    finally:
        cursor.close()


def interactive_menu(conn):
    """Simple interactive menu loop when no subcommand is given."""
    while True:
        print("\n--- Smart Parking Management CLI ---")
        print("1. Register Vehicle")
        print("2. Park Vehicle")
        print("3. Exit Vehicle & Pay")
        print("4. View Reports (Vacant / Occupancy / Revenue)")
        print("5. Quit")
        choice = input("Choose [1-5]: ").strip()

        try:
            if choice == "1":
                ns = argparse.Namespace(
                    owner_name=input("Owner Name: ").strip(),
                    phone=input("Phone: ").strip(),
                    email=input("Email (optional): ").strip(),
                    address=input("Address (optional): ").strip(),
                    reg_number=input("Reg Number (e.g. KA01XY1234): ").strip(),
                    vehicle_type=input("Vehicle Type (Bike/Car/SUV/Truck): ").strip(),
                    make=input("Make (optional): ").strip(),
                    model=input("Model (optional): ").strip(),
                    color=input("Color (optional): ").strip(),
                )
                cmd_register(conn, ns)
            elif choice == "2":
                reg = input("Reg Number: ").strip()
                cmd_park(conn, argparse.Namespace(reg_number=reg))
            elif choice == "3":
                reg = input("Reg Number: ").strip()
                method = input("Payment Method (Cash/Card/UPI): ").strip() or "UPI"
                cmd_exit(conn, argparse.Namespace(reg_number=reg, method=method))
            elif choice == "4":
                kind = input("Report (vacant/occupancy/revenue/all) [all]: ").strip() or "all"
                cmd_report(conn, argparse.Namespace(kind=kind))
            elif choice == "5":
                print("Goodbye.")
                break
            else:
                print("Invalid option.")
        except Error as err:
            print(f"[MySQL Error] {err.msg}")


def build_parser():
    parser = argparse.ArgumentParser(description="Smart Parking Management System CLI")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "smart_parking_db"))

    sub = parser.add_subparsers(dest="command")

    p_reg = sub.add_parser("register", help="Register owner and vehicle")
    p_reg.add_argument("--owner-name", required=True)
    p_reg.add_argument("--phone", required=True)
    p_reg.add_argument("--email", default="")
    p_reg.add_argument("--address", default="")
    p_reg.add_argument("--reg-number", required=True)
    p_reg.add_argument("--vehicle-type", required=True, choices=["Bike", "Car", "SUV", "Truck"])
    p_reg.add_argument("--make", default="")
    p_reg.add_argument("--model", default="")
    p_reg.add_argument("--color", default="")

    p_park = sub.add_parser("park", help="Park a registered vehicle")
    p_park.add_argument("--reg-number", required=True)

    p_exit = sub.add_parser("exit", help="Exit a parked vehicle and record payment")
    p_exit.add_argument("--reg-number", required=True)
    p_exit.add_argument("--method", default="UPI", choices=["Cash", "Card", "UPI"])

    p_rep = sub.add_parser("report", help="Run summary reports")
    p_rep.add_argument("--kind", default="all", choices=["vacant", "occupancy", "revenue", "all"])

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        conn = get_connection(args)
    except Error as err:
        print(f"Connection failed: {err}", file=sys.stderr)
        sys.exit(1)

    try:
        if args.command == "register":
            cmd_register(conn, args)
        elif args.command == "park":
            cmd_park(conn, args)
        elif args.command == "exit":
            cmd_exit(conn, args)
        elif args.command == "report":
            cmd_report(conn, args)
        else:
            interactive_menu(conn)
    except Error as err:
        print(f"[MySQL Error] {err.msg}", file=sys.stderr)
        sys.exit(2)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
