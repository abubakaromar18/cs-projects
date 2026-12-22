variable "name" {
  description = "Name prefix applied to every resource in this network."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,30}$", var.name))
    error_message = "name must be 2-31 chars of lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "cidr_block" {
  description = "IPv4 CIDR block for the VPC, e.g. 10.0.0.0/16."
  type        = string

  validation {
    condition     = can(cidrhost(var.cidr_block, 0)) && tonumber(split("/", var.cidr_block)[1]) >= 16 && tonumber(split("/", var.cidr_block)[1]) <= 24
    error_message = "cidr_block must be a valid IPv4 CIDR with a prefix between /16 and /24 (AWS VPC limits)."
  }
}

variable "azs" {
  description = "Availability zones to spread subnets across. One subnet per tier is created in each AZ."
  type        = list(string)

  validation {
    condition     = length(var.azs) >= 1 && length(var.azs) <= 6 && length(distinct(var.azs)) == length(var.azs)
    error_message = "azs must contain between 1 and 6 distinct availability zones."
  }
}

variable "subnet_newbits" {
  description = <<-EOT
    Bits added to the VPC prefix to size each subnet. With a /16 VPC and
    newbits = 4, every subnet is a /20 (4,091 usable hosts) and there are
    2^4 = 16 slots available for the three tiers.
  EOT
  type        = number
  default     = 4

  validation {
    condition     = var.subnet_newbits >= 2 && var.subnet_newbits <= 8
    error_message = "subnet_newbits must be between 2 and 8."
  }
}

variable "nat_gateway_mode" {
  description = <<-EOT
    How private subnets reach the internet:
      none   - no NAT; private subnets are egress-isolated (cheapest)
      single - one shared NAT gateway (cheap, but a single-AZ failure point)
      per_az - one NAT gateway per AZ (highly available, costs more)
  EOT
  type        = string
  default     = "single"

  validation {
    condition     = contains(["none", "single", "per_az"], var.nat_gateway_mode)
    error_message = "nat_gateway_mode must be one of: none, single, per_az."
  }
}

variable "enable_flow_logs" {
  description = "Ship VPC flow logs to CloudWatch Logs for network auditing."
  type        = bool
  default     = false
}

variable "flow_log_retention_days" {
  description = "Retention for the flow log group, when flow logs are enabled."
  type        = number
  default     = 30
}

variable "tags" {
  description = "Extra tags merged onto every resource."
  type        = map(string)
  default     = {}
}
