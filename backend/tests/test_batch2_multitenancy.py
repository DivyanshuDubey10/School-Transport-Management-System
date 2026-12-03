"""
Batch 2 — school_id multi-tenancy for core CRUD & dashboard.

Every test runs against a disposable PostgreSQL database with two fully seeded
tenants (School A and School B) so that cross-tenant reads, writes, updates and
deletes can be asserted against real composite FKs and ON DELETE RESTRICT rules.
"""
import os
import sys
import psycopg2
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

ORIGINAL_DB_NAME = os.environ.get("DB_NAME", "stms_db")
TEST_DB_NAME = "neoyatra_test_batch2"

os.environ["ENVIRONMENT"] = "development"

import database
import security
from dal import db_dal
from main import app
from middleware.rate_limiter import reset_all_rate_limits

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="module", autouse=True)
def setup_disposable_database():
    """Create an isolated database seeded with two independent school tenants."""
    old_db = os.environ.get("DB_NAME", "stms_db")
    os.environ["DB_NAME"] = TEST_DB_NAME

    admin_conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname="postgres",
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )
    admin_conn.autocommit = True
    cur = admin_conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME};")
    cur.execute(f"CREATE DATABASE {TEST_DB_NAME};")
    cur.close()
    admin_conn.close()

    database.initialize_database()

    conn = database.connect_database()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO school (school_code, school_name, is_active, timezone) "
        "VALUES ('SCH_A', 'Alpha Academy', TRUE, 'Asia/Kolkata') RETURNING school_id;"
    )
    school_a = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO school (school_code, school_name, is_active, timezone) "
        "VALUES ('SCH_B', 'Beta High', TRUE, 'Asia/Kolkata') RETURNING school_id;"
    )
    school_b = cursor.fetchone()[0]

    # Routes
    cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, 'Alpha Route 1') RETURNING route_id;", (school_a,))
    route_a1 = cursor.fetchone()[0]
    cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, 'Alpha Route 2') RETURNING route_id;", (school_a,))
    route_a2 = cursor.fetchone()[0]
    cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, 'Beta Route 1') RETURNING route_id;", (school_b,))
    route_b1 = cursor.fetchone()[0]
    cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, 'Beta Route 2') RETURNING route_id;", (school_b,))
    route_b2 = cursor.fetchone()[0]

    # Admins
    cursor.execute(
        "INSERT INTO admin (school_id, USERNAME, password, full_name) VALUES (%s, 'admin_a', %s, 'Admin Alpha') RETURNING admin_id;",
        (school_a, security.hash_password("AdminAlpha123!")),
    )
    admin_a = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO admin (school_id, USERNAME, password, full_name) VALUES (%s, 'admin_b', %s, 'Admin Beta') RETURNING admin_id;",
        (school_b, security.hash_password("AdminBeta123!")),
    )
    admin_b = cursor.fetchone()[0]

    # Buses (BUS-B2 carries a completed trip to exercise ON DELETE RESTRICT)
    cursor.execute(
        "INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password) "
        "VALUES (%s, 'BUS-A1', 'Driver Alpha', '9800000001', 40, %s, 'driver_a', %s) RETURNING bus_id;",
        (school_a, route_a1, security.hash_password("DriverAlpha123!")),
    )
    bus_a1 = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password) "
        "VALUES (%s, 'BUS-B1', 'Driver Beta', '9800000002', 30, %s, 'driver_b', %s) RETURNING bus_id;",
        (school_b, route_b1, security.hash_password("DriverBeta123!")),
    )
    bus_b1 = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password) "
        "VALUES (%s, 'BUS-B2', 'Driver Beta Two', '9800000003', 25, %s, 'driver_b2', %s) RETURNING bus_id;",
        (school_b, route_b2, security.hash_password("DriverBetaTwo123!")),
    )
    bus_b2 = cursor.fetchone()[0]

    # Parents
    cursor.execute(
        "INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password) "
        "VALUES (%s, 'Parent Alpha', '9811111111', 'Alpha Street', 'Alpha Stop 1', 'parent_a', %s) RETURNING parent_id;",
        (school_a, security.hash_password("ParentAlpha123!")),
    )
    parent_a = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password) "
        "VALUES (%s, 'Parent Beta', '9822222222', 'Beta Street', 'Beta Stop 1', 'parent_b', %s) RETURNING parent_id;",
        (school_b, security.hash_password("ParentBeta123!")),
    )
    parent_b = cursor.fetchone()[0]

    # Students
    cursor.execute(
        "INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, fee_status, fee_paid, fee_balance, transport_status) "
        "VALUES (%s, 'Student Alpha', 'Grade 5', %s, %s, 'Paid', 5000.0, 0.0, 'Active') RETURNING student_id;",
        (school_a, parent_a, route_a1),
    )
    student_a = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, fee_status, fee_paid, fee_balance, transport_status) "
        "VALUES (%s, 'Student Beta', 'Grade 6', %s, %s, 'Pending', 1000.0, 500.0, 'Active') RETURNING student_id;",
        (school_b, parent_b, route_b1),
    )
    student_b = cursor.fetchone()[0]

    # Attendance
    cursor.execute(
        "INSERT INTO attendance (school_id, student_id, bus_id, date, status) VALUES (%s, %s, %s, '2026-11-20', 'Present');",
        (school_a, student_a, bus_a1),
    )
    cursor.execute(
        "INSERT INTO attendance (school_id, student_id, bus_id, date, status) VALUES (%s, %s, %s, '2026-11-20', 'Absent');",
        (school_b, student_b, bus_b1),
    )

    # Trip on BUS-B2 so deleting that bus/route is blocked by fk_trips_bus_tenant (RESTRICT)
    cursor.execute(
        "INSERT INTO trips (school_id, bus_id, route_id, driver_name_snapshot, status) VALUES (%s, %s, %s, 'Driver Beta Two', 'completed');",
        (school_b, bus_b2, route_b2),
    )

    conn.commit()
    cursor.close()
    conn.close()

    yield {
        "school_a_id": school_a,
        "school_b_id": school_b,
        "route_a1": route_a1,
        "route_a2": route_a2,
        "route_b1": route_b1,
        "route_b2": route_b2,
        "admin_a_id": admin_a,
        "admin_b_id": admin_b,
        "bus_a1": bus_a1,
        "bus_b1": bus_b1,
        "bus_b2": bus_b2,
        "parent_a_id": parent_a,
        "parent_b_id": parent_b,
        "student_a_id": student_a,
        "student_b_id": student_b,
    }

    try:
        cleanup_conn = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5432"),
            dbname="postgres",
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "postgres"),
        )
        cleanup_conn.autocommit = True
        c = cleanup_conn.cursor()
        c.execute(f"""
            SELECT pg_terminate_backend(pg_stat_activity.pid)
            FROM pg_stat_activity
            WHERE pg_stat_activity.datname = '{TEST_DB_NAME}' AND pid <> pg_backend_pid();
        """)
        c.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME};")
        c.close()
        cleanup_conn.close()
    except Exception as e:
        print(f"Warning: could not drop test database {TEST_DB_NAME}: {e}")
    finally:
        os.environ["DB_NAME"] = ORIGINAL_DB_NAME


