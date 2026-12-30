# LexBase

**Legal document research for law firms.**  
Search your firm's PDFs by meaning, not just keywords — with page-level citations and grounded AI summaries.

<p>
  <a href="https://lexbase-seven.vercel.app" target="_blank"><img src="https://img.shields.io/badge/Live%20Demo-lexbase--seven.vercel.app-0b1f33?style=flat-square&logo=vercel&logoColor=white" alt="Live Demo"/></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12"/>
  <img src="https://img.shields.io/badge/FastAPI-0.111-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19"/>
  <img src="https://img.shields.io/badge/PostgreSQL-16%20+%20pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL"/>
</p>

---

## Live Demo

> **[https://lexbase-seven.vercel.app](https://lexbase-seven.vercel.app)**

The demo is the public welcome page only; it has no shared user accounts or documents. Deploy your own backend and database to use research, uploads, and AI answers using the [deployment guide](README-DEPLOY.md) or the Quick Start below.

---

## What it does

LexBase lets a law firm upload PDF documents and search them in plain English. Hybrid search retrieves relevant passages with page citations. Lawyers and Associates can request an AI answer based on those passages; verify every answer against its sources.

| Capability | Detail |
|---|---|
| **Hybrid search** | Vector cosine similarity + BM25 full-text, fused via Reciprocal Rank Fusion |
| **Bulk PDF upload** | Upload up to 1,000 PDFs per request; the firm-wide document cap is configurable |
| **Page-level citations** | Every result shows the document name and page number |
| **Cited AI answers** | Answers use retrieved passages and numbered citations; generated answers can still be wrong and must be checked against their sources |
| **Firm and user scoping** | Protected APIs scope documents to firm members and research chats to their owner |
| **Local embeddings** | Documents are embedded on your own server — no text sent to third parties during indexing |
| **Pluggable LLM** | Switch between Groq, OpenRouter, and Ollama from the UI or from `.env` |
| **Role-based access** | Lawyer · Associate · Paralegal — each with different permissions |
| **Persistent research chats** | Follow-ups retrieve passages again from documents; messages and citations are saved until the chat is deleted |
| **Branching and document scope** | Branch from a response or passage, or limit retrieval to one ready document |
| **Chat management** | Rename, pin, duplicate, sort, export, and delete chats |
| **Duplicate detection** | Re-uploads with matching extracted text are detected even when filenames differ |

---

## Architecture

```
Browser  (React 19 · TypeScript · Vite · Tailwind CSS 4)
    │
    │  HTTPS / JSON
    ▼
FastAPI  (Python 3.12 · uvicorn)
    │
    ├── /auth            JWT issue · refresh · revoke · change-password
    ├── /admin           Super Admin: create / suspend lawyers + firms
    ├── /users           Lawyer: create / deactivate team members
    ├── /documents       Upload · list · view · download · delete PDFs
    ├── /search          Hybrid vector + keyword search (RRF fusion)
    ├── /generate        LLM-grounded answer with [N] citations
    ├── /suggestions     Document-aware query chips (TF-IDF)
    ├── /research/chats  Persistent multi-turn chats, branching, scoped retrieval, and exports
    └── /chat-history    Legacy research history endpoints
         │
         ├── PostgreSQL 16 + pgvector
         │     ├── firms · users · refresh_tokens
         │     ├── documents · chunks (vector + tsvector + HNSW index)
         │     ├── query_logs · suggested_queries
         │     └── chat_history
         │
         ├── Local disk  (uploads/ — gitignored)
         ├── BAAI/bge-small-en-v1.5  (local embeddings — zero API cost)
         └── Groq / OpenRouter / Ollama  (pluggable LLM providers)
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI · Python 3.12 · uvicorn |
| Database | PostgreSQL 16 + pgvector · HNSW vector index · GIN full-text index |
| ORM / Migrations | SQLAlchemy 2.0 + Alembic |
| Embeddings | BAAI/bge-small-en-v1.5 · 384 dims · runs locally · zero API cost |
| Search | Hybrid RRF — vector cosine + tsvector keyword fusion |
| LLM | Groq / OpenRouter / Ollama — pluggable, switchable from the UI |
| PDF Extraction | PyMuPDF (fitz) — page-level text extraction |
| Chunking | tiktoken cl100k\_base — 400 token target · 60 token overlap |
| Suggestions | scikit-learn TF-IDF — n-gram (1,3) · zero LLM cost |
| Rate Limiting | slowapi — per-IP · 10/min login · 30/min search |
| Frontend | React 19 + TypeScript · Vite 8 · Tailwind CSS 4 |
| HTTP Client | Axios + TanStack Query · JWT attach · silent 401 refresh |

---

## Role Model

| Role | Upload | Search | AI Summary | View PDF | Manage Team | Admin Panel |
|---|---|---|---|---|---|---|
| Super Admin | — | — | — | — | — | ✅ |
| Lawyer | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| Associate | — | ✅ | ✅ | ✅ | — | — |
| Paralegal | — | ✅ | — | ✅ | — | — |

Role enforcement is applied on both the frontend (navigation guards) and backend (`require_role` dependency on every endpoint). The backend is the authoritative security layer.

---

## Security

| Concern | Implementation |
|---|---|
| Authentication | JWT HS256 · 15 min access token · 7 day refresh (SHA-256 hashed, revocable) |
| Authorisation | `require_role` FastAPI dependency on every protected endpoint |
| Tenant isolation | `firm_id` from JWT · `WHERE firm_id = :firm_id` enforced in all queries |
| Secrets | Local `.env` files are gitignored; production secrets belong in the host's secret store |
| Browser tokens | JWTs are currently stored in browser local storage; XSS could expose them, so deploy trusted frontend code and keep dependencies updated |
| Rate limiting | slowapi per-IP · 10/min login · 30/min search · 10/min generate |
| Password policy | ≥ 8 chars · uppercase · lowercase · digit · special character |
| Upload safety | Extension + magic-bytes check · size limit · UUID filenames on disk |
| CORS | Origin whitelist from `ALLOWED_ORIGINS` · no wildcard |
| Prompt safety | Retrieved passages are treated as untrusted context; verify generated output against original sources |

### Data handling

Uploaded PDFs and persistent research chats are stored by the deployment. Embeddings are generated locally. When a user requests an AI answer, retrieved passage text is sent to the configured language-model provider; review that provider's data terms and your firm's policies before use. LexBase does not claim a compliance certification.

---

## Quick Start (local)

### Prerequisites

| Tool | Version |
|---|---|
| Python | 3.12 |
| Node.js | 20+ |
| Docker Desktop | Latest |

### 1 — Clone

```bash
git clone https://github.com/<owner>/<repository>.git
cd Lexbase
```

Replace `<owner>/<repository>` with the GitHub repository path.

### 2 — Configure environment

```bash
cp .env.example .env
```

Fill in the required values:

| Variable | Note |
|---|---|
| `POSTGRES_PASSWORD` | Any strong password |
| `DATABASE_URL` | Must match `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` |
| `SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `SUPER_ADMIN_EMAIL` | A private administrator email of your choice |
| `SUPER_ADMIN_PASSWORD` | A unique password of at least 12 characters with upper/lowercase letters, digits, and symbols |
| `GROQ_API_KEY` | From [console.groq.com](https://console.groq.com) |

### 3 — Start the database

```bash
docker compose up -d
```

Starts PostgreSQL 16 + pgvector on port `5433`.

### 4 — Set up the backend

```bash
cd backend

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp ../.env.example .env   # fill values if not done at root

alembic upgrade head      # run all migrations
python seed.py            # create the Super Admin account
uvicorn main:app --reload # start API server
```

Backend: **http://localhost:8000**  
API docs: **http://localhost:8000/docs**

### 5 — Set up the frontend

```bash
cd frontend
npm install
cp .env.example .env      # VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Frontend: **http://localhost:5173**

### 6 — First login

| Field | Value |
|---|---|
| Email | value of `SUPER_ADMIN_EMAIL` in your `.env` |
| Password | value of `SUPER_ADMIN_PASSWORD` in your `.env` |

---

## Production Deployment

See **[README-DEPLOY.md](README-DEPLOY.md)** for the full step-by-step guide.

**Summary:**
- **Frontend** → Vercel (free, global CDN) — set `VITE_API_BASE_URL` to your backend URL
- **Backend** → Railway or Render (Docker-based, free tier available)
- **Database** → PostgreSQL + pgvector provisioned by Railway/Render

Configurable limits (set as environment variables on your backend host):

| Variable | Default | Description |
|---|---|---|
| `MAX_DOCS_PER_FIRM` | `1000` | Max documents per firm |
| `SUMMARY_GENERATION_TIMEOUT_SECONDS` | `4` | Maximum LLM summary generation time before source-excerpt fallback |
| `MAX_FILE_SIZE_MB` | `25` | Max upload size in MB |
| `MAX_PAGES_PER_DOC` | `800` | Max pages per document |

---

## API Reference

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `POST` | `/auth/login` | Public | Email + password → token pair |
| `POST` | `/auth/refresh` | Public | Rotate refresh token |
| `POST` | `/auth/logout` | Any | Revoke refresh token |
| `POST` | `/auth/change-password` | Any | Change own password |
| `POST` | `/admin/lawyers` | Super Admin | Create lawyer + firm |
| `GET` | `/admin/lawyers` | Super Admin | List all lawyers |
| `PATCH` | `/admin/lawyers/{id}/suspend` | Super Admin | Suspend a lawyer |
| `PATCH` | `/admin/lawyers/{id}/reactivate` | Super Admin | Reactivate a lawyer |
| `GET` | `/users` | Lawyer | List own firm's team |
| `POST` | `/users` | Lawyer | Create associate / paralegal |
| `PATCH` | `/users/{id}/deactivate` | Lawyer | Deactivate team member |
| `POST` | `/documents` | Lawyer | Upload PDF |
| `GET` | `/documents` | Firm | List firm's documents |
| `DELETE` | `/documents/{id}` | Lawyer | Delete document + chunks |
| `GET` | `/documents/{id}/file` | Firm | Stream or download PDF |
| `POST` | `/search` | Firm | Hybrid vector + keyword search |
| `POST` | `/generate` | Lawyer + Associate | LLM answer with citations |
| `GET` | `/suggestions` | Firm | Query suggestion chips |
| `GET` | `/research/chats` | Owner | List and sort your saved chats |
| `POST` | `/research/chats` | Firm user | Start a chat with an initial question |
| `POST` | `/research/chats/{id}/messages` | Owner | Add a follow-up question |
| `POST` | `/research/chats/{id}/messages/{message_id}/run` | Owner | Retrieve fresh passages and generate an answer when allowed by role |
| `POST` | `/research/chats/{id}/branches` | Owner | Branch from a response or cited passage |
| `GET` | `/research/chats/{id}/export` | Owner | Export a chat |
| `GET` | `/chat-history` | Firm user | Retrieve legacy research sessions |
| `GET` | `/health` | Public | Service + database health check |

---

## Repository Layout

```
Lexbase/
├── backend/
│   ├── alembic/versions/         Database migration scripts
│   ├── api/                      Route handlers (auth · admin · users · documents · search · generate · …)
│   ├── core/                     Config · security · rate limiter · LLM providers
│   ├── db/                       SQLAlchemy session factory
│   ├── models/orm.py             All ORM models
│   ├── repositories/             Database query layer
│   ├── services/                 Business logic layer
│   ├── main.py                   App entry point
│   ├── seed.py                   Super Admin bootstrap
│   ├── Dockerfile                Production Docker image
│   ├── railway.json              Railway deploy config
│   ├── Procfile                  Render deploy config
│   └── .env.example              Environment variable template
│
├── frontend/
│   └── src/
│       ├── components/           Sidebar · ProtectedRoute · AppHeader · …
│       ├── context/AuthContext.tsx
│       ├── lib/api.ts            Axios instance with silent refresh queue
│       └── pages/                WelcomePage · LoginPage · DashboardPage · ResearchPage · …
│
├── vercel.json                   Vercel SPA config + security headers
├── render.yaml                   Render Blueprint (web + Postgres)
├── README-DEPLOY.md              Self-hosted deployment guide
├── .env.example                  Root environment variable template
└── docker-compose.yml            PostgreSQL 16 + pgvector (local dev)
```

---

## Milestone History

| Milestone | Description | Status |
|---|---|---|
| M0 | Environment & tooling | ✅ |
| M1 | Data model & migrations | ✅ |
| M2 | Authentication & RBAC | ✅ |
| M3 | Frontend shell | ✅ |
| M4 | Account & team management | ✅ |
| M5 | Document ingestion pipeline | ✅ |
| M6 | Embeddings & vector search | ✅ |
| M7 | Hybrid search — RRF | ✅ |
| M8 | LLM generation & guardrails | ✅ |
| M9 | Research interface | ✅ |
| M10 | Hardening & handover | ✅ |
| M11 | Persistent research history | ✅ |
| M12 | Public demo deployment | ✅ |
