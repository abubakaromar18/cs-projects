terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.40, < 6.0"
    }
  }

  # Remote state. Uncomment and point at a bucket you own before a real apply.
  # backend "s3" {
  #   bucket         = "my-tfstate-bucket"
  #   key            = "cs-projects/prod/terraform.tfstate"
  #   region         = "us-east-1"
  #   dynamodb_table = "terraform-locks"
  #   encrypt        = true
  # }
}

provider "aws" {
  region = var.region

  # Every resource gets these tags, which makes cost reports and cleanup easy.
  default_tags {
    tags = {
      Project     = "cs-projects-iac"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
