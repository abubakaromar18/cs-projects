# Unit tests for the database module (AWS provider mocked; runs offline).

mock_provider "aws" {
  mock_resource "aws_security_group" {
    defaults = { id = "sg-0dddddddddddddddd" }
  }
}

variables {
  name                       = "orders"
  vpc_id                     = "vpc-0123456789abcdef0"
  subnet_ids                 = ["subnet-db1", "subnet-db2"]
  allowed_security_group_ids = ["sg-0aaaaaaaaaaaaaaa1"]
}

run "postgres_defaults_are_secure" {
  assert {
    condition     = aws_db_instance.this.publicly_accessible == false
    error_message = "Database must never be publicly accessible."
  }
  assert {
    condition     = aws_db_instance.this.storage_encrypted
    error_message = "Storage must be encrypted at rest."
  }
  assert {
    condition     = aws_db_instance.this.manage_master_user_password && aws_db_instance.this.password == null
    error_message = "Password must be managed by RDS/Secrets Manager, never set in config."
  }
  assert {
    condition     = aws_db_instance.this.port == 5432
    error_message = "Postgres should listen on 5432."
  }
  assert {
    condition     = aws_db_parameter_group.this.family == "postgres16"
    error_message = "Parameter group family should be derived from engine + version."
  }
  assert {
    condition     = one([for p in aws_db_parameter_group.this.parameter : p.value if p.name == "rds.force_ssl"]) == "1"
    error_message = "Postgres parameter group must force TLS."
  }
}

run "only_allowed_groups_can_connect" {
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.from_allowed) == 1
    error_message = "One ingress rule per allowed security group expected."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.from_allowed[0].referenced_security_group_id == "sg-0aaaaaaaaaaaaaaa1"
    error_message = "Ingress must reference the allowed security group."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.from_allowed[0].from_port == 5432 && aws_vpc_security_group_ingress_rule.from_allowed[0].to_port == 5432
    error_message = "Ingress must be limited to the engine port."
  }
}

run "no_allowed_groups_means_no_ingress" {
  variables {
    allowed_security_group_ids = []
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.from_allowed) == 0
    error_message = "With no allowed groups the database should accept no connections."
  }
}

run "mysql_switches_port_family_and_tls_param" {
  variables {
    engine         = "mysql"
    engine_version = "8.0"
  }
  assert {
    condition     = aws_db_instance.this.port == 3306 && aws_db_parameter_group.this.family == "mysql8.0"
    error_message = "MySQL should use port 3306 and family mysql8.0."
  }
  assert {
    condition     = one([for p in aws_db_parameter_group.this.parameter : p.value if p.name == "require_secure_transport"]) == "ON"
    error_message = "MySQL parameter group must require secure transport."
  }
}

run "dev_mode_skips_final_snapshot" {
  assert {
    condition     = aws_db_instance.this.skip_final_snapshot && aws_db_instance.this.final_snapshot_identifier == null
    error_message = "Unprotected databases should skip the final snapshot."
  }
}

run "protected_mode_takes_final_snapshot" {
  variables {
    deletion_protection = true
    multi_az            = true
  }
  assert {
    condition     = aws_db_instance.this.deletion_protection && aws_db_instance.this.multi_az
    error_message = "Protection and multi-AZ flags should pass through."
  }
  assert {
    condition     = !aws_db_instance.this.skip_final_snapshot && aws_db_instance.this.final_snapshot_identifier == "orders-final"
    error_message = "Protected databases must take a named final snapshot."
  }
}

run "storage_autoscaling_can_be_disabled" {
  variables {
    max_allocated_storage = 0
  }
  assert {
    condition     = aws_db_instance.this.max_allocated_storage == null || aws_db_instance.this.max_allocated_storage == 0
    error_message = "max_allocated_storage = 0 should disable storage autoscaling."
  }
}

# --- Validation ----------------------------------------------------------------

run "rejects_single_subnet" {
  command = plan
  variables {
    subnet_ids = ["subnet-db1"]
  }
  expect_failures = [var.subnet_ids]
}

run "rejects_unsupported_engine" {
  command = plan
  variables {
    engine = "oracle-ee"
  }
  expect_failures = [var.engine]
}

run "rejects_storage_ceiling_below_floor" {
  command = plan
  variables {
    allocated_storage     = 50
    max_allocated_storage = 30
  }
  expect_failures = [aws_db_instance.this]
}

run "rejects_multi_az_without_backups" {
  command = plan
  variables {
    multi_az              = true
    backup_retention_days = 0
  }
  expect_failures = [aws_db_instance.this]
}
