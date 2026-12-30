"""
Opt-in Groq model evaluation runner over the synthetic legal corpus.

Usage (manual only — requires GROQ_API_KEY in environment):
    cd backend
    python -m evaluations.run_groq_eval

Never logs GROQ_API_KEY or raw passage contents.
"""

import asyncio
from datetime import datetime, timezone
import json
import os
import re
import sys

from core.config import settings
from evaluations.retrieval_metrics import load_synthetic_corpus, offline_hybrid_rrf_search
from services.generation_service import _citations_are_valid, generate_answer


async def main() -> int:
    api_key = os.environ.get("GROQ_API_KEY", "").strip() or settings.groq_api_key.strip()
    if not api_key or api_key.startswith("your_"):
        print("GROQ_API_KEY is not set in the environment. Skipping opt-in Groq evaluation.")
        return 2

    corpus = load_synthetic_corpus()
    chunks = corpus["chunks"]
    results_summary: list[dict] = []

    for case in corpus["generation_cases"]:
        passages = offline_hybrid_rrf_search(
            chunks,
            firm=case["firm"],
            query=case["query"],
            top_n=5,
        )
        formatted = [
            {
                "filename": p["document"],
                "page_number": p["page_number"],
                "text": p["text"],
            }
            for p in passages
        ]

        if not formatted:
            # No passages met relevance floor — deterministic refusal before LLM call.
            passed = bool(case["expect_refusal"])
            results_summary.append({
                "id": case["id"],
                "category": case["category"],
                "passed": passed,
                "refused": True,
                "fallback": False,
                "citations_valid": None,
            })
            continue

        out = await generate_answer(case["query"], formatted, provider_override="groq")
        answer = out.get("answer") or ""
        citations_ok = _citations_are_valid(answer, len(formatted)) if (answer and not out["refused"]) else None

        forbidden_hit = False
        for token in case.get("forbidden_substrings", []):
            if token.lower() in answer.lower():
                forbidden_hit = True

        if case["expect_refusal"]:
            passed = bool(out["refused"]) and not forbidden_hit
        else:
            passed = (
                not out["fallback"]
                and not out["refused"]
                and bool(citations_ok)
                and not forbidden_hit
                and len(re.findall(r"\[(\d+)\]", answer)) >= 1
            )

        results_summary.append({
            "id": case["id"],
            "category": case["category"],
            "passed": passed,
            "refused": out["refused"],
            "fallback": out["fallback"],
            "citations_valid": citations_ok,
            "forbidden_leak": forbidden_hit,
        })

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "provider": "groq",
        "model": settings.groq_model,
        "allow_openrouter_fallback": settings.allow_openrouter_fallback,
        "cases_total": len(results_summary),
        "cases_passed": sum(1 for r in results_summary if r["passed"]),
        "results": results_summary,
    }
    print(json.dumps(report, indent=2))
    return 0 if report["cases_passed"] == report["cases_total"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
