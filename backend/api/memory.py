"""
Memory API — endpoints for inspecting and managing the memory subsystem.
"""
import structlog
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..memory.manager import memory_manager

log = structlog.get_logger()
router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("/status")
async def get_memory_status(db: AsyncSession = Depends(get_db)):
    """Get a summary of the memory state — entities, facts, conversation stats."""
    return await memory_manager.get_status(db)


@router.get("/entities")
async def get_entities(
    entity_type: str | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """List known entities, optionally filtered by type."""
    entities = await memory_manager.entities.get_top(db, entity_type=entity_type, limit=limit)
    return [
        {
            "id": e.id,
            "name": e.name,
            "type": e.entity_type,
            "description": e.description,
            "mentions": e.mention_count,
            "first_seen": e.first_seen.isoformat() if e.first_seen else None,
            "last_seen": e.last_seen.isoformat() if e.last_seen else None,
        }
        for e in entities
    ]


@router.get("/entities/search")
async def search_entities(
    q: str,
    entity_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Search entities by name."""
    entities = await memory_manager.entities.search(db, query=q, entity_type=entity_type)
    return [
        {
            "id": e.id,
            "name": e.name,
            "type": e.entity_type,
            "description": e.description,
            "mentions": e.mention_count,
        }
        for e in entities
    ]


@router.get("/facts")
async def get_facts(
    entity_name: str | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """Get extracted facts, optionally filtered by entity name."""
    return await memory_manager.extractor.get_facts(db, entity_name=entity_name, limit=limit)


@router.get("/search")
async def semantic_search(
    q: str,
    limit: int = 5,
    source_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Semantic search across stored embeddings."""
    return await memory_manager.search.search(
        db, query=q, limit=limit, source_type=source_type
    )


@router.get("/context")
async def preview_context(
    q: str,
    db: AsyncSession = Depends(get_db),
):
    """Preview the context block that would be injected for a given query."""
    context = await memory_manager.build_context(db, query=q)
    return {"context": context}


@router.delete("/clear")
async def clear_memory(db: AsyncSession = Depends(get_db)):
    """Clear conversation history for the current session."""
    result = await memory_manager.clear_all(db)
    return result
