"""
DB-free regression tests for DoS protection, HTTP security headers,
request body size limits, /health caching, LIKE wildcard escaping,
proxy IP parsing, and SQLi parameter safety.
"""
import os
import sys
import asyncio
import importlib
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import database
import security
from dal import DAL, db_dal
import main as maybe_main
backend_main = sys.modules.get("backend.main") or maybe_main
if not hasattr(backend_main, "reset_health_cache"):
    backend_main = importlib.import_module("backend.main")
from middleware import rate_limiter


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    rate_limiter.reset_all_rate_limits()
    backend_main.reset_health_cache()
    monkeypatch.setenv("ENABLE_GLOBAL_RATE_LIMIT", "true")
    monkeypatch.setenv("GLOBAL_RATE_LIMIT_MAX", "300")
    monkeypatch.setenv("GLOBAL_RATE_LIMIT_WINDOW", "60")
    monkeypatch.setenv("HEALTH_CHECK_CACHE_SECONDS", "5")
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "1048576")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    yield
    rate_limiter.reset_all_rate_limits()
    backend_main.reset_health_cache()


class TestSecurityHeaders:
    def test_production_headers_include_hsts_and_strict_csp(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("ENABLE_API_DOCS", "false")
        prod_app = backend_main.create_app("production")
        prod_client = TestClient(prod_app, raise_server_exceptions=False)

        resp = prod_client.get("/")
        assert resp.status_code == 200
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"
        assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "geolocation=(self)" in resp.headers["permissions-policy"]
        assert resp.headers["cross-origin-opener-policy"] == "same-origin"
        assert resp.headers["x-xss-protection"] == "0"
        assert resp.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        assert resp.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"

    def test_development_headers_omit_hsts_and_skip_csp_on_docs(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "development")
        dev_app = backend_main.create_app("development")
        dev_client = TestClient(dev_app, raise_server_exceptions=False)

        root_resp = dev_client.get("/")
        assert "strict-transport-security" not in root_resp.headers
        assert root_resp.headers["x-content-type-options"] == "nosniff"

        docs_resp = dev_client.get("/docs")
        assert docs_resp.status_code == 200
        assert "content-security-policy" not in docs_resp.headers


class TestBodySizeLimit:
    def test_content_length_over_limit_returns_413(self, monkeypatch):
        monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "1024")
        app = backend_main.create_app("test")
        client = TestClient(app, raise_server_exceptions=False)

        oversized = "x" * 2048
        resp = client.post(
            "/api/v1/auth/login",
            content=oversized,
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 413
        assert resp.json()["detail"] == "Request payload too large."
        assert resp.headers["x-content-type-options"] == "nosniff"

    def test_streamed_chunked_body_over_limit_returns_413(self):
        sent_messages = []

        async def dummy_app(scope, receive, send):
            while True:
                msg = await receive()
                if msg["type"] == "http.disconnect" or not msg.get("more_body", False):
                    break

        mw = backend_main.RequestBodySizeLimitMiddleware(dummy_app, max_bytes=1024)
        chunks = [
            {"type": "http.request", "body": b"a" * 600, "more_body": True},
            {"type": "http.request", "body": b"b" * 600, "more_body": False},
        ]

        async def fake_receive():
            return chunks.pop(0)

        async def fake_send(msg):
            sent_messages.append(msg)

        scope = {"type": "http", "method": "POST", "path": "/api/v1/auth/login", "headers": []}
        asyncio.run(mw(scope, fake_receive, fake_send))

        assert sent_messages[0]["type"] == "http.response.start"
        assert sent_messages[0]["status"] == 413


class TestHealthCacheAndRateLimit:
    def test_health_caches_db_ping_within_ttl(self, monkeypatch):
        ping_count = 0

        class HealthyCursor:
            def execute(self, sql):
                pass

            def fetchone(self):
                return (1,)

            def close(self):
                pass

        class HealthyConn:
            def cursor(self):
                return HealthyCursor()

            def close(self):
                pass

        def counting_connect():
            nonlocal ping_count
            ping_count += 1
            return HealthyConn()

        monkeypatch.setattr(database, "connect_database", counting_connect)
        app = backend_main.create_app("test")
        client = TestClient(app, raise_server_exceptions=False)

        for _ in range(15):
            r = client.get("/health")
            assert r.status_code == 200
            assert r.json()["database"] == "connected"

        assert ping_count == 1

    def test_global_rate_limit_blocks_api_floods(self, monkeypatch):
        monkeypatch.setenv("GLOBAL_RATE_LIMIT_MAX", "10")
        monkeypatch.setenv("GLOBAL_RATE_LIMIT_WINDOW", "60")
        app = backend_main.create_app("test")
        client = TestClient(app, raise_server_exceptions=False)

        # Hit an unknown /api/v1 path so auth DB logic is never invoked
        for _ in range(10):
            r = client.get("/api/v1/nonexistent-ping")
            assert r.status_code == 404

        blocked = client.get("/api/v1/nonexistent-ping")
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers
        assert blocked.headers["x-content-type-options"] == "nosniff"

    def test_rate_limiter_bounds_memory_under_many_keys(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX_KEYS", "100")
        for i in range(180):
            rate_limiter.consume_rate_limit(f"flood:{i}", max_requests=5, window_seconds=60, block_duration_seconds=60)
        assert len(rate_limiter._KEY_EXPIRY) <= 100

    def test_proxy_ip_ignores_xff_unless_enabled_and_uses_rightmost_hop(self, monkeypatch):
        headers = [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.10")]
        scope = {"headers": headers, "client": ("10.0.0.5", 50000)}

        # Disabled: ignores spoofable XFF
        monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
        assert rate_limiter.get_client_ip_from_scope(scope) == "10.0.0.5"

        # Enabled with 1 trusted proxy: takes rightmost hop (203.0.113.10), NOT spoofed leftmost (1.2.3.4)
        monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
        monkeypatch.setenv("TRUSTED_PROXY_COUNT", "1")
        assert rate_limiter.get_client_ip_from_scope(scope) == "203.0.113.10"

    def test_telemetry_endpoint_rate_limited(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "test")
        monkeypatch.setenv("JWT_SECRET", "ci-test-secret-key-at-least-32-characters-long")
        monkeypatch.setattr(db_dal, "is_user_and_school_active", lambda ut, uid, sid: True)
        monkeypatch.setattr(
            db_dal,
            "ingest_telemetry_event",
            lambda sid, data: (1, True, False, "accepted"),
        )
        token = security.create_access_token({
            "user_id": 10,
            "user_type": "driver",
            "username": "driver_rl",
            "bus_id": 10,
            "school_id": 1,
        })
        app = backend_main.create_app("test")
        client = TestClient(app, raise_server_exceptions=False)
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "bus_id": 10,
            "trip_id": 1,
            "client_event_id": "11111111-1111-1111-1111-111111111111",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "speed_kmh": 25.0,
        }
        for i in range(120):
            payload["client_event_id"] = f"11111111-1111-1111-1111-{i:012d}"
            r = client.post("/api/v1/tracking/event", json=payload, headers=headers)
            assert r.status_code == 200

        payload["client_event_id"] = "11111111-1111-1111-1111-999999999999"
        r_blocked = client.post("/api/v1/tracking/event", json=payload, headers=headers)
        assert r_blocked.status_code == 429


class TestLikeEscapingAndSqlInjectionSafety:
    def test_escape_like_escapes_wildcards_and_backslash(self):
        assert DAL._escape_like(r"100%_test\a") == r"100\%\_test\\a"

    def test_login_sqli_payload_passed_as_literal_and_rejected_401(self, monkeypatch):
        seen_usernames = []
        seen_school_codes = []

        def fake_school(code):
            seen_school_codes.append(code)
            return (1, "Default", "DEFAULT", True, "Asia/Kolkata")

        def fake_user(username, school_id=None):
            seen_usernames.append(username)
            return None

        monkeypatch.setattr(db_dal, "get_school_by_code", fake_school)
        monkeypatch.setattr(db_dal, "get_admin_by_username", fake_user)
        monkeypatch.setattr(db_dal, "get_parent_by_username", fake_user)
        monkeypatch.setattr(db_dal, "get_driver_by_username", fake_user)

        app = backend_main.create_app("test")
        client = TestClient(app, raise_server_exceptions=False)

        payload_user = "admin' OR '1'='1' --"
        payload_school = "DEFAULT' OR 1=1--"
        resp = client.post(
            "/api/v1/auth/login",
            json={"school_code": payload_school, "username": payload_user, "password": "x"},
        )
        assert resp.status_code == 401
        assert seen_school_codes == [payload_school]
        assert payload_user in seen_usernames
