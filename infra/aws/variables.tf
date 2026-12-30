variable "aws_region" {
  description = "Target AWS region for LexBase."
  type        = string
  default     = "ap-southeast-2"
}

variable "project_name" {
  description = "Resource name prefix."
  type        = string
  default     = "lexbase"
}

variable "environment" {
  description = "Deployment environment label (demo or production)."
  type        = string
  default     = "demo"

  validation {
    condition     = contains(["demo", "production"], var.environment)
    error_message = "environment must be 'demo' or 'production'."
  }
}

variable "allowed_ingress_cidrs" {
  description = "Explicit IPv4 CIDR allowlist for HTTPS ingress (never 0.0.0.0/0 for private demo)."
  type        = list(string)

  validation {
    condition     = length(var.allowed_ingress_cidrs) > 0 && !contains(var.allowed_ingress_cidrs, "0.0.0.0/0")
    error_message = "Provide at least one specific CIDR block and never 0.0.0.0/0."
  }
}

variable "document_s3_prefix" {
  description = "Prefix inside the private PDF S3 bucket."
  type        = string
  default     = "lexbase"
}

variable "enable_rds" {
  description = "Provision private Amazon RDS PostgreSQL 16 (set false for single-EC2 Docker Compose demo)."
  type        = bool
  default     = false
}

variable "rds_instance_class" {
  description = "RDS instance class when enable_rds is true."
  type        = string
  default     = "db.t4g.micro"
}

variable "rds_master_username" {
  description = "RDS master database username (password must be set out-of-band or via Secrets Manager, never in git)."
  type        = string
  default     = "lexbase_admin"
}

variable "budget_limit_usd" {
  description = "Monthly AWS Budget alert threshold in USD (notifications only, not a hard stop)."
  type        = number
  default     = 20
}

variable "budget_alert_email" {
  description = "Email address for AWS Budgets cost alerts."
  type        = string
}
