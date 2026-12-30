# LexBase AWS Infrastructure (`ap-southeast-2`)

This directory contains a partial Terraform baseline for LexBase in **`ap-southeast-2` (Sydney)**. It provisions networking, a private S3 bucket, IAM, optional RDS, and a budget. It does **not** provision ECR, ECS, an Application Load Balancer, ACM/TLS, or a complete public API endpoint. The current app subnet also does not assign a public IP, so the outputs are not a ready-to-use EC2 deployment recipe.

For the intended Vercel frontend + AWS backend arrangement, use the deployment checklist in [AWS-DEPLOY.md](../../AWS-DEPLOY.md) and extend/review infrastructure before applying it. A public HTTPS endpoint is required for Vercel clients; keep RDS and S3 private.

Nothing in this directory applies changes automatically, and no secrets are stored in Terraform files or state (`rds` uses AWS-managed `manage_master_user_password = true`, and application secrets live in SSM Parameter Store / Secrets Manager).

---

## Verified AWS Service Notes (`ap-southeast-2`)

- **AWS App Runner is NOT used**: Per official AWS documentation, App Runner stopped accepting new customers on **April 30, 2026**; AWS recommends **Amazon ECS Express Mode** (`AWS::ECS::ExpressGatewayService`) or standard ECS Fargate.
- **Amazon RDS PostgreSQL 16 + `pgvector`**: Supported in `ap-southeast-2`. PostgreSQL 15+ defaults `rds.force_ssl=1`; the parameter group in `main.tf` enforces TLS (`DB_SSL_MODE=verify-full` with the regional RDS CA bundle).
- **AWS Free Plan & Public IPv4 Pricing**: Accounts created on/after **July 15, 2025** receive a credit-based Free Plan ($100 sign-up + up to $100 onboarding credits, valid 6 months or until exhausted) rather than legacy 12-month EC2/RDS hour buckets. Public IPv4 addresses cost **$0.005/hr (~$3.65/mo)** per IP. Budgets send email alerts only—they do **not** stop instances.

---

## Pre-Apply Verification & Cost Checks

```bash
cd infra/aws
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your actual public IP/32 and alert email

terraform init
terraform validate
terraform plan
```

### Billable Always-On Resources to Watch
- **EC2 compute** (launch manually into `public_app_subnet_id` with `app_instance_profile_name` and `app_security_group_id` for Path A demo; **Stop** instance when idle).
- **Public IPv4 / Elastic IP** (~$3.65/mo whenever attached/allocated).
- **Amazon RDS** (if `enable_rds = true`): hourly instance + `gp3` storage + backups; **note that a stopped RDS instance automatically restarts after 7 days**.
- **ECS Fargate + ALB + NAT Gateway** (Path B production): ALB (~$18+/mo) and NAT Gateway (~$32+/mo per AZ) charge 24/7 even with zero traffic.

---

## Secrets Setup (Never Put in Git or `.tfvars`)

Store runtime secrets as `SecureString` parameters in `ap-southeast-2`:

```bash
aws ssm put-parameter --region ap-southeast-2 --name "/lexbase/demo/SECRET_KEY" --type SecureString --value "<64-hex-chars>"
aws ssm put-parameter --region ap-southeast-2 --name "/lexbase/demo/GROQ_API_KEY" --type SecureString --value "<groq-key>"
aws ssm put-parameter --region ap-southeast-2 --name "/lexbase/demo/DATABASE_URL" --type SecureString --value "<postgres-url>"
aws ssm put-parameter --region ap-southeast-2 --name "/lexbase/demo/SUPER_ADMIN_EMAIL" --type SecureString --value "admin@lexbase.internal"
aws ssm put-parameter --region ap-southeast-2 --name "/lexbase/demo/SUPER_ADMIN_PASSWORD" --type SecureString --value "<strong-16plus-password>"
```

---

## One-Time Migration & Admin Bootstrap (Never on Every Replica Start)

Run once per release from an administrative SSM Session Manager shell or one-off ECS task:

```bash
alembic upgrade head
python seed.py
```

---

## Teardown Checklist

1. Stop/terminate EC2 instances (or scale ECS desired count to `0` and delete service).
2. If `enable_rds = true`, take a final snapshot if needed, then set `enable_rds = false` or `terraform destroy`.
3. Empty all object versions from the S3 PDF bucket before `terraform destroy` (`aws s3api list-object-versions` -> delete versions/markers).
4. Release any Elastic IPs, delete unattached EBS volumes/snapshots, and delete SSM parameters / Secrets Manager secrets.
5. Run `terraform destroy` and verify in AWS Billing / Cost Explorer that zero active EC2/RDS/ALB/NAT/EIP resources remain.
