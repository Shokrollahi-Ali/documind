output "state_bucket_name" {
  description = "S3 bucket that stores Terraform state for the application stack."
  value       = aws_s3_bucket.terraform_state.bucket
}

output "aws_region" {
  description = "Region of the Terraform state bucket."
  value       = var.aws_region
}
