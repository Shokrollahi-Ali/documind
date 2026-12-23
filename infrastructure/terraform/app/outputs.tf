output "documents_bucket_name" {
  description = "S3 bucket for uploaded documents and database backups."
  value       = aws_s3_bucket.documents.bucket
}

output "container_repository_urls" {
  description = "Container registry URL for each service image."
  value       = { for name, repository in aws_ecr_repository.services : name => repository.repository_url }
}

output "server_role_name" {
  description = "IAM role used by the application server."
  value       = aws_iam_role.server.name
}

output "server_instance_id" {
  description = "EC2 instance ID, used to open a Session Manager terminal."
  value       = aws_instance.server.id
}

output "server_public_ip" {
  description = "Fixed public IP address of the application server."
  value       = aws_eip.server.public_ip
}

output "log_group_name" {
  description = "CloudWatch log group for every application container."
  value       = aws_cloudwatch_log_group.application.name
}

output "settings_path" {
  description = "Parameter Store path that holds every application setting."
  value       = local.parameter_path
}

output "github_deploy_role_arn" {
  description = "IAM role that GitHub Actions assumes to deploy."
  value       = aws_iam_role.github_deploy.arn
}
