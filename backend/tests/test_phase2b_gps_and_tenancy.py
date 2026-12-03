import os
import sys
import uuid
import datetime
import psycopg2
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

ORIGINAL_DB_NAME = os.environ.get("DB_NAME", "stms_db")
TEST_DB_NAME = "neoyatra_test_phase2b"

os.environ["ENVIRONMENT"] = "development"

import database
import security
from dal import db_dal
from main import app
from middleware.rate_limiter import reset_all_rate_limits
from middleware.db_retry import with_psycopg2_retry

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="module", autouse=True)
def setup_disposable_database():
    """Create a completely isolated disposable PostgreSQL database for live Phase 2B integration tests."""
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

    # Apply all Alembic migrations (0001 -> 0005)
    database.initialize_database()

    # Seed test entities across 2 active schools and 1 suspended school
    conn = database.connect_database()
    cursor = conn.cursor()

    # School A
    cursor.execute("""
        INSERT INTO school (school_code, school_name, is_active, timezone)
        VALUES ('SCH_A', 'Alpha Academy', TRUE, 'Asia/Kolkata')
        RETURNING school_id;
    """)
    school_a_id = cursor.fetchone()[0]

    # School B
    cursor.execute("""
        INSERT INTO school (school_code, school_name, is_active, timezone)
        VALUES ('SCH_B', 'Beta High', TRUE, 'Asia/Kolkata')
        RETURNING school_id;
    """)
    school_b_id = cursor.fetchone()[0]

    # Suspended School
    cursor.execute("""
        INSERT INTO school (school_code, school_name, is_active, timezone)
        VALUES ('SCH_SUSP', 'Suspended Institution', FALSE, 'Asia/Kolkata')
        RETURNING school_id;
    """)
    school_susp_id = cursor.fetchone()[0]

    # School A Service Area (Delhi coordinates)
    cursor.execute("""
        INSERT INTO school_service_area (school_id, area_name, bbox_lat_min, bbox_lat_max, bbox_lng_min, bbox_lng_max, is_active)
        VALUES (%s, 'Delhi NCR Metropolitan', 28.4000, 28.9000, 77.0000, 77.5000, TRUE);
    """, (school_a_id,))

    # School A Route & Stops
    cursor.execute("""
        INSERT INTO route (school_id, route_name)
        VALUES (%s, 'Alpha Route 1')
        RETURNING route_id;
    """, (school_a_id,))
    route_a_id = cursor.fetchone()[0]

    cursor.execute("""
        INSERT INTO route_stop (school_id, route_id, stop_name, sequence, latitude, longitude, stop_type, geofence_radius_m)
        VALUES
        (%s, %s, 'Alpha School Campus', 1, 28.6139, 77.2090, 'school', 100),
        (%s, %s, 'Alpha Stop 1', 2, 28.6200, 77.2150, 'stop', 50),
        (%s, %s, 'Alpha Stop 2', 3, 28.6300, 77.2250, 'stop', 50);
    """, (school_a_id, route_a_id, school_a_id, route_a_id, school_a_id, route_a_id))

    # School B Route
    cursor.execute("""
        INSERT INTO route (school_id, route_name)
        VALUES (%s, 'Beta Route 1')
        RETURNING route_id;
    """, (school_b_id,))
    route_b_id = cursor.fetchone()[0]

    # School A Bus (with driver credentials)
    cursor.execute("""
        INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
        VALUES (%s, 'BUS-A1', 'Driver Alpha', '9800000001', 40, %s, 'driver_a', %s)
        RETURNING bus_id;
    """, (school_a_id, route_a_id, security.hash_password("DriverAlpha123!")))
    bus_a_id = cursor.fetchone()[0]

    # School B Bus
    cursor.execute("""
        INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
        VALUES (%s, 'BUS-B1', 'Driver Beta', '9800000002', 35, %s, 'driver_b', %s)
        RETURNING bus_id;
    """, (school_b_id, route_b_id, security.hash_password("DriverBeta123!")))
    bus_b_id = cursor.fetchone()[0]

    # School A Admin
    cursor.execute("""
        INSERT INTO admin (school_id, USERNAME, password, full_name)
        VALUES (%s, 'admin_a', %s, 'Admin Alpha')
        RETURNING admin_id;
    """, (school_a_id, security.hash_password("AdminAlpha123!")))
    admin_a_id = cursor.fetchone()[0]

    # School B Admin
    cursor.execute("""
        INSERT INTO admin (school_id, USERNAME, password, full_name)
        VALUES (%s, 'admin_b', %s, 'Admin Beta')
        RETURNING admin_id;
    """, (school_b_id, security.hash_password("AdminBeta123!")))
    admin_b_id = cursor.fetchone()[0]

    # Suspended School Admin
    cursor.execute("""
        INSERT INTO admin (school_id, USERNAME, password, full_name)
        VALUES (%s, 'admin_susp', %s, 'Admin Suspended')
        RETURNING admin_id;
    """, (school_susp_id, security.hash_password("AdminSusp123!")))
    admin_susp_id = cursor.fetchone()[0]

    # School A Parent & Student
    cursor.execute("""
        INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password)
        VALUES (%s, 'Parent Alpha', '9811111111', 'Sector 14', 'Alpha Stop 1', 'parent_a', %s)
        RETURNING parent_id;
    """, (school_a_id, security.hash_password("ParentAlpha123!")))
    parent_a_id = cursor.fetchone()[0]

    cursor.execute("""
        INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, fee_paid, fee_balance, transport_status)
        VALUES (%s, 'Student Alpha', 'Grade 5', %s, %s, 5000.0, 0.0, 'Active')
        RETURNING student_id;
    """, (school_a_id, parent_a_id, route_a_id))
    student_a_id = cursor.fetchone()[0]

    # School A Retention Policy
    cursor.execute("""
        INSERT INTO retention_policy (school_id, scope, default_days, min_days, max_days, purge_enabled)
        VALUES 
            (%s, 'telemetry_events', 30,  7,  90,  TRUE),
            (%s, 'trips',            365, 90, 730, TRUE),
            (%s, 'audit_logs',        365, 90, 1095, TRUE)
        ON CONFLICT (school_id, scope) DO UPDATE SET purge_enabled = EXCLUDED.purge_enabled;
    """, (school_a_id, school_a_id, school_a_id))

    conn.commit()
    cursor.close()
    conn.close()

    yield {
        "school_a_id": school_a_id,
        "school_b_id": school_b_id,
        "school_susp_id": school_susp_id,
        "bus_a_id": bus_a_id,
        "bus_b_id": bus_b_id,
        "route_a_id": route_a_id,
        "route_b_id": route_b_id,
        "admin_a_id": admin_a_id,
        "admin_b_id": admin_b_id,
        "admin_susp_id": admin_susp_id,
        "parent_a_id": parent_a_id,
        "student_a_id": student_a_id,
    }

    # Teardown: terminate sessions and drop test database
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


