resource "random_password" "postgres" {
  length  = 40
  special = false
}

resource "aws_ssm_parameter" "postgres_password" {
  name  = "${local.parameter_path}POSTGRES_PASSWORD"
  type  = "SecureString"
  value = random_password.postgres.result
}

resource "aws_ssm_parameter" "openai_api_key" {
  name  = "${local.parameter_path}DOCUMIND_OPENAI_API_KEY"
  type  = "SecureString"
  value = "set-with-aws-ssm-put-parameter"

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_ssm_parameter" "plain_settings" {
  for_each = {
    AWS_REGION            = var.aws_region
    DOCUMIND_S3_BUCKET    = aws_s3_bucket.documents.bucket
    DOCUMIND_LOG_GROUP    = aws_cloudwatch_log_group.application.name
    DOCUMIND_ANSWER_MODEL = var.answer_model
    DOCUMIND_DOMAIN       = var.domain_name
  }

  name  = "${local.parameter_path}${each.key}"
  type  = "String"
  value = each.value
}
