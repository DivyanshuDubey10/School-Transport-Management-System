from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dal import db_dal, DELETE_DELETED, DELETE_RESTRICTED
from middleware.auth_middleware import require_admin, get_school_id

router = APIRouter(prefix="/students", tags=["Students"])


class StudentCreate(BaseModel):
    student_name: Optional[str] = None
    name: Optional[str] = None
    student_class: Optional[str] = None
    class_name: Optional[str] = None
    parent_id: int
    route_id: Optional[int] = None
    fee_paid: float = 0.0
    fee_balance: float = 0.0


class StudentUpdate(BaseModel):
    student_name: Optional[str] = None
    name: Optional[str] = None
    student_class: Optional[str] = None
    class_name: Optional[str] = None
    parent_id: int
    route_id: Optional[int] = None
    fee_paid: float = 0.0
    fee_balance: float = 0.0


class StudentOut(BaseModel):
    id: int
    student_id: int
    name: str
    student_name: str
    class_name: str
    student_class: str
    parent_id: int
    phone: Optional[str]
    parent_phone: Optional[str]
    address: Optional[str]
    bus_id: Optional[int]
    route_id: Optional[int]
    fee_paid: float
    fee_balance: float
    transport_status: str


@router.get("", response_model=List[StudentOut])
def list_students(
    search: str = Query(default="", alias="search"),
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """List students in the caller's school, optionally filtered by name or class (admin only)."""
    rows = db_dal.get_all_students(school_id=school_id, search_query=search)
    return [
        StudentOut(
            id=r[0],
            student_id=r[0],
            name=r[1],
            student_name=r[1],
            class_name=r[2],
            student_class=r[2],
            parent_id=r[3],
            phone=r[4],
            parent_phone=r[4],
            address=r[5],
            bus_id=r[6],
            route_id=r[7],
            fee_paid=float(r[8]) if r[8] is not None else 0.0,
            fee_balance=float(r[9]) if r[9] is not None else 0.0,
            transport_status=r[10] or "active",
        )
        for r in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_student(
    body: StudentCreate,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Add a new student to the caller's school (admin only)."""
    if body.route_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="route_id is required and must belong to your school.",
        )
    s_name = body.student_name or body.name or ""
    s_class = body.student_class or body.class_name or ""
    ok = db_dal.add_student(
        school_id=school_id,
        student_name=s_name,
        student_class=s_class,
        parent_id=body.parent_id,
        route_id=body.route_id,
        fee_paid=body.fee_paid,
        fee_balance=body.fee_balance,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create student. Verify parent_id and route_id belong to your school.",
        )
    return {"message": "Student created successfully"}


@router.put("/{student_id}")
def update_student(
    student_id: int,
    body: StudentUpdate,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Update an existing student in the caller's school (admin only)."""
    existing = db_dal.get_student_by_id(school_id=school_id, student_id=student_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    s_name = body.student_name or body.name or ""
    s_class = body.student_class or body.class_name or ""
    # Resolve the route inside the tenant instead of falling back to a global default.
    route_id = body.route_id if body.route_id is not None else existing[4]
    if route_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="route_id is required and must belong to your school.",
        )
    ok = db_dal.update_student(
        school_id=school_id,
        student_id=student_id,
        name=s_name,
        class_name=s_class,
        parent_id=body.parent_id,
        route_id=route_id,
        fee_paid=body.fee_paid,
        fee_balance=body.fee_balance,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update student. Verify parent_id and route_id belong to your school.",
        )
    return {"message": "Student updated successfully"}


@router.delete("/{student_id}", status_code=status.HTTP_200_OK)
def delete_student(
    student_id: int,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Delete a student record in the caller's school (admin only)."""
    result = db_dal.delete_student(school_id=school_id, student_id=student_id)
    if result == DELETE_RESTRICTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student cannot be deleted because related records still reference it.",
        )
    if result != DELETE_DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return {"message": "Student deleted successfully"}
