from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dal import db_dal
from middleware.auth_middleware import require_admin, require_driver, get_current_user, get_school_id

router = APIRouter(prefix="/attendance", tags=["Attendance"])


class AttendanceRecord(BaseModel):
    student_id: int
    status: str  # "Present" | "Absent"


class MarkAttendanceRequest(BaseModel):
    date: str  # YYYY-MM-DD
    records: List[AttendanceRecord]


class AttendanceAdminOut(BaseModel):
    date: str
    student_name: str
    student_class: str
    bus_number: str
    attendance_status: str


class StudentForDriver(BaseModel):
    student_id: int
    student_name: str
    student_class: str
    pickup_point: Optional[str]
    phone: Optional[str]
    parent_name: Optional[str]


class StudentAttendanceHistory(BaseModel):
    date: str
    attendance_status: str


@router.get("", response_model=List[AttendanceAdminOut])
def list_attendance(
    search: str = Query(default="", alias="search"),
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Return attendance records for the caller's school (admin only)."""
    rows = db_dal.get_attendance_history_for_admin(school_id=school_id, search_query=search)
    return [
        AttendanceAdminOut(
            date=str(r[0]),
            student_name=r[1],
            student_class=r[2],
            bus_number=r[3],
            attendance_status=r[4],
        )
        for r in rows
    ]


@router.get("/my-students", response_model=List[StudentForDriver])
def my_students(
    user: dict = Depends(require_driver),
    school_id: int = Depends(get_school_id),
):
    """Return the list of students on the driver's bus (driver only)."""
    bus_id = user.get("bus_id") or user.get("user_id")
    rows = db_dal.get_students_by_bus(school_id=school_id, bus_id=bus_id)
    return [
        StudentForDriver(
            student_id=r[0],
            student_name=r[1],
            student_class=r[2],
            pickup_point=r[3],
            phone=r[4],
            parent_name=r[5],
        )
        for r in rows
    ]


@router.post("/mark", status_code=status.HTTP_201_CREATED)
def mark_attendance(
    body: MarkAttendanceRequest,
    user: dict = Depends(require_driver),
    school_id: int = Depends(get_school_id),
):
    """Mark attendance for students on the driver's bus for a given date (driver only)."""
    bus_id = user.get("bus_id") or user.get("user_id")
    failures = []
    for record in body.records:
        if not db_dal.is_student_on_driver_bus(record.student_id, bus_id, school_id=school_id):
            failures.append(record.student_id)
            continue
        ok = db_dal.mark_attendance(
            school_id=school_id,
            student_id=record.student_id,
            bus_id=bus_id,
            date=body.date,
            status=record.status,
        )
        if not ok:
            failures.append(record.student_id)
    if failures:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed or unauthorized to mark attendance for student IDs: {failures}",
        )
    return {"message": "Attendance marked successfully"}


@router.get("/student/{student_id}", response_model=List[StudentAttendanceHistory])
def student_attendance_history(
    student_id: int,
    user: dict = Depends(get_current_user),
    school_id: int = Depends(get_school_id),
):
    """
    Return last 30 attendance records for a student in the caller's school.
    Enforces tenant scoping plus object-level ownership:
    - Admin: can view any student in their school
    - Parent: can ONLY view their own children
    - Driver: can ONLY view students assigned to their bus
    """
    student = db_dal.get_student_by_id(school_id=school_id, student_id=student_id)
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    user_type = user.get("user_type")
    user_id = user.get("user_id")

    if user_type == "parent":
        parent_id = user.get("parent_id") or user_id
        student_parent_id = student[3]  # parent_id is at index 3
        if student_parent_id != parent_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view attendance records for this student.",
            )
    elif user_type == "driver":
        bus_id = user.get("bus_id") or user_id
        if not db_dal.is_student_on_driver_bus(student_id, bus_id, school_id=school_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view attendance for students not on your assigned bus.",
            )
    elif user_type != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized access.",
        )

    rows = db_dal.get_attendance_history_for_student(school_id=school_id, student_id=student_id)
    return [
        StudentAttendanceHistory(date=str(r[0]), attendance_status=r[1])
        for r in rows
    ]
