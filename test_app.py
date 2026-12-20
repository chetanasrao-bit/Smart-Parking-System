"""
Smart Parking Management System - Integration & Concurrency Test Script
Tests:
  1. Web API CRUD flow (Create, Read/Search/Filter, Update, Delete)
  2. Foreign-key delete restriction when vehicle has parking history
  3. Concurrent park_vehicle() calls using FOR UPDATE SKIP LOCKED
"""

import argparse
import json
import os
import threading
import urllib.error
import urllib.request
import mysql.connector

import web_app


def http_json(base_url, path, payload=None):
    """Send GET or POST JSON request and return (status_code, parsed_json)."""
    url = base_url + path
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json"},
        )
    else:
        req = urllib.request.Request(url, method="GET")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_crud_api(base_url, db_cfg):
    """Verify full Create -> Read/Filter -> Update -> FK-Blocked Delete -> Safe Delete."""
    results = []
    reg = "KA99CRUD01"
    phone = "9899900111"

    # 1. Create
    code, body = http_json(base_url, "/api/register", {
        "owner_name": "Test CRUD User",
        "phone": phone,
        "email": "crud.test@example.com",
        "address": "Yelahanka, Bengaluru",
        "reg_number": reg,
        "vehicle_type": "Car",
        "make": "Tata",
        "model": "Tiago",
        "color": "White",
    })
    assert code == 200 and body["result"]["reg_number"] == reg, f"Create failed: {body}"
    veh_id = body["result"]["vehicle_id"]
    owner_id = body["result"]["owner_id"]
    results.append(("API Create (Register)", "PASS", f"Created vehicle_id={veh_id}"))

    # 2. Duplicate registration rejected
    code_dup, body_dup = http_json(base_url, "/api/register", {
        "owner_name": "Dup User",
        "phone": "9899900222",
        "reg_number": reg,
        "vehicle_type": "Car",
    })
    assert code_dup == 400 and "Duplicate" in body_dup["error"], f"Dup check failed: {body_dup}"
    results.append(("API Duplicate Rejection", "PASS", body_dup["error"]))

    # 3. Read & Search/Filter
    code_r, body_r = http_json(base_url, f"/api/vehicles?q={reg}&type=Car")
    assert code_r == 200 and len(body_r["vehicles"]) == 1, f"Search failed: {body_r}"
    results.append(("API Read & Search/Filter", "PASS", f"Found {body_r['vehicles'][0]['reg_number']}"))

    # 4. Update
    code_u, body_u = http_json(base_url, "/api/vehicles/update", {
        "vehicle_id": veh_id,
        "owner_name": "Test CRUD Updated",
        "phone": phone,
        "email": "crud.test@example.com",
        "address": "Sahakara Nagar, Bengaluru",
        "reg_number": reg,
        "vehicle_type": "Car",
        "make": "Tata",
        "model": "Tiago EV",
        "color": "Blue",
    })
    assert code_u == 200 and body_u["result"]["color"] == "Blue", f"Update failed: {body_u}"
    results.append(("API Update Vehicle & Owner", "PASS", "Updated color=Blue, model=Tiago EV"))

    # 5. Park & Exit to create history, then confirm FK blocks deletion
    code_p, _ = http_json(base_url, "/api/park", {"reg_number": reg})
    assert code_p == 200
    code_e, _ = http_json(base_url, "/api/exit", {"reg_number": reg, "payment_method": "UPI"})
    assert code_e == 200

    code_del_fk, body_del_fk = http_json(base_url, "/api/vehicles/delete", {"vehicle_id": veh_id})
    assert code_del_fk == 400 and "foreign-key" in body_del_fk["error"].lower(), f"FK check failed: {body_del_fk}"
    results.append(("API FK Delete Protection", "PASS", body_del_fk["error"]))

    # 6. Register unreferenced vehicle & delete safely
    code2, body2 = http_json(base_url, "/api/register", {
        "owner_name": "Safe Delete User",
        "phone": "9899900333",
        "reg_number": "KA99DEL02",
        "vehicle_type": "Bike",
    })
    assert code2 == 200
    del_id = body2["result"]["vehicle_id"]
    del_owner_id = body2["result"]["owner_id"]

    code_d, body_d = http_json(base_url, "/api/vehicles/delete", {"vehicle_id": del_id})
    assert code_d == 200 and body_d["ok"] is True
    results.append(("API Safe Delete (0 history)", "PASS", f"Deleted vehicle_id={del_id}"))

    # Clean up synthetic test rows from DB
    conn = mysql.connector.connect(**db_cfg)
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE p FROM payment p JOIN parking_record pr ON pr.record_id = p.record_id WHERE pr.vehicle_id = %s",
            (veh_id,),
        )
        cur.execute("DELETE FROM parking_record WHERE vehicle_id = %s", (veh_id,))
        cur.execute("DELETE FROM vehicle WHERE vehicle_id = %s", (veh_id,))
        cur.execute("DELETE FROM owner WHERE owner_id IN (%s, %s)", (owner_id, del_owner_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()

    return results


def test_concurrency(db_cfg):
    """Verify two threads racing for 1 remaining Truck slot never double-book."""
    conn = mysql.connector.connect(**db_cfg)
    cur = conn.cursor()
    saved_slots = []
    outcomes = []

    try:
        # Leave exactly 1 Vacant Truck slot; temporarily mark others Reserved
        cur.execute("SELECT slot_id FROM parking_slot WHERE slot_type = 'Truck' AND status = 'Vacant' ORDER BY slot_id")
        vacant_trucks = [row[0] for row in cur.fetchall()]
        if len(vacant_trucks) > 1:
            saved_slots = vacant_trucks[1:]
            fmt = ",".join(["%s"] * len(saved_slots))
            cur.execute(f"UPDATE parking_slot SET status = 'Reserved' WHERE slot_id IN ({fmt})", saved_slots)
            conn.commit()

        # Two unparked Trucks from sample_data.sql: KA04HH4021 and KA02MM4025
        barrier = threading.Barrier(2)

        def worker(reg_no):
            c = mysql.connector.connect(**db_cfg)
            wcur = c.cursor()
            try:
                barrier.wait(timeout=5)
                wcur.callproc("park_vehicle", [reg_no])
                outcomes.append((reg_no, "PARKED"))
            except mysql.connector.Error as err:
                outcomes.append((reg_no, f"REJECTED: {err.msg}"))
            finally:
                wcur.close()
                c.close()

        t1 = threading.Thread(target=worker, args=("KA04HH4021",))
        t2 = threading.Thread(target=worker, args=("KA02MM4025",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        parked_count = sum(1 for _, status in outcomes if status == "PARKED")
        rejected_count = sum(1 for _, status in outcomes if status.startswith("REJECTED"))
        assert parked_count == 1 and rejected_count == 1, f"Unexpected concurrency outcome: {outcomes}"
        return ("Concurrent park_vehicle (2 threads, 1 slot)", "PASS", str(outcomes))
    finally:
        # Clean up any active test session for KA04HH4021 / KA02MM4025 and restore slots
        for reg_no in ("KA04HH4021", "KA02MM4025"):
            cur.execute(
                """
                DELETE pr FROM parking_record pr
                JOIN vehicle v ON v.vehicle_id = pr.vehicle_id
                WHERE v.reg_number = %s AND pr.exit_time IS NULL
                """,
                (reg_no,),
            )
        if saved_slots:
            fmt = ",".join(["%s"] * len(saved_slots))
            cur.execute(f"UPDATE parking_slot SET status = 'Vacant' WHERE slot_id IN ({fmt})", saved_slots)
        conn.commit()
        cur.close()
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Run CRUD and Concurrency integration tests")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "smart_parking_db"))
    args = parser.parse_args()

    db_cfg = {
        "host": args.host,
        "port": args.port,
        "user": args.user,
        "password": args.password,
        "database": args.database,
    }
    web_app.DB_CONFIG.update(db_cfg)

    server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.DashboardHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        base_url = f"http://127.0.0.1:{port}"
        results = test_crud_api(base_url, db_cfg)
        results.append(test_concurrency(db_cfg))
        for name, status, detail in results:
            print(f"[{status}] {name}: {detail}")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
