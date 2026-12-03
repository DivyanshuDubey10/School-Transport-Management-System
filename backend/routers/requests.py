from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from typing import List, Optional
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import security
from dal import db_dal
from middleware.auth_middleware import require_admin, require_parent, get_school_id

router = APIRouter(prefix="/requests", tags=["Transport Requests"])


class CreateRequestBody(BaseModel):
    student_id: int
    requested_pickup_point: str


class ApproveRequestBody(BaseModel):
    new_route_id: Optional[int] = None
    new_pickup_point: Optional[str] = None


class TransportRequestOut(BaseModel):
    id: int
    request_id: int
    student_id: int
    student_name: str
    student_class: str
    class_name: str
    parent_name: str
    requested_pickup_point: str
    current_pickup_point: Optional[str] = ""
    request_status: str
    status: str
    parent_id: int


@router.get("", response_model=List[TransportRequestOut])
def list_pending_requests(
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """List pending transport change requests for the caller's school (admin only)."""
    rows = db_dal.get_pending_requests(school_id=school_id)
    return [
        TransportRequestOut(
            id=r[0],
            request_id=r[0],
            student_id=r[1],
            student_name=r[2],
            student_class=r[3],
            class_name=r[3],
            parent_name=r[4],
            requested_pickup_point=r[5],
            current_pickup_point="",
            request_status=r[6],
            status=r[6].lower(),
            parent_id=r[7],
        )
        for r in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_request(
    body: CreateRequestBody,
    user: dict = Depends(require_parent),
    school_id: int = Depends(get_school_id),
):
    """Create a transport change request (parent only for their own children)."""
    parent_id = user.get("parent_id") or user.get("user_id")
    # Tenant-scoped lookup: cross-school student IDs are indistinguishable from missing ones.
    student = db_dal.get_student_by_id(school_id=school_id, student_id=body.student_id)
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    student_parent_id = student[3]
    if student_parent_id != parent_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only submit transport change requests for your own children.",
        )

    ok = db_dal.create_change_request(
        school_id=school_id,
        student_id=body.student_id,
        new_pickup_point=body.requested_pickup_point,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to create request")
    return {"message": "Transport change request submitted successfully"}


@router.put("/{request_id}/approve")
@router.patch("/{request_id}/approve")
def approve_request(
    request_id: int,
    request: Request,
    body: Optional[ApproveRequestBody] = None,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Approve a transport change request in the caller's school (admin only)."""
    pending = db_dal.get_pending_requests(school_id=school_id)
    req = next((r for r in pending if r[0] == request_id), None)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found or already processed")

    student_id = req[1]
    pickup = (body.new_pickup_point if body and body.new_pickup_point else req[5])
    parent_id = req[7]

    # Resolve the route inside the tenant instead of defaulting to a global route id.
    if body and body.new_route_id:
        route_id = body.new_route_id
    else:
        student = db_dal.get_student_by_id(school_id=school_id, student_id=student_id)
        if not student:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
        route_id = student[4]

    if route_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid new_route_id is required because the student has no assigned route.",
        )

    ok = db_dal.approve_change_request(
        school_id=school_id,
        request_id=request_id,
        student_id=student_id,
        new_route_id=route_id,
        new_pickup_point=pickup,
        parent_id=parent_id,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to approve request. Verify new_route_id belongs to your school.",
        )
    db_dal.log_audit_event(
        school_id=school_id,
        actor_type="admin",
        actor_id=user.get("user_id"),
        actor_username=user.get("username"),
        action="request.approve",
        target_table="transport_change_request",
        target_id=request_id,
        detail={"student_id": student_id, "route_id": route_id},
        ip_address=security.get_valid_audit_ip(request),
    )
    return {"message": "Request approved successfully"}


@router.put("/{request_id}/reject")
@router.patch("/{request_id}/reject")
def reject_request(
    request_id: int,
    request: Request,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Reject a transport change request in the caller's school (admin only)."""
    ok = db_dal.reject_change_request(school_id=school_id, request_id=request_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found or already processed")
    db_dal.log_audit_event(
        school_id=school_id,
        actor_type="admin",
        actor_id=user.get("user_id"),
        actor_username=user.get("username"),
        action="request.reject",
        target_table="transport_change_request",
        target_id=request_id,
        ip_address=security.get_valid_audit_ip(request),
    )
    return {"message": "Request rejected successfully"}
