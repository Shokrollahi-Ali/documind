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

variable "server_instance_type" {
  description = "EC2 instance type for the application server."
  type        = string
  default     = "t4g.small"
}

variable "server_disk_size_gb" {
  description = "Size of the application server's disk in GB."
  type        = number
  default     = 30
}

variable "docker_compose_version" {
  description = "Docker Compose plugin version installed on the server."
  type        = string
  default     = "v5.8.1"
}

variable "docker_compose_sha256" {
  description = "SHA-256 checksum of the Docker Compose plugin for linux-aarch64."
  type        = string
  default     = "e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce"
}

variable "log_retention_days" {
  description = "Days to keep application logs in CloudWatch."
  type        = number
  default     = 180
}

variable "answer_model" {
  description = "OpenAI model used to answer questions."
  type        = string
  default     = "gpt-5.6-terra"
}

variable "domain_name" {
  description = "Public domain name that points to the server's fixed IP."
  type        = string
  default     = "ali-documind.duckdns.org"
}

variable "github_owner" {
  description = "GitHub account that owns the repository allowed to deploy."
  type        = string
  default     = "Shokrollahi-Ali"
}

variable "github_owner_id" {
  description = "Permanent numeric ID of the GitHub account."
  type        = string
  default     = "61978409"
}

variable "github_repository_name" {
  description = "Name of the GitHub repository allowed to deploy."
  type        = string
  default     = "documind"
}

variable "github_repository_id" {
  description = "Permanent numeric ID of the GitHub repository."
  type        = string
  default     = "1375261765"
}

variable "github_deploy_environment" {
  description = "GitHub Actions environment allowed to deploy."
  type        = string
  default     = "production"
}
