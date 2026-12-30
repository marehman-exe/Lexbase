# LexBase self-hosted license: seller package

This folder is prepared for a self-hosted software-license offer. Complete the owner-supplied fields before publishing or accepting payment. Do not claim certifications, legal compliance, uptime, support response times, customer results, or ownership rights that have not been verified.

## Listing draft

**Title:** LexBase — Self-Hosted Legal Document Research for Law Firms

**Short description:** Let your team search its own PDF library by meaning and keywords, inspect page-level source passages, and generate cited research summaries. Deploy LexBase in infrastructure you control.

**Description:** LexBase is a self-hosted research workspace for law firms and legal teams. Administrators create firm workspaces and manage lawyer, associate, and paralegal accounts. Authorized staff upload PDFs, search indexed passages using hybrid semantic and full-text retrieval, open the source document at its cited page, and (for permitted roles) request an answer grounded in retrieved passages. Search history is retained for a configurable application period.

The application includes a React web client, FastAPI API, PostgreSQL/pgvector schema and migrations, PDF ingestion, local embedding generation, provider adapters for Groq/OpenRouter/Ollama, and Docker deployment files. A buyer supplies and operates hosting, database, backup, model-provider accounts, domain, and TLS. Uploaded files and prompts may leave buyer infrastructure when a third-party LLM provider is enabled; use local Ollama or disable generation when that is not acceptable.

**Included:** source code, deployment configuration, database migrations, environment templates, operator documentation, and evaluation fixtures. **Not included unless separately agreed:** hosting, legal advice, customer data, third-party API credits, provider accounts, custom implementation, or guaranteed support.

**Current disclosed limits:** the default ingestion path uses FastAPI background tasks and does not provide durable queue retries; local storage requires persistent volumes and backups; production readiness and security need to be validated in the buyer's environment. The evaluation report describes offline synthetic tests and their limits. Do not describe these as a third-party security audit or end-to-end production certification.

**License / price / support:** [OWNER TO COMPLETE]

## Buyer fit and deployment

Suitable in principle for solo lawyers, small practices, and larger firms that can operate a web application and PostgreSQL. Scale, jurisdictional suitability, and performance depend on the buyer's deployment and must be validated before production use.

Primary deployment path: private network or buyer-controlled cloud, HTTPS at the ingress, PostgreSQL with pgvector, private persistent file storage (S3-compatible storage is supported), restricted administrator access, backups, monitoring, and buyer-managed secrets. See [SELLER-DEPLOYMENT.md](SELLER-DEPLOYMENT.md).

## Publication checklist — owner action required

- Confirm chain of title and permission to commercially license every source file, image, font, logo, and included asset; resolve the README's MIT claim versus older internal-use statements.
- Choose license scope (one firm, multi-firm, reseller, source redistribution), territory, term, update rights, transfer rights, and price. Have counsel review the license and applicable consumer, privacy, export, and tax terms.
- Replace placeholders; provide seller identity, contact, refund policy, support scope, and a current demo that does not expose real client data or credentials.
- Produce a software bill of materials and review direct/transitive dependency licenses and model/provider terms before making redistribution or commercial-use claims.
- Run clean install, migrations, role/isolation, upload/download, backup/restore, and deployment checks in a disposable environment; record versions and results. Obtain an independent security review before making security assurance claims.
- Confirm every advertised feature against the shipped revision. The public demo currently describes a welcome page, not a hosted full-app trial.
- Set a supported release/version and provide upgrade, backup, restore, and incident contact procedures.

## Claims policy

Use “designed to isolate firm data” rather than guaranteeing isolation. Use “answers grounded in retrieved passages” rather than promising no hallucinations. Do not call the system compliant with a privacy/security regime unless the deployment and organizational controls have been assessed and the claim approved by qualified counsel.
