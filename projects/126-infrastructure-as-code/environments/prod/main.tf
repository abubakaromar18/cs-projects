# -----------------------------------------------------------------------------
# Root module: wires the vpc, compute and database modules into one stack.
#
#   vpc.public_subnet_ids   -> compute (load balancer)
#   vpc.private_subnet_ids  -> compute (instances)
#   vpc.database_subnet_ids -> database
#   compute.app_security_group_id -> database (only the app may connect)
# -----------------------------------------------------------------------------

# Discover AZs unless the caller pinned them explicitly via var.azs.
data "aws_availability_zones" "available" {
  count = length(var.azs) == 0 ? 1 : 0
  state = "available"
}

# Latest Amazon Linux 2023 AMI, published by AWS as a public SSM parameter.
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

locals {
  name = "${var.project}-${var.environment}"
  azs = length(var.azs) > 0 ? var.azs : try(
    slice(data.aws_availability_zones.available[0].names, 0, var.az_count), []
  )
}

module "vpc" {
  source = "../../modules/vpc"

  name             = local.name
  cidr_block       = var.vpc_cidr
  azs              = local.azs
  nat_gateway_mode = var.nat_gateway_mode
  enable_flow_logs = var.enable_flow_logs
}

module "compute" {
  source = "../../modules/compute"

  name               = local.name
  vpc_id             = module.vpc.vpc_id
  public_subnet_ids  = module.vpc.public_subnet_ids
  private_subnet_ids = module.vpc.private_subnet_ids
  ami_id             = nonsensitive(data.aws_ssm_parameter.al2023.value)
  instance_type      = var.instance_type
  min_size           = var.asg_min
  max_size           = var.asg_max
  desired_capacity   = var.asg_desired
}

module "database" {
  source = "../../modules/database"

  name                       = local.name
  vpc_id                     = module.vpc.vpc_id
  subnet_ids                 = module.vpc.database_subnet_ids
  allowed_security_group_ids = [module.compute.app_security_group_id]
  instance_class             = var.db_instance_class
  multi_az                   = var.db_multi_az
  deletion_protection        = var.db_deletion_protection
  backup_retention_days      = var.db_backup_retention_days
}
