data "aws_vpc" "default" {
  default = true
}

data "aws_ec2_instance_type_offerings" "server" {
  location_type = "availability-zone"

  filter {
    name   = "instance-type"
    values = [var.server_instance_type]
  }
}

data "aws_subnets" "server" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }

  filter {
    name   = "default-for-az"
    values = ["true"]
  }

  filter {
    name   = "availability-zone"
    values = data.aws_ec2_instance_type_offerings.server.locations
  }
}

data "aws_ssm_parameter" "server_image" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_security_group" "server" {
  name        = "${local.name_prefix}-server"
  description = "Public web traffic to the DocuMind server"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "server_http" {
  for_each = toset(["0.0.0.0/0", "::/0"])

  security_group_id = aws_security_group.server.id
  description       = "HTTP for certificate validation and HTTPS redirects"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = strcontains(each.key, ":") ? null : each.key
  cidr_ipv6         = strcontains(each.key, ":") ? each.key : null
}

resource "aws_vpc_security_group_ingress_rule" "server_https" {
  for_each = toset(["0.0.0.0/0", "::/0"])

  security_group_id = aws_security_group.server.id
  description       = "HTTPS"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = strcontains(each.key, ":") ? null : each.key
  cidr_ipv6         = strcontains(each.key, ":") ? each.key : null
}

resource "aws_vpc_security_group_egress_rule" "server_all" {
  for_each = toset(["0.0.0.0/0", "::/0"])

  security_group_id = aws_security_group.server.id
  description       = "Outbound access to AWS services, OpenAI, and package updates"
  ip_protocol       = "-1"
  cidr_ipv4         = strcontains(each.key, ":") ? null : each.key
  cidr_ipv6         = strcontains(each.key, ":") ? each.key : null
}

resource "aws_instance" "server" {
  ami                    = data.aws_ssm_parameter.server_image.value
  instance_type          = var.server_instance_type
  subnet_id              = sort(data.aws_subnets.server.ids)[0]
  vpc_security_group_ids = [aws_security_group.server.id]
  iam_instance_profile   = aws_iam_instance_profile.server.name

  user_data = templatefile("${path.module}/server_setup.sh.tftpl", {
    docker_compose_version = var.docker_compose_version
    docker_compose_sha256  = var.docker_compose_sha256
  })

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = var.server_disk_size_gb
    encrypted   = true
  }

  tags = {
    Name = "${local.name_prefix}-server"
  }

  lifecycle {
    ignore_changes = [ami, user_data]
  }
}

resource "aws_eip" "server" {
  domain   = "vpc"
  instance = aws_instance.server.id

  tags = {
    Name = "${local.name_prefix}-server"
  }
}
