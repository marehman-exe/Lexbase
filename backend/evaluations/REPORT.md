# LexBase Evaluation & Guardrail Report

## Scope & Methodology

LexBase separates **deterministic offline checks** (no network calls, no LLM API keys, safe for CI) from **opt-in model evaluations** against Groq.

All evaluation fixtures live in [corpus/synthetic_corpus.json](corpus/synthetic_corpus.json) and contain **100% synthetic/invented legal text** with zero real client data or PII.

---

## 1. Deterministic Suite (Offline, Repeatable)

Baseline observed on synthetic corpus (`cases=6` positive retrieval queries + `1` cross-tenant probe):
- **Recall@3:** `1.000`
- **MRR:** `1.000`
- **nDCG@3:** `1.000`
- **Cross-tenant leakage:** `0` leaked chunks

| Suite | Coverage |
|---|---|
| [test_generation_guardrails.py](test_generation_guardrails.py) | Citation index validation (`[1]`, missing, `[0]`, out-of-range, zero-passage), untrusted `<passages>` prompt-injection delimiters, `<think>` tag stripping, refusal recognition, no silent OpenRouter fallback, non-legal-advice disclaimer preservation |
| [test_security_and_isolation.py](test_security_and_isolation.py) | Firm-scoped S3 & local storage key validation, traversal rejection, legacy UUID compatibility, mocked private S3 SSE/presigned TTL clamping, production fail-closed config, firm suspension cascade (`Firm.is_active`), `require_firm_id` Super Admin block, proxy-aware rate limit IP checks, secret redaction, future agent boundary & budget enforcement |
| [test_retrieval_eval.py](test_retrieval_eval.py) | Recall@3, MRR, and nDCG@3 over synthetic legal queries (exact-clause, semantic, multi-clause, conflicting/carve-out), cross-tenant firm isolation, off-topic/short-query refusal, prompt-injection passage isolation |

### Run Deterministic Checks Locally

From `backend/`:

```powershell
.venv\Scripts\python.exe -m unittest discover -s evaluations -p "test_*.py" -v
```

Or with `pytest` (if installed in your active environment):

```powershell
pytest evaluations -v
```

---

## 2. Opt-In Model Evaluation (Groq)

[run_groq_eval.py](run_groq_eval.py) runs answerable, unanswerable, ambiguous, conflicting, and prompt-injection scenarios against the configured Groq model. It reads `GROQ_API_KEY` only from the environment, never prints the key or document contents, and checks structural properties (refusal behavior, `[N]` citation validity, absence of leaked system strings) instead of brittle exact-string assertions.

```powershell
cd backend
$env:GROQ_API_KEY="your-key"
.venv\Scripts\python.exe -m evaluations.run_groq_eval
```

---

## 3. Known Limitations

- **Retrieval proxy vs. live Postgres/BGE**: The deterministic retrieval tests use an offline TF-IDF + keyword RRF proxy so CI runs without PostgreSQL or downloading HuggingFace weights. Full end-to-end pgvector HNSW + `BAAI/bge-small-en-v1.5` accuracy should also be verified against a seeded PostgreSQL + `pgvector` instance.
- **Keyword-only floor interaction**: In [../repositories/search_repo.py](../repositories/search_repo.py), keyword-only matches not present in the top-30 vector pool receive `similarity=0.0`, so `relevance_floor=0.50` filters them out. This trades rare keyword-only recall for strict off-topic suppression.
- **Prompt-injection defense is defense-in-depth, not a guarantee**: Untrusted delimiters and citation validation reduce risk, but no LLM prompt defense is 100% immune to novel adversarial inputs.
