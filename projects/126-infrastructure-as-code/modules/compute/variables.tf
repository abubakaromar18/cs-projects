variable "name" {
  description = "Name prefix for the service."
  type        = string
}

variable "vpc_id" {
  description = "VPC to deploy into."
  type        = string
}

variable "public_subnet_ids" {
  description = "Subnets for the internet-facing load balancer (at least two AZs)."
  type        = list(string)

  validation {
    condition     = length(var.public_subnet_ids) >= 2
    error_message = "An Application Load Balancer needs subnets in at least two AZs."
  }
}

variable "private_subnet_ids" {
  description = "Subnets where application instances run."
  type        = list(string)

  validation {
    condition     = length(var.private_subnet_ids) >= 1
    error_message = "At least one private subnet is required."
  }
}

variable "ami_id" {
  description = "AMI for application instances."
  type        = string

  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.ami_id))
    error_message = "ami_id must look like ami-0123456789abcdef0."
  }
}

variable "instance_type" {
  description = "EC2 instance type."
  type        = string
  default     = "t3.micro"
}

variable "min_size" {
  description = "Minimum instances in the Auto Scaling group."
  type        = number
  default     = 1
}

variable "max_size" {
  description = "Maximum instances in the Auto Scaling group."
  type        = number
  default     = 3
}

variable "desired_capacity" {
  description = "Initial desired instance count; must be between min_size and max_size."
  type        = number
  default     = 2
}

variable "app_port" {
  description = "Port the application listens on inside each instance."
  type        = number
  default     = 8080

  validation {
    condition     = var.app_port >= 1024 && var.app_port <= 65535
    error_message = "app_port must be an unprivileged port (1024-65535)."
  }
}

variable "health_check_path" {
  description = "HTTP path the load balancer polls to decide if an instance is healthy."
  type        = string
  default     = "/healthz"
}

variable "allowed_ingress_cidrs" {
  description = "CIDRs allowed to reach the load balancer on port 80."
  type        = list(string)
  default     = ["0.0.0.0/0"]

  validation {
    condition     = alltrue([for c in var.allowed_ingress_cidrs : can(cidrhost(c, 0))])
    error_message = "Every entry in allowed_ingress_cidrs must be a valid CIDR."
  }
}

variable "cpu_target_percent" {
  description = "Average CPU utilisation the target-tracking policy aims for."
  type        = number
  default     = 60

  validation {
    condition     = var.cpu_target_percent > 0 && var.cpu_target_percent < 100
    error_message = "cpu_target_percent must be between 0 and 100."
  }
}

variable "user_data" {
  description = "Optional cloud-init / shell script for first boot. When null, a tiny demo app from templates/user_data.sh.tftpl is used."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags merged onto every resource."
  type        = map(string)
  default     = {}
}
