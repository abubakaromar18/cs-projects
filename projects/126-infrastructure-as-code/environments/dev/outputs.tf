output "url" {
  description = "Public URL of the application load balancer."
  value       = "http://${module.compute.alb_dns_name}"
}

output "vpc_id" {
  value = module.vpc.vpc_id
}

output "subnet_layout" {
  description = "Computed CIDR plan for each tier."
  value       = module.vpc.subnet_cidrs
}

output "database_endpoint" {
  value = module.database.endpoint
}

output "database_secret_arn" {
  description = "Secrets Manager ARN holding the generated DB master password."
  value       = module.database.master_user_secret_arn
}
