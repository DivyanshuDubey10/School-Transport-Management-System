import os
import time
import logging
import datetime
import threading
from typing import Dict, Optional, Tuple, Any
import psycopg2
import psycopg2.pool
import psycopg2.extensions
from dotenv import load_dotenv
import security

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '.env'))

logger = logging.getLogger(__name__)

_pool_lock = threading.Lock()
_pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None
_pool_key: Optional[Tuple[Any, ...]] = None
_conn_last_returned: Dict[int, float] = {}
_POOL_IDLE_PING_SECONDS = 30.0


def get_database_url() -> Optional[str]:
    """
    Finds the PostgreSQL connection URL from environment variables,
    accounting for case variations (DATABASE_URL vs database_url)
    and common provider names (Neon, Render, Supabase).
    """
    candidate_keys = [
        "DATABASE_URL",
        "database_url",
        "Database_Url",
        "POSTGRES_URL",
        "postgres_url",
        "NEON_DATABASE_URL",
        "neon_database_url",
        "DB_URL",
        "db_url",
    ]
    for key in candidate_keys:
        val = os.getenv(key)
        if val and val.strip():
            return val.strip()

    # Search all env vars case-insensitively
    for k, v in os.environ.items():
        if k.lower() in ("database_url", "postgres_url", "neon_database_url", "db_url", "neon_url"):
            if v and v.strip():
                return v.strip()

    # Check for any environment variable whose value begins with postgresql:// or postgres://
    for k, v in os.environ.items():
        if isinstance(v, str) and (v.strip().startswith("postgresql://") or v.strip().startswith("postgres://")):
            return v.strip()

    return None


def _parse_pool_bounds() -> Tuple[int, int]:
    """Reads safe min/max connection pool bounds from DB_POOL_MIN / DB_POOL_MAX."""
    try:
        minconn = max(1, int(os.getenv("DB_POOL_MIN", "1")))
    except (TypeError, ValueError):
        minconn = 1
    try:
        maxconn = max(minconn, int(os.getenv("DB_POOL_MAX", "10")))
    except (TypeError, ValueError):
        maxconn = max(minconn, 10)
    return minconn, maxconn


def _normalize_postgres_url(database_url: str, driver_prefix: str = "postgresql://") -> str:
    """Normalizes postgres:// scheme and ensures sslmode=require for hosted cloud Postgres."""
    url = database_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", driver_prefix, 1)
    elif url.startswith("postgresql://") and driver_prefix != "postgresql://":
        url = url.replace("postgresql://", driver_prefix, 1)

    if "sslmode=" not in url and ("neon.tech" in url or "render.com" in url or "supabase.co" in url):
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


def get_sqlalchemy_database_url() -> str:
    """Returns SQLAlchemy+psycopg2 connection URL with SSL normalization for Alembic."""
    database_url = get_database_url()
    if database_url:
        return _normalize_postgres_url(database_url, driver_prefix="postgresql+psycopg2://")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("DB_NAME", "stms_db")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "postgres")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}"


def _resolve_db_target() -> Tuple[Tuple[Any, ...], Dict[str, Any]]:
    """Resolves connection target kwargs and a hashable key for pool lifecycle management."""
    minconn, maxconn = _parse_pool_bounds()
    database_url = get_database_url()
    if database_url:
        database_url = _normalize_postgres_url(database_url, driver_prefix="postgresql://")
        key = ("dsn", database_url, minconn, maxconn)
        return key, {"dsn": database_url}

    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("DB_NAME", "stms_db")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "postgres")
    key = ("discrete", host, port, dbname, user, password, minconn, maxconn)
    return key, {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": user,
        "password": password,
    }


