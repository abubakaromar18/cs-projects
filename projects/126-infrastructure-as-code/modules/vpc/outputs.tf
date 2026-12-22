output "vpc_id" {
  description = "ID of the VPC."
  value       = aws_vpc.this.id
}

output "vpc_cidr_block" {
  description = "CIDR block of the VPC."
  value       = aws_vpc.this.cidr_block
}

output "public_subnet_ids" {
  description = "Public subnet IDs, one per AZ, in var.azs order."
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "Private (application) subnet IDs, one per AZ."
  value       = aws_subnet.private[*].id
}

output "database_subnet_ids" {
  description = "Isolated database subnet IDs, one per AZ."
  value       = aws_subnet.database[*].id
}

output "subnet_cidrs" {
  description = "Computed CIDRs for each tier (useful for documentation and firewall rules)."
  value = {
    public   = local.public_cidrs
    private  = local.private_cidrs
    database = local.database_cidrs
  }
}

output "nat_gateway_ids" {
  description = "NAT gateway IDs (empty when nat_gateway_mode = none)."
  value       = aws_nat_gateway.this[*].id
}

output "private_route_table_ids" {
  description = "Route tables used by the private tier."
  value       = aws_route_table.private[*].id
}
