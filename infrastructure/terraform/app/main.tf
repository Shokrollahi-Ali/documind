data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

locals {
  name_prefix           = "${var.project_name}-${var.environment}"
  account_id            = data.aws_caller_identity.current.account_id
  partition             = data.aws_partition.current.partition
  log_group_name        = "/${var.project_name}/${var.environment}"
  parameter_path        = "/${var.project_name}/${var.environment}/"
  log_group_arn         = "arn:${local.partition}:logs:${var.aws_region}:${local.account_id}:log-group:${local.log_group_name}"
  parameter_path_arn    = "arn:${local.partition}:ssm:${var.aws_region}:${local.account_id}:parameter${local.parameter_path}"
  github_repository     = "${var.github_owner}@${var.github_owner_id}/${var.github_repository_name}@${var.github_repository_id}"
  github_deploy_subject = "repo:${local.github_repository}:environment:${var.github_deploy_environment}"
}
