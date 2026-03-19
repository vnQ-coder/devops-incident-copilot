"""Vector similarity search for past incidents using pgvector."""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import IncidentEmbedding, Analysis
from memory.embeddings import generate_embedding, build_incident_text, EMBEDDING_DIMENSION
from utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class SimilarIncident:
    """A past incident similar to the current one."""
    analysis_id: str
    similarity: float  # 0.0 - 1.0
    summary: str
    root_cause: str
    resolution: str
    severity: str
    time_to_resolve_minutes: int | None
    created_at: str


async def store_incident_embedding(
    db: AsyncSession,
    analysis_id: uuid.UUID,
    summary: str,
    root_cause: str,
    severity: str = "",
    error_types: list[str] | None = None,
    service: str = "",
    resolution: str = "",
) -> bool:
    """Generate and store an embedding for a completed analysis.

    Returns True if stored successfully, False otherwise.
    """
    incident_text = build_incident_text(summary, root_cause, severity, error_types, service)
    embedding = await generate_embedding(incident_text)
    if embedding is None:
        return False

    record = IncidentEmbedding(
        analysis_id=analysis_id,
        embedding=embedding,
        summary_text=summary[:2000],
        resolution_text=resolution[:2000] if resolution else "",
    )
    db.add(record)
    await db.flush()
    logger.info("incident_embedding_stored", analysis_id=str(analysis_id))
    return True


async def find_similar_incidents(
    db: AsyncSession,
    org_id: uuid.UUID,
    summary: str,
    root_cause: str,
    severity: str = "",
    error_types: list[str] | None = None,
    service: str = "",
    limit: int = 3,
    min_similarity: float = 0.7,
) -> list[SimilarIncident]:
    """Search for similar past incidents using vector similarity.

    Returns up to `limit` similar incidents with similarity >= min_similarity.
    """
    incident_text = build_incident_text(summary, root_cause, severity, error_types, service)
    query_embedding = await generate_embedding(incident_text)
    if query_embedding is None:
        return []

    # Use pgvector cosine distance operator (<=>)
    # cosine_distance = 1 - cosine_similarity, so we invert
    embedding_str = "[" + ",".join(str(x) for x in query_embedding) + "]"

    sql = text("""
        SELECT
            ie.analysis_id,
            1 - (ie.embedding <=> :query_embedding::vector) as similarity,
            ie.summary_text,
            ie.resolution_text,
            a.severity,
            a.root_cause,
            a.created_at,
            EXTRACT(EPOCH FROM (a.completed_at - a.started_at)) / 60 as resolve_minutes
        FROM incident_embeddings ie
        JOIN analyses a ON a.id = ie.analysis_id
        WHERE a.org_id = :org_id
          AND a.status = 'completed'
          AND 1 - (ie.embedding <=> :query_embedding::vector) >= :min_similarity
        ORDER BY ie.embedding <=> :query_embedding::vector
        LIMIT :limit
    """)

    try:
        result = await db.execute(sql, {
            "query_embedding": embedding_str,
            "org_id": str(org_id),
            "min_similarity": min_similarity,
            "limit": limit,
        })
        rows = result.fetchall()

        incidents = []
        for row in rows:
            incidents.append(SimilarIncident(
                analysis_id=str(row[0]),
                similarity=round(float(row[1]), 2),
                summary=row[2] or "",
                root_cause=row[5] or "",
                resolution=row[3] or "",
                severity=row[4] or "",
                time_to_resolve_minutes=int(row[7]) if row[7] else None,
                created_at=row[6].isoformat() if row[6] else "",
            ))

        logger.info("similar_incidents_found", count=len(incidents))
        return incidents
    except Exception as e:
        logger.warning("similarity_search_failed", error=str(e))
        return []
