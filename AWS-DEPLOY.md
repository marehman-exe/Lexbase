# LexBase deployment: Vercel frontend + AWS backend

This deployment keeps the React/Vite frontend on Vercel and runs the FastAPI API, PostgreSQL, and private PDF storage on AWS in `ap-southeast-2` (Sydney). This guide prepares the application configuration; it does not create AWS resources or publish the app.

## Deployment shape

```text
Browser ── HTTPS ──> Vercel (React SPA)
   │
   └── HTTPS API requests ──> AWS public HTTPS endpoint ──> FastAPI container
                                                           ├── RDS PostgreSQL + pgvector
                                                           └── private S3 PDF bucket
```

Use one API task/instance for the initial deployment. Document ingestion currently runs in FastAPI `BackgroundTasks`, so scaling to multiple API replicas or replacing a task during ingestion can interrupt work. `INGESTION_MODE=sqs` is only a configuration placeholder; there is no SQS worker implementation yet.

## AWS resources to provision

Choose one compute path and keep the database private:

- **Recommended managed path:** ECS Fargate service (one task), ECR image repository, public Application Load Balancer with ACM TLS certificate, private RDS PostgreSQL 16 database, private S3 bucket, task execution/task roles, CloudWatch logs, and a cost budget. The ALB must be reachable from the public internet for Vercel users; restrict the database security group to the API task security group. For production, use private task subnets with NAT or the required VPC endpoints.
- **Single EC2 demo:** EC2 with Docker, a stable HTTPS endpoint and certificate, S3 instance profile, and private RDS or local Postgres. Do not use the existing Terraform outputs as a complete EC2 recipe: its app subnet does not assign a public IP, it does not provision TLS termination, and its ingress CIDRs are an IP allowlist unsuitable for general Vercel visitors.

`infra/aws/` currently provisions networking, S3, IAM, optional RDS, and a budget. It does **not** provision ECR, ECS, an ALB, ACM, or a complete publicly reachable HTTPS API. Review and extend the Terraform before applying it for the ECS path. Do not run `terraform apply` expecting a working API deployment.

### Container

Build from the backend directory so the Docker build context excludes frontend files and local environment files:

```bash
docker build -t lexbase-api ./backend
```

The image listens on port `8000`, runs as a non-root user, and has a `/health` Docker health check. Configure the ECS target group/container health check to use `/ready` (HTTP 200 only when Postgres, pgvector, and storage are ready). Push the image to ECR and deploy one task initially. Keep API docs disabled in production unless temporarily needed.

Run database setup as a one-off task using the same image, networking, and runtime environment as the API:

```bash
alembic upgrade head
python seed.py
```

Run these once per new database/release as appropriate, never in each API replica's startup command. `seed.py` is idempotent.

## Runtime environment

Set these in ECS task secrets/environment (SSM Parameter Store `SecureString` or Secrets Manager for secrets). Never bake secret values into the image, Vercel variables, Terraform files, build arguments, or source control.

| Variable | AWS value |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL for the private RDS database; use an application database user, not the RDS master account |
| `SECRET_KEY` | Unique random secret, at least 32 characters |
| `ALLOWED_ORIGINS` | Exact Vercel production origin, e.g. `https://lexbase.vercel.app`; add the custom domain origin if configured; comma-separated, no paths or wildcard |
| `DOCUMENT_STORAGE_BACKEND` | `s3` |
| `DOCUMENT_S3_BUCKET` | Private PDF bucket name |
| `DOCUMENT_S3_PREFIX` | `lexbase` (or another dedicated prefix) |
| `AWS_REGION` | `ap-southeast-2` |
| `LLM_PROVIDER` | `groq`, or `disabled` if generation is not enabled |
| `GROQ_API_KEY` | Secret only when `LLM_PROVIDER=groq`; retrieved passages are sent to Groq |
| `SUPER_ADMIN_EMAIL` | Initial admin email, only needed for first seed |
| `SUPER_ADMIN_PASSWORD` | Unique strong initial password, only needed for first seed |
| `DB_SSL_MODE` | `verify-full` for RDS |
| `DB_SSL_ROOT_CERT` | Path to the current AWS RDS CA bundle mounted/downloaded into the container |
| `ENABLE_API_DOCS` | `false` |
| `INGESTION_MODE` | `background` until a real queue worker is implemented |

Give the ECS **task role** least-privilege access to `s3:GetObject`, `s3:PutObject`, and `s3:DeleteObject` under only the configured prefix, plus `s3:ListBucket` constrained to that prefix. Give the execution role permission to pull from ECR, write CloudWatch logs, and retrieve only the named secrets. Do not pass AWS access keys to the container.

For RDS, create a dedicated database/user and install/verify the `vector` extension before migration. Allow inbound TCP 5432 only from the API task security group. Require TLS and use the current regional RDS CA bundle; do not expose RDS publicly.

## Vercel setup

1. Set Vercel project root to `frontend` (or configure the monorepo project root accordingly).
2. Set `VITE_API_BASE_URL` for Production to the complete public AWS API origin, for example `https://api.example.com`. Do not include `/api` unless the backend is actually mounted under that prefix; LexBase routes are currently at the root (`/auth`, `/documents`, etc.).
3. Set the same variable for Preview only if preview deployments should call the AWS environment. Preview Vercel hostnames are distinct origins; add only the exact preview origins you intend to allow in backend `ALLOWED_ORIGINS`.
4. Redeploy Vercel after changing build variables. This value is public frontend configuration; never put backend secrets in any `VITE_*` variable.
5. Configure the Vercel domain and API domain to use HTTPS. Verify the API origin is included exactly in the backend CORS allowlist.

The placeholder in `frontend/.env.production.example` is documentation only. Set the actual AWS URL in Vercel's project settings, not in a committed file.

## Release checklist

- [ ] Review and apply infrastructure only after `terraform plan` shows the intended resources and estimated costs.
- [ ] Confirm ALB/API DNS and TLS certificate work; confirm RDS is private and S3 public access is blocked.
- [ ] Create runtime secrets and the least-privilege database user; do not reuse any credentials stored in local login notes.
- [ ] Build and push the backend image; run migrations and seed once.
- [ ] Start one API task and confirm `GET /health` and `GET /ready` return HTTP 200.
- [ ] Set Vercel `VITE_API_BASE_URL`, set backend `ALLOWED_ORIGINS`, then redeploy both sides.
- [ ] Verify login, refresh, PDF upload/download, search, and generation with synthetic or redacted documents.
- [ ] Confirm no secret appears in container logs, browser bundles, or Vercel build output.
- [ ] Configure backups, CloudWatch alarms/log retention, and cost alerts; test restoration before real data.

## Known deployment limitations

- In-process ingestion is not durable across task restarts and is not safe for multiple API replicas. Add and implement SQS plus a separate worker before scaling.
- Rate limiting is process-local; multiple API replicas would not share counters. Use a shared limiter backend before relying on rate limits across replicas.
- Groq receives retrieved passage text when generation is enabled. Use only data approved for that external processing path.
- The current `infra/aws` Terraform is a partial baseline, not a complete ECS deployment. The backend container is prepared, but AWS provisioning and a live endpoint still require the infrastructure above.
