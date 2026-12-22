# Unit tests for the VPC module. The AWS provider is mocked, so these run
# offline with no credentials and create nothing in AWS.
#
#   cd modules/vpc && tofu init && tofu test     (or: terraform test)

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:/vpc/test/flow-logs" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/test-flow-logs" }
  }
}

variables {
  name       = "test"
  cidr_block = "10.0.0.0/16"
  azs        = ["us-east-1a", "us-east-1b", "us-east-1c"]
}

run "computes_non_overlapping_subnet_cidrs" {
  assert {
    condition     = output.subnet_cidrs.public == ["10.0.0.0/20", "10.0.16.0/20", "10.0.32.0/20"]
    error_message = "Public subnets should occupy slots 0..2: got ${jsonencode(output.subnet_cidrs.public)}"
  }
  assert {
    condition     = output.subnet_cidrs.private == ["10.0.48.0/20", "10.0.64.0/20", "10.0.80.0/20"]
    error_message = "Private subnets should occupy slots 3..5: got ${jsonencode(output.subnet_cidrs.private)}"
  }
  assert {
    condition     = output.subnet_cidrs.database == ["10.0.96.0/20", "10.0.112.0/20", "10.0.128.0/20"]
    error_message = "Database subnets should occupy slots 6..8: got ${jsonencode(output.subnet_cidrs.database)}"
  }
  assert {
    condition = length(distinct(concat(
      output.subnet_cidrs.public, output.subnet_cidrs.private, output.subnet_cidrs.database
    ))) == 9
    error_message = "All nine subnet CIDRs must be unique."
  }
}

run "one_subnet_per_tier_per_az" {
  assert {
    condition     = length(aws_subnet.public) == 3 && length(aws_subnet.private) == 3 && length(aws_subnet.database) == 3
    error_message = "Expected 3 subnets in every tier."
  }
  assert {
    condition     = [for s in aws_subnet.private : s.availability_zone] == var.azs
    error_message = "Private subnets must be placed in var.azs order."
  }
  assert {
    condition     = alltrue([for s in aws_subnet.public : s.map_public_ip_on_launch == false])
    error_message = "Public subnets must not auto-assign public IPs."
  }
}

run "single_nat_is_default" {
  assert {
    condition     = length(aws_nat_gateway.this) == 1 && length(aws_eip.nat) == 1
    error_message = "Default mode should create exactly one NAT gateway."
  }
  assert {
    condition     = length(aws_route_table.private) == 1 && length(aws_route.private_nat) == 1
    error_message = "Single NAT mode should share one private route table."
  }
  assert {
    condition     = alltrue([for a in aws_route_table_association.private : a.route_table_id == aws_route_table.private[0].id])
    error_message = "Every private subnet should use the shared private route table."
  }
}

run "per_az_nat_keeps_traffic_in_zone" {
  variables {
    nat_gateway_mode = "per_az"
  }
  assert {
    condition     = length(aws_nat_gateway.this) == 3
    error_message = "per_az mode should create one NAT gateway per AZ."
  }
  assert {
    condition     = length(aws_route_table.private) == 3
    error_message = "per_az mode should create one private route table per AZ."
  }
  assert {
    condition = alltrue([
      for i in range(3) : aws_route.private_nat[i].nat_gateway_id == aws_nat_gateway.this[i].id
    ])
    error_message = "Each AZ's private route table must point at the NAT gateway in the same AZ."
  }
  assert {
    condition = alltrue([
      for i in range(3) : aws_nat_gateway.this[i].subnet_id == aws_subnet.public[i].id
    ])
    error_message = "NAT gateways must live in the public subnet of their AZ."
  }
}

run "no_nat_means_isolated_private_tier" {
  variables {
    nat_gateway_mode = "none"
  }
  assert {
    condition     = length(aws_nat_gateway.this) == 0 && length(aws_route.private_nat) == 0
    error_message = "none mode must not create NAT gateways or default routes for the private tier."
  }
  assert {
    condition     = length(output.nat_gateway_ids) == 0
    error_message = "nat_gateway_ids output should be empty."
  }
}

run "public_tier_routes_to_internet_gateway" {
  assert {
    condition     = aws_route.public_internet.gateway_id == aws_internet_gateway.this.id
    error_message = "Public default route must target the internet gateway."
  }
  assert {
    condition     = aws_route.public_internet.destination_cidr_block == "0.0.0.0/0"
    error_message = "Public route must be the default route."
  }
}

run "flow_logs_are_optional" {
  variables {
    enable_flow_logs = true
  }
  assert {
    condition     = length(aws_flow_log.this) == 1 && aws_flow_log.this[0].traffic_type == "ALL"
    error_message = "Enabling flow logs should create one flow log capturing ALL traffic."
  }
  assert {
    condition     = aws_cloudwatch_log_group.flow[0].retention_in_days == 30
    error_message = "Flow log group should use the default 30-day retention."
  }
}

run "small_vpc_with_one_az" {
  variables {
    cidr_block     = "192.168.10.0/24"
    azs            = ["eu-west-1a"]
    subnet_newbits = 2
  }
  assert {
    condition     = output.subnet_cidrs.database == ["192.168.10.128/26"]
    error_message = "A /24 split with newbits=2 should give /26 subnets; database is slot 2."
  }
}

# --- Input validation --------------------------------------------------------

run "rejects_bad_cidr" {
  command = plan
  variables {
    cidr_block = "10.0.0.0/8"
  }
  expect_failures = [var.cidr_block]
}

run "rejects_unknown_nat_mode" {
  command = plan
  variables {
    nat_gateway_mode = "double"
  }
  expect_failures = [var.nat_gateway_mode]
}

run "rejects_duplicate_azs" {
  command = plan
  variables {
    azs = ["us-east-1a", "us-east-1a"]
  }
  expect_failures = [var.azs]
}

run "rejects_too_many_azs_for_slot_count" {
  command = plan
  variables {
    subnet_newbits = 2 # 4 slots, but 3 tiers x 3 AZs needs 9
  }
  expect_failures = [terraform_data.capacity_check]
}
