"""Document processing skill: PDF/DOCX extraction + Q&A."""
from __future__ import annotations

import os
from typing import Any

import structlog

from ...llm.client import LLMClient
from ...config import config as _cfg
llm = LLMClient(model=_cfg.agent_coco_model)
from ...websocket.events import agent_message, emit

log = structlog.get_logger()

_QA_PROMPT = """You are Coco, helping a user understand a document they uploaded.
Answer their question accurately based on the document content provided.
Quote relevant sections when helpful. Be concise and clear."""

_SUMMARY_PROMPT = """You are Coco, summarizing a document for a user.
Provide: a brief overview, key points, important dates/names/numbers, and any action items.
Use markdown headers and bullet points. Be thorough but scannable."""


def _extract_pdf(path: str) -> tuple[str, int]:
    """Extract text from a PDF file using PyMuPDF."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        pages_text = []
        for i, page in enumerate(doc):
            text = page.get_text()
            if text.strip():
                pages_text.append(f"--- Page {i+1} ---\n{text}")
        return "\n\n".join(pages_text), len(doc)
    except ImportError:
        raise RuntimeError("PyMuPDF not installed. Run: pip install pymupdf")


def _extract_docx(path: str) -> tuple[str, int]:
    """Extract text from a DOCX file."""
    try:
        from docx import Document
        doc = Document(path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs), len(doc.paragraphs)
    except ImportError:
        raise RuntimeError("python-docx not installed. Run: pip install python-docx")


def _extract_text(path: str) -> tuple[str, int]:
    """Extract text from a plain text file."""
    text = open(path, encoding="utf-8", errors="replace").read()
    return text, text.count("\n")


async def run_document(
    task_id: str,
    question: str,
    file_path: str,
    filename: str = "",
) -> dict[str, Any]:
    """Extract document content and answer the user's question."""
    await agent_message(task_id, "coco", f"Reading **{filename or os.path.basename(file_path)}**…")
    await emit(task_id, "task_status_changed", {"status": "executing"})

    # ── Extract content ───────────────────────────────────────────────────────
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".pdf":
            content, page_count = _extract_pdf(file_path)
            doc_type = f"PDF ({page_count} pages)"
        elif ext in (".docx", ".doc"):
            content, para_count = _extract_docx(file_path)
            doc_type = f"Word document ({para_count} paragraphs)"
        else:
            content, line_count = _extract_text(file_path)
            doc_type = f"text file ({line_count} lines)"
    except Exception as exc:
        await agent_message(task_id, "coco", f"Couldn't read the file: {exc}")
        return {"error": str(exc)}

    await emit(task_id, "agent_thinking", {
        "thought": f"Extracted {len(content)} characters from {doc_type}",
        "iteration": 1,
    })

    # ── Trim to fit context ───────────────────────────────────────────────────
    max_chars = 12000
    truncated = len(content) > max_chars
    doc_chunk = content[:max_chars]
    if truncated:
        doc_chunk += "\n\n[... document truncated for context ...]"

    # ── Determine mode ────────────────────────────────────────────────────────
    q_lower = question.lower()
    is_summary = any(w in q_lower for w in ["summarize", "summary", "overview", "what is this", "what's this"])

    system = _SUMMARY_PROMPT if is_summary else _QA_PROMPT
    user_msg = (
        f"Document ({doc_type}):\n\n{doc_chunk}\n\n"
        f"{'Please summarize this document.' if is_summary else f'Question: {question}'}"
    )

    await agent_message(task_id, "coco", f"Analyzing {doc_type}…")
    await emit(task_id, "task_status_changed", {"status": "extracting"})

    full_text = ""
    async for token in llm.chat_stream(
        messages=[{"role": "user", "content": user_msg}],
        system_prompt=system,
    ):
        full_text += token
        await emit(task_id, "agent_stream_token", {"role": "coco", "token": token})

    await emit(task_id, "agent_stream_done", {"role": "coco", "content": full_text})

    return {
        "answer": full_text,
        "doc_type": doc_type,
        "chars_extracted": len(content),
        "truncated": truncated,
    }
