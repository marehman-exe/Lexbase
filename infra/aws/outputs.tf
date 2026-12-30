output "aws_region" {
  value = var.aws_region
}

output "vpc_id" {
  value = aws_vpc.main.id
}

output "public_app_subnet_id" {
  value = aws_subnet.public_app.id
}

output "private_db_subnet_ids" {
  value = aws_subnet.private_db[*].id
}

output "app_security_group_id" {
  value = aws_security_group.app.id
}

output "db_security_group_id" {
  value = aws_security_group.db.id
}

output "document_s3_bucket" {
  value = aws_s3_bucket.documents.bucket
}

output "app_iam_role_arn" {
  value = aws_iam_role.app.arn
}

output "app_instance_profile_name" {
  value = aws_iam_instance_profile.app.name
}

output "rds_endpoint" {
  value = var.enable_rds ? aws_db_instance.postgres[0].endpoint : null
}

output "rds_master_user_secret_arn" {
  value = var.enable_rds ? aws_db_instance.postgres[0].master_user_secret[0].secret_arn : null
}
