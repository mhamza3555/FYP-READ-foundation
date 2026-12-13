from fastapi import APIRouter, Depends, Query

from sqlalchemy import func, select

from database.database import engine
from database import models as m
from database.models import audit_events
from services.auth_service import require_admin


router = APIRouter()


def record_event(
    conn,
    user,
    family,
    action,
    outcome,
    status_code=200,
    report=None,
    batch_id=None,
):

    report = report or {}

    conn.execute(
        audit_events.insert().values(
            username=user["username"],
            dataset_family=family,
            action=action,
            outcome=outcome,
            status_code=status_code,
            batch_id=batch_id,
            total_records=report.get("total_records"),
            valid_records=report.get("valid_records"),
            invalid_records=report.get("invalid_records"),
            unlinked_records=report.get("unlinked_records"),
            errors=report.get("errors"),
            warnings=report.get("warnings"),
        )
    )


@router.get(
    "/history",
    dependencies=[Depends(require_admin)],
)
def get_import_history(
    limit: int = Query(default=100, ge=1, le=500),
):

    batches = m.import_batches

    with engine.connect() as conn:

        batch_rows = conn.execute(
            select(
                batches.c.batch_id,
                batches.c.source_filename,
                batches.c.dataset_family,
                batches.c.imported_at,
                batches.c.status,
            )
            .order_by(
                batches.c.imported_at.desc(),
                batches.c.batch_id.desc(),
            )
            .limit(limit)
        ).mappings().all()

        event_rows = conn.execute(
            select(audit_events)
            .order_by(audit_events.c.event_id.desc())
            .limit(limit)
        ).mappings().all()

        total_batches = conn.execute(
            select(func.count()).select_from(batches)
        ).scalar_one()

        total_events = conn.execute(
            select(func.count()).select_from(audit_events)
        ).scalar_one()

    return {
        "total_batches": total_batches,
        "total_events": total_events,
        "batches": [dict(row) for row in batch_rows],
        "audit_events": [dict(row) for row in event_rows],
    }