@pytest.fixture(autouse=True)
def clean_rate_limits():
    reset_all_rate_limits()
    yield
    reset_all_rate_limits()


def _admin(school, suffix, data):
    return {
        "Authorization": "Bearer " + security.create_access_token({
            "user_id": data[f"admin_{suffix}_id"],
            "user_type": "admin",
            "username": f"admin_{suffix}",
            "school_id": data[f"school_{suffix}_id"],
        })
    }


def _parent(school, suffix, data):
    return {
        "Authorization": "Bearer " + security.create_access_token({
            "user_id": data[f"parent_{suffix}_id"],
            "user_type": "parent",
            "username": f"parent_{suffix}",
            "parent_id": data[f"parent_{suffix}_id"],
            "school_id": data[f"school_{suffix}_id"],
        })
    }


def _driver(bus_key, username, school, data):
    return {
        "Authorization": "Bearer " + security.create_access_token({
            "user_id": data[bus_key],
            "user_type": "driver",
            "username": username,
            "bus_id": data[bus_key],
            "school_id": data[f"school_{school}_id"],
        })
    }


def _scalar(sql, params):
    conn = database.connect_database()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        conn.close()


# ===========================================================================
# 1. Tenant-scoped reads
# ===========================================================================
class TestTenantScopedReads:
    def test_student_list_is_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        rows_b = client.get("/api/v1/students", headers=_admin("b", "b", data)).json()
        names_b = [r["student_name"] for r in rows_b]
        assert "Student Beta" in names_b
        assert "Student Alpha" not in names_b

        rows_a = client.get("/api/v1/students", headers=_admin("a", "a", data)).json()
        names_a = [r["student_name"] for r in rows_a]
        assert "Student Alpha" in names_a
        assert "Student Beta" not in names_a

    def test_parent_list_is_scoped_and_search_is_case_insensitive(self, setup_disposable_database):
        data = setup_disposable_database
        rows = client.get("/api/v1/parents", headers=_admin("b", "b", data)).json()
        assert [r["parent_name"] for r in rows] == ["Parent Beta"]

        # ILIKE: lower-case search term must match capitalised stored values
        found = client.get("/api/v1/parents?search=alpha", headers=_admin("a", "a", data)).json()
        assert [r["parent_name"] for r in found] == ["Parent Alpha"]
        assert client.get("/api/v1/parents?search=alpha", headers=_admin("b", "b", data)).json() == []

    def test_bus_list_is_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        rows_b = client.get("/api/v1/buses", headers=_admin("b", "b", data)).json()
        numbers_b = {r["bus_number"] for r in rows_b}
        assert numbers_b == {"BUS-B1", "BUS-B2"}
        # Case-insensitive ILIKE search inside the tenant
        assert [r["bus_number"] for r in client.get("/api/v1/buses?search=beta", headers=_admin("b", "b", data)).json()] == ["BUS-B1", "BUS-B2"]

        rows_a = client.get("/api/v1/buses", headers=_admin("a", "a", data)).json()
        assert {r["bus_number"] for r in rows_a} == {"BUS-A1"}

    def test_route_list_is_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        rows_a = client.get("/api/v1/routes", headers=_admin("a", "a", data)).json()
        assert {r["route_name"] for r in rows_a} == {"Alpha Route 1", "Alpha Route 2"}

        rows_b = client.get("/api/v1/routes", headers=_admin("b", "b", data)).json()
        assert {r["route_name"] for r in rows_b} == {"Beta Route 1", "Beta Route 2"}

        search = client.get("/api/v1/routes?search=beta%20route", headers=_admin("b", "b", data)).json()
        assert len(search) == 2

    def test_attendance_list_is_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        rows_b = client.get("/api/v1/attendance", headers=_admin("b", "b", data)).json()
        assert [r["student_name"] for r in rows_b] == ["Student Beta"]
        rows_a = client.get("/api/v1/attendance", headers=_admin("a", "a", data)).json()
        assert [r["student_name"] for r in rows_a] == ["Student Alpha"]

    def test_parent_children_are_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        rows = client.get("/api/v1/parents/my-children", headers=_parent("a", "a", data)).json()
        assert [r["student_name"] for r in rows] == ["Student Alpha"]

    def test_dashboard_metrics_are_scoped(self, setup_disposable_database):
        data = setup_disposable_database

        summary_b = client.get("/api/v1/dashboard", headers=_admin("b", "b", data)).json()
        assert summary_b["stats"] == {
            "total_students": 1,
            "active_buses": 2,
            "designated_routes": 2,
            "total_parents": 1,
        }
        assert sorted(r["route_name"] for r in summary_b["route_occupancy"]) == ["Beta Route 1", "Beta Route 2"]
        occupied = {r["route_name"]: r for r in summary_b["route_occupancy"]}
        assert occupied["Beta Route 1"]["students"] == 1
        assert occupied["Beta Route 1"]["capacity"] == 30
        assert occupied["Beta Route 2"]["students"] == 0
        assert occupied["Beta Route 2"]["capacity"] == 25
        assert summary_b["fee_status"] == {"paid": 0, "pending": 1}

        summary_a = client.get("/api/v1/dashboard", headers=_admin("a", "a", data)).json()
        assert summary_a["stats"] == {
            "total_students": 1,
            "active_buses": 1,
            "designated_routes": 2,
            "total_parents": 1,
        }
        assert [r["route_name"] for r in summary_a["route_occupancy"]] == ["Alpha Route 1", "Alpha Route 2"]
        assert summary_a["fee_status"] == {"paid": 1, "pending": 0}

        stats_b = client.get("/api/v1/dashboard/stats", headers=_admin("b", "b", data)).json()
        assert stats_b == {"total_students": 1, "total_buses": 2, "total_routes": 2}
        fees_b = client.get("/api/v1/dashboard/fees", headers=_admin("b", "b", data)).json()
        assert fees_b == {"fully_paid": 0, "pending": 1}


