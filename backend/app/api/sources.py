"""Estado de fuentes y ejecuciones recientes (endpoint protegido de fase 1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select

from app.api.deps import get_db, get_user_session
from app.models import CollectionRun, DataSource, Entity

router = APIRouter(prefix="/api/v1", tags=["sources"])


@router.get("/sources")
async def list_sources(
    db: Depends = Depends(get_db),
    session: Depends = Depends(get_user_session),
) -> dict:
    """Fuentes declaradas y últimas ejecuciones; sin secretos ni coordenadas."""
    del session  # solo se requiere sesión válida para leer
    entity_count = (
        select(func.count())
        .where(Entity.source_id == DataSource.id)
        .correlate(DataSource)
        .scalar_subquery()
    )
    sources_rows = await db.execute(
        select(
            DataSource.key,
            DataSource.kind,
            DataSource.enabled,
            DataSource.last_success_at,
            entity_count.label("entities"),
        ).order_by(DataSource.key)
    )
    sources = [
        {
            "key": row.key,
            "kind": row.kind,
            "enabled": row.enabled,
            "last_success_at": row.last_success_at.isoformat() if row.last_success_at else None,
            "entities": row.entities,
        }
        for row in sources_rows
    ]
    runs_rows = await db.execute(
        select(
            CollectionRun.job_key,
            CollectionRun.started_at,
            CollectionRun.ended_at,
            CollectionRun.status,
            CollectionRun.counts,
            CollectionRun.sanitized_error,
        )
        .order_by(desc(CollectionRun.started_at))
        .limit(20)
    )
    recent_runs = [
        {
            "job_key": row.job_key,
            "started_at": row.started_at.isoformat(),
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "status": row.status,
            "counts": row.counts or {},
            "sanitized_error": row.sanitized_error,
        }
        for row in runs_rows
    ]
    return {"sources": sources, "recent_runs": recent_runs}
