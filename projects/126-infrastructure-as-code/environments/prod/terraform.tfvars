# Prod: highly available and protected.
environment              = "prod"
vpc_cidr                 = "10.20.0.0/16"
az_count                 = 3
nat_gateway_mode         = "per_az"
enable_flow_logs         = true
instance_type            = "t3.small"
asg_min                  = 2
asg_max                  = 6
asg_desired              = 3
db_instance_class        = "db.t4g.medium"
db_multi_az              = true
db_deletion_protection   = true
db_backup_retention_days = 14
