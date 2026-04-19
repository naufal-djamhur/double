"""
Auto-Extraction — uses LLM to extract entities and facts from messages.
Runs asynchronously after each conversation turn so it doesn't block
the main response flow.
"""
from __future__ import annotations

import json
import re
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from ..llm.client import llm
from .entity_memory import EntityMemory
from .models import ExtractedFact

log = structlog.get_logger()

_EXTRACT_PROMPT = """Analyze the following conversation message and extract:
1. **Entities** — people, projects, companies, technologies, locations
2. **Facts** — concrete, memorable pieces of information worth remembering

Return JSON only:
{
  "entities": [
    {"name": "...", "type": "person|project|company|technology|location", "description": "brief description"}
  ],
  "facts": [
    {"fact": "...", "confidence": 0.0-1.0, "entity_name": "optional entity this fact is about"}
  ]
}

Rules:
- Only extract clear, specific information — skip vague statements
- Skip greetings, filler, and meta-conversation
- Confidence should be 0.9+ for explicit statements, 0.6-0.8 for inferred
- If nothing interesting to extract, return {"entities": [], "facts": []}

Message to analyze:
"""


class AutoExtractor:
    """Extracts entities and facts from messages via LLM."""

    def __init__(self) -> None:
        self._entity_memory = EntityMemory()

    async def extract(
        self,
        db: AsyncSession,
        message: str,
        role: str = "user",
        turn_id: str | None = None,
    ) -> dict[str, Any]:
        """Extract entities and facts from a message.

        Returns {"entities_found": int, "facts_found": int}.
        """
        # Skip short or trivial messages
        if len(message.strip()) < 15:
            return {"entities_found": 0, "facts_found": 0}

        # Skip system/tool messages
        if role in ("system", "tool"):
            return {"entities_found": 0, "facts_found": 0}

        try:
            resp = await llm.chat(
                messages=[{"role": "user", "content": f"{_EXTRACT_PROMPT}\n\n{message[:1500]}"}],
                temperature=0.0,
            )
            raw = llm.extract_text(resp).strip()

            # Extract JSON from response
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if not m:
                return {"entities_found": 0, "facts_found": 0}

            data = json.loads(m.group())
            entities_data = data.get("entities", [])
            facts_data = data.get("facts", [])

            # Upsert entities
            entity_map: dict[str, str] = {}  # name -> id
            for ent in entities_data:
                name = ent.get("name", "").strip()
                etype = ent.get("type", "unknown").strip()
                desc = ent.get("description", "").strip()
                if not name:
                    continue
                entity = await self._entity_memory.upsert(
                    db, name=name, entity_type=etype, description=desc
                )
                entity_map[name.lower()] = entity.id

            # Store facts
            facts_stored = 0
            for fact_item in facts_data:
                fact_text = fact_item.get("fact", "").strip()
                confidence = float(fact_item.get("confidence", 0.8))
                entity_name = fact_item.get("entity_name", "")
                if not fact_text:
                    continue

                entity_id = entity_map.get(entity_name.lower()) if entity_name else None

                fact = ExtractedFact(
                    entity_id=entity_id,
                    fact=fact_text,
                    confidence=confidence,
                    source_turn_id=turn_id,
                )
                db.add(fact)
                facts_stored += 1

            await db.flush()

            log.info(
                "auto_extract_done",
                entities=len(entities_data),
                facts=facts_stored,
            )
            return {
                "entities_found": len(entities_data),
                "facts_found": facts_stored,
            }

        except Exception as exc:
            log.warning("auto_extract_error", error=str(exc))
            return {"entities_found": 0, "facts_found": 0}

    async def get_facts(
        self,
        db: AsyncSession,
        entity_name: str | None = None,
        limit: int = 20,
    ) -> list[dict]:
        """Get stored facts, optionally filtered by entity."""
        from sqlalchemy import select
        from .models import ExtractedFact, Entity

        stmt = select(ExtractedFact).order_by(
            ExtractedFact.confidence.desc()
        ).limit(limit)

        if entity_name:
            # Find entity first
            ent_result = await db.execute(
                select(Entity).where(Entity.name.ilike(f"%{entity_name}%"))
            )
            entity = ent_result.scalar_one_or_none()
            if entity:
                stmt = select(ExtractedFact).where(
                    ExtractedFact.entity_id == entity.id
                ).order_by(ExtractedFact.confidence.desc()).limit(limit)

        result = await db.execute(stmt)
        facts = result.scalars().all()
        return [
            {
                "fact": f.fact,
                "confidence": f.confidence,
                "entity_id": f.entity_id,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in facts
        ]

    async def get_facts_context_block(
        self,
        db: AsyncSession,
        limit: int = 10,
    ) -> str:
        """Build a context block with the most relevant facts."""
        facts = await self.get_facts(db, limit=limit)
        if not facts:
            return ""

        lines = ["## Key Facts"]
        for f in facts:
            conf = f["confidence"]
            lines.append(f"- {f['fact']} (confidence: {conf:.0%})")
        return "\n".join(lines)
