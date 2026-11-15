# Partial configuration: bucket and region are passed by CI via -backend-config.
# Locking uses S3-native lockfiles (requires Terraform >= 1.10), so no DynamoDB table.
terraform {
  required_version = ">= 1.10"

  backend "s3" {
    key          = "cloud/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
