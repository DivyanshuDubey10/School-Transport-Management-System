import os
import re
import sys
import importlib
import asyncio
import datetime
import psycopg2
import psycopg2.errors
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

ORIGINAL_DB_NAME = os.environ.get("DB_NAME", "stms_db")
TEST_DB_NAME = "neoyatra_test_batch4"

os.environ["ENVIRONMENT"] = "development"

import database
import security
import main as maybe_main
backend_main = sys.modules.get("backend.main") or maybe_main
if not hasattr(backend_main, "create_app"):
    backend_main = importlib.import_module("backend.main")
from dal import DAL, db_dal, _is_timestamp_stale

client = TestClient(backend_main.app, raise_server_exceptions=False)


@pytest.fixture(scope="module")
def disposable_batch4_db():
    """Creates an isolated disposable database for Batch 4 retention and audit integration tests."""
    old_db = os.environ.get("DB_NAME", "stms_db")
    os.environ["DB_NAME"] = TEST_DB_NAME
    database.close_db_pool()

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
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO school (school_code, school_name, is_active, timezone)
            VALUES ('B4SCH', 'Batch4 School', TRUE, 'Asia/Kolkata')
            RETURNING school_id;
        """)
        school_id = cur.fetchone()[0]

        cur.execute("""
            INSERT INTO retention_policy (school_id, scope, default_days, min_days, max_days, purge_enabled)
            VALUES
                (%s, 'telemetry_events', 30, 7, 90, TRUE),
                (%s, 'trips',            365, 90, 730, TRUE),
                (%s, 'audit_logs',       90, 30, 365, TRUE);
        """, (school_id, school_id, school_id))

        cur.execute("""
            INSERT INTO route (school_id, route_name)
            VALUES (%s, 'Batch4 Route') RETURNING route_id;
        """, (school_id,))
        route_id = cur.fetchone()[0]

        cur.execute("""
            INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
            VALUES (%s, 'B4-BUS-1', 'B4 Driver', '9000000044', 30, %s, 'b4driver', %s)
            RETURNING bus_id;
        """, (school_id, route_id, security.hash_password("DriverPass123!")))
        bus_id = cur.fetchone()[0]

        conn.commit()
    finally:
        conn.close()

    yield {"school_id": school_id, "route_id": route_id, "bus_id": bus_id}

    database.close_db_pool()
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
    finally:
        os.environ["DB_NAME"] = old_db
        database.close_db_pool()


class TestHealthDocsRoutingAndCors:
    def test_health_returns_minimal_status_without_counts_or_environment(self, monkeypatch):
        class HealthyCursor:
            def execute(self, sql):
                assert sql.strip().upper().startswith("SELECT 1")

            def fetchone(self):
                return (1,)

            def close(self):
                pass

        class HealthyConn:
            def cursor(self):
                return HealthyCursor()

            def close(self):
                pass

        monkeypatch.setattr(database, "connect_database", lambda: HealthyConn())

        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"status": "ok", "service": "NeoYatra API", "database": "connected"}
        for forbidden in ("records", "admins", "parents", "buses", "environment"):
            assert forbidden not in body

        assert client.head("/").status_code == 200
        assert client.head("/health").status_code == 200

    def test_sqlalchemy_url_normalization_and_sslmode_for_alembic(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "postgres://user:p%40ss%25w0rd@ep-demo.neon.tech/neondb")
        norm = database.get_sqlalchemy_database_url()
        assert norm == "postgresql+psycopg2://user:p%40ss%25w0rd@ep-demo.neon.tech/neondb?sslmode=require"
        from alembic.config import Config
        cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", norm.replace("%", "%%"))
        assert cfg.get_main_option("sqlalchemy.url") == norm

    def test_health_unhealthy_db_returns_503_degraded(self, monkeypatch):
        def broken_db():
            raise RuntimeError("sensitive internal connection string postgresql://user:pass@db/prod")

        monkeypatch.setattr(database, "connect_database", broken_db)

        resp = client.get("/health")
        assert resp.status_code == 503
        body = resp.json()
        assert body == {"status": "degraded", "service": "NeoYatra API", "database": "unhealthy"}
        assert "postgresql://" not in str(body)

    def test_production_disables_docs_unless_explicitly_opted_in(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("ENABLE_API_DOCS", "false")
        prod_app = backend_main.create_app("production")
        prod_client = TestClient(prod_app, raise_server_exceptions=False)

        assert prod_client.get("/docs").status_code == 404
        assert prod_client.get("/redoc").status_code == 404
        assert prod_client.get("/openapi.json").status_code == 404
        root_data = prod_client.get("/").json()
        assert "documentation" not in root_data

        monkeypatch.setenv("ENABLE_API_DOCS", "true")
        docs_app = backend_main.create_app("production")
        docs_client = TestClient(docs_app, raise_server_exceptions=False)
        assert docs_client.get("/docs").status_code == 200
        assert docs_client.get("/openapi.json").status_code == 200

    def test_redundant_root_routes_removed_and_api_v1_canonical(self):
        assert client.post("/auth/login", json={"username": "a", "password": "b"}).status_code == 404
        assert client.get("/students").status_code == 404
        assert client.get("/tracking/fleet").status_code == 404

        # Canonical /api/v1 prefix remains mounted (401 without token on protected endpoint)
        assert client.get("/api/v1/tracking/fleet").status_code in (401, 403)

    def test_production_cors_strips_localhost_loopback_and_wildcard(self, monkeypatch):
        monkeypatch.setenv(
            "ALLOWED_ORIGINS",
            "*,http://localhost:5173,http://127.0.0.1:3000,http://[::1]:5173,https://transportneoyatra.vercel.app",
        )
        origins = backend_main.resolve_allowed_origins(env="production")
        assert origins == ["https://transportneoyatra.vercel.app"]

        prod_app = backend_main.create_app("production")
        prod_client = TestClient(prod_app, raise_server_exceptions=False)

        r_local = prod_client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert r_local.headers.get("access-control-allow-origin") is None

        r_loopback = prod_client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://127.0.0.1:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert r_loopback.headers.get("access-control-allow-origin") is None

        r_prod = prod_client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://transportneoyatra.vercel.app",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert r_prod.status_code == 200
        assert r_prod.headers.get("access-control-allow-origin") == "https://transportneoyatra.vercel.app"


class TestConnectionPoolingAndRetry:
    def test_threaded_connection_pool_checkout_return_and_overflow_fallback(self, disposable_batch4_db, monkeypatch):
        monkeypatch.setenv("DB_POOL_MIN", "1")
        monkeypatch.setenv("DB_POOL_MAX", "2")
        database.close_db_pool()

        # Sequential checkouts well above DB_POOL_MAX=2 must return cleanly to the pool without exhausting it
        for _ in range(6):
            conn = database.connect_database()
            try:
                cur = conn.cursor()
                cur.execute("SELECT 1;")
                assert cur.fetchone() == (1,)
                cur.close()
            finally:
                conn.close()

        # Hold both pooled slots concurrently -> 3rd checkout triggers graceful direct fallback instead of failing
        c1 = database.connect_database()
        c2 = database.connect_database()
        c3 = database.connect_database()
        try:
            for c in (c1, c2, c3):
                cur = c.cursor()
                cur.execute("SELECT 1;")
                assert cur.fetchone() == (1,)
                cur.close()
        finally:
            c3.close()
            c2.close()
            c1.close()
            database.close_db_pool()

    def test_dal_transactional_writes_retry_on_40001_and_40p01(self, monkeypatch):
        test_dal = DAL()

        class FakeCursor:
            def __init__(self, state):
                self.state = state
                self.last_sql = ""
                self.rowcount = 1

            def execute(self, sql, params=None):
                self.last_sql = sql
                self.state["exec_calls"] += 1
                # Raise transient conflict once per failure budget before letting queries succeed
                if self.state["failures_remaining"] > 0:
                    self.state["failures_remaining"] -= 1
                    err_cls = self.state["error_cls"]
                    raise err_cls("simulated lock conflict")

            def fetchone(self):
                if re.search(r"\bFROM bus\b", self.last_sql):
                    return (10, "BUS-1", 5, "Driver")
                if "AND status = 'active'" in self.last_sql:
                    if "FOR UPDATE" in self.last_sql:
                        return (77, datetime.datetime(2026, 12, 3, 10, 0, tzinfo=datetime.timezone.utc), 5)
                    return None
                if "INSERT INTO trips" in self.last_sql:
                    return (77, datetime.datetime(2026, 12, 3, 10, 0, tzinfo=datetime.timezone.utc))
                if "SELECT status, bus_id" in self.last_sql:
                    return ("active", 10)
                if "FROM bus_telemetry_events" in self.last_sql and "client_event_id" in self.last_sql:
                    return None
                if "COUNT(*)" in self.last_sql:
                    return (0, 0)
                if "SELECT NOW()" in self.last_sql:
                    return (datetime.datetime(2026, 12, 3, 10, 5, tzinfo=datetime.timezone.utc),)
                if "FROM school_service_area" in self.last_sql:
                    return None
                if "SELECT last_trip_sequence" in self.last_sql:
                    return (None,)
                if "RETURNING event_id" in self.last_sql:
                    return (999,)
                return None

            def fetchall(self):
                return []

        class FakeConn:
            def __init__(self, state):
                self.autocommit = False
                self.state = state

            def cursor(self):
                return FakeCursor(self.state)

            def commit(self):
                self.state["commits"] += 1

            def rollback(self):
                self.state["rollbacks"] += 1

            def close(self):
                self.state["closes"] += 1

        # 1. start_trip recovers from SQLSTATE 40001 SerializationFailure
        state_40001 = {"failures_remaining": 2, "error_cls": psycopg2.errors.SerializationFailure, "exec_calls": 0, "commits": 0, "rollbacks": 0, "closes": 0}
        monkeypatch.setattr(test_dal, "_get_connection", lambda: FakeConn(state_40001))
        trip_id, _ = test_dal.start_trip(school_id=1, bus_id=10)
        assert trip_id == 77
        assert state_40001["rollbacks"] == 2
        assert state_40001["commits"] == 1
        assert state_40001["closes"] == 3

        # 2. stop_trip recovers from SQLSTATE 40P01 DeadlockDetected
        state_40p01 = {"failures_remaining": 1, "error_cls": psycopg2.errors.DeadlockDetected, "exec_calls": 0, "commits": 0, "rollbacks": 0, "closes": 0}
        monkeypatch.setattr(test_dal, "_get_connection", lambda: FakeConn(state_40p01))
        stopped_id, summary = test_dal.stop_trip(school_id=1, bus_id=10)
        assert stopped_id == 77
        assert summary["status"] == "completed"
        assert state_40p01["rollbacks"] == 1

        # 3. ingest_telemetry_event raises 503 when all 3 attempts fail with 40001
        state_exhausted = {"failures_remaining": 5, "error_cls": psycopg2.errors.SerializationFailure, "exec_calls": 0, "commits": 0, "rollbacks": 0, "closes": 0}
        monkeypatch.setattr(test_dal, "_get_connection", lambda: FakeConn(state_exhausted))
        with pytest.raises(HTTPException) as exc_info:
            test_dal.ingest_telemetry_event(1, {
                "trip_id": 77,
                "bus_id": 10,
                "client_event_id": "11111111-1111-1111-1111-111111111111",
                "trip_sequence": 1,
                "device_timestamp": datetime.datetime.now(datetime.timezone.utc),
                "latitude": 28.6139,
                "longitude": 77.2090,
            })
        assert exc_info.value.status_code == 503
        assert state_exhausted["rollbacks"] == 3

    def test_is_timestamp_stale_normalizes_naive_and_aware_timestamps(self):
        ref_utc = datetime.datetime(2026, 12, 3, 12, 0, 45, tzinfo=datetime.timezone.utc)
        ref_naive = datetime.datetime(2026, 12, 3, 12, 0, 45)
        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        est = datetime.timezone(datetime.timedelta(hours=-5))

        assert _is_timestamp_stale(None, ref_utc) is False

        # Exact 45s boundary (not strictly > 45) vs 46s across naive & aware offsets
        naive_fresh = datetime.datetime(2026, 12, 3, 12, 0, 0)
        naive_stale = datetime.datetime(2026, 12, 3, 11, 59, 59)
        assert _is_timestamp_stale(naive_fresh, ref_utc, threshold_seconds=45) is False
        assert _is_timestamp_stale(naive_stale, ref_utc, threshold_seconds=45) is True

        # Aware IST compared against naive UTC reference (previously raised TypeError)
        ist_fresh = datetime.datetime(2026, 12, 3, 17, 30, 10, tzinfo=ist)  # 12:00:10 UTC (35s old)
        ist_stale = datetime.datetime(2026, 12, 3, 17, 29, 50, tzinfo=ist)  # 11:59:50 UTC (55s old)
        assert _is_timestamp_stale(ist_fresh, ref_naive, threshold_seconds=45) is False
        assert _is_timestamp_stale(ist_stale, ref_naive, threshold_seconds=45) is True

        # Negative offset EST compared against IST reference
        ref_ist = ref_utc.astimezone(ist)
        est_stale = datetime.datetime(2026, 12, 3, 6, 59, 0, tzinfo=est)   # 11:59:00 UTC (105s old)
        assert _is_timestamp_stale(est_stale, ref_ist, threshold_seconds=45) is True


class TestMaintenanceWorkerRetentionAndAudit:
    def test_maintenance_worker_runs_via_to_thread_after_initial_delay(self, monkeypatch):
        sleep_calls = []
        to_thread_calls = []

        async def fake_sleep(seconds):
            sleep_calls.append(seconds)
            if len(sleep_calls) >= 2:
                raise asyncio.CancelledError()

        async def fake_to_thread(fn, *args, **kwargs):
            to_thread_calls.append(fn.__name__)
            return fn(*args, **kwargs)

        monkeypatch.setenv("ENABLE_MAINTENANCE_WORKER", "true")
        monkeypatch.setenv("MAINTENANCE_INITIAL_DELAY_SECONDS", "60")
        monkeypatch.setenv("MAINTENANCE_INTERVAL_SECONDS", "86400")
        monkeypatch.setattr(backend_main.asyncio, "sleep", fake_sleep)
        monkeypatch.setattr(backend_main.asyncio, "to_thread", fake_to_thread)
        monkeypatch.setattr(db_dal, "run_retention_purge", lambda: {"telemetry_events": 2, "trips": 0, "audit_logs": 1})
        monkeypatch.setattr(db_dal, "mask_audit_ips", lambda: 1)

        asyncio.run(backend_main._scheduled_retention_and_audit_worker())

        assert sleep_calls == [60.0, 86400.0]
        assert to_thread_calls == ["_run_maintenance_cycle"]

    def test_retention_purge_supports_audit_logs_and_audit_ip_logging(self, disposable_batch4_db):
        school_id = disposable_batch4_db["school_id"]
        bus_id = disposable_batch4_db["bus_id"]

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            old_ts = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=120)
            fresh_ts = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)
            cur.execute("""
                INSERT INTO audit_log (school_id, actor_type, actor_id, actor_username, action, occurred_at)
                VALUES (%s, 'admin', 1, 'b4', 'old.event', %s) RETURNING log_id;
            """, (school_id, old_ts))
            old_id = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO audit_log (school_id, actor_type, actor_id, actor_username, action, occurred_at)
                VALUES (%s, 'admin', 1, 'b4', 'fresh.event', %s) RETURNING log_id;
            """, (school_id, fresh_ts))
            fresh_id = cur.fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        purged = db_dal.run_retention_purge(school_id=school_id)
        assert purged["audit_logs"] >= 1

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("SELECT log_id FROM audit_log WHERE log_id = %s;", (old_id,))
            assert cur.fetchone() is None
            cur.execute("SELECT log_id FROM audit_log WHERE log_id = %s;", (fresh_id,))
            assert cur.fetchone() is not None
        finally:
            conn.close()

        # Verify invalid IP strings never crash log_audit_event, and valid X-Forwarded-For IP is recorded on trip.start
        assert db_dal.log_audit_event(
            school_id=school_id,
            actor_type="system",
            actor_id=None,
            actor_username="system",
            action="ip.sanity",
            ip_address="not-a-valid-ip",
        ) is True

        driver_token = security.create_access_token({
            "user_id": bus_id,
            "user_type": "driver",
            "username": "b4driver",
            "bus_id": bus_id,
            "school_id": school_id,
        })
        start_resp = client.post(
            "/api/v1/tracking/trip/start",
            json={"bus_id": bus_id},
            headers={"Authorization": f"Bearer {driver_token}", "X-Forwarded-For": "198.51.100.42"},
        )
        assert start_resp.status_code == 200
        trip_id = start_resp.json()["trip_id"]
        client.post(
            "/api/v1/tracking/trip/stop",
            json={"bus_id": bus_id},
            headers={"Authorization": f"Bearer {driver_token}", "X-Forwarded-For": "198.51.100.42"},
        )

        conn = database.connect_database()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT action, host(ip_address)
                FROM audit_log
                WHERE school_id = %s AND target_table = 'trips' AND target_id = %s
                ORDER BY log_id ASC;
            """, (school_id, trip_id))
            rows = cur.fetchall()
            assert ("trip.start", "198.51.100.42") in rows
            assert ("trip.stop", "198.51.100.42") in rows
        finally:
            conn.close()


class TestEnvTemplateHygiene:
    def test_backend_env_example_has_no_blocklisted_jwt_secret(self):
        env_path = os.path.join(BACKEND_DIR, ".env.example")
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()

        jwt_lines = [line.strip() for line in lines if line.strip().startswith("JWT_SECRET=")]
        assert len(jwt_lines) == 1
        secret_val = jwt_lines[0].split("=", 1)[1].strip()
        assert secret_val not in security.INSECURE_DEFAULT_SECRETS
        assert len(secret_val) >= 32
