import psycopg2
import hashlib
import math
import json
import datetime
import database
import security
from typing import List, Dict, Any, Optional, Tuple
from middleware.db_retry import with_psycopg2_retry


def _haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_earth = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2.0)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r_earth * c


def _hash_reset_token(token: str) -> str:
    """Hashes a password reset token using SHA-256 before storing it in the database."""
    return hashlib.sha256(token.strip().encode('utf-8')).hexdigest()


def _to_utc(ts: datetime.datetime) -> datetime.datetime:
    """Normalizes a naive or timezone-aware datetime to timezone-aware UTC."""
    if ts.tzinfo is None:
        return ts.replace(tzinfo=datetime.timezone.utc)
    return ts.astimezone(datetime.timezone.utc)


def _is_timestamp_stale(
    srv_ts: Optional[datetime.datetime],
    now_utc: Optional[datetime.datetime] = None,
    threshold_seconds: int = 45,
) -> bool:
    """Normalizes both server timestamp and reference clock to UTC before checking staleness."""
    if not srv_ts:
        return False
    srv_utc = _to_utc(srv_ts)
    ref_utc = _to_utc(now_utc) if now_utc is not None else datetime.datetime.now(datetime.timezone.utc)
    return (ref_utc - srv_utc).total_seconds() > threshold_seconds


def _format_utc_iso(ts: Optional[datetime.datetime]) -> Optional[str]:
    if not ts:
        return None
    return _to_utc(ts).isoformat()


# Delete outcome signals (never silently downgraded to a generic failure)
DELETE_DELETED = "deleted"
DELETE_NOT_FOUND = "not_found"
DELETE_RESTRICTED = "restricted"


