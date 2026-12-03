import os
import sys
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

# Ensure backend directory is in sys.path
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import security
from dal import db_dal
from middleware.rate_limiter import reset_all_rate_limits
from main import app

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Test Data & Mock Setup
# ---------------------------------------------------------------------------
HASHED_ADMIN_PW = security.hash_password("AdminSecure123!")
HASHED_PARENT1_PW = security.hash_password("ParentSecure123!")
HASHED_PARENT2_PW = security.hash_password("ParentSecure123!")
HASHED_DRIVER1_PW = security.hash_password("DriverSecure123!")
HASHED_DRIVER2_PW = security.hash_password("DriverSecure123!")

MOCK_ADMIN = (1, "admin", HASHED_ADMIN_PW, "Admin User")
MOCK_LEGACY_ADMIN = (2, "legacyadmin", "PlaintextSecret123!", "Legacy Admin")
MOCK_PARENT1 = (1, "Parent One", "9876543210", "123 Street", "Stop A", "parent1", HASHED_PARENT1_PW)
MOCK_PARENT2 = (2, "Parent Two", "9876543211", "456 Avenue", "Stop B", "parent2", HASHED_PARENT2_PW)
MOCK_BUS1 = (101, "BUS-01", "Driver One", "9876543220", 30, 1, "driver1", HASHED_DRIVER1_PW)
MOCK_BUS2 = (102, "BUS-02", "Driver Two", "9876543221", 30, 2, "driver2", HASHED_DRIVER2_PW)

MOCK_STUDENT1 = (1, "Student One", "5th", 1, 1, 500.0, 0.0, "Active")  # Parent 1, Route 1 (Bus 101)
MOCK_STUDENT2 = (2, "Student Two", "6th", 2, 2, 500.0, 0.0, "Active")  # Parent 2, Route 2 (Bus 102)


@pytest.fixture(autouse=True)
def setup_teardown(monkeypatch):
    """Reset rate limiter state and default tenant/auth DAL mocks before each test."""
    reset_all_rate_limits()
    monkeypatch.setattr(
        db_dal,
        "get_school_by_code",
        lambda code: (1, "Default School", "DEFAULT", True, "Asia/Kolkata")
        if (code or "").strip().upper() == "DEFAULT"
        else None,
    )
    monkeypatch.setattr(db_dal, "is_user_and_school_active", lambda ut, uid, sid: True)
    monkeypatch.setattr(db_dal, "resolve_legacy_user_tenant", lambda ut, uid: 1)
    yield
    reset_all_rate_limits()


def get_token(user_type: str, user_id: int, username: str, **kwargs) -> str:
    payload = {"user_type": user_type, "user_id": user_id, "username": username, "school_id": 1}
    payload.update(kwargs)
    if payload.get("school_id") is None:
        payload.pop("school_id", None)
    return security.create_access_token(payload)


# ===========================================================================
# Task 1: Public Test Account Endpoint Removal Tests
# ===========================================================================
class TestEndpointRemoval:
    def test_setup_test_accounts_root_get_returns_404(self):
        resp = client.get("/setup-test-accounts")
        assert resp.status_code == 404

    def test_setup_test_accounts_root_post_returns_404(self):
        resp = client.post("/setup-test-accounts")
        assert resp.status_code == 404

    def test_setup_test_accounts_api_v1_get_returns_404(self):
        resp = client.get("/api/v1/setup-test-accounts")
        assert resp.status_code == 404

    def test_setup_test_accounts_api_v1_post_returns_404(self):
        resp = client.post("/api/v1/setup-test-accounts")
        assert resp.status_code == 404

    def test_root_endpoint_does_not_expose_setup_route(self):
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert "setup_test_accounts" not in data


