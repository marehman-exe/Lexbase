# LexBase buyer deployment guide

This guide is for a buyer deploying the licensed source in infrastructure they control. It is an operator checklist, not a compliance certification.

## Before deployment

Choose the data region and hosting account, confirm applicable client-confidentiality and privacy requirements with qualified counsel, and decide whether document text may be sent to an external LLM. Keep the database and object store private. Use a private network where possible, TLS at the ingress, least-privilege cloud roles, strong unique secrets, and managed backups.

## Configure

1. Use the supplied `.env.example` as a template; never copy a seller's real `.env` or credentials. Generate a unique `SECRET_KEY` and strong initial administrator password.
2. Set `ENVIRONMENT=production`, exact `ALLOWED_ORIGINS`, buyer-owned `DATABASE_URL`, and the required database TLS settings for the chosen provider.
3. Configure `DOCUMENT_STORAGE_BACKEND=s3`, a private bucket, region, prefix, encryption, and a least-privilege application identity. Use local storage only with a persistent protected volume and a tested backup plan.
4. Select an explicitly approved LLM provider. Configure provider credentials as deployment secrets. For no external prompt/document transfer, use an appropriately secured local Ollama deployment or set `LLM_PROVIDER=disabled`.
5. Review resource limits (`MAX_FILE_SIZE_MB`, `MAX_PAGES_PER_DOC`, `MAX_DOCS_PER_FIRM`), database pool sizing, trusted proxy CIDRs, and rate limits against the deployment.

## Deploy

Build the backend and frontend images from the reviewed source revision. Provision PostgreSQL with pgvector, run `alembic upgrade head` as a controlled release step, and execute `python seed.py` only with the intended initial administrator settings. Publish the frontend behind HTTPS and set its `VITE_API_BASE_URL` to the API origin. Configure the API CORS allowlist to the exact frontend origin. Do not expose PostgreSQL, object storage, API docs, or admin interfaces publicly unless explicitly required and protected.

## Operate

- Verify `/health` and `/ready`, then exercise login, role permissions, a synthetic PDF upload, indexing, search, citations, download, and deletion with synthetic data.
- Confirm firm A cannot enumerate, retrieve, or download firm B content. Use separate test firms and accounts.
- Configure encrypted database and object-store backups; test a restore and document recovery time and recovery point expectations.
- Monitor API errors, database capacity, ingestion failures, storage growth, provider usage, and security events. Establish an owner for patching and incident response.
- Rotate initial credentials and provider secrets; remove test accounts and sample data before admitting real client material.

## Known operational boundary

The current ingestion path uses in-process background work, so a process crash can interrupt indexing. Treat this as a single-instance/small-deployment constraint until durable job processing and recovery are implemented and verified. Do not promise high availability or a particular scale without deployment-specific evidence.