class _PooledConnectionProxy:
    """
    Transparent wrapper around a psycopg2 connection whose close() returns the
    connection safely to its ThreadedConnectionPool (or closes unpooled fallbacks).
    """

    def __init__(self, conn, pool_ref: Optional[psycopg2.pool.ThreadedConnectionPool]):
        object.__setattr__(self, "_conn", conn)
        object.__setattr__(self, "_pool_ref", pool_ref)
        object.__setattr__(self, "_returned", False)

    @property
    def closed(self) -> int:
        if object.__getattribute__(self, "_returned"):
            return 1
        return object.__getattribute__(self, "_conn").closed

    def close(self):
        return_connection(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return object.__getattribute__(self, "_conn").__exit__(exc_type, exc_val, exc_tb)

    def __del__(self):
        try:
            if not object.__getattribute__(self, "_returned"):
                return_connection(self)
        except Exception:
            pass

    def __getattr__(self, name: str):
        return getattr(object.__getattribute__(self, "_conn"), name)

    def __setattr__(self, name: str, value: Any):
        if name in ("_conn", "_pool_ref", "_returned"):
            object.__setattr__(self, name, value)
        else:
            setattr(object.__getattribute__(self, "_conn"), name, value)


def _get_or_create_pool() -> Tuple[psycopg2.pool.ThreadedConnectionPool, Tuple[Any, ...], Dict[str, Any]]:
    global _pool, _pool_key
    target_key, connect_kwargs = _resolve_db_target()
    minconn, maxconn = target_key[-2], target_key[-1]

    with _pool_lock:
        if _pool is None or getattr(_pool, "closed", False) or _pool_key != target_key:
            old_pool = _pool
            if old_pool is not None:
                try:
                    old_pool.closeall()
                except Exception:
                    pass
                _conn_last_returned.clear()
            _pool = psycopg2.pool.ThreadedConnectionPool(minconn, maxconn, **connect_kwargs)
            _pool_key = target_key
        return _pool, target_key, connect_kwargs


def return_connection(conn) -> None:
    """
    Safely returns a connection to the pool after rolling back any dirty/open
    transaction state, or closes it cleanly if orphaned or broken. Idempotent.
    """
    if conn is None:
        return

    if isinstance(conn, _PooledConnectionProxy):
        if object.__getattribute__(conn, "_returned"):
            return
        object.__setattr__(conn, "_returned", True)
        raw_conn = object.__getattribute__(conn, "_conn")
        pool_ref = object.__getattribute__(conn, "_pool_ref")
    else:
        raw_conn = conn
        pool_ref = None

    should_close_raw = False
    try:
        if getattr(raw_conn, "closed", 1) == 0:
            try:
                if not getattr(raw_conn, "autocommit", False):
                    tx_status = raw_conn.get_transaction_status()
                    if tx_status != psycopg2.extensions.TRANSACTION_STATUS_IDLE:
                        raw_conn.rollback()
                else:
                    raw_conn.autocommit = False
            except Exception:
                should_close_raw = True
        else:
            should_close_raw = True
    except Exception:
        should_close_raw = True

    if pool_ref is None:
        try:
            if getattr(raw_conn, "closed", 1) == 0:
                raw_conn.close()
        except Exception:
            pass
        return

    with _pool_lock:
        is_current_pool = (_pool is pool_ref) and not getattr(pool_ref, "closed", False)
        if is_current_pool:
            try:
                pool_ref.putconn(raw_conn, close=should_close_raw)
                if not should_close_raw:
                    _conn_last_returned[id(raw_conn)] = time.monotonic()
                else:
                    _conn_last_returned.pop(id(raw_conn), None)
                return
            except Exception:
                pass

    # Pool was replaced or closed while connection was checked out
    _conn_last_returned.pop(id(raw_conn), None)
    try:
        if getattr(raw_conn, "closed", 1) == 0:
            raw_conn.close()
    except Exception:
        pass


def close_db_pool() -> None:
    """Closes the active PostgreSQL connection pool cleanly on application shutdown."""
    global _pool, _pool_key
    with _pool_lock:
        if _pool is not None:
            try:
                _pool.closeall()
            except Exception as e:
                logger.warning(f"Error closing PostgreSQL connection pool: {e}")
            finally:
                _pool = None
                _pool_key = None
                _conn_last_returned.clear()


def connect_database(use_pool: bool = True):
    """
    Acquires a PostgreSQL connection from the thread-safe ThreadedConnectionPool
    (or opens a direct fallback connection when pooling is bypassed or exhausted).
    Callers must close the returned connection via .close() in a finally block.
    """
    if not use_pool:
        _, connect_kwargs = _resolve_db_target()
        return psycopg2.connect(**connect_kwargs)

    pool, _, connect_kwargs = _get_or_create_pool()

    for _ in range(2):
        try:
            raw_conn = pool.getconn()
        except psycopg2.pool.PoolError:
            logger.warning("PostgreSQL connection pool exhausted; opening direct fallback connection.")
            raw_fallback = psycopg2.connect(**connect_kwargs)
            return _PooledConnectionProxy(raw_fallback, None)

        with _pool_lock:
            last_ret = _conn_last_returned.pop(id(raw_conn), None)

        if getattr(raw_conn, "closed", 1) != 0:
            try:
                pool.putconn(raw_conn, close=True)
            except Exception:
                pass
            continue

        # Reset transaction isolation state before lending
        try:
            if getattr(raw_conn, "autocommit", False):
                raw_conn.autocommit = False
            if raw_conn.get_transaction_status() != psycopg2.extensions.TRANSACTION_STATUS_IDLE:
                raw_conn.rollback()

            # Ping only if connection sat idle for at least _POOL_IDLE_PING_SECONDS
            if last_ret is not None and (time.monotonic() - last_ret) >= _POOL_IDLE_PING_SECONDS:
                cur = raw_conn.cursor()
                try:
                    cur.execute("SELECT 1;")
                finally:
                    cur.close()
                raw_conn.rollback()

            return _PooledConnectionProxy(raw_conn, pool)
        except psycopg2.Error:
            try:
                pool.putconn(raw_conn, close=True)
            except Exception:
                pass
            continue

    # Last-resort fresh connection if pooled sockets were repeatedly stale
    logger.warning("Replacing stale pooled PostgreSQL connections with fresh connection.")
    return _PooledConnectionProxy(psycopg2.connect(**connect_kwargs), None)


def run_alembic_migrations():
    """Applies all Alembic migrations to the current database. Fails fast on error."""
    from alembic.config import Config
    from alembic import command
    alembic_ini_path = os.path.join(os.path.dirname(__file__), "alembic.ini")
    if not os.path.exists(alembic_ini_path):
        raise FileNotFoundError(f"Alembic configuration file not found at {alembic_ini_path}")
    cfg = Config(alembic_ini_path)
    command.upgrade(cfg, "head")


def seed_demo_data():
    """
    Seeds initial demo accounts and routes strictly in non-production environments
    when ENABLE_DEMO_SEED=true. Never overwrites existing user passwords.
    """
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    if env == "production":
        return

    conn = connect_database()
    cursor = conn.cursor()
    try:
        # Dynamically resolve default school_id
        cursor.execute("SELECT school_id FROM school WHERE LOWER(school_code) = 'default' LIMIT 1;")
        school_row = cursor.fetchone()
        if not school_row:
            return
        default_school_id = school_row[0]

        # -------------------------------------------------------------------
        # Default Demo Accounts (Insert-Only — Never Overwrite Existing Passwords)
        # -------------------------------------------------------------------

        # A. Default Admin (admin / admin123)
        cursor.execute("SELECT admin_id FROM admin WHERE school_id = %s AND LOWER(USERNAME) = 'admin';", (default_school_id,))
        if not cursor.fetchone():
            hashed_admin = security.hash_password("admin123")
            cursor.execute(
                """
                INSERT INTO admin (school_id, USERNAME, password, full_name)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT DO NOTHING;
                """,
                (default_school_id, "admin", hashed_admin, "System Administrator"),
            )

        # B. Routes
        cursor.execute("SELECT route_id FROM route WHERE school_id = %s AND route_name = %s LIMIT 1;", (default_school_id, "North Route - Purana Bazar"))
        r1_row = cursor.fetchone()
        if not r1_row:
            cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, %s) RETURNING route_id;", (default_school_id, "North Route - Purana Bazar"))
            route_id_1 = cursor.fetchone()[0]
        else:
            route_id_1 = r1_row[0]

        cursor.execute("SELECT route_id FROM route WHERE school_id = %s AND route_name = %s LIMIT 1;", (default_school_id, "South Route - Sector 14 & Ring Road"))
        r2_row = cursor.fetchone()
        if not r2_row:
            cursor.execute("INSERT INTO route (school_id, route_name) VALUES (%s, %s) RETURNING route_id;", (default_school_id, "South Route - Sector 14 & Ring Road"))
            route_id_2 = cursor.fetchone()[0]
        else:
            route_id_2 = r2_row[0]

        # C. Drivers & Buses (Insert-Only — Never Overwrite Existing Passwords)
        hashed_driver = security.hash_password("driver123")
        cursor.execute("SELECT bus_id FROM bus WHERE school_id = %s AND LOWER(username) = 'driver';", (default_school_id,))
        b1_row = cursor.fetchone()
        if not b1_row:
            cursor.execute(
                """
                INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING bus_id;
                """,
                (default_school_id, "DL 1P 1001", "Rajesh Sharma", "9876543210", 40, route_id_1, "driver", hashed_driver),
            )
            inserted_b1 = cursor.fetchone()
            bus_id_1 = inserted_b1[0] if inserted_b1 else None
        else:
            bus_id_1 = b1_row[0]

        cursor.execute("SELECT bus_id FROM bus WHERE school_id = %s AND LOWER(username) = 'driver1';", (default_school_id,))
        b2_row = cursor.fetchone()
        if not b2_row:
            cursor.execute(
                """
                INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING bus_id;
                """,
                (default_school_id, "DL 1P 1002", "Suresh Kumar", "9876543211", 35, route_id_2, "driver1", hashed_driver),
            )
            inserted_b2 = cursor.fetchone()
            bus_id_2 = inserted_b2[0] if inserted_b2 else None
        else:
            bus_id_2 = b2_row[0]

        # D. Parents (Insert-Only — Never Overwrite Existing Passwords)
        hashed_parent = security.hash_password("parent123")
        cursor.execute("SELECT parent_id FROM parent WHERE school_id = %s AND LOWER(username) = 'parent';", (default_school_id,))
        p1_row = cursor.fetchone()
        if not p1_row:
            cursor.execute(
                """
                INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING parent_id;
                """,
                (default_school_id, "Sharma Family", "9876543200", "42, Purana Bazar, New Delhi", "Purana Bazar Chowk", "parent", hashed_parent),
            )
            inserted_p1 = cursor.fetchone()
            parent_id_1 = inserted_p1[0] if inserted_p1 else None
        else:
            parent_id_1 = p1_row[0]

        cursor.execute("SELECT parent_id FROM parent WHERE school_id = %s AND LOWER(username) = 'parent1';", (default_school_id,))
        p2_row = cursor.fetchone()
        if not p2_row:
            cursor.execute(
                """
                INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING parent_id;
                """,
                (default_school_id, "Verma Family", "9876543201", "15, Sector 14, New Delhi", "Sector 14 Metro Station", "parent1", hashed_parent),
            )
            inserted_p2 = cursor.fetchone()
            parent_id_2 = inserted_p2[0] if inserted_p2 else None
        else:
            parent_id_2 = p2_row[0]

        # E. Students
        s1_id = s2_id = s3_id = None
        if parent_id_1 is not None:
            cursor.execute("SELECT student_id FROM student WHERE school_id = %s AND student_name = %s LIMIT 1;", (default_school_id, "Aarav Sharma"))
            s1 = cursor.fetchone()
            if not s1:
                cursor.execute(
                    """
                    INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, transport_status, fee_status, fee_paid, fee_balance)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING student_id;
                    """,
                    (default_school_id, "Aarav Sharma", "Class 5A", parent_id_1, route_id_1, "Active", "Paid", 1500.0, 0.0),
                )
                s1_id = cursor.fetchone()[0]
            else:
                s1_id = s1[0]

            cursor.execute("SELECT student_id FROM student WHERE school_id = %s AND student_name = %s LIMIT 1;", (default_school_id, "Diya Sharma"))
            s2 = cursor.fetchone()
            if not s2:
                cursor.execute(
                    """
                    INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, transport_status, fee_status, fee_paid, fee_balance)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING student_id;
                    """,
                    (default_school_id, "Diya Sharma", "Class 8B", parent_id_1, route_id_1, "Active", "Pending", 1000.0, 500.0),
                )
                s2_id = cursor.fetchone()[0]
            else:
                s2_id = s2[0]

        if parent_id_2 is not None:
            cursor.execute("SELECT student_id FROM student WHERE school_id = %s AND student_name = %s LIMIT 1;", (default_school_id, "Kabir Verma"))
            s3 = cursor.fetchone()
            if not s3:
                cursor.execute(
                    """
                    INSERT INTO student (school_id, student_name, student_class, parent_id, route_id, transport_status, fee_status, fee_paid, fee_balance)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING student_id;
                    """,
                    (default_school_id, "Kabir Verma", "Class 6C", parent_id_2, route_id_2, "Active", "Paid", 1500.0, 0.0),
                )
                s3_id = cursor.fetchone()[0]
            else:
                s3_id = s3[0]

        # F. Sample Attendance
        today = datetime.date.today()
        yesterday = today - datetime.timedelta(days=1)
        for (sid, bid) in [(s1_id, bus_id_1), (s2_id, bus_id_1), (s3_id, bus_id_2)]:
            if sid is None or bid is None:
                continue
            cursor.execute(
                """
                INSERT INTO attendance (school_id, student_id, bus_id, date, status)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (school_id, student_id, date) DO NOTHING;
                """,
                (default_school_id, sid, bid, today, "Present"),
            )
            cursor.execute(
                """
                INSERT INTO attendance (school_id, student_id, bus_id, date, status)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (school_id, student_id, date) DO NOTHING;
                """,
                (default_school_id, sid, bid, yesterday, "Present"),
            )

        # G. Sample Transport Change Request
        if s2_id is not None:
            cursor.execute("SELECT request_id FROM transport_change_request WHERE school_id = %s LIMIT 1;", (default_school_id,))
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO transport_change_request (school_id, student_id, requested_pickup_point, status)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (default_school_id, s2_id, "Community Center Gate 2", "Pending"),
                )

        # H. Seed Route Stops for North and South Routes if not present
        cursor.execute("SELECT COUNT(*) FROM route_stop WHERE school_id = %s;", (default_school_id,))
        if cursor.fetchone()[0] == 0:
            cursor.execute("""
                INSERT INTO route_stop (school_id, route_id, sequence, stop_name, latitude, longitude, stop_type, geofence_radius_m)
                VALUES
                    (%s, %s, 1, 'School Main Campus', 28.6139, 77.2090, 'school', 80),
                    (%s, %s, 2, 'Purana Bazar Chowk', 28.6190, 77.2150, 'stop', 50),
                    (%s, %s, 3, 'Old Market Crossing', 28.6250, 77.2210, 'stop', 50),
                    (%s, %s, 1, 'School South Gate', 28.6130, 77.2080, 'school', 80),
                    (%s, %s, 2, 'Sector 14 Metro Station', 28.6010, 77.1990, 'stop', 50),
                    (%s, %s, 3, 'Ring Road Junction', 28.5910, 77.1900, 'stop', 50);
            """, (default_school_id, route_id_1, default_school_id, route_id_1, default_school_id, route_id_1,
                  default_school_id, route_id_2, default_school_id, route_id_2, default_school_id, route_id_2))

        # I. Initialize Bus Live Location records for seed buses
        for bid in [bus_id_1, bus_id_2]:
            if bid is not None:
                cursor.execute("""
                    INSERT INTO bus_live_location (bus_id, school_id, status, is_stale)
                    VALUES (%s, %s, 'Idle', FALSE)
                    ON CONFLICT (bus_id) DO NOTHING;
                """, (bid, default_school_id))

        conn.commit()
    finally:
        cursor.close()
        conn.close()


