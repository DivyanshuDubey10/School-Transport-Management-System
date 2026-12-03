from fastapi import APIRouter, Depends
from typing import List, Dict, Any
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dal import db_dal
from middleware.auth_middleware import require_admin, get_school_id

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard_summary(
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
) -> Dict[str, Any]:
    """Return aggregated dashboard statistics for the admin overview of the caller's school."""
    stats = db_dal.get_dashboard_stats(school_id=school_id)
    parents = db_dal.get_all_parents(school_id=school_id)
    occupancy_rows = db_dal.get_route_occupancy(school_id=school_id)
    fees = db_dal.get_fee_status_distribution(school_id=school_id)

    return {
        "stats": {
            "total_students": stats.get("total_students", 0),
            "active_buses": stats.get("total_buses", 0),
            "designated_routes": stats.get("total_routes", 0),
            "total_parents": len(parents),
        },
        "route_occupancy": [
            {
                "route_name": r[0],
                "students": r[1],
                "capacity": r[2],
            }
            for r in occupancy_rows
        ],
        "fee_status": {
            "paid": fees.get("fully_paid", 0),
            "pending": fees.get("pending", 0),
        },
    }


@router.get("/stats")
def get_stats(
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
) -> Dict[str, Any]:
    """Return high-level dashboard statistics for the caller's school (admin only)."""
    return db_dal.get_dashboard_stats(school_id=school_id)


@router.get("/occupancy")
def get_occupancy(
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
) -> List[Dict[str, Any]]:
    """Return per-route occupancy data for the caller's school (admin only)."""
    rows = db_dal.get_route_occupancy(school_id=school_id)
    return [
        {
            "route_name": row[0],
            "students": row[1],
            "capacity": row[2],
        }
        for row in rows
    ]


@router.get("/fees")
def get_fees(
    user: dict = Depends(require_admin),
    school_id: int = Depends(get_school_id),
) -> Dict[str, int]:
    """Return fee payment distribution for the caller's school (admin only)."""
    return db_dal.get_fee_status_distribution(school_id=school_id)