# ===========================================================================
# Task 2: Authentication & Password Hardening Tests
# ===========================================================================
class TestAuthenticationHardening:
    def test_login_success_with_valid_bcrypt_admin(self, monkeypatch):
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)

        resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "AdminSecure123!"})
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["user_type"] == "admin"
        assert data["user_id"] == 1

    def test_login_failure_with_wrong_password(self, monkeypatch):
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)

        resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "WrongPassword999!"})
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Invalid username or password."

    def test_login_rejects_previously_hardcoded_bypass_password(self, monkeypatch):
        # Admin password in DB is 'AdminSecure123!', attempt to use old bypass 'admin123' must fail with 401
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)

        resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Invalid username or password."

    def test_login_transparent_legacy_plaintext_migration(self, monkeypatch):
        # User has legacy unhashed password in database
        upgraded_hashes = []
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_LEGACY_ADMIN if u == "legacyadmin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(
            db_dal,
            "set_admin_password_hash",
            lambda uid, h, school_id=None: upgraded_hashes.append((uid, h)) or True,
        )

        resp = client.post("/api/v1/auth/login", json={"username": "legacyadmin", "password": "PlaintextSecret123!"})
        assert resp.status_code == 200
        assert len(upgraded_hashes) == 1
        assert upgraded_hashes[0][0] == 2
        # Verify it upgraded to a valid bcrypt hash
        assert security.is_bcrypt_hash(upgraded_hashes[0][1])

    def test_rate_limiting_lockout_after_multiple_failed_logins(self, monkeypatch):
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)

        # 5 failed attempts: return 401
        for _ in range(5):
            r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "BadPassword1!"})
            assert r.status_code == 401

        # 6th attempt triggers rate limit block (429)
        r6 = client.post("/api/v1/auth/login", json={"username": "admin", "password": "BadPassword1!"})
        assert r6.status_code == 429
        assert "Too many" in r6.json()["detail"]

    def test_password_strength_validator(self):
        # Too short (<8)
        valid, msg = security.validate_password_strength("Short1!")
        assert not valid
        assert "8 characters" in msg

        # Only letters
        valid, msg = security.validate_password_strength("NoNumbersAtAll")
        assert not valid
        assert "letter and one number" in msg

        # Only numbers
        valid, msg = security.validate_password_strength("1234567890")
        assert not valid
        assert "letter and one number" in msg

        # Valid password
        valid, msg = security.validate_password_strength("ValidPassword123")
        assert valid
        assert msg == ""

    def test_change_password_with_incorrect_current_password(self, monkeypatch):
        token = get_token("admin", 1, "admin")
        monkeypatch.setattr(db_dal, "get_admin_by_id", lambda uid, school_id=None: MOCK_ADMIN)

        resp = client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "WrongPassword123!", "new_password": "NewStrongPass456!"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 400
        assert "Current password is incorrect" in resp.json()["detail"]

    def test_change_password_success(self, monkeypatch):
        token = get_token("admin", 1, "admin")
        saved_hashes = []
        monkeypatch.setattr(db_dal, "get_admin_by_id", lambda uid, school_id=None: MOCK_ADMIN)
        monkeypatch.setattr(db_dal, "set_admin_password_hash", lambda uid, h, school_id=None: saved_hashes.append(h) or True)
        monkeypatch.setattr(db_dal, "clear_all_password_reset_tokens", lambda ut, uid, school_id=None: True)

        resp = client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "AdminSecure123!", "new_password": "NewStrongPass456!"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert len(saved_hashes) == 1
        assert security.verify_password("NewStrongPass456!", saved_hashes[0])

    def test_forgot_password_enumeration_protection_and_no_token_leak(self, monkeypatch):
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "get_parent_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "get_driver_by_username", lambda u, school_id=None: None)
        monkeypatch.setattr(db_dal, "save_password_reset_token", lambda *a, **k: True)

        # Existing user
        resp_existing = client.post("/api/v1/auth/forgot-password", json={"username": "admin"})
        assert resp_existing.status_code == 200
        data_existing = resp_existing.json()
        assert "reset_token" not in data_existing
        assert data_existing["status"] == "ok"

        # Non-existing user
        resp_missing = client.post("/api/v1/auth/forgot-password", json={"username": "nonexistent_user_999"})
        assert resp_missing.status_code == 200
        data_missing = resp_missing.json()
        assert "reset_token" not in data_missing
        assert data_missing["status"] == "ok"

        # Responses must be identical to prevent enumeration
        assert data_existing["message"] == data_missing["message"]

    def test_reset_token_is_hashed_and_single_use(self, monkeypatch):
        import time
        import hashlib
        saved_settings = {}
        now_ts = int(time.time())

        # Mock settings store
        monkeypatch.setattr(db_dal, "get_user_settings", lambda ut, uid, school_id=None: dict(saved_settings))
        def mock_set_setting(ut, uid, k, v, school_id=None):
            saved_settings[k] = v
            return True
        monkeypatch.setattr(db_dal, "set_user_setting", mock_set_setting)
        def mock_clear_all(ut, uid, school_id=None):
            for k in list(saved_settings.keys()):
                if k.startswith("pwd_reset_"):
                    del saved_settings[k]
            return True
        monkeypatch.setattr(db_dal, "clear_all_password_reset_tokens", mock_clear_all)
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "set_admin_password_hash", lambda uid, h, school_id=None: True)

        # Save token
        raw_token = security.generate_secure_token()
        db_dal.save_password_reset_token("admin", 1, raw_token, now_ts + 900, school_id=1)

        # Verify key contains SHA-256 hash and NOT raw token
        raw_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        assert f"pwd_reset_{raw_hash}" in saved_settings
        assert f"pwd_reset_{raw_token}" not in saved_settings

        # First use succeeds
        resp1 = client.post("/api/v1/auth/reset-password", json={
            "username": "admin",
            "user_type": "admin",
            "reset_token": raw_token,
            "new_password": "BrandNewPassword123!",
        })
        assert resp1.status_code == 200
        assert "reset successfully" in resp1.json()["message"]

        # Replay attempt fails because token was invalidated
        resp2 = client.post("/api/v1/auth/reset-password", json={
            "username": "admin",
            "user_type": "admin",
            "reset_token": raw_token,
            "new_password": "AnotherNewPassword456!",
        })
        assert resp2.status_code == 400
        assert "Invalid or expired" in resp2.json()["detail"]

    def test_reset_password_rate_limiting(self, monkeypatch):
        monkeypatch.setattr(db_dal, "get_admin_by_username", lambda u, school_id=None: MOCK_ADMIN if u == "admin" else None)
        monkeypatch.setattr(db_dal, "verify_password_reset_token", lambda *a, **k: False)

        for _ in range(5):
            r = client.post("/api/v1/auth/reset-password", json={
                "username": "admin",
                "user_type": "admin",
                "reset_token": "wrong-token",
                "new_password": "StrongPassword123!",
            })
            assert r.status_code == 400

        r6 = client.post("/api/v1/auth/reset-password", json={
            "username": "admin",
            "user_type": "admin",
            "reset_token": "wrong-token",
            "new_password": "StrongPassword123!",
        })
        assert r6.status_code == 429

    def test_legacy_token_and_fail_closed_auth_middleware(self, monkeypatch):
        # Legacy token that cannot resolve to an active tenant must return 401 (never default to school_id=1)
        monkeypatch.setattr(db_dal, "resolve_legacy_user_tenant", lambda ut, uid: None)
        legacy_token = get_token("admin", 999, "orphan", school_id=None)

        resp_missing = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {legacy_token}"})
        assert resp_missing.status_code == 401

        # Active flag false must reject with 401 even when ENVIRONMENT=development
        monkeypatch.setenv("ENVIRONMENT", "development")
        monkeypatch.setattr(db_dal, "is_user_and_school_active", lambda ut, uid, sid: False)
        std_token = get_token("admin", 1, "admin", school_id=1)
        resp_inactive = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {std_token}"})
        assert resp_inactive.status_code == 401

    def test_dal_tenant_lookups_fail_closed_on_db_error(self, monkeypatch):
        from dal import DAL
        real_dal = DAL()

        def broken_conn():
            raise RuntimeError("DB unreachable")

        monkeypatch.setattr(real_dal, "_get_connection", broken_conn)

        with pytest.raises(RuntimeError):
            real_dal.get_school_by_code("DEFAULT")
        with pytest.raises(RuntimeError):
            real_dal.get_school_by_id(1)
        with pytest.raises(RuntimeError):
            real_dal.resolve_legacy_user_tenant("admin", 1)
        with pytest.raises(RuntimeError):
            real_dal.is_user_and_school_active("admin", 1, 1)


