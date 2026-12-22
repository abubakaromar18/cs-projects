# Integration test for the prod stack: all three modules wired together, with
# the AWS provider mocked. terraform.tfvars in this directory is loaded
# automatically, so these assertions check the real prod settings.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:/vpc/flow-logs" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/flow-logs" }
  }
  mock_resource "aws_security_group" {
    defaults = { id = "sg-0123456789abcdef0" }
  }
  mock_resource "aws_lb" {
    defaults = {
      arn      = "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/csapp/0123456789abcdef"
      dns_name = "csapp-alb.us-east-1.elb.amazonaws.com"
    }
  }
  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:us-east-1:123456789012:targetgroup/csapp/0123456789abcdef" }
  }
  mock_resource "aws_launch_template" {
    defaults = { id = "lt-0123456789abcdef0", latest_version = 1 }
  }
}

# Pin AZs so the test is deterministic (and skips the AZ lookup).
variables {
  azs = ["us-east-1a", "us-east-1b", "us-east-1c"]
}

override_data {
  target = data.aws_ssm_parameter.al2023
  values = { value = "ami-0123456789abcdef0" }
}

run "stack_plans_and_wires_modules_together" {
  assert {
    condition     = length(module.vpc.public_subnet_ids) == length(var.azs)
    error_message = "VPC should create one public subnet per requested AZ."
  }
  assert {
    condition     = module.compute.autoscaling_group_name == "${var.project}-${var.environment}-asg"
    error_message = "ASG name should follow the <project>-<env>-asg convention."
  }
  assert {
    condition     = output.url == "http://csapp-alb.us-east-1.elb.amazonaws.com"
    error_message = "url output should be built from the ALB DNS name."
  }
  assert {
    condition     = length(distinct(flatten(values(output.subnet_layout)))) == 3 * length(var.azs)
    error_message = "Each tier should get its own, non-overlapping subnet CIDRs."
  }
}

run "prod_is_highly_available" {
  assert {
    condition     = length(module.vpc.nat_gateway_ids) == 3 && length(module.vpc.private_route_table_ids) == 3
    error_message = "Prod should run one NAT gateway and route table per AZ."
  }
  assert {
    condition     = output.subnet_layout.database == ["10.20.96.0/20", "10.20.112.0/20", "10.20.128.0/20"]
    error_message = "Prod database subnets should be slots 6-8 of 10.20.0.0/16."
  }
}

run "rejects_unknown_environment_name" {
  command = plan
  variables {
    environment = "production"
  }
  expect_failures = [var.environment]
}
