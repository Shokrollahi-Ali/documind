variable "aws_region" {
  description = "AWS region for every application resource."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name used to prefix every resource."
  type        = string
  default     = "documind"
}

variable "environment" {
  description = "Deployment environment name."
  type        = string
  default     = "production"
}

variable "incomplete_upload_retention_days" {
  description = "Days before unfinished multipart uploads are removed from the documents bucket."
  type        = number
  default     = 7
}

variable "backup_retention_days" {
  description = "Days to keep database backups in the documents bucket."
  type        = number
  default     = 30
}

variable "container_images_to_keep" {
  description = "Number of recent images kept in each container repository."
  type        = number
  default     = 10
}
