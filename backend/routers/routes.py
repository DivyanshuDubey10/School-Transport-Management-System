from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dal import db_dal, DELETE_DELETED, DELETE_RESTRICTED
from middleware.auth_middleware import require_admin, get_school_id

router = APIRouter(prefix="/routes", tags=["Routes"])


class RouteCreate(BaseModel):
    route_name: str


class RouteUpdate(BaseModel):
    route_name: str


class RouteOut(BaseModel):
    id: int
    route_id: int
    route_name: str


@router.get("", response_model=List[RouteOut])
def list_routes(
    search: str = Query(default="", alias="search"),
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """List routes in the caller's school (admin only)."""
    rows = db_dal.get_all_routes(school_id=school_id, search_query=search)
    return [RouteOut(id=r[0], route_id=r[0], route_name=r[1]) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_route(
    body: RouteCreate,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Add a new route to the caller's school (admin only)."""
    ok = db_dal.add_route(school_id=school_id, route_name=body.route_name)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to create route")
    return {"message": "Route created successfully"}


@router.put("/{route_id}")
def update_route(
    route_id: int,
    body: RouteUpdate,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Update a route's name in the caller's school (admin only)."""
    ok = db_dal.update_route(school_id=school_id, route_id=route_id, route_name=body.route_name)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found or update failed")
    return {"message": "Route updated successfully"}


@router.delete("/{route_id}", status_code=status.HTTP_200_OK)
def delete_route(
    route_id: int,
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
):
    """Delete a route in the caller's school, cascading to its buses and students (admin only)."""
    result = db_dal.delete_route(school_id=school_id, route_id=route_id)
    if result == DELETE_RESTRICTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Route cannot be deleted because related records still reference it.",
        )
    if result != DELETE_DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")
    return {"message": "Route deleted successfully"}