# ===========================================================================
# Task 3: Broken Object-Level Authorization (BOLA/IDOR) Tests
# ===========================================================================
class TestObjectLevelAuthorization:
    # --- Attendance Ownership ---
    def test_parent_can_view_own_child_attendance(self, monkeypatch):
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "get_student_by_id", lambda student_id=None, *a, **k: MOCK_STUDENT1 if student_id == 1 else None)
        monkeypatch.setattr(db_dal, "get_attendance_history_for_student", lambda student_id=None, *a, **k: [("2026-11-01", "Present")])

        resp = client.get("/api/v1/attendance/student/1", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["attendance_status"] == "Present"

    def test_parent_cannot_view_other_parent_child_attendance(self, monkeypatch):
        # Parent 1 tries to access Student 2 (Parent 2's child) -> MUST FAIL with 403 Forbidden
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "get_student_by_id", lambda student_id=None, *a, **k: MOCK_STUDENT2 if student_id == 2 else None)

        resp = client.get("/api/v1/attendance/student/2", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403
        assert "permission" in resp.json()["detail"].lower()

    def test_driver_can_only_view_attendance_for_students_on_their_bus(self, monkeypatch):
        token = get_token("driver", 101, "driver1", bus_id=101)
        monkeypatch.setattr(db_dal, "get_student_by_id", lambda student_id=None, *a, **k: MOCK_STUDENT1 if student_id == 1 else MOCK_STUDENT2)
        monkeypatch.setattr(db_dal, "is_student_on_driver_bus", lambda sid, bid, school_id=None: (sid == 1 and bid == 101))
        monkeypatch.setattr(db_dal, "get_attendance_history_for_student", lambda student_id=None, *a, **k: [("2026-11-01", "Present")])

        # Allowed: Student 1 is on Bus 101
        ok_resp = client.get("/api/v1/attendance/student/1", headers={"Authorization": f"Bearer {token}"})
        assert ok_resp.status_code == 200

        # Forbidden: Student 2 is NOT on Bus 101
        forbidden_resp = client.get("/api/v1/attendance/student/2", headers={"Authorization": f"Bearer {token}"})
        assert forbidden_resp.status_code == 403

    # --- Transport Change Request Ownership ---
    def test_parent_can_create_request_for_own_child(self, monkeypatch):
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "get_student_by_id", lambda student_id=None, school_id=None, **k: MOCK_STUDENT1 if student_id == 1 else None)
        monkeypatch.setattr(db_dal, "create_change_request", lambda *a, **k: True)

        resp = client.post(
            "/api/v1/requests",
            json={"student_id": 1, "requested_pickup_point": "New Stop Plaza"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201
        assert "submitted successfully" in resp.json()["message"]

    def test_parent_cannot_create_request_for_other_parent_child(self, monkeypatch):
        # Parent 1 tries to submit change request for Student 2 (Parent 2's child) -> MUST FAIL with 403 Forbidden
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "get_student_by_id", lambda student_id=None, school_id=None, **k: MOCK_STUDENT2 if student_id == 2 else None)

        resp = client.post(
            "/api/v1/requests",
            json={"student_id": 2, "requested_pickup_point": "Malicious Transfer"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403
        assert "own children" in resp.json()["detail"].lower()

    # --- Bus Live Tracking BOLA ---
    def test_parent_can_track_assigned_bus(self, monkeypatch):
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "is_parent_authorized_for_bus", lambda pid, bid, school_id=None: (pid == 1 and bid == 101))
        monkeypatch.setattr(db_dal, "get_bus_by_id", lambda bid, school_id=None: MOCK_BUS1 if bid == 101 else None)
        monkeypatch.setattr(db_dal, "get_all_routes", lambda school_id=None, **k: [(1, "Route 1"), (2, "Route 2")])

        resp = client.get("/api/v1/tracking/bus/101", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["bus_id"] == 101
        assert body["latitude"] is None
        assert body["longitude"] is None
        assert body["has_coordinates"] is False

    def test_parent_cannot_track_unassigned_bus(self, monkeypatch):
        # Parent 1 tries to track Bus 102 (Student 1 is NOT on Bus 102) -> MUST FAIL with 403 Forbidden
        token = get_token("parent", 1, "parent1", parent_id=1)
        monkeypatch.setattr(db_dal, "is_parent_authorized_for_bus", lambda pid, bid, school_id=None: False)

        resp = client.get("/api/v1/tracking/bus/102", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403
        assert "not authorized to track this bus" in resp.json()["detail"]

    def test_driver_cannot_track_other_bus(self, monkeypatch):
        token = get_token("driver", 101, "driver1", bus_id=101)
        resp = client.get("/api/v1/tracking/bus/102", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403
        assert "only authorized to track your own assigned bus" in resp.json()["detail"]

    def test_driver_cannot_broadcast_gps_for_other_bus(self, monkeypatch):
        token = get_token("driver", 101, "driver1", bus_id=101)
        resp = client.post(
            "/api/v1/tracking/update",
            json={"bus_id": 102, "latitude": 28.6139, "longitude": 77.2090, "speed": 30.0},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403
        assert "only authorized to broadcast locations for your assigned bus" in resp.json()["detail"]

    def test_parent_cannot_broadcast_gps_location(self):
        token = get_token("parent", 1, "parent1", parent_id=1)
        resp = client.post(
            "/api/v1/tracking/update",
            json={"bus_id": 101, "latitude": 28.6139, "longitude": 77.2090},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403

    def test_fleet_tracking_restricted_to_admin(self, monkeypatch):
        parent_token = get_token("parent", 1, "parent1", parent_id=1)
        driver_token = get_token("driver", 101, "driver1", bus_id=101)
        admin_token = get_token("admin", 1, "admin")

        monkeypatch.setattr(db_dal, "get_all_buses", lambda school_id=None, **k: [MOCK_BUS1, MOCK_BUS2])
        monkeypatch.setattr(db_dal, "get_all_routes", lambda school_id=None, **k: [(1, "Route 1"), (2, "Route 2")])

        # Parent: 403 Forbidden
        p_resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {parent_token}"})
        assert p_resp.status_code == 403

        # Driver: 403 Forbidden
        d_resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {driver_token}"})
        assert d_resp.status_code == 403

        # Admin: 200 OK
        a_resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {admin_token}"})
        assert a_resp.status_code == 200
        assert len(a_resp.json()) == 2

    def test_gps_coordinate_validation_bounds(self):
        admin_token = get_token("admin", 1, "admin")

        # Invalid latitude (>90.0)
        resp1 = client.post(
            "/api/v1/tracking/update",
            json={"bus_id": 101, "latitude": 95.0, "longitude": 77.2090},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp1.status_code == 422

        # Invalid longitude (>180.0)
        resp2 = client.post(
            "/api/v1/tracking/update",
            json={"bus_id": 101, "latitude": 28.6139, "longitude": 185.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp2.status_code == 422


# ===========================================================================
# Task 4: Production Configuration & Safeguards Tests
# ===========================================================================
class TestProductionSafeguards:
    def test_production_jwt_secret_rejection(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")

        # Insecure default secret must raise RuntimeError
        monkeypatch.setenv("JWT_SECRET", "neoyatra-production-super-secret-jwt-key-2026")
        with pytest.raises(RuntimeError) as exc_info:
            security.get_jwt_secret()
        assert "CRITICAL SECURITY CONFIGURATION ERROR" in str(exc_info.value)

        # Secret too short (<32 chars) must raise RuntimeError
        monkeypatch.setenv("JWT_SECRET", "short_secret_key_123")
        with pytest.raises(RuntimeError):
            security.get_jwt_secret()

        # Secure 32+ character secret succeeds
        secure_key = "a-secure-randomly-generated-key-of-at-least-32-bytes-length"
        monkeypatch.setenv("JWT_SECRET", secure_key)
        assert security.get_jwt_secret() == secure_key

    def test_reset_db_aborts_in_production_and_staging(self, monkeypatch):
        import reset_db

        monkeypatch.setenv("ENVIRONMENT", "production")
        with pytest.raises(RuntimeError) as exc_p:
            reset_db.reset_to_clean_development()
        assert "strictly forbidden in PRODUCTION" in str(exc_p.value)

        monkeypatch.setenv("ENVIRONMENT", "staging")
        with pytest.raises(RuntimeError) as exc_s:
            reset_db.reset_to_clean_development()
        assert "strictly forbidden in STAGING" in str(exc_s.value)

    def test_reset_db_requires_cli_confirmation_flag(self, monkeypatch):
        import reset_db
        monkeypatch.setenv("ENVIRONMENT", "development")
        monkeypatch.setattr(sys, "argv", ["reset_db.py"])

        with pytest.raises(SystemExit) as exit_code:
            reset_db.reset_to_clean_development()
        assert exit_code.value.code == 1

    def test_global_exception_handler_sanitizes_500_errors(self, monkeypatch):
        # When an unexpected server exception occurs, it must return a generic 500 error
        # without disclosing database internals, queries, or credentials
        admin_token = get_token("admin", 1, "admin")

        def broken_get_all_buses(school_id=None, **kwargs):
            raise Exception("psycopg2.OperationalError: could not connect to server: Connection refused\nIs the server running at localhost:5432?")

        monkeypatch.setattr(db_dal, "get_all_buses", broken_get_all_buses)

        resp = client.get("/api/v1/tracking/fleet", headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 500
        data = resp.json()
        assert data["detail"] == "An internal server error occurred. Please contact system support."
        assert "psycopg2" not in str(data)
        assert "5432" not in str(data)

    def test_cors_preflight_whitelisted_origin(self):
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert "POST" in resp.headers.get("access-control-allow-methods", "")

    def test_cors_preflight_production_domain_origin(self):
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://transportneoyatra.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "https://transportneoyatra.vercel.app"
        assert "POST" in resp.headers.get("access-control-allow-methods", "")

        # Also verify custom domain neoyatra.app
        resp2 = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://neoyatra.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        assert resp2.status_code == 200
        assert resp2.headers.get("access-control-allow-origin") == "https://neoyatra.app"

    def test_cors_preflight_rejects_unauthorized_origin(self):
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://malicious-attacker-website.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        # Origin must not be allowed
        assert resp.headers.get("access-control-allow-origin") != "https://malicious-attacker-website.com"

    def test_production_startup_raises_when_migrations_or_init_fail(self, monkeypatch):
        import asyncio
        import database
        import main as maybe_root_main

        backend_main = sys.modules.get("backend.main") or maybe_root_main
        if not hasattr(backend_main, "on_startup"):
            import importlib
            backend_main = importlib.import_module("backend.main")

        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("JWT_SECRET", "a-secure-randomly-generated-key-of-at-least-32-bytes-length")
        monkeypatch.setattr(database, "run_alembic_migrations", lambda: (_ for _ in ()).throw(RuntimeError("Migration failed")))

        with pytest.raises(RuntimeError, match="Migration failed"):
            asyncio.run(backend_main.on_startup())
