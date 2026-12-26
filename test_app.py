"""
Smart Parking Management System - Integration & Concurrency Test Script
Tests:
  1. Worker login, Driver login, and role-based access control
  2. Driver slot selection (park_vehicle_in_slot) & Worker unpaid/paid exit
  3. Day-by-day revenue lookup by date
  4. Web API CRUD flow (Create, Read/Search/Filter, Update, Delete + FK check)
  5. Concurrent park_vehicle() calls using FOR UPDATE SKIP LOCKED
"""

import argparse
import json
import os
import threading
import urllib.error
import urllib.request
import mysql.connector

import web_app


def http_json(base_url, path, payload=None, token=None):
    """Send GET or POST JSON request and return (status_code, parsed_json)."""
    url = base_url + path
    headers = {}
    if token:
        headers["X-Auth-Token"] = token
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    else:
        req = urllib.request.Request(url, method="GET", headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_crud_and_roles(base_url, db_cfg):
    """Verify Worker & Driver logins, slot picking, unpaid exit, daily revenue, and CRUD."""
    results = []
    reg = "KA99CRUD01"
    phone = "9899900111"
    email = "crud.driver@gmail.com"

    # 1. Worker login
    code_wl, body_wl = http_json(base_url, "/api/login", {
        "mode": "worker",
        "username": "worker@smartpark.com",
        "password": "worker123",
    })
    assert code_wl == 200 and body_wl["session"]["role"] == "worker", f"Worker login failed: {body_wl}"
    worker_token = body_wl["token"]
    results.append(("Worker Login", "PASS", body_wl["session"]["username"]))

    # 2. Create (Register new driver & vehicle)
    code, body = http_json(base_url, "/api/register", {
        "owner_name": "Test CRUD User",
        "phone": phone,
        "email": email,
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

    # 3. Duplicate registration rejected
    code_dup, body_dup = http_json(base_url, "/api/register", {
        "owner_name": "Dup User",
        "phone": "9899900222",
        "reg_number": reg,
        "vehicle_type": "Car",
    })
    assert code_dup == 400 and "Duplicate" in body_dup["error"], f"Dup check failed: {body_dup}"
    results.append(("API Duplicate Rejection", "PASS", body_dup["error"]))

    # 4. Driver login & role restriction check (invalid login -> 401; driver cannot exit -> 403)
    code_bad_dl, _ = http_json(base_url, "/api/login", {
        "mode": "driver",
        "identifier": "0000000000",
        "reg_number": "KA00NOPE00",
    })
    assert code_bad_dl == 401, f"Expected 401 for invalid driver login, got {code_bad_dl}"
    results.append(("Invalid Driver Login Blocked", "PASS", "401 Unauthorized"))

    code_dl, body_dl = http_json(base_url, "/api/login", {
        "mode": "driver",
        "identifier": email,
        "reg_number": reg,
    })
    assert code_dl == 200 and body_dl["session"]["role"] == "driver", f"Driver login failed: {body_dl}"
    driver_token = body_dl["token"]
    results.append(("Driver Login", "PASS", f"{reg} ({email})"))

    code_forbid, _ = http_json(base_url, "/api/exit", {"reg_number": reg}, token=driver_token)
    assert code_forbid == 403, f"Expected 403 when driver tries exit, got {code_forbid}"
    results.append(("Driver Blocked From Worker Exit", "PASS", "403 Forbidden"))

    # 5. Driver chooses a specific available Car slot & parks; occupied slot cannot enter Maintenance
    _, dash_d = http_json(base_url, "/api/dashboard", token=driver_token)
    vacant_car_slot = next(s for s in dash_d["slots"] if s["slot_type"] == "Car" and s["status"] == "Vacant")
    code_dp, body_dp = http_json(base_url, "/api/driver/park", {
        "reg_number": reg,
        "slot_id": vacant_car_slot["slot_id"],
    }, token=driver_token)
    assert code_dp == 200 and body_dp["result"]["slot_number"] == vacant_car_slot["slot_number"]
    results.append(("Driver Slot Selection Park", "PASS", f"Parked at {vacant_car_slot['slot_number']}"))

    code_maint_occ, _ = http_json(base_url, "/api/slots/status", {
        "slot_id": vacant_car_slot["slot_id"],
        "status": "Maintenance",
    }, token=worker_token)
    assert code_maint_occ == 400, f"Expected 400 when marking occupied slot Maintenance, got {code_maint_occ}"
    results.append(("Occupied Slot Maintenance Blocked", "PASS", "400 Rejected"))

    # 6. Worker exits vehicle as Pending (Left Unpaid), checks Gmail & Phone, settles, blocks duplicate settle (409)
    code_ex, body_ex = http_json(base_url, "/api/exit", {
        "reg_number": reg,
        "payment_method": "UPI",
        "payment_status": "Pending",
    }, token=worker_token)
    assert code_ex == 200 and body_ex["result"]["payment_status"] == "Pending"

    _, dash_w = http_json(base_url, "/api/dashboard", token=worker_token)
    unpaid_match = [p for p in dash_w["pending_payments"] if p["reg_number"] == reg]
    assert unpaid_match and unpaid_match[0]["owner_email"] == email and unpaid_match[0]["owner_phone"] == phone
    results.append(("Unpaid Exit Contact Lookup", "PASS", f"Found {email} / {phone}"))

    pay_id = unpaid_match[0]["payment_id"]
    code_st, _ = http_json(base_url, "/api/settle-payment", {"payment_id": pay_id, "payment_method": "Cash"}, token=worker_token)
    assert code_st == 200

    code_st_dup, _ = http_json(base_url, "/api/settle-payment", {"payment_id": pay_id, "payment_method": "Cash"}, token=worker_token)
    assert code_st_dup == 409, f"Expected 409 on duplicate payment settlement, got {code_st_dup}"
    results.append(("Duplicate Payment Settlement Blocked", "PASS", "409 Conflict"))

    code_dh, body_dh = http_json(base_url, "/api/driver/history?status=Paid", token=driver_token)
    assert code_dh == 200 and any(h["reg_number"] == reg for h in body_dh["history"])
    results.append(("Driver History Filter (Paid)", "PASS", f"Found {reg} in history"))

    today_str = dash_w["today_date"]
    code_rev, body_rev = http_json(base_url, f"/api/revenue-by-date?date={today_str}", token=worker_token)
    assert code_rev == 200 and body_rev["summary"]["paid_count"] >= 1
    results.append(("Daily Revenue By Date", "PASS", f"{today_str} paid_count={body_rev['summary']['paid_count']}"))

    # 7. Worker Read/Search/Filter + Update + FK-Blocked Delete
    code_r, body_r = http_json(base_url, f"/api/vehicles?q={reg}&type=Car", token=worker_token)
    assert code_r == 200 and len(body_r["vehicles"]) == 1, f"Search failed: {body_r}"
    results.append(("API Read & Search/Filter", "PASS", f"Found {body_r['vehicles'][0]['reg_number']}"))

    code_u, body_u = http_json(base_url, "/api/vehicles/update", {
        "vehicle_id": veh_id,
        "owner_name": "Test CRUD Updated",
        "phone": phone,
        "email": email,
        "address": "Sahakara Nagar, Bengaluru",
        "reg_number": reg,
        "vehicle_type": "Car",
        "make": "Tata",
        "model": "Tiago EV",
        "color": "Blue",
    }, token=worker_token)
    assert code_u == 200 and body_u["result"]["color"] == "Blue", f"Update failed: {body_u}"
    results.append(("API Update Vehicle & Owner", "PASS", "Updated color=Blue, model=Tiago EV"))

    code_del_fk, body_del_fk = http_json(base_url, "/api/vehicles/delete", {"vehicle_id": veh_id}, token=worker_token)
    assert code_del_fk == 400 and "foreign-key" in body_del_fk["error"].lower(), f"FK check failed: {body_del_fk}"
    results.append(("API FK Delete Protection", "PASS", body_del_fk["error"]))

    # 8. Register unreferenced vehicle & delete safely
    code2, body2 = http_json(base_url, "/api/register", {
        "owner_name": "Safe Delete User",
        "phone": "9899900333",
        "reg_number": "KA99DEL02",
        "vehicle_type": "Bike",
    })
    assert code2 == 200
    del_id = body2["result"]["vehicle_id"]
    del_owner_id = body2["result"]["owner_id"]

    code_d, body_d = http_json(base_url, "/api/vehicles/delete", {"vehicle_id": del_id}, token=worker_token)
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
        cur.execute("SELECT slot_id FROM parking_slot WHERE slot_type = 'Truck' AND status = 'Vacant' ORDER BY slot_id")
        vacant_trucks = [row[0] for row in cur.fetchall()]
        if len(vacant_trucks) > 1:
            saved_slots = vacant_trucks[1:]
            fmt = ",".join(["%s"] * len(saved_slots))
            cur.execute(f"UPDATE parking_slot SET status = 'Reserved' WHERE slot_id IN ({fmt})", saved_slots)
            conn.commit()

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
    parser = argparse.ArgumentParser(description="Run CRUD, Auth, and Concurrency integration tests")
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
        results = test_crud_and_roles(base_url, db_cfg)
        results.append(test_concurrency(db_cfg))
        for name, status, detail in results:
            print(f"[{status}] {name}: {detail}")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