# ===========================================================================
# 2. Tenant-scoped creates & reference validation
# ===========================================================================
class TestTenantScopedCreates:
    def test_student_requires_route_id(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/students",
            json={"student_name": "No Route Kid", "student_class": "3A", "parent_id": data["parent_b_id"]},
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 400
        assert "route_id" in resp.json()["detail"]

    def test_student_rejects_foreign_parent(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/students",
            json={
                "student_name": "Cross Tenant Kid",
                "student_class": "3A",
                "parent_id": data["parent_a_id"],
                "route_id": data["route_b1"],
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 400
        assert _scalar(
            "SELECT COUNT(*) FROM student WHERE school_id = %s AND student_name = 'Cross Tenant Kid';",
            (data["school_b_id"],),
        ) == 0

    def test_student_rejects_foreign_route(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/students",
            json={
                "student_name": "Cross Route Kid",
                "student_class": "3A",
                "parent_id": data["parent_b_id"],
                "route_id": data["route_a1"],
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 400
        assert _scalar(
            "SELECT COUNT(*) FROM student WHERE school_id = %s AND student_name = 'Cross Route Kid';",
            (data["school_b_id"],),
        ) == 0

    def test_student_created_with_explicit_school_id(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/students",
            json={
                "student_name": "Tenant Owned Kid",
                "student_class": "2B",
                "parent_id": data["parent_b_id"],
                "route_id": data["route_b1"],
                "fee_paid": 100.0,
                "fee_balance": 50.0,
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 201
        assert _scalar(
            "SELECT school_id FROM student WHERE student_name = 'Tenant Owned Kid' AND school_id = %s;",
            (data["school_b_id"],),
        ) == data["school_b_id"]

    def test_bus_rejects_foreign_route(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/buses",
            json={
                "bus_number": "BUS-B-X",
                "driver_name": "Cross Driver",
                "driver_phone": "9800000099",
                "capacity": 20,
                "route_id": data["route_a1"],
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 400
        assert _scalar("SELECT COUNT(*) FROM bus WHERE bus_number = 'BUS-B-X';", ()) == 0

    def test_route_create_and_delete_are_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post("/api/v1/routes", json={"route_name": "Beta Route 3"}, headers=_admin("b", "b", data))
        assert resp.status_code == 201
        route_id = _scalar("SELECT route_id FROM route WHERE route_name = 'Beta Route 3' AND school_id = %s;", (data["school_b_id"],))
        assert route_id is not None
        assert "Beta Route 3" not in {r["route_name"] for r in client.get("/api/v1/routes", headers=_admin("a", "a", data)).json()}

        # Cross-tenant delete is a 404 and leaves the row intact
        assert client.delete(f"/api/v1/routes/{route_id}", headers=_admin("a", "a", data)).status_code == 404
        assert _scalar("SELECT COUNT(*) FROM route WHERE route_id = %s;", (route_id,)) == 1

        assert client.delete(f"/api/v1/routes/{route_id}", headers=_admin("b", "b", data)).status_code == 200


# ===========================================================================
# 3. Cross-tenant updates & deletes
# ===========================================================================
class TestCrossTenantMutationIsolation:
    def test_student_update_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.put(
            f"/api/v1/students/{data['student_a_id']}",
            json={
                "student_name": "Hijacked Name",
                "student_class": "9Z",
                "parent_id": data["parent_b_id"],
                "route_id": data["route_b1"],
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 404
        assert _scalar("SELECT student_name FROM student WHERE student_id = %s;", (data["student_a_id"],)) == "Student Alpha"
        assert _scalar("SELECT route_id FROM student WHERE student_id = %s;", (data["student_a_id"],)) == data["route_a1"]

    def test_parent_update_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.put(
            f"/api/v1/parents/{data['parent_a_id']}",
            json={
                "parent_name": "Hijacked Parent",
                "phone": "9000000000",
                "address": "Nowhere",
                "pickup_point": "Nowhere",
                "username": "parent_a_hijacked",
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 404
        assert _scalar("SELECT parent_name FROM parent WHERE parent_id = %s;", (data["parent_a_id"],)) == "Parent Alpha"

    def test_bus_update_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.put(
            f"/api/v1/buses/{data['bus_a1']}",
            json={
                "bus_number": "BUS-HIJACK",
                "driver_name": "Hijacker",
                "driver_phone": "9000000001",
                "capacity": 5,
                "route_id": data["route_b1"],
            },
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 404
        assert _scalar("SELECT bus_number FROM bus WHERE bus_id = %s;", (data["bus_a1"],)) == "BUS-A1"

    def test_route_update_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.put(
            f"/api/v1/routes/{data['route_a1']}",
            json={"route_name": "Hijacked Route"},
            headers=_admin("b", "b", data),
        )
        assert resp.status_code == 404
        assert _scalar("SELECT route_name FROM route WHERE route_id = %s;", (data["route_a1"],)) == "Alpha Route 1"

    def test_non_admin_cannot_reach_crud(self, setup_disposable_database):
        data = setup_disposable_database
        assert client.get("/api/v1/students", headers=_parent("a", "a", data)).status_code == 403
        assert client.get("/api/v1/buses", headers=_parent("a", "a", data)).status_code == 403
        assert client.get("/api/v1/dashboard", headers=_parent("a", "a", data)).status_code == 403

    def test_deletes_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        headers_b = _admin("b", "b", data)
        assert client.delete(f"/api/v1/students/{data['student_a_id']}", headers=headers_b).status_code == 404
        assert client.delete(f"/api/v1/parents/{data['parent_a_id']}", headers=headers_b).status_code == 404
        assert client.delete(f"/api/v1/buses/{data['bus_a1']}", headers=headers_b).status_code == 404
        assert client.delete(f"/api/v1/routes/{data['route_a1']}", headers=headers_b).status_code == 404

        assert _scalar("SELECT COUNT(*) FROM student WHERE student_id = %s;", (data["student_a_id"],)) == 1
        assert _scalar("SELECT COUNT(*) FROM parent WHERE parent_id = %s;", (data["parent_a_id"],)) == 1
        assert _scalar("SELECT COUNT(*) FROM bus WHERE bus_id = %s;", (data["bus_a1"],)) == 1
        assert _scalar("SELECT COUNT(*) FROM route WHERE route_id = %s;", (data["route_a1"],)) == 1

    def test_update_bus_applies_and_validates_route_id(self, setup_disposable_database):
        data = setup_disposable_database
        payload = {
            "bus_number": "BUS-B1",
            "driver_name": "Driver Beta",
            "driver_phone": "9800000002",
            "capacity": 30,
            "route_id": data["route_b2"],
        }
        resp = client.put(f"/api/v1/buses/{data['bus_b1']}", json=payload, headers=_admin("b", "b", data))
        assert resp.status_code == 200
        assert _scalar("SELECT route_id FROM bus WHERE bus_id = %s;", (data["bus_b1"],)) == data["route_b2"]

        # Foreign tenant route is rejected and the stored route is unchanged
        payload["route_id"] = data["route_a1"]
        resp = client.put(f"/api/v1/buses/{data['bus_b1']}", json=payload, headers=_admin("b", "b", data))
        assert resp.status_code == 404
        assert _scalar("SELECT route_id FROM bus WHERE bus_id = %s;", (data["bus_b1"],)) == data["route_b2"]

        # Omitting route_id keeps the current assignment
        payload.pop("route_id")
        resp = client.put(f"/api/v1/buses/{data['bus_b1']}", json=payload, headers=_admin("b", "b", data))
        assert resp.status_code == 200
        assert _scalar("SELECT route_id FROM bus WHERE bus_id = %s;", (data["bus_b1"],)) == data["route_b2"]

        # Restore the original assignment
        payload["route_id"] = data["route_b1"]
        assert client.put(f"/api/v1/buses/{data['bus_b1']}", json=payload, headers=_admin("b", "b", data)).status_code == 200

    def test_delete_bus_restricted_by_trip(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.delete(f"/api/v1/buses/{data['bus_b2']}", headers=_admin("b", "b", data))
        assert resp.status_code == 409
        assert "referenc" in resp.json()["detail"].lower()
        assert _scalar("SELECT COUNT(*) FROM bus WHERE bus_id = %s;", (data["bus_b2"],)) == 1

    def test_delete_route_restricted_by_trip(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.delete(f"/api/v1/routes/{data['route_b2']}", headers=_admin("b", "b", data))
        assert resp.status_code == 409
        assert _scalar("SELECT COUNT(*) FROM route WHERE route_id = %s;", (data["route_b2"],)) == 1
        assert _scalar("SELECT COUNT(*) FROM bus WHERE bus_id = %s;", (data["bus_b2"],)) == 1

    def test_delete_student_and_parent_within_tenant(self, setup_disposable_database):
        data = setup_disposable_database
        headers_b = _admin("b", "b", data)

        assert client.post(
            "/api/v1/parents",
            json={
                "parent_name": "Temp Parent",
                "phone": "9833333333",
                "address": "Temp Street",
                "pickup_point": "Temp Stop",
                "username": "temp_parent_b",
                "password": "TempParent123!",
            },
            headers=headers_b,
        ).status_code == 201
        temp_parent = _scalar("SELECT parent_id FROM parent WHERE username = 'temp_parent_b' AND school_id = %s;", (data["school_b_id"],))

        assert client.post(
            "/api/v1/students",
            json={"student_name": "Temp Student", "student_class": "1A", "parent_id": temp_parent, "route_id": data["route_b1"]},
            headers=headers_b,
        ).status_code == 201
        temp_student = _scalar("SELECT student_id FROM student WHERE student_name = 'Temp Student' AND school_id = %s;", (data["school_b_id"],))

        # Student deletion is tenant-scoped and removes dependent attendance/requests
        assert client.delete(f"/api/v1/students/{temp_student}", headers=headers_b).status_code == 200
        assert _scalar("SELECT COUNT(*) FROM student WHERE student_id = %s;", (temp_student,)) == 0

        assert client.delete(f"/api/v1/parents/{temp_parent}", headers=headers_b).status_code == 200
        assert _scalar("SELECT COUNT(*) FROM parent WHERE parent_id = %s;", (temp_parent,)) == 0


# ===========================================================================
# 4. Attendance, requests and DAL fail-closed behaviour
# ===========================================================================
class TestAttendanceAndRequestIsolation:
    def test_attendance_history_cross_tenant_404(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.get(f"/api/v1/attendance/student/{data['student_a_id']}", headers=_admin("b", "b", data))
        assert resp.status_code == 404

        own = client.get(f"/api/v1/attendance/student/{data['student_a_id']}", headers=_admin("a", "a", data))
        assert own.status_code == 200
        assert own.json()[0]["attendance_status"] == "Present"

    def test_driver_cannot_mark_foreign_student(self, setup_disposable_database):
        data = setup_disposable_database
        driver_b = _driver("bus_b1", "driver_b", "b", data)
        resp = client.post(
            "/api/v1/attendance/mark",
            json={"date": "2026-12-01", "records": [{"student_id": data["student_a_id"], "status": "Present"}]},
            headers=driver_b,
        )
        assert resp.status_code == 400
        assert _scalar(
            "SELECT COUNT(*) FROM attendance WHERE student_id = %s AND date = DATE '2026-12-01';",
            (data["student_a_id"],),
        ) == 0

        # The same driver can mark their own student
        own = client.post(
            "/api/v1/attendance/mark",
            json={"date": "2026-12-01", "records": [{"student_id": data["student_b_id"], "status": "Present"}]},
            headers=driver_b,
        )
        assert own.status_code == 201
        assert _scalar(
            "SELECT school_id FROM attendance WHERE student_id = %s AND date = DATE '2026-12-01';",
            (data["student_b_id"],),
        ) == data["school_b_id"]

    def test_parent_cannot_request_for_foreign_student(self, setup_disposable_database):
        data = setup_disposable_database
        resp = client.post(
            "/api/v1/requests",
            json={"student_id": data["student_b_id"], "requested_pickup_point": "Hijacked Gate"},
            headers=_parent("a", "a", data),
        )
        assert resp.status_code == 404
        assert _scalar(
            "SELECT COUNT(*) FROM transport_change_request WHERE student_id = %s;",
            (data["student_b_id"],),
        ) == 0

    def test_request_ownership_within_tenant_still_enforced(self, setup_disposable_database):
        data = setup_disposable_database
        # Create a second parent in School A so the student exists but ownership fails
        headers_a = _admin("a", "a", data)
        assert client.post(
            "/api/v1/parents",
            json={
                "parent_name": "Other Alpha Parent",
                "phone": "9844444444",
                "address": "Other Street",
                "pickup_point": "Other Stop",
                "username": "other_parent_a",
                "password": "OtherParent123!",
            },
            headers=headers_a,
        ).status_code == 201
        other_id = _scalar("SELECT parent_id FROM parent WHERE username = 'other_parent_a';", ())
        other_token = "Bearer " + security.create_access_token({
            "user_id": other_id,
            "user_type": "parent",
            "username": "other_parent_a",
            "parent_id": other_id,
            "school_id": data["school_a_id"],
        })
        resp = client.post(
            "/api/v1/requests",
            json={"student_id": data["student_a_id"], "requested_pickup_point": "Not My Child Gate"},
            headers={"Authorization": other_token},
        )
        assert resp.status_code == 403

    def test_request_list_and_decisions_are_tenant_scoped(self, setup_disposable_database):
        data = setup_disposable_database
        headers_a = _admin("a", "a", data)
        headers_b = _admin("b", "b", data)

        # Dedicated student for the approval flow
        assert client.post(
            "/api/v1/students",
            json={
                "student_name": "Approve Target",
                "student_class": "4A",
                "parent_id": data["parent_a_id"],
                "route_id": data["route_a2"],
            },
            headers=headers_a,
        ).status_code == 201
        target_id = _scalar("SELECT student_id FROM student WHERE student_name = 'Approve Target' AND school_id = %s;", (data["school_a_id"],))

        assert client.post(
            "/api/v1/requests",
            json={"student_id": target_id, "requested_pickup_point": "New Alpha Gate"},
            headers=_parent("a", "a", data),
        ).status_code == 201
        request_id = _scalar(
            "SELECT request_id FROM transport_change_request WHERE student_id = %s AND status = 'Pending';",
            (target_id,),
        )
        assert request_id is not None

        # Cross-tenant visibility and decisions are impossible
        assert target_id not in {r["student_id"] for r in client.get("/api/v1/requests", headers=headers_b).json()}
        assert request_id in {r["request_id"] for r in client.get("/api/v1/requests", headers=headers_a).json()}
        assert client.put(f"/api/v1/requests/{request_id}/approve", json={}, headers=headers_b).status_code == 404
        assert client.put(f"/api/v1/requests/{request_id}/reject", headers=headers_b).status_code == 404
        assert _scalar("SELECT status FROM transport_change_request WHERE request_id = %s;", (request_id,)) == "Pending"

        # Approving with a foreign route id fails without changing anything
        assert client.put(
            f"/api/v1/requests/{request_id}/approve",
            json={"new_route_id": data["route_b1"]},
            headers=headers_a,
        ).status_code == 400
        assert _scalar("SELECT route_id FROM student WHERE student_id = %s;", (target_id,)) == data["route_a2"]

        # Same-tenant approval resolves a valid route inside the school
        assert client.put(f"/api/v1/requests/{request_id}/approve", json={}, headers=headers_a).status_code == 200
        assert _scalar("SELECT route_id FROM student WHERE student_id = %s;", (target_id,)) == data["route_a2"]
        assert _scalar("SELECT status FROM transport_change_request WHERE request_id = %s;", (request_id,)) == "Approved"

        # Explicit route change is applied
        assert client.post(
            "/api/v1/requests",
            json={"student_id": target_id, "requested_pickup_point": "Second Gate"},
            headers=_parent("a", "a", data),
        ).status_code == 201
        second_id = _scalar(
            "SELECT request_id FROM transport_change_request WHERE student_id = %s AND status = 'Pending';",
            (target_id,),
        )
        assert client.put(
            f"/api/v1/requests/{second_id}/approve",
            json={"new_route_id": data["route_a1"]},
            headers=headers_a,
        ).status_code == 200
        assert _scalar("SELECT route_id FROM student WHERE student_id = %s;", (target_id,)) == data["route_a1"]

        # Cross-tenant reject also cannot see the request
        assert client.put(f"/api/v1/requests/{second_id}/reject", headers=headers_b).status_code == 404

    def test_dal_fails_closed_without_school_id(self):
        with pytest.raises(ValueError):
            db_dal.get_all_students(school_id=None)
        with pytest.raises(ValueError):
            db_dal.get_all_buses(school_id=0)
        with pytest.raises(ValueError):
            db_dal.get_dashboard_stats(school_id=None)
        with pytest.raises(ValueError):
            db_dal.get_all_parents(school_id=None)
