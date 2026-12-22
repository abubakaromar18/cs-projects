# Unit tests for the compute module (AWS provider mocked; runs offline).

# The AWS provider still validates attribute formats (e.g. "lt-..." IDs), so
# mocks return realistic-looking identifiers instead of random strings.
mock_provider "aws" {
  mock_resource "aws_security_group" {
    defaults = { id = "sg-0123456789abcdef0" }
  }
  mock_resource "aws_lb" {
    defaults = {
      arn      = "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/web-alb/0123456789abcdef"
      dns_name = "web-alb-123.us-east-1.elb.amazonaws.com"
    }
  }
  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:us-east-1:123456789012:targetgroup/web-tg/0123456789abcdef" }
  }
  mock_resource "aws_launch_template" {
    defaults = { id = "lt-0123456789abcdef0", latest_version = 1 }
  }
}

# Give the two security groups distinct IDs so reference checks are meaningful.
override_resource {
  target = aws_security_group.alb
  values = { id = "sg-0aaaaaaaaaaaaaaa1" }
}

override_resource {
  target = aws_security_group.app
  values = { id = "sg-0bbbbbbbbbbbbbbb2" }
}

variables {
  name               = "web"
  vpc_id             = "vpc-0123456789abcdef0"
  public_subnet_ids  = ["subnet-pub1", "subnet-pub2"]
  private_subnet_ids = ["subnet-prv1", "subnet-prv2"]
  ami_id             = "ami-0123456789abcdef0"
}

run "app_tier_only_trusts_the_load_balancer" {
  assert {
    condition     = aws_vpc_security_group_ingress_rule.app_from_alb.referenced_security_group_id == aws_security_group.alb.id
    error_message = "App ingress must reference the ALB security group, not a CIDR."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.app_from_alb.cidr_ipv4 == null
    error_message = "App ingress must not be opened to any CIDR."
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.alb_to_app.referenced_security_group_id == "sg-0bbbbbbbbbbbbbbb2"
    error_message = "ALB egress must target the app security group."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.app_from_alb.from_port == 8080
    error_message = "App ingress should use the default app_port 8080."
  }
}

run "load_balancer_is_public_and_spans_azs" {
  assert {
    condition     = aws_lb.this.internal == false && length(aws_lb.this.subnets) == 2
    error_message = "ALB should be internet-facing across both public subnets."
  }
  assert {
    condition     = aws_lb.this.drop_invalid_header_fields
    error_message = "ALB should drop invalid HTTP headers (request smuggling hardening)."
  }
  assert {
    condition     = output.alb_dns_name == "web-alb-123.us-east-1.elb.amazonaws.com"
    error_message = "alb_dns_name output should expose the ALB DNS name."
  }
}

run "instances_run_in_private_subnets_behind_target_group" {
  assert {
    condition     = toset(aws_autoscaling_group.app.vpc_zone_identifier) == toset(var.private_subnet_ids)
    error_message = "ASG must launch into private subnets only."
  }
  assert {
    condition     = contains(aws_autoscaling_group.app.target_group_arns, aws_lb_target_group.app.arn)
    error_message = "ASG must register instances with the target group."
  }
  assert {
    condition     = aws_autoscaling_group.app.health_check_type == "ELB"
    error_message = "ASG should replace instances the load balancer marks unhealthy."
  }
}

run "launch_template_is_hardened" {
  assert {
    condition     = aws_launch_template.app.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be enforced."
  }
  assert {
    condition     = aws_launch_template.app.block_device_mappings[0].ebs[0].encrypted == "true"
    error_message = "Root volume must be encrypted."
  }
  assert {
    condition     = strcontains(base64decode(aws_launch_template.app.user_data), "http.server 8080")
    error_message = "Default user data should start the demo app on app_port."
  }
}

run "ingress_cidrs_are_configurable" {
  variables {
    allowed_ingress_cidrs = ["203.0.113.0/24", "198.51.100.0/24"]
    app_port              = 3000
    cpu_target_percent    = 45
  }
  assert {
    condition     = [for r in aws_vpc_security_group_ingress_rule.alb_http : r.cidr_ipv4] == var.allowed_ingress_cidrs
    error_message = "One ALB ingress rule per allowed CIDR expected."
  }
  assert {
    condition     = aws_lb_target_group.app.port == 3000 && aws_vpc_security_group_egress_rule.alb_to_app.from_port == 3000
    error_message = "Custom app_port should flow to the target group and ALB egress rule."
  }
  assert {
    condition     = aws_autoscaling_policy.cpu.target_tracking_configuration[0].target_value == 45
    error_message = "Scaling policy should use cpu_target_percent."
  }
}

run "custom_user_data_overrides_template" {
  variables {
    user_data = "#!/bin/bash\necho custom"
  }
  assert {
    condition     = base64decode(aws_launch_template.app.user_data) == "#!/bin/bash\necho custom"
    error_message = "Provided user_data should be used verbatim."
  }
}

# --- Validation ----------------------------------------------------------------

run "rejects_capacity_outside_bounds" {
  command = plan
  variables {
    min_size         = 2
    desired_capacity = 5
    max_size         = 4
  }
  expect_failures = [aws_autoscaling_group.app]
}

run "rejects_single_az_load_balancer" {
  command = plan
  variables {
    public_subnet_ids = ["subnet-pub1"]
  }
  expect_failures = [var.public_subnet_ids]
}

run "rejects_privileged_app_port" {
  command = plan
  variables {
    app_port = 80
  }
  expect_failures = [var.app_port]
}

run "rejects_malformed_ami" {
  command = plan
  variables {
    ami_id = "ubuntu-latest"
  }
  expect_failures = [var.ami_id]
}
