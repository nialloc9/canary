provider "aws" {
  region = var.aws_region
}

# Add infrastructure here. Reusable modules live in ./modules, e.g.:
#
# module "landing_zone" {
#   source       = "./modules/aws-snowflake/aws/landing-zone"
#   name         = "landing"
#   project_name = "analytics"
#   env          = "dev"
# }
