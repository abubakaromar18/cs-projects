# Dev: cheap and disposable.
environment              = "dev"
vpc_cidr                 = "10.10.0.0/16"
az_count                 = 2
nat_gateway_mode         = "single"
instance_type            = "t3.micro"
asg_min                  = 1
asg_max                  = 2
asg_desired              = 1
db_instance_class        = "db.t4g.micro"
db_multi_az              = false
db_deletion_protection   = false
db_backup_retention_days = 1
