"""
Entity Memory — tracks people, projects, companies, technologies and
other named entities mentioned in conversations.
"""
from __future__ import annotations

import json
from typing import Optional

import structlog
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Entity

log = structlog.get_logger()


class EntityMemory:
    """CRUD + lookup for named entities extracted from conversations."""

    async def upsert(
        self,
        db: AsyncSession,
        name: str,
        entity_type: str,
        description: str = "",
        attributes: dict | None = None,
    ) -> Entity:
        """Create or update an entity. Increments mention_count on update."""
        # Normalise name for matching
        norm = name.strip().lower()
        result = await db.execute(
            select(Entity).where(
                Entity.name.ilike(norm),
                Entity.entity_type == entity_type,
            )
        )
        entity = result.scalar_one_or_none()

        if entity:
            entity.mention_count += 1
            if description and len(description) > len(entity.description):
                entity.description = description
            if attributes:
                existing = json.loads(entity.attributes) if entity.attributes else {}
                existing.update(attributes)
                entity.attributes = json.dumps(existing)
            log.debug("entity_updated", name=name, mentions=entity.mention_count)
        else:
            entity = Entity(
                name=name.strip(),
                entity_type=entity_type,
                description=description,
                attributes=json.dumps(attributes) if attributes else None,
            )
            db.add(entity)
            log.debug("entity_created", name=name, type=entity_type)

        await db.flush()
        return entity

    async def search(
        self,
        db: AsyncSession,
        query: str,
        entity_type: str | None = None,
        limit: int = 10,
    ) -> list[Entity]:
        """Search entities by name (case-insensitive substring match)."""
        stmt = select(Entity).where(Entity.name.ilike(f"%{query}%"))
        if entity_type:
            stmt = stmt.where(Entity.entity_type == entity_type)
        stmt = stmt.order_by(Entity.mention_count.desc()).limit(limit)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_top(
        self,
        db: AsyncSession,
        entity_type: str | None = None,
        limit: int = 15,
    ) -> list[Entity]:
        """Get the most-mentioned entities."""
        stmt = select(Entity)
        if entity_type:
            stmt = stmt.where(Entity.entity_type == entity_type)
        stmt = stmt.order_by(Entity.mention_count.desc()).limit(limit)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_all(self, db: AsyncSession) -> list[Entity]:
        """Return all entities (for debug / export)."""
        result = await db.execute(
            select(Entity).order_by(Entity.last_seen.desc()).limit(200)
        )
        return list(result.scalars().all())

    async def get_context_block(
        self,
        db: AsyncSession,
        limit: int = 10,
    ) -> str:
        """Build a context block suitable for LLM injection."""
        entities = await self.get_top(db, limit=limit)
        if not entities:
            return ""

        lines = ["## Known Entities"]
        for e in entities:
            attrs = ""
            if e.attributes:
                try:
                    data = json.loads(e.attributes)
                    attrs = " | " + ", ".join(f"{k}: {v}" for k, v in data.items())
                except json.JSONDecodeError:
                    pass
            lines.append(
                f"- **{e.name}** ({e.entity_type}): {e.description}{attrs}"
                f"  [mentioned {e.mention_count}×]"
            )
        return "\n".join(lines)
