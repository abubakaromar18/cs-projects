terraform {
  # mock_provider in tests needs Terraform >= 1.7 or OpenTofu >= 1.8.
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.40, < 6.0"
    }
  }
}