def initialize_database():
    """
    Creates base schema tables if they do not exist and runs Alembic migrations.
    Demo seeding only executes when ENVIRONMENT != 'production' and ENABLE_DEMO_SEED=true.
    """
    conn = connect_database()
    cursor = conn.cursor()

    try:
        # 1. Admin table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS admin (
                admin_id SERIAL PRIMARY KEY,
                USERNAME VARCHAR(255) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL,
                full_name VARCHAR(255) NOT NULL
            );
        """)

        # 2. Parent table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parent (
                parent_id SERIAL PRIMARY KEY,
                parent_name VARCHAR(255) NOT NULL,
                phone VARCHAR(50) NOT NULL,
                address TEXT NOT NULL,
                pickup_point VARCHAR(255) NOT NULL,
                username VARCHAR(255) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL
            );
        """)

        # 3. Route table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS route (
                route_id SERIAL PRIMARY KEY,
                route_name VARCHAR(255) NOT NULL
            );
        """)

        # 4. Bus table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bus (
                bus_id SERIAL PRIMARY KEY,
                bus_number VARCHAR(100) NOT NULL UNIQUE,
                driver_name VARCHAR(255) NOT NULL,
                driver_phone VARCHAR(50) NOT NULL,
                capacity INTEGER NOT NULL,
                route_id INTEGER,
                username VARCHAR(255) UNIQUE,
                password VARCHAR(255)
            );
        """)

        # 5. Student table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS student (
                student_id SERIAL PRIMARY KEY,
                student_name VARCHAR(255) NOT NULL,
                student_class VARCHAR(50) NOT NULL,
                parent_id INTEGER NOT NULL,
                route_id INTEGER,
                transport_status VARCHAR(50) DEFAULT 'Active',
                fee_status VARCHAR(50) DEFAULT 'Pending',
                fee_paid DECIMAL DEFAULT 0.0,
                fee_balance DECIMAL DEFAULT 0.0
            );
        """)

        # 6. Transport change request table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transport_change_request (
                request_id SERIAL PRIMARY KEY,
                student_id INTEGER NOT NULL,
                requested_pickup_point VARCHAR(255) NOT NULL,
                status VARCHAR(50) DEFAULT 'Pending'
            );
        """)

        # 7. Attendance table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                attendance_id SERIAL PRIMARY KEY,
                student_id INTEGER NOT NULL,
                bus_id INTEGER NOT NULL,
                date DATE NOT NULL,
                status VARCHAR(50) NOT NULL,
                UNIQUE (student_id, date)
            );
        """)

        # 8. User settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                setting_id SERIAL PRIMARY KEY,
                user_type VARCHAR(50) NOT NULL,
                user_id INTEGER NOT NULL,
                setting_key VARCHAR(255) NOT NULL,
                setting_value VARCHAR(255),
                UNIQUE(user_type, user_id, setting_key)
            );
        """)

        conn.commit()
    finally:
        cursor.close()
        conn.close()

    # Apply all Alembic migrations up to head (raises fast on failure)
    run_alembic_migrations()

    # Only seed demo records in non-production environments when explicitly opted in
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    enable_demo_seed = os.getenv("ENABLE_DEMO_SEED", "false").strip().lower() == "true"
    if env != "production" and enable_demo_seed:
        seed_demo_data()


if __name__ == "__main__":
    initialize_database()
    print("Database initialized with test credentials successfully.")
