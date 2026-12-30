# LexBase AWS Deployment — Start Here

This is the single checklist for deploying the LexBase backend on AWS while keeping the frontend on Vercel. It is written for a first AWS deployment. Work through it in order; do not create resources until the infrastructure plan and costs have been reviewed.

## Decisions already recorded

| Item | Current choice/status |
| --- | --- |
| Frontend | Vercel: `https://lexbase-seven.vercel.app/` |
| AWS region | Sydney: `ap-southeast-2` |
| Backend runtime | ECS Fargate is the proposed managed container service; one task to start |
| Database | Amazon RDS for PostgreSQL with `pgvector` |
| AI generation | Groq free tier; key must be stored in AWS, never in Vercel or Git |
| AWS account | Available |
| AWS CLI | Installed in the computer terminal previously checked |
| Terraform | Installed as v1.17.3; direct command works (see below), PATH setup still needed |
| API domain | Not selected. The Vercel domain is the frontend, not a separate backend domain |

## What we are building

```text
Browser → Vercel frontend → HTTPS → AWS API → private RDS PostgreSQL + private S3 PDFs
```

ECS Fargate runs the backend container for you, so you do not manage a server. RDS stores the database, and S3 stores uploaded PDFs. An HTTPS load balancer provides the public API endpoint. Begin with one backend task: ingestion currently runs inside the API process and may be interrupted if tasks restart or if multiple tasks are used.

## Before provisioning AWS

### 1. Confirm AWS CLI can see your account

Open a new PowerShell window. Check the CLI:

```powershell
aws --version
```

Then check whether it is configured:

```powershell
aws sts get-caller-identity
```

This prints your AWS account ID and identity, not your secret access key. If it reports that no credentials are configured, use AWS IAM Identity Center (recommended for a human user) or configure an approved AWS profile. Do not paste credentials into chat or commit them to this repository.

### 2. Make Terraform convenient to run

Terraform v1.17.3 is installed here:

```powershell
& "$env:LOCALAPPDATA\Microsoft\WinGet\Links\terraform.exe" -version
```

That command works even though the `terraform` alias is not on PATH. To enable the short command, add this folder to your **User PATH**:

```text
%LOCALAPPDATA%\Microsoft\WinGet\Links
```

Find this via **Start → Edit environment variables for your account → Path → Edit → New**. Save, open a new PowerShell window, and verify with `terraform -version`.

### 3. Choose the backend hostname

The existing address `https://lexbase-seven.vercel.app/` is the frontend. For the API, choose one of these:

- **Custom domain:** provide a domain you own, for example `api.example.com`. You will add a DNS record after the load balancer is created and request an AWS Certificate Manager TLS certificate. Only share the domain name, never registrar credentials.
- **AWS-provided load balancer hostname:** no domain purchase needed. We can use the AWS hostname for the API; HTTPS certificate and browser compatibility need to be checked for the chosen endpoint before launch.

No API hostname has been selected yet. The Vercel URL should be added to backend `ALLOWED_ORIGINS` exactly as `https://lexbase-seven.vercel.app` (without the trailing slash).

## Secrets: prepare privately in AWS

Do not put any of these values in this file, chat, Git, `.tfvars`, Docker build arguments, or Vercel variables. Add them in AWS Systems Manager Parameter Store as `SecureString` or AWS Secrets Manager:

- `SECRET_KEY`: generate a unique random value at least 32 characters long.
- `DATABASE_URL`: application database username/password and private RDS endpoint. Keep the master account separate from the application account.
- `GROQ_API_KEY`: add the existing Groq key only if AI generation is enabled. LexBase sends retrieved passage text to Groq when generating answers.
- `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD`: bootstrap credentials for the first database seed. Use a unique strong password and change/store it securely.

The application task also needs nonsecret settings such as `ENVIRONMENT=production`, `DOCUMENT_STORAGE_BACKEND=s3`, `DOCUMENT_S3_BUCKET`, `AWS_REGION=ap-southeast-2`, `ALLOWED_ORIGINS=https://lexbase-seven.vercel.app`, `DB_SSL_MODE=verify-full`, and `INGESTION_MODE=background`.

## Provisioning sequence

The Terraform under `infra/aws/` is currently a **partial foundation**, not a complete deployment. It does not yet create ECS, ECR, the HTTPS load balancer, or its certificate and API endpoint. Do not run `terraform apply` expecting a working service. The infrastructure must be completed and reviewed first.

Once the Terraform includes the backend deployment resources, the sequence will be:

1. Review AWS cost estimates, region, public access, and the complete `terraform plan`.
2. Provision networking, ECR, ECS Fargate, HTTPS load balancer, private RDS, private S3, IAM roles, and logging/budget alerts.
3. Create runtime secrets in AWS and configure the database application user and `pgvector` extension.
4. Build and push the backend image from the repository root:

   ```powershell
   docker build -t lexbase-api ./backend
   ```

5. Run `alembic upgrade head` and `python seed.py` once using the release image and production environment.
6. Start one API task; verify `/health` and `/ready` return HTTP 200.
7. Set Vercel project **Settings → Environment Variables → `VITE_API_BASE_URL`** to the final HTTPS API origin, then redeploy the frontend.
8. Test login, token refresh, PDF upload/download, search, and generation using synthetic or redacted PDFs.

Full backend settings and the release checklist are also in [AWS-DEPLOY.md](AWS-DEPLOY.md). Infrastructure notes are in [infra/aws/README.md](infra/aws/README.md).

## What I still need from you

No secret values are needed in chat. When ready, share only the following status/choices:

1. Does `aws sts get-caller-identity` succeed? (Yes/no; do not paste account IDs.)
2. API address preference: a domain you own (domain name only) or AWS-provided hostname?
3. Confirm the proposed ECS Fargate + RDS approach, or tell me what part you want explained first.
4. Is the production Vercel address still `https://lexbase-seven.vercel.app/`?

## Cost and data notes

AWS credits may offset eligible charges but do not assume every service or configuration is covered. ECS, load balancers, RDS, storage, networking, logs, and data transfer can incur charges. Review the actual AWS pricing estimate and budget alerts before provisioning. A budget alert is not a spending cap. Use synthetic or redacted PDFs for initial verification. For AI generation, retrieved text is sent to Groq.