class DAL:
    def __init__(self):
        pass

    def _get_connection(self):
        return database.connect_database()

    # --- Tenant & Multi-Tenant Support ---
    def get_school_by_code(self, school_code: str) -> Optional[Tuple]:
        if not school_code or not school_code.strip():
            return None
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT school_id, school_name, school_code, is_active, timezone FROM school WHERE LOWER(school_code) = LOWER(%s) LIMIT 1",
                (school_code.strip(),)
            )
            return cursor.fetchone()
        finally:
            conn.close()

    def get_school_by_id(self, school_id: int) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT school_id, school_name, school_code, is_active, timezone FROM school WHERE school_id = %s LIMIT 1",
                (school_id,)
            )
            return cursor.fetchone()
        finally:
            conn.close()

    def resolve_legacy_user_tenant(self, user_type: str, user_id: int) -> Optional[int]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if user_type == "admin":
                cursor.execute("SELECT school_id FROM admin WHERE admin_id = %s LIMIT 1", (user_id,))
            elif user_type == "parent":
                cursor.execute("SELECT school_id FROM parent WHERE parent_id = %s LIMIT 1", (user_id,))
            elif user_type == "driver":
                cursor.execute("SELECT school_id FROM bus WHERE bus_id = %s LIMIT 1", (user_id,))
            else:
                return None
            row = cursor.fetchone()
            if not row:
                return None
            school_id = row[0]
            cursor.execute("SELECT is_active FROM school WHERE school_id = %s LIMIT 1", (school_id,))
            s_row = cursor.fetchone()
            if not s_row or not s_row[0]:
                return None
            return school_id
        finally:
            conn.close()

    def is_user_and_school_active(self, user_type: str, user_id: int, school_id: int) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT is_active FROM school WHERE school_id = %s LIMIT 1", (school_id,))
            s_row = cursor.fetchone()
            if not s_row or not s_row[0]:
                return False

            if user_type == "admin":
                cursor.execute("SELECT admin_id FROM admin WHERE school_id = %s AND admin_id = %s LIMIT 1", (school_id, user_id))
            elif user_type == "parent":
                cursor.execute("SELECT parent_id FROM parent WHERE school_id = %s AND parent_id = %s LIMIT 1", (school_id, user_id))
            elif user_type == "driver":
                cursor.execute("SELECT bus_id FROM bus WHERE school_id = %s AND bus_id = %s LIMIT 1", (school_id, user_id))
            else:
                return False
            return cursor.fetchone() is not None
        finally:
            conn.close()

    # --- Auth & Users ---
    def get_admin_by_username(self, username: str, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if school_id is not None:
                cursor.execute("SELECT * FROM admin WHERE school_id = %s AND LOWER(USERNAME) = LOWER(%s) LIMIT 1", (school_id, username.strip()))
            else:
                cursor.execute("SELECT * FROM admin WHERE LOWER(USERNAME) = LOWER(%s) LIMIT 1", (username.strip(),))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_parent_by_username(self, username: str, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            u = username.strip().lower()
            if school_id is not None:
                cursor.execute("SELECT * FROM parent WHERE school_id = %s AND LOWER(username) = %s LIMIT 1", (school_id, u))
            else:
                cursor.execute("SELECT * FROM parent WHERE LOWER(username) = %s LIMIT 1", (u,))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_driver_by_username(self, username: str, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            u = username.strip().lower()
            if school_id is not None:
                cursor.execute("SELECT * FROM bus WHERE school_id = %s AND LOWER(username) = %s LIMIT 1", (school_id, u))
            else:
                cursor.execute("SELECT * FROM bus WHERE LOWER(username) = %s LIMIT 1", (u,))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_admin_by_id(self, admin_id: int = 1, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if school_id is not None:
                cursor.execute("SELECT * FROM admin WHERE school_id = %s AND admin_id = %s", (school_id, admin_id))
            else:
                cursor.execute("SELECT * FROM admin WHERE admin_id = %s", (admin_id,))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_parent_by_id(self, parent_id: int, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if school_id is not None:
                cursor.execute("SELECT * FROM parent WHERE school_id = %s AND parent_id = %s", (school_id, parent_id))
            else:
                cursor.execute("SELECT * FROM parent WHERE parent_id = %s", (parent_id,))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_bus_by_id(self, bus_id: int, school_id: Optional[int] = None) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if school_id is not None:
                cursor.execute("SELECT * FROM bus WHERE school_id = %s AND bus_id = %s", (school_id, bus_id))
            else:
                cursor.execute("SELECT * FROM bus WHERE bus_id = %s", (bus_id,))
            return cursor.fetchone()
        finally:
            conn.close()

    def set_admin_password_hash(self, admin_id: int, password_hash: str, school_id: int) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE admin SET password = %s WHERE school_id = %s AND admin_id = %s",
                (password_hash, school_id, admin_id)
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating admin password hash: {e}")
            return False
        finally:
            conn.close()

    def set_parent_password_hash(self, parent_id: int, password_hash: str, school_id: int) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE parent SET password = %s WHERE school_id = %s AND parent_id = %s",
                (password_hash, school_id, parent_id)
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating parent password hash: {e}")
            return False
        finally:
            conn.close()

    def set_driver_password_hash(self, bus_id: int, password_hash: str, school_id: int) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE bus SET password = %s WHERE school_id = %s AND bus_id = %s",
                (password_hash, school_id, bus_id)
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating driver password hash: {e}")
            return False
        finally:
            conn.close()

    def save_password_reset_token(self, user_type: str, user_id: int, token: str, expiry_timestamp: int, school_id: int) -> bool:
        """Saves a SHA-256 hashed password reset token with its expiration timestamp."""
        token_hash = _hash_reset_token(token)
        # Invalidate any prior active reset tokens for this user first
        self.clear_all_password_reset_tokens(user_type, user_id, school_id=school_id)
        return self.set_user_setting(user_type, user_id, f"pwd_reset_{token_hash}", str(expiry_timestamp), school_id=school_id)

    def verify_password_reset_token(self, user_type: str, user_id: int, token: str, current_timestamp: int, school_id: int) -> bool:
        """Verifies an incoming reset token by comparing its SHA-256 hash against the database."""
        token_hash = _hash_reset_token(token)
        settings = self.get_user_settings(user_type, user_id, school_id=school_id)
        expiry_str = settings.get(f"pwd_reset_{token_hash}")
        if not expiry_str:
            return False
        try:
            expiry = int(expiry_str)
            return current_timestamp <= expiry
        except ValueError:
            return False

    def clear_password_reset_token(self, user_type: str, user_id: int, token: str, school_id: int) -> bool:
        """Deletes a used password reset token from the database."""
        token_hash = _hash_reset_token(token)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM user_settings WHERE school_id = %s AND user_type = %s AND user_id = %s AND setting_key = %s",
                (school_id, user_type, user_id, f"pwd_reset_{token_hash}")
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error clearing reset token: {e}")
            return False
        finally:
            conn.close()

    def clear_all_password_reset_tokens(self, user_type: str, user_id: int, school_id: int) -> bool:
        """Invalidates all pending password reset tokens for a given user."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM user_settings WHERE school_id = %s AND user_type = %s AND user_id = %s AND setting_key LIKE 'pwd_reset_%%'",
                (school_id, user_type, user_id)
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error clearing all reset tokens: {e}")
            return False
        finally:
            conn.close()

    def update_admin_profile(self, admin_id: int, username: str, full_name: str, password: Optional[str] = None) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if password and password.strip():
                hashed_pw = security.hash_password(password.strip())
                cursor.execute(
                    "UPDATE admin SET USERNAME = %s, full_name = %s, password = %s WHERE admin_id = %s",
                    (username, full_name, hashed_pw, admin_id)
                )
            else:
                cursor.execute(
                    "UPDATE admin SET USERNAME = %s, full_name = %s WHERE admin_id = %s",
                    (username, full_name, admin_id)
                )
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()

    def update_parent_profile(self, parent_id: int, name: str, phone: str, address: str, pickup_point: str, username: str, password: Optional[str] = None) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if password and password.strip():
                hashed_pw = security.hash_password(password.strip())
                cursor.execute(
                    """
                    UPDATE parent
                    SET parent_name = %s, phone = %s, address = %s, pickup_point = %s, username = %s, password = %s
                    WHERE parent_id = %s
                    """,
                    (name, phone, address, pickup_point, username, hashed_pw, parent_id)
                )
            else:
                cursor.execute(
                    """
                    UPDATE parent
                    SET parent_name = %s, phone = %s, address = %s, pickup_point = %s, username = %s
                    WHERE parent_id = %s
                    """,
                    (name, phone, address, pickup_point, username, parent_id)
                )
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()

    def update_driver_profile(self, bus_id: int, driver_name: str, driver_phone: str, username: str, password: Optional[str] = None) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if password and password.strip():
                hashed_pw = security.hash_password(password.strip())
                cursor.execute(
                    """
                    UPDATE bus
                    SET driver_name = %s, driver_phone = %s, username = %s, password = %s
                    WHERE bus_id = %s
                    """,
                    (driver_name, driver_phone, username, hashed_pw, bus_id)
                )
            else:
                cursor.execute(
                    """
                    UPDATE bus
                    SET driver_name = %s, driver_phone = %s, username = %s
                    WHERE bus_id = %s
                    """,
                    (driver_name, driver_phone, username, bus_id)
                )
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()

    # --- Tenant Guard Helpers ---
    @staticmethod
    def _require_school_id(school_id: Optional[int]) -> int:
        """
        Fail closed: every tenant-scoped query must receive an explicit school_id.
        There is no implicit fallback to the legacy default school.
        """
        if isinstance(school_id, bool) or not isinstance(school_id, int) or school_id <= 0:
            raise ValueError("A valid school_id tenant context is required for this operation.")
        return school_id

    _TENANT_TABLES = {
        "parent": "parent_id",
        "route": "route_id",
        "bus": "bus_id",
        "student": "student_id",
    }

    def _row_in_school(self, cursor, table: str, row_id: Optional[int], school_id: int) -> bool:
        """Validates that a referenced row exists inside the caller's tenant."""
        id_column = self._TENANT_TABLES.get(table)
        if not id_column or row_id is None:
            return False
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE school_id = %s AND {id_column} = %s LIMIT 1",
            (school_id, row_id),
        )
        return cursor.fetchone() is not None

    @staticmethod
    def _escape_like(value: str) -> str:
        """Escapes LIKE/ILIKE wildcard characters so user searches match literally."""
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    # --- Dashboard Stats ---
    def get_dashboard_stats(self, school_id: int) -> Dict[str, Any]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM student WHERE school_id = %s AND transport_status = 'Active'",
                (school_id,),
            )
            total_students = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM bus WHERE school_id = %s", (school_id,))
            total_buses = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM route WHERE school_id = %s", (school_id,))
            total_routes = cursor.fetchone()[0]
            return {
                "total_students": total_students,
                "total_buses": total_buses,
                "total_routes": total_routes,
            }
        finally:
            conn.close()

    def get_route_occupancy(self, school_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT r.route_name,
                       (SELECT COUNT(*) FROM student s
                         WHERE s.school_id = r.school_id AND s.route_id = r.route_id
                           AND s.transport_status = 'Active') as students,
                       (SELECT COALESCE(SUM(capacity), 0) FROM bus b
                         WHERE b.school_id = r.school_id AND b.route_id = r.route_id) as capacity
                FROM route r
                WHERE r.school_id = %s
                ORDER BY r.route_id ASC;
            """, (school_id,))
            return cursor.fetchall()
        finally:
            conn.close()

    def get_fee_status_distribution(self, school_id: int) -> Dict[str, int]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    SUM(CASE WHEN fee_balance = 0 THEN 1 ELSE 0 END) as fully_paid,
                    SUM(CASE WHEN fee_balance > 0 THEN 1 ELSE 0 END) as pending
                FROM student
                WHERE school_id = %s AND transport_status = 'Active';
            """, (school_id,))
            row = cursor.fetchone()
            fully_paid = row[0] if row and row[0] is not None else 0
            pending = row[1] if row and row[1] is not None else 0
            return {"fully_paid": int(fully_paid), "pending": int(pending)}
        finally:
            conn.close()

    def get_parent_dashboard_students(self, school_id: int, parent_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.student_id, s.student_name, s.student_class, s.fee_paid, s.fee_balance, b.bus_number,
                       b.driver_name, b.driver_phone, r.route_name, p.pickup_point, b.bus_id
                FROM student s
                JOIN parent p ON s.school_id = p.school_id AND s.parent_id = p.parent_id
                LEFT JOIN route r ON s.school_id = r.school_id AND s.route_id = r.route_id
                LEFT JOIN bus b ON r.school_id = b.school_id AND r.route_id = b.route_id
                WHERE s.school_id = %s AND s.parent_id = %s
            ''', (school_id, parent_id))
            return cursor.fetchall()
        finally:
            conn.close()

    # --- Student Management ---
    def get_all_parents_dropdown(self, school_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT parent_id, parent_name FROM parent WHERE school_id = %s ORDER BY parent_id ASC",
                (school_id,),
            )
            return cursor.fetchall()
        finally:
            conn.close()

    def get_all_routes_with_bus_dropdown(self, school_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT r.route_id, r.route_name, b.bus_number
                FROM route r
                LEFT JOIN bus b ON r.school_id = b.school_id AND r.route_id = b.route_id
                WHERE r.school_id = %s
                ORDER BY r.route_id ASC
                """,
                (school_id,),
            )
            return cursor.fetchall()
        finally:
            conn.close()

    def get_all_students(self, school_id: int, search_query: str = "") -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            query = '''
                SELECT s.student_id, s.student_name, s.student_class,
                       s.parent_id, p.phone, p.address, b.bus_id, s.route_id, s.fee_paid, s.fee_balance, s.transport_status
                FROM student s
                JOIN parent p ON s.school_id = p.school_id AND s.parent_id = p.parent_id
                LEFT JOIN bus b ON s.school_id = b.school_id AND s.route_id = b.route_id
                WHERE s.school_id = %s
            '''
            params: List[Any] = [school_id]
            if search_query:
                like_term = f"%{self._escape_like(search_query)}%"
                query += r" AND (s.student_name ILIKE %s ESCAPE '\' OR s.student_class ILIKE %s ESCAPE '\')"
                params.extend([like_term, like_term])
            query += " ORDER BY s.student_id ASC"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            conn.close()

    def add_student(
        self,
        school_id: int,
        student_name: str,
        student_class: str,
        parent_id: int,
        route_id: int,
        fee_paid: float,
        fee_balance: float,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # References must resolve inside the same tenant.
            if not self._row_in_school(cursor, "parent", parent_id, school_id):
                return False
            if not self._row_in_school(cursor, "route", route_id, school_id):
                return False
            cursor.execute(
                """
                INSERT INTO student
                (school_id, student_name, student_class, parent_id, route_id, fee_status, fee_paid, fee_balance, transport_status)
                VALUES (%s, %s, %s, %s, %s, 'Active', %s, %s, 'Active')
                """,
                (school_id, student_name, student_class, parent_id, route_id, fee_paid, fee_balance),
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error adding student: {e}")
            return False
        finally:
            conn.close()

    def update_student(
        self,
        school_id: int,
        student_id: int,
        name: str,
        class_name: str,
        parent_id: int,
        route_id: int,
        fee_paid: float,
        fee_balance: float,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if not self._row_in_school(cursor, "parent", parent_id, school_id):
                return False
            if not self._row_in_school(cursor, "route", route_id, school_id):
                return False
            cursor.execute(
                """
                UPDATE student
                SET student_name = %s, student_class = %s, parent_id = %s, route_id = %s, fee_paid = %s, fee_balance = %s
                WHERE school_id = %s AND student_id = %s
                """,
                (name, class_name, parent_id, route_id, fee_paid, fee_balance, school_id, student_id),
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating student: {e}")
            return False
        finally:
            conn.close()

    def delete_student(self, school_id: int, student_id: int) -> str:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM transport_change_request WHERE school_id = %s AND student_id = %s",
                (school_id, student_id),
            )
            cursor.execute(
                "DELETE FROM attendance WHERE school_id = %s AND student_id = %s",
                (school_id, student_id),
            )
            cursor.execute(
                "DELETE FROM student WHERE school_id = %s AND student_id = %s",
                (school_id, student_id),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return DELETE_NOT_FOUND
            conn.commit()
            return DELETE_DELETED
        except psycopg2.IntegrityError as e:
            conn.rollback()
            print(f"Student deletion blocked by dependent records: {e}")
            return DELETE_RESTRICTED
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_student_by_id(self, school_id: int, student_id: int) -> Optional[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT student_id, student_name, student_class, parent_id, route_id, fee_paid, fee_balance, transport_status
                FROM student
                WHERE school_id = %s AND student_id = %s
                """,
                (school_id, student_id),
            )
            return cursor.fetchone()
        finally:
            conn.close()

    def is_student_on_driver_bus(self, student_id: int, bus_id: int, school_id: int) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 1 FROM student s
                JOIN bus b ON s.school_id = b.school_id AND s.route_id = b.route_id
                WHERE s.school_id = %s AND s.student_id = %s AND b.bus_id = %s
                """,
                (school_id, student_id, bus_id),
            )
            return cursor.fetchone() is not None
        finally:
            conn.close()

    def is_parent_authorized_for_bus(self, parent_id: int, bus_id: int, school_id: int) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 1 FROM student s
                JOIN bus b ON s.school_id = b.school_id AND s.route_id = b.route_id
                WHERE s.school_id = %s AND s.parent_id = %s AND b.bus_id = %s
                LIMIT 1
                """,
                (school_id, parent_id, bus_id),
            )
            return cursor.fetchone() is not None
        finally:
            conn.close()

    # --- Transport Change Requests ---
    def create_change_request(self, school_id: int, student_id: int, new_pickup_point: str) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if not self._row_in_school(cursor, "student", student_id, school_id):
                return False
            cursor.execute(
                """
                INSERT INTO transport_change_request
                (school_id, student_id, requested_pickup_point, status)
                VALUES (%s, %s, %s, 'Pending')
                """,
                (school_id, student_id, new_pickup_point),
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error creating change request: {e}")
            return False
        finally:
            conn.close()

    def get_pending_requests(self, school_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT tcr.request_id, s.student_id, s.student_name, s.student_class, p.parent_name,
                       tcr.requested_pickup_point, tcr.status, p.parent_id
                FROM transport_change_request tcr
                JOIN student s ON tcr.school_id = s.school_id AND tcr.student_id = s.student_id
                JOIN parent p ON s.school_id = p.school_id AND s.parent_id = p.parent_id
                WHERE tcr.school_id = %s AND tcr.status = 'Pending'
                ORDER BY tcr.request_id ASC
            ''', (school_id,))
            return cursor.fetchall()
        finally:
            conn.close()

    def approve_change_request(
        self,
        school_id: int,
        request_id: int,
        student_id: int,
        new_route_id: int,
        new_pickup_point: str,
        parent_id: int,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if not self._row_in_school(cursor, "route", new_route_id, school_id):
                return False
            if not self._row_in_school(cursor, "student", student_id, school_id):
                return False
            if not self._row_in_school(cursor, "parent", parent_id, school_id):
                return False

            cursor.execute(
                "UPDATE transport_change_request SET status = 'Approved' WHERE school_id = %s AND request_id = %s AND status = 'Pending'",
                (school_id, request_id),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return False
            cursor.execute(
                "UPDATE student SET route_id = %s WHERE school_id = %s AND student_id = %s",
                (new_route_id, school_id, student_id),
            )
            cursor.execute(
                "UPDATE parent SET pickup_point = %s WHERE school_id = %s AND parent_id = %s",
                (new_pickup_point, school_id, parent_id),
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error approving change request: {e}")
            return False
        finally:
            conn.close()

    def reject_change_request(self, school_id: int, request_id: int) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE transport_change_request SET status = 'Rejected' WHERE school_id = %s AND request_id = %s AND status = 'Pending'",
                (school_id, request_id),
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error rejecting change request: {e}")
            return False
        finally:
            conn.close()

    def update_transport_status(
        self,
        school_id: int,
        student_id: int,
        route_id: int,
        status: str,
        fee_balance: float = 0.0,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if not self._row_in_school(cursor, "route", route_id, school_id):
                return False
            fee_status = 'Active' if status == 'Active' else 'Pending'
            cursor.execute(
                """
                UPDATE student
                SET route_id = %s, transport_status = %s, fee_status = %s, fee_balance = %s
                WHERE school_id = %s AND student_id = %s
                """,
                (route_id, status, fee_status, fee_balance, school_id, student_id),
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating transport status: {e}")
            return False
        finally:
            conn.close()

    def check_bus_capacity(self, school_id: int, route_id: int) -> Tuple[bool, int, int]:
        """Returns (is_full, current_students, capacity)"""
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT bus_id, capacity FROM bus WHERE school_id = %s AND route_id = %s",
                (school_id, route_id),
            )
            bus_row = cursor.fetchone()
            if not bus_row:
                return False, 0, 0
            _, capacity = bus_row
            cursor.execute(
                "SELECT COUNT(*) FROM student WHERE school_id = %s AND route_id = %s",
                (school_id, route_id),
            )
            current_students = cursor.fetchone()[0]
            is_full = current_students >= capacity
            return is_full, current_students, capacity
        finally:
            conn.close()

    # --- Parent Management ---
    def get_all_parents(self, school_id: int, search_query: str = "") -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            query = "SELECT parent_id, parent_name, phone, address, pickup_point, username, password FROM parent WHERE school_id = %s"
            params: List[Any] = [school_id]
            if search_query:
                like_term = f"%{self._escape_like(search_query)}%"
                query += r" AND (parent_name ILIKE %s ESCAPE '\' OR username ILIKE %s ESCAPE '\' OR phone ILIKE %s ESCAPE '\')"
                params.extend([like_term, like_term, like_term])
            query += " ORDER BY parent_id ASC"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            conn.close()

    def add_parent(
        self,
        school_id: int,
        name: str,
        phone: str,
        address: str,
        pickup_point: str,
        username: str,
        password: str,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO parent (school_id, parent_name, phone, address, pickup_point, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (school_id, name, phone, address, pickup_point, username, password),
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error adding parent: {e}")
            return False
        finally:
            conn.close()

    def delete_parent(self, school_id: int, parent_id: int) -> str:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                DELETE FROM transport_change_request
                WHERE school_id = %s AND student_id IN (
                    SELECT student_id FROM student WHERE school_id = %s AND parent_id = %s
                )
                """,
                (school_id, school_id, parent_id),
            )
            cursor.execute(
                """
                DELETE FROM attendance
                WHERE school_id = %s AND student_id IN (
                    SELECT student_id FROM student WHERE school_id = %s AND parent_id = %s
                )
                """,
                (school_id, school_id, parent_id),
            )
            cursor.execute(
                "DELETE FROM student WHERE school_id = %s AND parent_id = %s",
                (school_id, parent_id),
            )
            cursor.execute(
                "DELETE FROM parent WHERE school_id = %s AND parent_id = %s",
                (school_id, parent_id),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return DELETE_NOT_FOUND
            conn.commit()
            return DELETE_DELETED
        except psycopg2.IntegrityError as e:
            conn.rollback()
            print(f"Parent deletion blocked by dependent records: {e}")
            return DELETE_RESTRICTED
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def update_parent(
        self,
        school_id: int,
        parent_id: int,
        name: str,
        phone: str,
        address: str,
        pickup_point: str,
        username: str,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE parent
                SET parent_name = %s, phone = %s, address = %s, pickup_point = %s, username = %s
                WHERE school_id = %s AND parent_id = %s
                """,
                (name, phone, address, pickup_point, username, school_id, parent_id),
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating parent: {e}")
            return False
        finally:
            conn.close()

    # --- Bus Management ---
    def get_all_buses(self, school_id: int, search_query: str = "") -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            query = (
                "SELECT b.bus_id, b.bus_number, b.driver_name, b.driver_phone, b.capacity, b.route_id, r.route_name, b.username "
                "FROM bus b "
                "LEFT JOIN route r ON b.school_id = r.school_id AND b.route_id = r.route_id "
                "WHERE b.school_id = %s"
            )
            params: List[Any] = [school_id]
            if search_query:
                like_term = f"%{self._escape_like(search_query)}%"
                query += r" AND (b.bus_number ILIKE %s ESCAPE '\' OR b.driver_name ILIKE %s ESCAPE '\' OR r.route_name ILIKE %s ESCAPE '\')"
                params.extend([like_term, like_term, like_term])
            query += " ORDER BY b.bus_id ASC"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            conn.close()

    def get_all_pickup_points(self, school_id: int) -> List[str]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT DISTINCT pickup_point FROM parent
                WHERE school_id = %s AND pickup_point IS NOT NULL AND pickup_point != ''
                """,
                (school_id,),
            )
            points = [row[0] for row in cursor.fetchall()]
            default_points = ["Main Campus", "North Station", "South Station", "East Gate", "West End", "City Center"]
            for p in default_points:
                if p not in points:
                    points.append(p)
            return sorted(points)
        finally:
            conn.close()

    def get_or_create_route(self, school_id: int, route_name: str) -> int:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT route_id FROM route WHERE school_id = %s AND route_name = %s",
                (school_id, route_name),
            )
            res = cursor.fetchone()
            if res:
                return res[0]
            cursor.execute(
                "INSERT INTO route (school_id, route_name) VALUES (%s, %s) RETURNING route_id",
                (school_id, route_name),
            )
            new_id = cursor.fetchone()[0]
            conn.commit()
            return new_id
        finally:
            conn.close()

    def add_bus(
        self,
        school_id: int,
        bus_number: str,
        driver_name: str,
        driver_phone: str,
        capacity: int,
        route_id: int,
        username: str = None,
        password: str = None,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if not self._row_in_school(cursor, "route", route_id, school_id):
                return False
            if username and password:
                hashed_pw = security.hash_password(password)
                cursor.execute(
                    """
                    INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, hashed_pw),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO bus (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (school_id, bus_number, driver_name, driver_phone, capacity, route_id, username, password),
                )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error adding bus: {e}")
            return False
        finally:
            conn.close()

    def delete_bus(self, school_id: int, bus_id: int) -> str:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # Live-location state is not historical data and is removed with the bus.
            cursor.execute(
                "DELETE FROM bus_live_location WHERE school_id = %s AND bus_id = %s",
                (school_id, bus_id),
            )
            cursor.execute(
                "DELETE FROM attendance WHERE school_id = %s AND bus_id = %s",
                (school_id, bus_id),
            )
            cursor.execute(
                "DELETE FROM bus WHERE school_id = %s AND bus_id = %s",
                (school_id, bus_id),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return DELETE_NOT_FOUND
            conn.commit()
            return DELETE_DELETED
        except psycopg2.IntegrityError as e:
            conn.rollback()
            print(f"Bus deletion blocked by dependent records: {e}")
            return DELETE_RESTRICTED
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def update_bus(
        self,
        school_id: int,
        bus_id: int,
        bus_number: str,
        driver_name: str,
        driver_phone: str,
        capacity: int,
        username: str = None,
        password: str = None,
        route_id: Optional[int] = None,
    ) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # A provided route must belong to the same tenant; NULL keeps the current route.
            if route_id is not None and not self._row_in_school(cursor, "route", route_id, school_id):
                return False
            if password:
                hashed_pw = security.hash_password(password)
                cursor.execute('''
                    UPDATE bus
                    SET bus_number = %s, driver_name = %s, driver_phone = %s, capacity = %s,
                        username = %s, password = %s, route_id = COALESCE(%s, route_id)
                    WHERE school_id = %s AND bus_id = %s
                ''', (bus_number, driver_name, driver_phone, capacity, username, hashed_pw, route_id, school_id, bus_id))
            else:
                cursor.execute('''
                    UPDATE bus
                    SET bus_number = %s, driver_name = %s, driver_phone = %s, capacity = %s,
                        username = %s, route_id = COALESCE(%s, route_id)
                    WHERE school_id = %s AND bus_id = %s
                ''', (bus_number, driver_name, driver_phone, capacity, username, route_id, school_id, bus_id))
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating bus: {e}")
            return False
        finally:
            conn.close()

    # --- Route Management ---
    def get_all_routes(self, school_id: int, search_query: str = "") -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            query = "SELECT route_id, route_name FROM route WHERE school_id = %s"
            params: List[Any] = [school_id]
            if search_query:
                like_term = f"%{self._escape_like(search_query)}%"
                query += r" AND route_name ILIKE %s ESCAPE '\'"
                params.append(like_term)
            query += " ORDER BY route_id ASC"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            conn.close()

    def add_route(self, school_id: int, route_name: str) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO route (school_id, route_name) VALUES (%s, %s)",
                (school_id, route_name),
            )
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error adding route: {e}")
            return False
        finally:
            conn.close()

    def delete_route(self, school_id: int, route_id: int) -> str:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                DELETE FROM attendance
                WHERE school_id = %s AND (
                    bus_id IN (SELECT bus_id FROM bus WHERE school_id = %s AND route_id = %s)
                    OR student_id IN (SELECT student_id FROM student WHERE school_id = %s AND route_id = %s)
                )
                """,
                (school_id, school_id, route_id, school_id, route_id),
            )
            cursor.execute(
                """
                DELETE FROM transport_change_request
                WHERE school_id = %s AND student_id IN (
                    SELECT student_id FROM student WHERE school_id = %s AND route_id = %s
                )
                """,
                (school_id, school_id, route_id),
            )
            cursor.execute(
                """
                DELETE FROM bus_live_location
                WHERE school_id = %s AND bus_id IN (
                    SELECT bus_id FROM bus WHERE school_id = %s AND route_id = %s
                )
                """,
                (school_id, school_id, route_id),
            )
            cursor.execute(
                "DELETE FROM bus WHERE school_id = %s AND route_id = %s",
                (school_id, route_id),
            )
            cursor.execute(
                "DELETE FROM student WHERE school_id = %s AND route_id = %s",
                (school_id, route_id),
            )
            cursor.execute(
                "DELETE FROM route WHERE school_id = %s AND route_id = %s",
                (school_id, route_id),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return DELETE_NOT_FOUND
            conn.commit()
            return DELETE_DELETED
        except psycopg2.IntegrityError as e:
            conn.rollback()
            print(f"Route deletion blocked by dependent records: {e}")
            return DELETE_RESTRICTED
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def update_route(self, school_id: int, route_id: int, route_name: str) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE route SET route_name = %s WHERE school_id = %s AND route_id = %s",
                (route_name, school_id, route_id),
            )
            updated = cursor.rowcount > 0
            conn.commit()
            return updated
        except Exception as e:
            conn.rollback()
            print(f"Error updating route: {e}")
            return False
        finally:
            conn.close()

    # --- Driver & Attendance Management ---
    def get_students_by_bus(self, school_id: int, bus_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.student_id, s.student_name, s.student_class, p.pickup_point, p.phone, p.parent_name
                FROM student s
                JOIN parent p ON s.school_id = p.school_id AND s.parent_id = p.parent_id
                WHERE s.school_id = %s
                  AND s.route_id = (SELECT route_id FROM bus WHERE school_id = %s AND bus_id = %s)
                ORDER BY s.student_id ASC
            ''', (school_id, school_id, bus_id))
            return cursor.fetchall()
        finally:
            conn.close()

    def mark_attendance(self, school_id: int, student_id: int, bus_id: int, date: str, status: str) -> bool:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # Both references must resolve inside the tenant; never guess a school.
            if not self._row_in_school(cursor, "student", student_id, school_id):
                return False
            if not self._row_in_school(cursor, "bus", bus_id, school_id):
                return False
            cursor.execute('''
                INSERT INTO attendance (school_id, student_id, bus_id, date, status)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (school_id, student_id, date) DO UPDATE SET status = EXCLUDED.status, bus_id = EXCLUDED.bus_id
            ''', (school_id, student_id, bus_id, date, status))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error marking attendance: {e}")
            return False
        finally:
            conn.close()

    def get_attendance_by_bus_and_date(self, school_id: int, bus_id: int, date: str) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT student_id, status FROM attendance
                WHERE school_id = %s AND bus_id = %s AND date = %s
            ''', (school_id, bus_id, date))
            return cursor.fetchall()
        finally:
            conn.close()

    def get_attendance_history_for_student(self, school_id: int, student_id: int) -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT date, status FROM attendance
                WHERE school_id = %s AND student_id = %s
                ORDER BY date DESC LIMIT 30
            ''', (school_id, student_id))
            return cursor.fetchall()
        finally:
            conn.close()

    def get_attendance_history_for_admin(self, school_id: int, search_query: str = "") -> List[Tuple]:
        school_id = self._require_school_id(school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            query = '''
                SELECT a.date, s.student_name, s.student_class, b.bus_number, a.status
                FROM attendance a
                JOIN student s ON a.school_id = s.school_id AND a.student_id = s.student_id
                JOIN bus b ON a.school_id = b.school_id AND a.bus_id = b.bus_id
                WHERE a.school_id = %s
            '''
            params: List[Any] = [school_id]
            if search_query:
                like_term = f"%{self._escape_like(search_query)}%"
                query += r" AND (s.student_name ILIKE %s ESCAPE '\' OR b.bus_number ILIKE %s ESCAPE '\')"
                params.extend([like_term, like_term])
            query += " ORDER BY a.date DESC"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            conn.close()

    # --- User Settings ---
    def get_user_settings(self, user_type: str, user_id: int, school_id: int) -> dict:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT setting_key, setting_value FROM user_settings
                WHERE school_id = %s AND user_type = %s AND user_id = %s
            ''', (school_id, user_type, user_id))
            rows = cursor.fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()

    def set_user_setting(self, user_type: str, user_id: int, key: str, value: str, school_id: int) -> bool:
        if not school_id:
            raise ValueError("school_id is required when storing user settings.")
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO user_settings (school_id, user_type, user_id, setting_key, setting_value)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (school_id, user_type, user_id, setting_key)
                DO UPDATE SET setting_value = EXCLUDED.setting_value
            ''', (school_id, user_type, user_id, key, value))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"Error setting user setting: {e}")
            return False
        finally:
            conn.close()


    # --- Audit Logging ---
    def log_audit_event(
        self,
        school_id: Optional[int],
        actor_type: str,
        actor_id: Optional[int],
        actor_username: Optional[str],
        action: str,
        target_table: Optional[str] = None,
        target_id: Optional[int] = None,
        detail: Optional[dict] = None,
        ip_address: Optional[str] = None
    ) -> bool:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            detail_json = json.dumps(detail) if detail else None
            valid_ip = security.validate_ip_address(ip_address)
            cursor.execute("""
                INSERT INTO audit_log (
                    school_id, actor_type, actor_id, actor_username, action,
                    target_table, target_id, detail, ip_address, occurred_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW());
            """, (
                school_id, actor_type, actor_id, actor_username, action,
                target_table, target_id, detail_json, valid_ip
            ))
            conn.commit()
            return True
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            print(f"Error writing audit log: {e}")
            return False
        finally:
            conn.close()

    # --- GPS Tracking & Telemetry (Phase 2B) ---
    def get_school_service_area(self, school_id: int) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT bbox_lat_min, bbox_lat_max, bbox_lng_min, bbox_lng_max, boundary_geojson
                FROM school_service_area
                WHERE school_id = %s AND is_active = TRUE
                LIMIT 1;
            """, (school_id,))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_route_stops(self, school_id: int, route_id: int) -> List[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT stop_id, sequence, stop_name, latitude, longitude, stop_type, geofence_radius_m
                FROM route_stop
                WHERE school_id = %s AND route_id = %s AND is_active = TRUE
                ORDER BY sequence ASC;
            """, (school_id, route_id))
            return cursor.fetchall()
        finally:
            conn.close()

    def get_active_trip_for_bus(self, school_id: int, bus_id: int) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT trip_id, school_id, bus_id, route_id, driver_name_snapshot, started_at, status
                FROM trips
                WHERE school_id = %s AND bus_id = %s AND status = 'active'
                LIMIT 1;
            """, (school_id, bus_id))
            return cursor.fetchone()
        finally:
            conn.close()

    def get_trip_by_id(self, school_id: int, trip_id: int) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT trip_id, school_id, bus_id, route_id, status, started_at, ended_at
                FROM trips
                WHERE school_id = %s AND trip_id = %s
                LIMIT 1;
            """, (school_id, trip_id))
            return cursor.fetchone()
        finally:
            conn.close()

    @with_psycopg2_retry(max_retries=3, base_backoff_ms=25)
    def upsert_idle_bus_location(
        self,
        school_id: int,
        bus_id: int,
        status_text: str,
        latitude: float,
        longitude: float,
        speed_kmh: float,
        heading_degrees: float,
        next_stop: Optional[str],
        device_timestamp: datetime.datetime,
    ) -> Tuple[bool, str]:
        """
        Safely updates bus_live_location for a bus verified to belong to school_id
        when no formal trip is active. Never overwrites school_id across tenants.
        """
        conn = self._get_connection()
        try:
            conn.autocommit = False
            cursor = conn.cursor()

            cursor.execute("""
                SELECT bus_id
                FROM bus
                WHERE school_id = %s AND bus_id = %s
                FOR SHARE;
            """, (school_id, bus_id))
            if not cursor.fetchone():
                raise ValueError("Bus not found in the specified institution.")

            cursor.execute("""
                SELECT bbox_lat_min, bbox_lat_max, bbox_lng_min, bbox_lng_max
                FROM school_service_area
                WHERE school_id = %s AND is_active = TRUE
                LIMIT 1;
            """, (school_id,))
            area_row = cursor.fetchone()
            if area_row:
                lat_min, lat_max, lng_min, lng_max = area_row
                if not (lat_min <= latitude <= lat_max and lng_min <= longitude <= lng_max):
                    conn.rollback()
                    return False, "outside_school_service_area"

            cursor.execute("""
                INSERT INTO bus_live_location (
                    bus_id, school_id, status, latitude, longitude, speed_kmh, heading_degrees, next_stop,
                    device_timestamp, server_received_at, is_stale
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), FALSE
                ) ON CONFLICT (bus_id) DO UPDATE SET
                    status             = EXCLUDED.status,
                    latitude           = EXCLUDED.latitude,
                    longitude          = EXCLUDED.longitude,
                    speed_kmh          = EXCLUDED.speed_kmh,
                    heading_degrees    = EXCLUDED.heading_degrees,
                    next_stop          = EXCLUDED.next_stop,
                    device_timestamp   = EXCLUDED.device_timestamp,
                    server_received_at = NOW(),
                    is_stale           = FALSE
                WHERE bus_live_location.school_id = EXCLUDED.school_id;
            """, (
                bus_id, school_id, status_text, latitude, longitude,
                speed_kmh, heading_degrees, next_stop, device_timestamp
            ))
            if cursor.rowcount == 0:
                raise ValueError("Bus live location belongs to another institution.")

            conn.commit()
            return True, "accepted"
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @with_psycopg2_retry(max_retries=3, base_backoff_ms=25)
    def start_trip(self, school_id: int, bus_id: int, route_id: Optional[int] = None, driver_name: Optional[str] = None) -> Tuple[int, str]:
        conn = self._get_connection()
        try:
            conn.autocommit = False
            cursor = conn.cursor()

            # 1. Coordinate through bus row lock
            cursor.execute("""
                SELECT bus_id, bus_number, route_id, driver_name
                FROM bus
                WHERE school_id = %s AND bus_id = %s
                FOR UPDATE;
            """, (school_id, bus_id))
            bus_row = cursor.fetchone()
            if not bus_row:
                raise ValueError("Bus not found in the specified institution.")

            assigned_route_id = route_id if route_id is not None else bus_row[2]
            assigned_driver_name = driver_name or bus_row[3]

            # 2. Prevent duplicate active trips
            cursor.execute("""
                SELECT trip_id
                FROM trips
                WHERE school_id = %s AND bus_id = %s AND status = 'active';
            """, (school_id, bus_id))
            if cursor.fetchone():
                raise RuntimeError("An active trip is already in progress for this bus.")

            # 3. Insert active trip
            cursor.execute("""
                INSERT INTO trips (
                    school_id, bus_id, route_id, driver_name_snapshot, status, started_at
                ) VALUES (%s, %s, %s, %s, 'active', NOW())
                RETURNING trip_id, started_at;
            """, (school_id, bus_id, assigned_route_id, assigned_driver_name))
            trip_id, started_at = cursor.fetchone()

            # 4. Set bus_live_location to In Transit with NULL coordinates (NO fake coordinates!)
            cursor.execute("""
                INSERT INTO bus_live_location (
                    bus_id, school_id, trip_id, status, is_stale, latitude, longitude, speed_kmh, heading_degrees, last_trip_sequence
                ) VALUES (
                    %s, %s, %s, 'In Transit', FALSE, NULL, NULL, 0.0, 0.0, NULL
                )
                ON CONFLICT (bus_id) DO UPDATE SET
                    school_id          = EXCLUDED.school_id,
                    trip_id            = EXCLUDED.trip_id,
                    status             = 'In Transit',
                    is_stale           = FALSE,
                    latitude           = NULL,
                    longitude          = NULL,
                    speed_kmh          = 0.0,
                    heading_degrees    = 0.0,
                    last_trip_sequence = NULL;
            """, (bus_id, school_id, trip_id))

            conn.commit()
            return trip_id, started_at.isoformat() if hasattr(started_at, 'isoformat') else str(started_at)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @with_psycopg2_retry(max_retries=3, base_backoff_ms=25)
    def stop_trip(self, school_id: int, bus_id: int) -> Tuple[int, Dict[str, Any]]:
        conn = self._get_connection()
        try:
            conn.autocommit = False
            cursor = conn.cursor()

            # 1. Lock active trip row
            cursor.execute("""
                SELECT trip_id, started_at, route_id
                FROM trips
                WHERE school_id = %s AND bus_id = %s AND status = 'active'
                FOR UPDATE;
            """, (school_id, bus_id))
            trip_row = cursor.fetchone()
            if not trip_row:
                raise ValueError("No active trip found for this bus.")

            trip_id, started_at, route_id = trip_row

            # 2. Gather non-rejected telemetry coordinates to compute Haversine distance
            cursor.execute("""
                SELECT latitude, longitude
                FROM bus_telemetry_events
                WHERE school_id = %s AND trip_id = %s AND is_hard_rejected = FALSE
                ORDER BY device_timestamp ASC;
            """, (school_id, trip_id))
            coords = cursor.fetchall()

            total_distance_km = 0.0
            if len(coords) >= 2:
                for i in range(len(coords) - 1):
                    p1 = coords[i]
                    p2 = coords[i+1]
                    d = _haversine_distance_km(p1[0], p1[1], p2[0], p2[1])
                    if d >= 0.010:  # Filter stationary jitter below 10m
                        total_distance_km += d

            total_distance_km = round(total_distance_km, 3)

            # 3. Count total and rejected events
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE is_hard_rejected = TRUE)
                FROM bus_telemetry_events
                WHERE school_id = %s AND trip_id = %s;
            """, (school_id, trip_id))
            counts = cursor.fetchone()
            total_events = counts[0] if counts else 0
            filtered_events = counts[1] if counts else 0

            # 4. Compute duration
            cursor.execute("SELECT NOW();")
            ended_at = cursor.fetchone()[0]
            duration_minutes = round((ended_at - started_at).total_seconds() / 60.0, 1) if started_at else 0.0

            # 5. Complete trip record
            cursor.execute("""
                UPDATE trips
                SET status           = 'completed',
                    ended_at         = %s,
                    end_reason       = 'driver_stopped',
                    total_events     = %s,
                    filtered_events  = %s,
                    duration_minutes = %s,
                    distance_km      = %s,
                    updated_at       = NOW()
                WHERE trip_id = %s;
            """, (ended_at, total_events, filtered_events, duration_minutes, total_distance_km, trip_id))

            # 6. Set bus live location to Idle
            cursor.execute("""
                UPDATE bus_live_location
                SET status             = 'Idle',
                    trip_id            = NULL,
                    speed_kmh          = 0.0,
                    is_stale           = FALSE,
                    server_received_at = NOW()
                WHERE school_id = %s AND bus_id = %s;
            """, (school_id, bus_id))

            summary = {
                "trip_id": trip_id,
                "bus_id": bus_id,
                "status": "completed",
                "total_events": total_events,
                "filtered_events": filtered_events,
                "duration_minutes": duration_minutes,
                "distance_km": total_distance_km,
                "ended_at": ended_at.isoformat() if hasattr(ended_at, 'isoformat') else str(ended_at)
            }

            conn.commit()
            return trip_id, summary
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @with_psycopg2_retry(max_retries=3, base_backoff_ms=25)
    def ingest_telemetry_event(self, school_id: int, event: dict) -> Tuple[int, bool, bool, str]:
        """
        Ingests a telemetry event.
        Returns: (event_id, is_accepted, is_out_of_order, note)
        """
        conn = self._get_connection()
        try:
            conn.autocommit = False
            cursor = conn.cursor()

            trip_id = event["trip_id"]
            bus_id = event["bus_id"]
            client_event_id = str(event["client_event_id"])
            trip_sequence = event["trip_sequence"]
            device_timestamp = event["device_timestamp"]
            latitude = event["latitude"]
            longitude = event["longitude"]
            altitude_m = event.get("altitude_m")
            accuracy_metres = event.get("accuracy_metres")
            speed_kmh = event.get("speed_kmh", 0.0)
            heading_degrees = event.get("heading_degrees", 0.0)
            next_stop = event.get("next_stop")

            # 1. Lock trip in KEY SHARE mode
            cursor.execute("""
                SELECT status, bus_id
                FROM trips
                WHERE school_id = %s AND trip_id = %s
                FOR KEY SHARE;
            """, (school_id, trip_id))
            trip_row = cursor.fetchone()
            if not trip_row:
                raise ValueError("Trip not found.")

            t_status, t_bus_id = trip_row
            if t_status != "active":
                raise RuntimeError(f"Cannot ingest telemetry: Trip is {t_status}.")

            if t_bus_id != bus_id:
                raise ValueError("Bus ID does not match active trip bus.")

            # 2. Check client_event_id idempotency across trips and tenants
            cursor.execute("""
                SELECT event_id, school_id, trip_id, bus_id
                FROM bus_telemetry_events
                WHERE client_event_id = %s;
            """, (client_event_id,))
            existing = cursor.fetchone()
            if existing:
                existing_id, ex_school, ex_trip, ex_bus = existing
                if ex_school == school_id and ex_trip == trip_id and ex_bus == bus_id:
                    conn.commit()
                    return existing_id, True, False, "duplicate_accepted"
                else:
                    raise RuntimeError("Reused client_event_id across different trip, bus, or tenant.")

            # 3. Classify GPS quality
            if accuracy_metres is None:
                gps_quality = "unknown"
            elif accuracy_metres <= 20.0:
                gps_quality = "good"
            elif accuracy_metres <= 100.0:
                gps_quality = "degraded"
            else:
                gps_quality = "poor"

            # 4. Service area validation (Tier 2 Diagnostic Rejection)
            is_hard_rejected = False
            rejection_reason = None

            cursor.execute("""
                SELECT bbox_lat_min, bbox_lat_max, bbox_lng_min, bbox_lng_max
                FROM school_service_area
                WHERE school_id = %s AND is_active = TRUE
                LIMIT 1;
            """, (school_id,))
            area_row = cursor.fetchone()
            if area_row:
                lat_min, lat_max, lng_min, lng_max = area_row
                if not (lat_min <= latitude <= lat_max and lng_min <= longitude <= lng_max):
                    is_hard_rejected = True
                    rejection_reason = "outside_school_service_area"

            # 5. Out-of-order check
            cursor.execute("""
                SELECT last_trip_sequence
                FROM bus_live_location
                WHERE school_id = %s AND bus_id = %s;
            """, (school_id, bus_id))
            live_row = cursor.fetchone()
            last_seq = live_row[0] if live_row else None
            is_out_of_order = False
            if last_seq is not None and trip_sequence <= last_seq:
                is_out_of_order = True

            # 6. Insert into bus_telemetry_events
            cursor.execute("""
                INSERT INTO bus_telemetry_events (
                    school_id, trip_id, bus_id, client_event_id, trip_sequence,
                    device_timestamp, server_received_at, latitude, longitude,
                    altitude_m, accuracy_metres, gps_quality, speed_kmh,
                    heading_degrees, is_out_of_order, is_hard_rejected, rejection_reason
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) RETURNING event_id;
            """, (
                school_id, trip_id, bus_id, client_event_id, trip_sequence,
                device_timestamp, latitude, longitude, altitude_m,
                accuracy_metres, gps_quality, speed_kmh, heading_degrees,
                is_out_of_order, is_hard_rejected, rejection_reason
            ))
            event_id = cursor.fetchone()[0]

            # 7. Atomic live location update (ONLY if not rejected and not out of order)
            if not is_hard_rejected and not is_out_of_order:
                cursor.execute("""
                    UPDATE bus_live_location
                    SET latitude           = %s,
                        longitude          = %s,
                        accuracy_metres    = %s,
                        gps_quality        = %s,
                        speed_kmh          = %s,
                        heading_degrees    = %s,
                        next_stop          = %s,
                        status             = 'In Transit',
                        device_timestamp   = %s,
                        server_received_at = NOW(),
                        is_stale           = FALSE,
                        last_trip_sequence = %s
                    WHERE school_id = %s
                      AND bus_id = %s
                      AND trip_id = %s
                      AND (last_trip_sequence IS NULL OR %s > last_trip_sequence);
                """, (
                    latitude, longitude, accuracy_metres, gps_quality,
                    speed_kmh, heading_degrees, next_stop, device_timestamp,
                    trip_sequence, school_id, bus_id, trip_id, trip_sequence
                ))

            conn.commit()
            return event_id, not is_hard_rejected, is_out_of_order, rejection_reason or "accepted"
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_bus_live_location(self, school_id: int, bus_id: int) -> Optional[Dict[str, Any]]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    b.bus_id, b.bus_number, b.driver_name, b.route_id,
                    r.route_name,
                    ll.trip_id, ll.latitude, ll.longitude, ll.speed_kmh,
                    ll.heading_degrees, ll.status, ll.next_stop,
                    ll.accuracy_metres, ll.gps_quality, ll.device_timestamp,
                    ll.server_received_at, ll.is_stale, ll.last_trip_sequence,
                    CASE
                        WHEN ll.trip_id IS NOT NULL THEN (
                            SELECT MAX(e.trip_sequence)
                            FROM bus_telemetry_events e
                            WHERE e.school_id = b.school_id
                              AND e.trip_id = ll.trip_id
                              AND e.is_hard_rejected = FALSE
                        )
                        ELSE NULL
                    END AS max_event_sequence
                FROM bus b
                LEFT JOIN route r ON b.school_id = r.school_id AND b.route_id = r.route_id
                LEFT JOIN bus_live_location ll ON b.school_id = ll.school_id AND b.bus_id = ll.bus_id
                WHERE b.school_id = %s AND b.bus_id = %s
                LIMIT 1;
            """, (school_id, bus_id))
            row = cursor.fetchone()
            if not row:
                return None

            (
                b_id, bus_num, driver, route_id, route_name,
                trip_id, lat, lng, speed, heading, status, next_stop,
                acc, quality, dev_ts, srv_ts, is_stale, last_trip_seq, max_event_seq
            ) = row

            # Stale check: if last update is older than 45 seconds in UTC, mark is_stale
            now = datetime.datetime.now(datetime.timezone.utc)
            if _is_timestamp_stale(srv_ts, now, threshold_seconds=45):
                is_stale = True

            effective_seq = max(last_trip_seq or 0, max_event_seq or 0) if (last_trip_seq is not None or max_event_seq is not None) else None

            # Retrieve route stops for waypoints
            waypoints = []
            if route_id:
                cursor.execute("""
                    SELECT stop_name, latitude, longitude, stop_type
                    FROM route_stop
                    WHERE school_id = %s AND route_id = %s AND is_active = TRUE
                    ORDER BY sequence ASC;
                """, (school_id, route_id))
                stops = cursor.fetchall()
                waypoints = [
                    {"name": s[0], "lat": s[1], "lng": s[2], "type": s[3]}
                    for s in stops
                ]

            return {
                "bus_id": b_id,
                "bus_number": bus_num,
                "driver_name": driver,
                "route_id": route_id,
                "route_name": route_name or "Assigned Route",
                "trip_id": trip_id,
                "latitude": lat,
                "longitude": lng,
                "speed": float(speed or 0.0),
                "heading": float(heading or 0.0),
                "status": status or "Idle",
                "next_stop": next_stop or (waypoints[1]["name"] if len(waypoints) > 1 else "Campus"),
                "accuracy_metres": float(acc) if acc is not None else None,
                "gps_quality": quality or "unknown",
                "is_stale": bool(is_stale),
                "has_coordinates": lat is not None and lng is not None,
                "last_updated": _format_utc_iso(srv_ts),
                "last_trip_sequence": effective_seq,
                "waypoints": waypoints
            }
        finally:
            conn.close()

    def get_fleet_live_locations(self, school_id: int) -> List[Dict[str, Any]]:
        # Invoke get_all_buses for consistency and backwards-compatible test error injection
        self.get_all_buses(school_id=school_id)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    b.bus_id, b.bus_number, b.driver_name, b.route_id,
                    r.route_name,
                    ll.trip_id, ll.latitude, ll.longitude, ll.speed_kmh,
                    ll.heading_degrees, ll.status, ll.next_stop,
                    ll.accuracy_metres, ll.gps_quality, ll.server_received_at, ll.is_stale
                FROM bus b
                LEFT JOIN route r ON b.school_id = r.school_id AND b.route_id = r.route_id
                LEFT JOIN bus_live_location ll ON b.school_id = ll.school_id AND b.bus_id = ll.bus_id
                WHERE b.school_id = %s
                ORDER BY b.bus_id ASC;
            """, (school_id,))
            rows = cursor.fetchall()

            # Preload active route stops for this school to attach waypoints per bus without N+1 queries
            cursor.execute("""
                SELECT route_id, stop_name, latitude, longitude, stop_type
                FROM route_stop
                WHERE school_id = %s AND is_active = TRUE
                ORDER BY route_id ASC, sequence ASC;
            """, (school_id,))
            waypoints_by_route: Dict[int, List[Dict[str, Any]]] = {}
            for r_id, s_name, s_lat, s_lng, s_type in cursor.fetchall():
                waypoints_by_route.setdefault(r_id, []).append(
                    {"name": s_name, "lat": s_lat, "lng": s_lng, "type": s_type}
                )

            now = datetime.datetime.now(datetime.timezone.utc)
            fleet = []
            for r in rows:
                (
                    b_id, bus_num, driver, route_id, route_name,
                    trip_id, lat, lng, speed, heading, status, next_stop,
                    acc, quality, srv_ts, is_stale
                ) = r

                if _is_timestamp_stale(srv_ts, now, threshold_seconds=45):
                    is_stale = True

                bus_waypoints = waypoints_by_route.get(route_id, []) if route_id else []

                fleet.append({
                    "bus_id": b_id,
                    "bus_number": bus_num,
                    "driver_name": driver,
                    "route_id": route_id,
                    "route_name": route_name or "Assigned Route",
                    "trip_id": trip_id,
                    "latitude": lat,
                    "longitude": lng,
                    "speed": float(speed or 0.0),
                    "heading": float(heading or 0.0),
                    "status": status or "Idle",
                    "next_stop": next_stop or (bus_waypoints[1]["name"] if len(bus_waypoints) > 1 else "Campus"),
                    "accuracy_metres": float(acc) if acc is not None else None,
                    "gps_quality": quality or "unknown",
                    "is_stale": bool(is_stale),
                    "has_coordinates": lat is not None and lng is not None,
                    "last_updated": _format_utc_iso(srv_ts),
                    "waypoints": bus_waypoints
                })
            return fleet
        finally:
            conn.close()

    def get_trip_events(self, school_id: int, trip_id: int, limit: int = 500, offset: int = 0) -> List[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    event_id, client_event_id, trip_sequence, device_timestamp,
                    latitude, longitude, altitude_m, accuracy_metres, gps_quality,
                    speed_kmh, heading_degrees, is_out_of_order
                FROM bus_telemetry_events
                WHERE school_id = %s AND trip_id = %s AND is_hard_rejected = FALSE
                ORDER BY device_timestamp ASC
                LIMIT %s OFFSET %s;
            """, (school_id, trip_id, limit, offset))
            return cursor.fetchall()
        finally:
            conn.close()

    # --- Retention & Purge ---
    def get_retention_policy(self, school_id: int, scope: str) -> Optional[Tuple]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT default_days, min_days, max_days, school_override_days, purge_enabled
                FROM retention_policy
                WHERE school_id = %s AND scope = %s;
            """, (school_id, scope))
            return cursor.fetchone()
        finally:
            conn.close()

    def run_retention_purge(self, school_id: Optional[int] = None) -> Dict[str, int]:
        """
        Executes automated retention purge respecting purge_enabled.
        Deletes telemetry points older than retention window, closed trips,
        and audit log rows older than configured retention days.
        """
        conn = self._get_connection()
        purged = {"telemetry_events": 0, "trips": 0, "audit_logs": 0}
        try:
            cursor = conn.cursor()
            query = """
                SELECT school_id, scope,
                       COALESCE(school_override_days, default_days) as active_retention_days,
                       purge_enabled
                FROM retention_policy
            """
            params = []
            if school_id:
                query += " WHERE school_id = %s"
                params.append(school_id)
            cursor.execute(query, tuple(params))
            policies = cursor.fetchall()

            for s_id, scope, retention_days, purge_enabled in policies:
                if not purge_enabled:
                    continue

                if scope == "telemetry_events":
                    cursor.execute("""
                        DELETE FROM bus_telemetry_events
                        WHERE school_id = %s
                          AND server_received_at < NOW() - (INTERVAL '1 day' * %s);
                    """, (s_id, retention_days))
                    purged["telemetry_events"] += cursor.rowcount

                elif scope == "trips":
                    cursor.execute("""
                        DELETE FROM trips
                        WHERE school_id = %s
                          AND status IN ('completed', 'timed_out', 'cancelled')
                          AND started_at < NOW() - (INTERVAL '1 day' * %s)
                          AND trip_id NOT IN (
                              SELECT DISTINCT trip_id FROM bus_telemetry_events WHERE school_id = %s
                          );
                    """, (s_id, retention_days, s_id))
                    purged["trips"] += cursor.rowcount

                elif scope == "audit_logs":
                    cursor.execute("""
                        DELETE FROM audit_log
                        WHERE school_id = %s
                          AND occurred_at < NOW() - (INTERVAL '1 day' * %s);
                    """, (s_id, retention_days))
                    purged["audit_logs"] += cursor.rowcount

            conn.commit()
            return purged
        except Exception as e:
            conn.rollback()
            print(f"Error during retention purge: {e}")
            return purged
        finally:
            conn.close()

    def mask_audit_ips(self) -> int:
        """Masks IP addresses in audit_log older than 90 days."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE audit_log
                SET ip_address = set_masklen(ip_address, 24)
                WHERE occurred_at < NOW() - INTERVAL '90 days'
                  AND family(ip_address) = 4
                  AND masklen(ip_address) = 32;
            """)
            masked_v4 = cursor.rowcount
            cursor.execute("""
                UPDATE audit_log
                SET ip_address = set_masklen(ip_address, 48)
                WHERE occurred_at < NOW() - INTERVAL '90 days'
                  AND family(ip_address) = 6
                  AND masklen(ip_address) = 128;
            """)
            masked_v6 = cursor.rowcount
            conn.commit()
            return masked_v4 + masked_v6
        except Exception as e:
            conn.rollback()
            print(f"Error masking audit IPs: {e}")
            return 0
        finally:
            conn.close()


# Global singleton for DAL
db_dal = DAL()