# ===========================================================================
# 1. Multi-Tenant Authentication & Session Verification
# ===========================================================================
class TestMultiTenantAuthentication:
    def test_login_with_valid_school_code_and_user_type(self):
        resp = client.post("/api/v1/auth/login", json={
            "username": "admin_a",
            "password": "AdminAlpha123!",
            "school_code": "SCH_A",
            "user_type": "admin"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["user_type"] == "admin"
        assert data["school_id"] is not None

    def test_login_with_wrong_school_code_rejected(self):
        resp = client.post("/api/v1/auth/login", json={
            "username": "admin_a",
            "password": "AdminAlpha123!",
            "school_code": "SCH_B",  # Admin A does not exist in School B
            "user_type": "admin"
        })
        assert resp.status_code == 401
        assert "Invalid username or password" in resp.json()["detail"]

    def test_login_with_mismatched_user_type_rejected(self):
        resp = client.post("/api/v1/auth/login", json={
            "username": "admin_a",
            "password": "AdminAlpha123!",
            "school_code": "SCH_A",
            "user_type": "driver"  # Mismatched role
        })
        assert resp.status_code == 401

    def test_login_to_suspended_institution_rejected(self):
        resp = client.post("/api/v1/auth/login", json={
            "username": "admin_susp",
            "password": "AdminSusp123!",
            "school_code": "SCH_SUSP",
            "user_type": "admin"
        })
        assert resp.status_code == 401
        assert "inactive" in resp.json()["detail"].lower()

    def test_legacy_token_in_flight_tenant_resolution(self, setup_disposable_database):
        # Create legacy token missing school_id
        admin_a_id = setup_disposable_database["admin_a_id"]
        legacy_token = security.create_access_token({
            "user_id": admin_a_id,
            "user_type": "admin",
            "username": "admin_a"
        })
        # Call fleet tracking which enforces school_id
        resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {legacy_token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert "buses" in data


# ===========================================================================
# 2. Cross-Tenant Data Isolation & Security Rejection
# ===========================================================================
class TestCrossTenantDataIsolation:
    def test_admin_cannot_access_other_school_fleet(self, setup_disposable_database):
        admin_b_token = security.create_access_token({
            "user_id": setup_disposable_database["admin_b_id"],
            "user_type": "admin",
            "username": "admin_b",
            "school_id": setup_disposable_database["school_b_id"]
        })
        resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {admin_b_token}"})
        assert resp.status_code == 200
        buses = resp.json()["buses"]
        # Must only see School B's bus, never School A's bus
        bus_numbers = [b["bus_number"] for b in buses]
        assert "BUS-B1" in bus_numbers
        assert "BUS-A1" not in bus_numbers

    def test_driver_cannot_start_trip_for_other_school_bus(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        # Attempt to start trip on School B's bus
        resp = client.post("/api/v1/tracking/trip/start", json={
            "bus_id": setup_disposable_database["bus_b_id"]
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        # Rejected because driver A is only authorized for bus A (403)
        assert resp.status_code == 403

    def test_parent_cannot_track_other_school_bus(self, setup_disposable_database):
        parent_a_token = security.create_access_token({
            "user_id": setup_disposable_database["parent_a_id"],
            "user_type": "parent",
            "username": "parent_a",
            "parent_id": setup_disposable_database["parent_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        resp = client.get(
            f"/api/v1/tracking/bus/{setup_disposable_database['bus_b_id']}",
            headers={"Authorization": f"Bearer {parent_a_token}"}
        )
        assert resp.status_code == 403


# ===========================================================================
# 3. GPS Trip Lifecycle & Telemetry Ingestion
# ===========================================================================
class TestGpsTripAndTelemetryLifecycle:
    @pytest.fixture(autouse=True)
    def cleanup_active_trips(self, setup_disposable_database):
        conn = database.connect_database()
        cur = conn.cursor()
        cur.execute("UPDATE trips SET status = 'completed', ended_at = NOW() WHERE status = 'active';")
        conn.commit()
        cur.close()
        conn.close()
        yield
        conn = database.connect_database()
        cur = conn.cursor()
        cur.execute("UPDATE trips SET status = 'completed', ended_at = NOW() WHERE status = 'active';")
        conn.commit()
        cur.close()
        conn.close()

    def test_trip_start_and_telemetry_flow(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        bus_id = setup_disposable_database["bus_a_id"]

        # 1. Start Trip
        start_resp = client.post("/api/v1/tracking/trip/start", json={
            "bus_id": bus_id
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert start_resp.status_code == 200
        trip_data = start_resp.json()
        assert trip_data["status"] == "started"
        trip_id = trip_data["trip_id"]

        # 2. Ingest first valid telemetry event
        event_uuid1 = str(uuid.uuid4())
        ev1_resp = client.post("/api/v1/tracking/event", json={
            "client_event_id": event_uuid1,
            "trip_id": trip_id,
            "bus_id": bus_id,
            "trip_sequence_number": 1,
            "latitude": 28.6145,
            "longitude": 77.2095,
            "speed_kmh": 32.5,
            "heading_degrees": 90.0,
            "accuracy_metres": 8.0,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "next_stop": "Alpha Stop 1"
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert ev1_resp.status_code == 200
        assert ev1_resp.json()["accepted"] is True

        # 3. Verify live bus location updated from PostgreSQL
        live_resp = client.get(f"/api/v1/tracking/bus/{bus_id}", headers={"Authorization": f"Bearer {driver_a_token}"})
        assert live_resp.status_code == 200
        live = live_resp.json()
        assert live["status"] == "In Transit"
        assert abs(live["latitude"] - 28.6145) < 0.0001
        assert live["accuracy_metres"] == 8.0
        assert live["gps_quality"] == "good"

        # 4. Stop Trip
        stop_resp = client.post("/api/v1/tracking/trip/stop", json={
            "bus_id": bus_id
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert stop_resp.status_code == 200
        assert stop_resp.json()["status"] == "stopped"

    def test_duplicate_client_event_id_rejected(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        bus_id = setup_disposable_database["bus_a_id"]

        start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert start_resp.status_code == 200
        trip_id = start_resp.json()["trip_id"]

        shared_uuid = str(uuid.uuid4())
        # First send on trip 1
        r1 = client.post("/api/v1/tracking/event", json={
            "client_event_id": shared_uuid,
            "trip_id": trip_id,
            "bus_id": bus_id,
            "trip_sequence_number": 1,
            "latitude": 28.6150,
            "longitude": 77.2100,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert r1.status_code == 200

        # Stop trip 1
        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})

        # Start trip 2
        start2_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert start2_resp.status_code == 200
        trip_id2 = start2_resp.json()["trip_id"]

        # Duplicate send on trip 2 with identical client_event_id from trip 1 -> MUST be rejected with 409
        dup_resp = client.post("/api/v1/tracking/event", json={
            "client_event_id": shared_uuid,
            "trip_id": trip_id2,
            "bus_id": bus_id,
            "trip_sequence_number": 1,
            "latitude": 28.6160,
            "longitude": 77.2110,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert dup_resp.status_code == 409
        assert "Reused client_event_id" in dup_resp.json()["detail"]

        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})

    def test_out_of_order_sequence_does_not_regress_live_location(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        bus_id = setup_disposable_database["bus_a_id"]

        start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        trip_id = start_resp.json()["trip_id"]

        # Send sequence #5 first
        client.post("/api/v1/tracking/event", json={
            "client_event_id": str(uuid.uuid4()),
            "trip_id": trip_id,
            "bus_id": bus_id,
            "trip_sequence_number": 5,
            "latitude": 28.6250,
            "longitude": 77.2200,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }, headers={"Authorization": f"Bearer {driver_a_token}"})

        # Send sequence #3 afterwards (out of order arrival)
        ev_ooo = client.post("/api/v1/tracking/event", json={
            "client_event_id": str(uuid.uuid4()),
            "trip_id": trip_id,
            "bus_id": bus_id,
            "trip_sequence_number": 3,
            "latitude": 28.6180,
            "longitude": 77.2130,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert ev_ooo.status_code == 200
        assert ev_ooo.json()["out_of_order"] is True

        # Verify live location remains at sequence 5 and did NOT regress to sequence 3
        live = client.get(f"/api/v1/tracking/bus/{bus_id}", headers={"Authorization": f"Bearer {driver_a_token}"}).json()
        assert abs(live["latitude"] - 28.6250) < 0.0001

        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})

    def test_coordinate_validation_impossible_and_service_area(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        bus_id = setup_disposable_database["bus_a_id"]

        # Impossible coordinates (lat > 90) must be rejected with 422
        resp = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_id,
            "latitude": 95.0000,
            "longitude": 77.2000
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert resp.status_code == 422

        # Telemetry event outside school service area must be hard rejected
        start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        trip_id = start_resp.json()["trip_id"]

        outside_resp = client.post("/api/v1/tracking/event", json={
            "client_event_id": str(uuid.uuid4()),
            "trip_id": trip_id,
            "bus_id": bus_id,
            "trip_sequence_number": 1,
            "latitude": 19.0760,  # Mumbai coordinates, outside School A Delhi NCR bounding box
            "longitude": 72.8777,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert outside_resp.status_code == 200
        assert outside_resp.json()["accepted"] is False
        assert "service_area" in outside_resp.json()["note"].lower() or "service area" in outside_resp.json()["note"].lower()

        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})


# ===========================================================================
# 4. Concurrency, Locking & Serialization Retry
# ===========================================================================
class TestConcurrencyAndIntegrity:
    def test_duplicate_active_trip_prevented(self, setup_disposable_database):
        driver_a_token = security.create_access_token({
            "user_id": setup_disposable_database["bus_a_id"],
            "user_type": "driver",
            "username": "driver_a",
            "bus_id": setup_disposable_database["bus_a_id"],
            "school_id": setup_disposable_database["school_a_id"]
        })
        bus_id = setup_disposable_database["bus_a_id"]

        # First trip start succeeds
        r1 = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert r1.status_code == 200

        # Attempt to start a second trip on the same bus while first is active fails
        r2 = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert r2.status_code == 409
        assert "active trip is already in progress" in r2.json()["detail"].lower()

        # Stop active trip
        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_id}, headers={"Authorization": f"Bearer {driver_a_token}"})

    def test_serialization_retry_decorator(self):
        attempts = 0

        class MockSerializationError(Exception):
            @property
            def pgcode(self):
                return "40001"

        @with_psycopg2_retry(max_retries=3, base_delay=0.01)
        def simulated_flaky_transaction():
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise MockSerializationError("Simulated serialization failure")
            return "SUCCESS"

        result = simulated_flaky_transaction()
        assert result == "SUCCESS"
        assert attempts == 3


# ===========================================================================
# 5. Retention Purge & Historical Preservation
# ===========================================================================
class TestRetentionPurgeAndAudit:
    def test_retention_purge_respects_purge_enabled_flag(self, setup_disposable_database):
        school_id = setup_disposable_database["school_a_id"]
        conn = database.connect_database()
        cur = conn.cursor()

        # Disable purge
        cur.execute("UPDATE retention_policy SET purge_enabled = FALSE WHERE school_id = %s;", (school_id,))
        conn.commit()
        cur.close()
        conn.close()

        purged_when_disabled = db_dal.run_retention_purge()
        assert purged_when_disabled.get("telemetry_events", 0) == 0

        # Re-enable purge
        conn = database.connect_database()
        cur = conn.cursor()
        cur.execute("UPDATE retention_policy SET purge_enabled = TRUE WHERE school_id = %s;", (school_id,))
        conn.commit()
        cur.close()
        conn.close()

        purged_when_enabled = db_dal.run_retention_purge()
        assert isinstance(purged_when_enabled, dict)
        assert "telemetry_events" in purged_when_enabled

    def test_audit_log_ip_masking(self, setup_disposable_database):
        school_id = setup_disposable_database["school_a_id"]
        # Seed an old audit entry (>90 days ago) with unmasked IP
        conn = database.connect_database()
        cur = conn.cursor()
        old_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=95)
        cur.execute("""
            INSERT INTO audit_log (school_id, actor_type, actor_id, actor_username, action, ip_address, occurred_at)
            VALUES (%s, 'admin', 1, 'admin_a', 'test.action', '192.168.1.150', %s)
            RETURNING log_id;
        """, (school_id, old_time))
        log_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        conn.close()

        # Execute masking
        masked_count = db_dal.mask_audit_ips()
        assert masked_count >= 1

        # Verify IP was masked (CIDR network mask /24)
        conn = database.connect_database()
        cur = conn.cursor()
        cur.execute("SELECT ip_address, masklen(ip_address) FROM audit_log WHERE log_id = %s;", (log_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        assert row is not None
        assert row[1] == 24
        masked_ip = row[0]
        assert str(masked_ip).startswith("192.168.1.")


# ===========================================================================
# 6. Batch 1 — Tenant Password Isolation, Legacy Fail-Closed & Boot Guard
# ===========================================================================
class TestBatch1MultiTenantAuthAndBoot:
    def test_cross_tenant_admin_reset_password_blocked_404(self, setup_disposable_database):
        data = setup_disposable_database
        admin_a_token = security.create_access_token({
            "user_id": data["admin_a_id"],
            "user_type": "admin",
            "username": "admin_a",
            "school_id": data["school_a_id"],
        })
        admin_b_token = security.create_access_token({
            "user_id": data["admin_b_id"],
            "user_type": "admin",
            "username": "admin_b",
            "school_id": data["school_b_id"],
        })

        # Admin B attempts to reset School A's admin, parent, and driver passwords -> 404
        for utype, uid in [
            ("admin", data["admin_a_id"]),
            ("parent", data["parent_a_id"]),
            ("driver", data["bus_a_id"]),
        ]:
            resp = client.post(
                "/api/v1/auth/admin/reset-password",
                json={"user_type": utype, "user_id": uid, "new_password": "HijackedPassword99!"},
                headers={"Authorization": f"Bearer {admin_b_token}"},
            )
            assert resp.status_code == 404

        # Verify School A admin's original password still logs in (unchanged)
        login_ok = client.post("/api/v1/auth/login", json={
            "username": "admin_a",
            "password": "AdminAlpha123!",
            "school_code": "SCH_A",
            "user_type": "admin",
        })
        assert login_ok.status_code == 200

        # Same-school Admin A resets School A parent password -> 200, clears tokens, writes audit log
        import time
        raw_token = security.generate_secure_token()
        db_dal.save_password_reset_token("parent", data["parent_a_id"], raw_token, int(time.time()) + 900, school_id=data["school_a_id"])

        reset_same = client.post(
            "/api/v1/auth/admin/reset-password",
            json={"user_type": "parent", "user_id": data["parent_a_id"], "new_password": "ParentResetOk123!"},
            headers={"Authorization": f"Bearer {admin_a_token}"},
        )
        assert reset_same.status_code == 200

        assert not db_dal.verify_password_reset_token("parent", data["parent_a_id"], raw_token, int(time.time()), school_id=data["school_a_id"])

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT action, target_id FROM audit_log WHERE school_id = %s AND action = 'admin.reset_password' AND target_id = %s;",
                (data["school_a_id"], data["parent_a_id"]),
            )
            audit_row = cur.fetchone()
            assert audit_row is not None
        finally:
            conn.close()

        # Restore Parent Alpha password cleanly
        db_dal.set_parent_password_hash(data["parent_a_id"], security.hash_password("ParentAlpha123!"), school_id=data["school_a_id"])

    def test_forgot_and_reset_password_tenant_isolation_duplicate_usernames(self, setup_disposable_database, monkeypatch):
        import time
        data = setup_disposable_database
        school_a_id = data["school_a_id"]
        school_b_id = data["school_b_id"]

        # Create shared username 'shared_admin' in BOTH School A and School B
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO admin (school_id, USERNAME, password, full_name) VALUES (%s, 'shared_admin', %s, 'Shared Alpha') RETURNING admin_id;",
                (school_a_id, security.hash_password("AlphaInit123!")),
            )
            shared_a_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO admin (school_id, USERNAME, password, full_name) VALUES (%s, 'shared_admin', %s, 'Shared Beta') RETURNING admin_id;",
                (school_b_id, security.hash_password("BetaInit123!")),
            )
            shared_b_id = cur.fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        # In production mode, missing school_code returns 400 on forgot-password & reset-password
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("JWT_SECRET", "a-secure-randomly-generated-key-of-at-least-32-bytes-length")
        r_forgot_no_code = client.post("/api/v1/auth/forgot-password", json={"username": "shared_admin"})
        assert r_forgot_no_code.status_code == 400
        r_reset_no_code = client.post("/api/v1/auth/reset-password", json={
            "username": "shared_admin",
            "user_type": "admin",
            "reset_token": "tok",
            "new_password": "StrongNewPass123!",
        })
        assert r_reset_no_code.status_code == 400

        # Capture token created by /forgot-password for School A
        captured = {}
        orig_save = db_dal.save_password_reset_token

        def spy_save(user_type, user_id, token, expiry_timestamp, school_id):
            captured["token"] = token
            captured["user_id"] = user_id
            captured["school_id"] = school_id
            return orig_save(user_type, user_id, token, expiry_timestamp, school_id=school_id)

        monkeypatch.setattr(db_dal, "save_password_reset_token", spy_save)

        r_forgot_a = client.post("/api/v1/auth/forgot-password", json={
            "username": "shared_admin",
            "school_code": "SCH_A",
            "user_type": "admin",
        })
        assert r_forgot_a.status_code == 200
        assert captured["school_id"] == school_a_id
        assert captured["user_id"] == shared_a_id

        # Using School A's token against School B's shared_admin fails
        r_reset_wrong_school = client.post("/api/v1/auth/reset-password", json={
            "username": "shared_admin",
            "user_type": "admin",
            "school_code": "SCH_B",
            "reset_token": captured["token"],
            "new_password": "ShouldNotWork123!",
        })
        assert r_reset_wrong_school.status_code == 400

        # Using School A's token against School A succeeds
        r_reset_ok = client.post("/api/v1/auth/reset-password", json={
            "username": "shared_admin",
            "user_type": "admin",
            "school_code": "SCH_A",
            "reset_token": captured["token"],
            "new_password": "AlphaChanged999!",
        })
        assert r_reset_ok.status_code == 200

        # School A uses new password; School B still uses BetaInit123!
        assert client.post("/api/v1/auth/login", json={
            "username": "shared_admin",
            "password": "AlphaChanged999!",
            "school_code": "SCH_A",
            "user_type": "admin",
        }).status_code == 200
        assert client.post("/api/v1/auth/login", json={
            "username": "shared_admin",
            "password": "BetaInit123!",
            "school_code": "SCH_B",
            "user_type": "admin",
        }).status_code == 200

        # Clean up temporary duplicate users
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM user_settings WHERE user_id IN (%s, %s);", (shared_a_id, shared_b_id))
            cur.execute("DELETE FROM admin WHERE admin_id IN (%s, %s);", (shared_a_id, shared_b_id))
            conn.commit()
        finally:
            conn.close()

    def test_legacy_token_missing_or_suspended_rejected_401_live_db(self, setup_disposable_database):
        data = setup_disposable_database

        # Legacy token for suspended school admin -> 401
        susp_legacy_token = security.create_access_token({
            "user_id": data["admin_susp_id"],
            "user_type": "admin",
            "username": "admin_susp",
        })
        assert client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {susp_legacy_token}"}).status_code == 401

        # Legacy token for non-existent user -> 401 (never falls back to school_id=1)
        ghost_legacy_token = security.create_access_token({
            "user_id": 999999,
            "user_type": "admin",
            "username": "ghost_admin",
        })
        assert client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {ghost_legacy_token}"}).status_code == 401

    def test_initialize_database_skips_demo_seed_in_prod_and_preserves_changed_password(self, setup_disposable_database, monkeypatch):
        # 1. Production mode NEVER seeds demo accounts even if ENABLE_DEMO_SEED=true
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("ENABLE_DEMO_SEED", "true")
        database.initialize_database()

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT school_id FROM school WHERE LOWER(school_code) = 'default' LIMIT 1;")
            default_school_id = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM admin WHERE school_id = %s AND LOWER(USERNAME) = 'admin';", (default_school_id,))
            assert cur.fetchone()[0] == 0
        finally:
            conn.close()

        # 2. Development mode without ENABLE_DEMO_SEED=true also skips seeding
        monkeypatch.setenv("ENVIRONMENT", "development")
        monkeypatch.setenv("ENABLE_DEMO_SEED", "false")
        database.initialize_database()

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM admin WHERE school_id = %s AND LOWER(USERNAME) = 'admin';", (default_school_id,))
            assert cur.fetchone()[0] == 0
        finally:
            conn.close()

        # 3. Development mode with ENABLE_DEMO_SEED=true inserts missing user once,
        #    and does NOT overwrite a subsequently changed password on reboot!
        monkeypatch.setenv("ENABLE_DEMO_SEED", "true")
        database.initialize_database()

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT admin_id FROM admin WHERE school_id = %s AND LOWER(USERNAME) = 'admin';", (default_school_id,))
            admin_row = cur.fetchone()
            assert admin_row is not None
            demo_admin_id = admin_row[0]
        finally:
            conn.close()

        custom_hash = security.hash_password("CustomChangedPass99!")
        assert db_dal.set_admin_password_hash(demo_admin_id, custom_hash, school_id=default_school_id)

        # Simulate restart calling initialize_database() again
        database.initialize_database()

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT password FROM admin WHERE admin_id = %s;", (demo_admin_id,))
            stored_after_restart = cur.fetchone()[0]
            assert security.verify_password("CustomChangedPass99!", stored_after_restart)
            assert not security.verify_password("admin123", stored_after_restart)
        finally:
            conn.close()


# ===========================================================================
# 7. Batch 3 — Tracking Security, No Fake Coordinates, Fleet Waypoints & UTC Stale
# ===========================================================================
class TestBatch3TrackingSecurityAndIntegrity:
    @pytest.fixture(autouse=True)
    def reset_trips_and_live_locations(self, setup_disposable_database):
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE trips SET status = 'completed', ended_at = NOW() WHERE status = 'active';")
            cur.execute("DELETE FROM bus_live_location;")
            conn.commit()
        finally:
            conn.close()
        yield
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE trips SET status = 'completed', ended_at = NOW() WHERE status = 'active';")
            cur.execute("DELETE FROM bus_live_location;")
            conn.commit()
        finally:
            conn.close()

    def test_trip_events_authorization_and_tenant_isolation(self, setup_disposable_database):
        data = setup_disposable_database
        school_a_id = data["school_a_id"]
        route_a_id = data["route_a_id"]
        bus_a_id = data["bus_a_id"]

        # Create a second bus + driver inside School A to verify intra-tenant driver isolation
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
                VALUES (%s, 'BUS-A2', 'Driver Alpha 2', '9800000099', 30, %s, 'driver_a2', %s)
                RETURNING bus_id;
                """,
                (school_a_id, route_a_id, security.hash_password("DriverAlpha2!")),
            )
            bus_a2_id = cur.fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        driver_a_token = security.create_access_token({
            "user_id": bus_a_id, "user_type": "driver", "username": "driver_a",
            "bus_id": bus_a_id, "school_id": school_a_id,
        })
        driver_a2_token = security.create_access_token({
            "user_id": bus_a2_id, "user_type": "driver", "username": "driver_a2",
            "bus_id": bus_a2_id, "school_id": school_a_id,
        })
        parent_a_token = security.create_access_token({
            "user_id": data["parent_a_id"], "user_type": "parent", "username": "parent_a",
            "parent_id": data["parent_a_id"], "school_id": school_a_id,
        })
        admin_a_token = security.create_access_token({
            "user_id": data["admin_a_id"], "user_type": "admin", "username": "admin_a",
            "school_id": school_a_id,
        })
        admin_b_token = security.create_access_token({
            "user_id": data["admin_b_id"], "user_type": "admin", "username": "admin_b",
            "school_id": data["school_b_id"],
        })
        driver_b_token = security.create_access_token({
            "user_id": data["bus_b_id"], "user_type": "driver", "username": "driver_b",
            "bus_id": data["bus_b_id"], "school_id": data["school_b_id"],
        })

        try:
            start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
            assert start_resp.status_code == 200
            trip_id = start_resp.json()["trip_id"]

            ev_resp = client.post("/api/v1/tracking/event", json={
                "client_event_id": str(uuid.uuid4()),
                "trip_id": trip_id,
                "bus_id": bus_a_id,
                "trip_sequence_number": 1,
                "latitude": 28.6150,
                "longitude": 77.2100,
                "heading_degrees": 135.0,
                "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }, headers={"Authorization": f"Bearer {driver_a_token}"})
            assert ev_resp.status_code == 200
            assert ev_resp.json()["accepted"] is True

            # 1. Parent -> 403 Forbidden
            assert client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {parent_a_token}"}).status_code == 403

            # 2. Same-school driver on different bus -> 403 Forbidden
            assert client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {driver_a2_token}"}).status_code == 403

            # 3. Cross-tenant Admin B & Driver B -> 404 Not Found
            assert client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {admin_b_token}"}).status_code == 404
            assert client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {driver_b_token}"}).status_code == 404

            # 4. School Admin A -> 200 OK
            admin_resp = client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {admin_a_token}"})
            assert admin_resp.status_code == 200
            assert admin_resp.json()["count"] == 1
            assert admin_resp.json()["events"][0]["heading_degrees"] == 135.0

            # 5. Assigned Driver A -> 200 OK
            driver_resp = client.get(f"/api/v1/tracking/trip/{trip_id}/events", headers={"Authorization": f"Bearer {driver_a_token}"})
            assert driver_resp.status_code == 200
            assert driver_resp.json()["count"] == 1
        finally:
            client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
            conn = database.connect_database()
            try:
                cur = conn.cursor()
                cur.execute("DELETE FROM bus WHERE bus_id = %s;", (bus_a2_id,))
                conn.commit()
            finally:
                conn.close()

    def test_tracking_update_cross_tenant_blocked_and_errors_surfaced(self, setup_disposable_database):
        data = setup_disposable_database
        bus_a_id = data["bus_a_id"]
        school_a_id = data["school_a_id"]

        admin_b_token = security.create_access_token({
            "user_id": data["admin_b_id"], "user_type": "admin", "username": "admin_b",
            "school_id": data["school_b_id"],
        })
        driver_a_token = security.create_access_token({
            "user_id": bus_a_id, "user_type": "driver", "username": "driver_a",
            "bus_id": bus_a_id, "school_id": school_a_id,
        })

        # 1. Cross-tenant Admin B trying to hijack School A bus via /tracking/update -> 404
        hijack_resp = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_a_id,
            "latitude": 28.6200,
            "longitude": 77.2150,
        }, headers={"Authorization": f"Bearer {admin_b_token}"})
        assert hijack_resp.status_code == 404

        # Verify no bus_live_location row was assigned to School B
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT school_id FROM bus_live_location WHERE bus_id = %s;", (bus_a_id,))
            assert cur.fetchone() is None
        finally:
            conn.close()

        # 2. Idle /tracking/update outside service area surfaces 422 instead of 200
        idle_out_resp = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_a_id,
            "latitude": 19.0760,
            "longitude": 72.8777,
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert idle_out_resp.status_code == 422

        # 3. Active trip /tracking/update surfaces rejection error (422) AND advances sequences sequentially
        start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert start_resp.status_code == 200

        active_out_resp = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_a_id,
            "latitude": 19.0760,
            "longitude": 72.8777,
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert active_out_resp.status_code == 422

        ok1 = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_a_id, "latitude": 28.6150, "longitude": 77.2100, "heading": 90.0
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert ok1.status_code == 200
        ok2 = client.post("/api/v1/tracking/update", json={
            "bus_id": bus_a_id, "latitude": 28.6160, "longitude": 77.2110, "heading": 95.0
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert ok2.status_code == 200

        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})

    def test_no_fake_coordinates_fleet_waypoints_and_utc_stale_check(self, setup_disposable_database):
        data = setup_disposable_database
        school_a_id = data["school_a_id"]
        bus_a_id = data["bus_a_id"]

        driver_a_token = security.create_access_token({
            "user_id": bus_a_id, "user_type": "driver", "username": "driver_a",
            "bus_id": bus_a_id, "school_id": school_a_id,
        })
        admin_a_token = security.create_access_token({
            "user_id": data["admin_a_id"], "user_type": "admin", "username": "admin_a",
            "school_id": school_a_id,
        })

        # 1. Start trip -> before any GPS event, live location must return NULL coords (never 28.6139, 77.2090)
        start_resp = client.post("/api/v1/tracking/trip/start", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert start_resp.status_code == 200
        start_tracking = start_resp.json()["tracking"]
        assert start_tracking["latitude"] is None
        assert start_tracking["longitude"] is None
        assert start_tracking["has_coordinates"] is False
        assert start_tracking["last_trip_sequence"] is None

        # 2. Fleet endpoint returns waypoints for School A bus and NULL coordinates while waiting for GPS fix
        fleet_resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {admin_a_token}"})
        assert fleet_resp.status_code == 200
        fleet_bus = next(b for b in fleet_resp.json()["buses"] if b["bus_id"] == bus_a_id)
        assert fleet_bus["latitude"] is None
        assert fleet_bus["longitude"] is None
        assert fleet_bus["has_coordinates"] is False
        assert len(fleet_bus["waypoints"]) == 3

        # 3. After sending seq #7, get_bus_live_location returns last_trip_sequence == 7 (prevents reload collision)
        trip_id = start_resp.json()["trip_id"]
        ev_resp = client.post("/api/v1/tracking/event", json={
            "client_event_id": str(uuid.uuid4()),
            "trip_id": trip_id,
            "bus_id": bus_a_id,
            "trip_sequence_number": 7,
            "latitude": 28.6200,
            "longitude": 77.2150,
            "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }, headers={"Authorization": f"Bearer {driver_a_token}"})
        assert ev_resp.status_code == 200

        live_after = client.get(f"/api/v1/tracking/bus/{bus_a_id}", headers={"Authorization": f"Bearer {driver_a_token}"}).json()
        assert live_after["last_trip_sequence"] == 7
        assert live_after["has_coordinates"] is True
        assert live_after["is_stale"] is False

        # 4. Verify non-UTC timezone conversion (+05:30 IST) for 45-second stale threshold
        conn = database.connect_database()
        try:
            cur = conn.cursor()
            ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
            fresh_ist = datetime.datetime.now(ist) - datetime.timedelta(seconds=20)
            cur.execute("UPDATE bus_live_location SET server_received_at = %s, is_stale = FALSE WHERE bus_id = %s;", (fresh_ist, bus_a_id))
            conn.commit()
        finally:
            conn.close()

        live_fresh = client.get(f"/api/v1/tracking/bus/{bus_a_id}", headers={"Authorization": f"Bearer {driver_a_token}"}).json()
        assert live_fresh["is_stale"] is False

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            stale_ist = datetime.datetime.now(ist) - datetime.timedelta(seconds=60)
            cur.execute("UPDATE bus_live_location SET server_received_at = %s, is_stale = FALSE WHERE bus_id = %s;", (stale_ist, bus_a_id))
            conn.commit()
        finally:
            conn.close()

        live_stale = client.get(f"/api/v1/tracking/bus/{bus_a_id}", headers={"Authorization": f"Bearer {driver_a_token}"}).json()
        assert live_stale["is_stale"] is True

        client.post("/api/v1/tracking/trip/stop", json={"bus_id": bus_a_id}, headers={"Authorization": f"Bearer {driver_a_token}"})
