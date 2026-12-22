# -----------------------------------------------------------------------------
# VPC module: a three-tier network (public / private / database) spread across
# N availability zones.
#
#   public   - internet-facing (load balancers, NAT gateways). Routes 0.0.0.0/0
#              to the internet gateway.
#   private  - application servers. Egress via NAT (if enabled), no ingress
#              from the internet.
#   database - fully isolated: no default route at all, reachable only from
#              inside the VPC.
#
# Subnet CIDRs are computed, not hand-written: the VPC block is divided into
# 2^subnet_newbits equal slots and each tier takes a contiguous run of them.
# -----------------------------------------------------------------------------

locals {
  az_count   = length(var.azs)
  slot_count = pow(2, var.subnet_newbits)

  # The tiers only fit if 3 * az_count slots exist. When they don't, the
  # CIDR lists collapse to empty so cidrsubnet() never errors and the
  # capacity_check precondition below can report a friendly message instead.
  fits     = 3 * local.az_count <= local.slot_count
  az_index = local.fits ? range(local.az_count) : []

  # Number of AZs actually provisioned (0 only when the precondition fails).
  subnet_count = length(local.az_index)

  # Slot layout: [public x N][private x N][database x N][unused...]
  public_cidrs   = [for i in local.az_index : cidrsubnet(var.cidr_block, var.subnet_newbits, i)]
  private_cidrs  = [for i in local.az_index : cidrsubnet(var.cidr_block, var.subnet_newbits, i + local.az_count)]
  database_cidrs = [for i in local.az_index : cidrsubnet(var.cidr_block, var.subnet_newbits, i + 2 * local.az_count)]

  nat_count = {
    none   = 0
    single = min(1, local.subnet_count)
    per_az = local.subnet_count
  }[var.nat_gateway_mode]

  # With per-AZ NAT each private subnet gets its own route table so traffic
  # stays in-zone; otherwise one shared private route table is enough.
  private_route_table_count = var.nat_gateway_mode == "per_az" ? local.subnet_count : 1

  tags = merge({ Module = "vpc", Network = var.name }, var.tags)
}

resource "terraform_data" "capacity_check" {
  # Fail at plan time (with a readable message) if the tiers do not fit.
  lifecycle {
    precondition {
      condition     = local.fits
      error_message = "Not enough subnet slots: 3 tiers x ${local.az_count} AZs needs ${3 * local.az_count} slots but subnet_newbits=${var.subnet_newbits} only provides ${local.slot_count}."
    }
  }
}

resource "aws_vpc" "this" {
  cidr_block           = var.cidr_block
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = merge(local.tags, { Name = var.name })
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${var.name}-igw" })
}

# --- Subnets -----------------------------------------------------------------

resource "aws_subnet" "public" {
  count = local.subnet_count

  vpc_id                  = aws_vpc.this.id
  cidr_block              = local.public_cidrs[count.index]
  availability_zone       = var.azs[count.index]
  map_public_ip_on_launch = false # instances should sit behind the LB, not get public IPs

  tags = merge(local.tags, { Name = "${var.name}-public-${var.azs[count.index]}", Tier = "public" })
}

resource "aws_subnet" "private" {
  count = local.subnet_count

  vpc_id            = aws_vpc.this.id
  cidr_block        = local.private_cidrs[count.index]
  availability_zone = var.azs[count.index]

  tags = merge(local.tags, { Name = "${var.name}-private-${var.azs[count.index]}", Tier = "private" })
}

resource "aws_subnet" "database" {
  count = local.subnet_count

  vpc_id            = aws_vpc.this.id
  cidr_block        = local.database_cidrs[count.index]
  availability_zone = var.azs[count.index]

  tags = merge(local.tags, { Name = "${var.name}-database-${var.azs[count.index]}", Tier = "database" })
}

# --- NAT ---------------------------------------------------------------------

resource "aws_eip" "nat" {
  count  = local.nat_count
  domain = "vpc"
  tags   = merge(local.tags, { Name = "${var.name}-nat-${count.index}" })
}

resource "aws_nat_gateway" "this" {
  count = local.nat_count

  allocation_id = aws_eip.nat[count.index].id
  subnet_id     = aws_subnet.public[count.index].id
  tags          = merge(local.tags, { Name = "${var.name}-nat-${var.azs[count.index]}" })

  depends_on = [aws_internet_gateway.this]
}

# --- Routing -----------------------------------------------------------------

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${var.name}-public", Tier = "public" })
}

resource "aws_route" "public_internet" {
  route_table_id         = aws_route_table.public.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.this.id
}

resource "aws_route_table_association" "public" {
  count          = local.subnet_count
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table" "private" {
  count  = local.private_route_table_count
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${var.name}-private-${count.index}", Tier = "private" })
}

resource "aws_route" "private_nat" {
  # One default route per private route table, only when NAT exists.
  count = local.nat_count > 0 ? local.private_route_table_count : 0

  route_table_id         = aws_route_table.private[count.index].id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.this[min(count.index, local.nat_count - 1)].id
}

resource "aws_route_table_association" "private" {
  count          = local.subnet_count
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private[min(count.index, local.private_route_table_count - 1)].id
}

resource "aws_route_table" "database" {
  # Deliberately no routes beyond the implicit "local" VPC route.
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${var.name}-database", Tier = "database" })
}

resource "aws_route_table_association" "database" {
  count          = local.subnet_count
  subnet_id      = aws_subnet.database[count.index].id
  route_table_id = aws_route_table.database.id
}

# Lock down the default security group so nothing accidentally uses an
# allow-all group (CIS AWS Foundations 5.4).
resource "aws_default_security_group" "this" {
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${var.name}-default-deny" })
}

# --- Flow logs (optional) ----------------------------------------------------

resource "aws_cloudwatch_log_group" "flow" {
  count             = var.enable_flow_logs ? 1 : 0
  name              = "/vpc/${var.name}/flow-logs"
  retention_in_days = var.flow_log_retention_days
  tags              = local.tags
}

data "aws_iam_policy_document" "flow_assume" {
  count = var.enable_flow_logs ? 1 : 0
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["vpc-flow-logs.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "flow" {
  count              = var.enable_flow_logs ? 1 : 0
  name               = "${var.name}-flow-logs"
  assume_role_policy = data.aws_iam_policy_document.flow_assume[0].json
  tags               = local.tags
}

data "aws_iam_policy_document" "flow_write" {
  count = var.enable_flow_logs ? 1 : 0
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
    resources = ["${aws_cloudwatch_log_group.flow[0].arn}:*"]
  }
}

resource "aws_iam_role_policy" "flow" {
  count  = var.enable_flow_logs ? 1 : 0
  name   = "write-flow-logs"
  role   = aws_iam_role.flow[0].id
  policy = data.aws_iam_policy_document.flow_write[0].json
}

resource "aws_flow_log" "this" {
  count           = var.enable_flow_logs ? 1 : 0
  vpc_id          = aws_vpc.this.id
  traffic_type    = "ALL"
  log_destination = aws_cloudwatch_log_group.flow[0].arn
  iam_role_arn    = aws_iam_role.flow[0].arn
  tags            = local.tags
}
