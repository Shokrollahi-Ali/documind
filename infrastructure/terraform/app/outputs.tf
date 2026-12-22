output "documents_bucket_name" {
  description = "S3 bucket for uploaded documents and database backups."
  value       = aws_s3_bucket.documents.bucket
}

output "container_repository_urls" {
  description = "Container registry URL for each service image."
  value       = { for name, repository in aws_ecr_repository.services : name => repository.repository_url }
}
