"""
Pytest safety guard and per-test isolation fixtures for NeoYatra backend tests.

Prevents accidental connections to live/remote databases (e.g. Neon URLs inside
backend/.env) during local test runs, and resets in-memory rate-limit buckets
and the /health DB ping cache before/after every test.
"""
import os
import sys
import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_LOCAL_DB_HOSTS = {"localhost", "127.0.0.1", "::1"}
_URL_ENV_KEYS = (
    "DATABASE_URL",
    "NEON_DATABASE_URL",
    "POSTGRES_URL",
    "DB_URL",
    "NEON_URL",
)


def pytest_configure(config):
    """
    Fail closed against running pytest against a non-local database.

    Because backend/database.py calls load_dotenv() (override=False), popping
    DATABASE_URL would allow backend/.env to reload a live Neon URL. Setting
    URL keys to empty string blocks load_dotenv() and causes
    database.get_database_url() to treat them as unset and fall back to DB_HOST.
    """
    allow_remote = os.getenv("ALLOW_REMOTE_TEST_DB", "").strip().lower() == "true"

    if not allow_remote:
        for key in _URL_ENV_KEYS:
            os.environ[key] = ""

    raw_host = os.environ.get("DB_HOST", "").strip()
    if not raw_host:
        raw_host = "localhost"
        os.environ["DB_HOST"] = raw_host

    if not allow_remote and raw_host.lower() not in _LOCAL_DB_HOSTS:
        pytest.exit(
            f"Refusing to run pytest with non-local DB_HOST={raw_host!r}. "
            "Use localhost/127.0.0.1/::1 or set ALLOW_REMOTE_TEST_DB=true explicitly.",
            returncode=2,
        )


@pytest.fixture(autouse=True)
def _reset_runtime_caches():
    """Reset in-memory rate limiter and /health cache around every test."""
    from middleware.rate_limiter import reset_all_rate_limits

    def _reset_health():
        for mod_name in ("main", "backend.main"):
            mod = sys.modules.get(mod_name)
            fn = getattr(mod, "reset_health_cache", None) if mod is not None else None
            if callable(fn):
                fn()

    reset_all_rate_limits()
    _reset_health()
    yield
    reset_all_rate_limits()
    _reset_health()
