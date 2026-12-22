variable "aws_region" {
  description = "AWS region for the Terraform state bucket."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name used to prefix every resource."
  type        = string
  default     = "documind"
}

variable "state_version_retention_days" {
  description = "Days to keep old versions of the Terraform state."
  type        = number
  default     = 90
}
