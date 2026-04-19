"""
QA Agent — validates scraped data and reports quality issues.
Runs inline after ScrapingAgent under the same task_id.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

import structlog

from ..websocket.events import agent_message, emit, qa_check, task_status

log = structlog.get_logger()

_QA_SYSTEM = """You are a data quality analyst. Given a scraping goal and a sample of the extracted records,
assess whether the data is relevant, complete, and useful for the stated goal.
Return ONLY a JSON object with these keys:
  verdict: "pass" | "warn" | "fail"
  summary: string (1-2 sentences)
  issues:  list[string] (empty list if none)"""


class QAAgent:
    """Stateless quality-assurance agent. Call run() after each scrape."""

    async def run(
        self,
        task_id: str,
        goal: str,
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        await task_status(task_id, "validating")
        await agent_message(task_id, "qa", f"Starting QA validation on {len(records)} records…")

        checks: list[dict] = []
        checks.append(await self._check_volume(task_id, records))
        checks.append(await self._check_schema(task_id, records))
        checks.append(await self._check_completeness(task_id, records))
        checks.append(await self._check_duplicates(task_id, records))

        relevance = await self._check_relevance(task_id, goal, records)
        if relevance:
            checks.append(relevance)

        statuses = [c["status"] for c in checks]
        if "fail" in statuses:
            verdict = "fail"
        elif "warn" in statuses:
            verdict = "warn"
        else:
            verdict = "pass"

        issues = [c["details"] for c in checks if c["status"] != "pass"]
        report = {
            "verdict": verdict,
            "checks": checks,
            "issues": issues,
            "records_validated": len(records),
        }

        await emit(task_id, "qa_report", {"report": report})

        _icon = {"pass": "✅", "warn": "⚠️", "fail": "❌"}[verdict]
        summary = f"{_icon} QA {verdict.upper()} — {len(records)} records validated."
        if issues:
            summary += " Issues: " + "; ".join(issues[:2])
        await agent_message(task_id, "qa", summary)

        return report

    # ── Individual checks ──────────────────────────────────────────────────────

    async def _check_volume(self, task_id: str, records: list) -> dict:
        n = len(records)
        if n == 0:
            status, details = "fail", "No records were extracted"
        elif n < 3:
            status, details = "warn", f"Only {n} record(s) extracted — low volume"
        else:
            status, details = "pass", f"{n} records extracted"
        await qa_check(task_id, "volume", status, details)
        return {"check": "volume", "status": status, "details": details}

    async def _check_schema(self, task_id: str, records: list) -> dict:
        if not records:
            return _skip("schema")

        key_sets = [frozenset(r.keys()) for r in records]
        n_inconsistent = len(set(key_sets)) - 1
        fields = sorted(key_sets[0])
        field_preview = ", ".join(fields[:5]) + ("…" if len(fields) > 5 else "")

        if n_inconsistent == 0:
            status = "pass"
            details = f"Consistent schema ({len(fields)} fields): {field_preview}"
        else:
            most_common = Counter(key_sets).most_common(1)[0][0]
            bad = sum(1 for ks in key_sets if ks != most_common)
            status = "warn"
            details = f"{bad} record(s) have inconsistent fields vs majority schema"

        await qa_check(task_id, "schema", status, details)
        return {"check": "schema", "status": status, "details": details}

    async def _check_completeness(self, task_id: str, records: list) -> dict:
        if not records:
            return _skip("completeness")

        all_values = [v for r in records for v in r.values()]
        total = len(all_values)
        empty = sum(1 for v in all_values if v is None or v == "" or v == [] or v == {})
        pct = round(100 * (total - empty) / total) if total else 0

        if pct >= 90:
            status, details = "pass", f"{pct}% of fields are populated"
        elif pct >= 65:
            status, details = "warn", f"Only {pct}% of fields populated ({empty} empty values)"
        else:
            status, details = "fail", f"Poor completeness — only {pct}% of fields populated"

        await qa_check(task_id, "completeness", status, details)
        return {"check": "completeness", "status": status, "details": details}

    async def _check_duplicates(self, task_id: str, records: list) -> dict:
        if not records:
            return _skip("duplicates")

        seen: set = set()
        dupes = 0
        for r in records:
            # Fingerprint on first 2 non-None values for stability
            vals = [v for v in r.values() if v is not None][:2]
            key = tuple(str(v)[:80] for v in vals)
            if key in seen:
                dupes += 1
            seen.add(key)

        pct = round(100 * dupes / len(records)) if records else 0
        if dupes == 0:
            status, details = "pass", "No duplicate records detected"
        elif pct <= 10:
            status, details = "warn", f"{dupes} duplicate record(s) found ({pct}%)"
        else:
            status, details = "fail", f"High duplication: {dupes} duplicates ({pct}% of records)"

        await qa_check(task_id, "duplicates", status, details)
        return {"check": "duplicates", "status": status, "details": details}

    async def _check_relevance(
        self, task_id: str, goal: str, records: list
    ) -> dict | None:
        if not records:
            return None
        try:
            from ..llm.client import llm

            sample = records[:5]
            prompt = (
                f"Scraping goal: {goal}\n\n"
                f"Sample data ({min(5, len(records))} of {len(records)} records):\n"
                f"{json.dumps(sample, indent=2, default=str)[:2000]}\n\n"
                'Does this data satisfy the goal? Return JSON: {"verdict":"...","summary":"...","issues":[]}'
            )
            response = await llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=_QA_SYSTEM,
                temperature=0.0,
            )
            text = llm.extract_text(response).strip()
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m:
                parsed = json.loads(m.group())
                status = parsed.get("verdict", "warn")
                details = parsed.get("summary", "Relevance check complete")
                extra_issues = parsed.get("issues", [])
                if extra_issues:
                    details += " | " + "; ".join(extra_issues[:2])
            else:
                status, details = "warn", "Could not parse LLM relevance response"

            await qa_check(task_id, "relevance", status, details)
            return {"check": "relevance", "status": status, "details": details}

        except Exception as exc:
            log.warning("qa_relevance_error", error=str(exc))
            return None


# ── Helpers ────────────────────────────────────────────────────────────────────

def _skip(name: str) -> dict:
    return {"check": name, "status": "fail", "details": "No records to evaluate"}
