# -----------------------------------------------------------------------------
# Database module: a managed relational database in isolated subnets.
#
# Secure-by-default choices:
#   * no public accessibility, and the subnets it uses have no internet route
#   * only explicitly listed security groups may connect, on the engine port
#   * storage encrypted at rest; TLS enforced via the parameter group
#   * master password generated and rotated by RDS in Secrets Manager
#     (manage_master_user_password), so no secret ever appears in code or state
# -----------------------------------------------------------------------------

locals {
  engine_defaults = {
    postgres = { port = 5432, family_prefix = "postgres", tls_param = "rds.force_ssl", tls_value = "1" }
    mysql    = { port = 3306, family_prefix = "mysql", tls_param = "require_secure_transport", tls_value = "ON" }
  }
  engine = local.engine_defaults[var.engine]

  # Parameter group family is derived from the major version, e.g. postgres16, mysql8.0.
  family = "${local.engine.family_prefix}${var.engine_version}"

  # A final snapshot is only meaningful for databases we have chosen to protect.
  skip_final_snapshot = !var.deletion_protection

  tags = merge({ Module = "database", Database = var.name }, var.tags)
}

resource "aws_db_subnet_group" "this" {
  name       = "${var.name}-db"
  subnet_ids = var.subnet_ids
  tags       = merge(local.tags, { Name = "${var.name}-db" })
}

resource "aws_security_group" "db" {
  name        = "${var.name}-db"
  description = "Access to the ${var.name} ${var.engine} database"
  vpc_id      = var.vpc_id
  tags        = merge(local.tags, { Name = "${var.name}-db" })
}

resource "aws_vpc_security_group_ingress_rule" "from_allowed" {
  # count (not for_each) because SG IDs are usually unknown until apply.
  count = length(var.allowed_security_group_ids)

  security_group_id            = aws_security_group.db.id
  description                  = "${var.engine} from allowed group ${count.index}"
  ip_protocol                  = "tcp"
  from_port                    = local.engine.port
  to_port                      = local.engine.port
  referenced_security_group_id = var.allowed_security_group_ids[count.index]
}

resource "aws_db_parameter_group" "this" {
  name_prefix = "${var.name}-"
  family      = local.family
  description = "Hardened parameters for ${var.name}"

  parameter {
    name  = local.engine.tls_param
    value = local.engine.tls_value
  }

  tags = local.tags

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_db_instance" "this" {
  identifier     = var.name
  engine         = var.engine
  engine_version = var.engine_version
  instance_class = var.instance_class
  port           = local.engine.port

  db_name                     = var.db_name
  username                    = var.username
  manage_master_user_password = true

  allocated_storage     = var.allocated_storage
  max_allocated_storage = var.max_allocated_storage > 0 ? var.max_allocated_storage : null
  storage_type          = "gp3"
  storage_encrypted     = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.db.id]
  parameter_group_name   = aws_db_parameter_group.this.name
  publicly_accessible    = false
  multi_az               = var.multi_az

  backup_retention_period    = var.backup_retention_days
  backup_window              = "03:00-04:00"
  maintenance_window         = "sun:04:30-sun:05:30"
  auto_minor_version_upgrade = true
  copy_tags_to_snapshot      = true

  deletion_protection       = var.deletion_protection
  skip_final_snapshot       = local.skip_final_snapshot
  final_snapshot_identifier = local.skip_final_snapshot ? null : "${var.name}-final"

  tags = local.tags

  lifecycle {
    precondition {
      condition     = var.max_allocated_storage == 0 || var.max_allocated_storage >= var.allocated_storage
      error_message = "max_allocated_storage (${var.max_allocated_storage}) must be 0 or >= allocated_storage (${var.allocated_storage})."
    }
    precondition {
      condition     = !var.multi_az || var.backup_retention_days > 0
      error_message = "Multi-AZ databases should have automated backups enabled (backup_retention_days > 0)."
    }
  }
}
