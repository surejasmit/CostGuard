# Production stack uses the exact same module topology with prod defaults in terraform.tfvars.
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }

  backend "s3" {}
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.common_tags
  }
}

locals {
  name_prefix = "costguard-${var.environment}"
  common_tags = {
    Project     = "CostGuard"
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

module "vpc" {
  source             = "../../modules/vpc"
  name_prefix        = local.name_prefix
  vpc_cidr           = var.vpc_cidr
  azs                = var.azs
  single_nat_gateway = var.single_nat_gateway
  tags               = local.common_tags
}

module "kms" {
  source      = "../../modules/kms"
  name_prefix = local.name_prefix
  tags        = local.common_tags
}

module "ecr" {
  source = "../../modules/ecr"
  tags   = local.common_tags
}

module "s3_cfn" {
  source            = "../../modules/s3"
  bucket_name       = var.cfn_bucket_name
  cfn_template_path = "${path.module}/../../../cloudformation/costguard-onboarding.yaml"
  tags              = local.common_tags
}

module "sqs" {
  source      = "../../modules/sqs"
  name_prefix = local.name_prefix
  kms_key_id  = module.kms.key_id
  tags        = local.common_tags
}

module "rds" {
  source              = "../../modules/rds"
  name_prefix         = local.name_prefix
  vpc_id              = module.vpc.vpc_id
  private_subnet_ids  = module.vpc.private_subnet_ids
  allowed_cidr_blocks = [var.vpc_cidr]
  kms_key_arn         = module.kms.key_arn
  instance_class      = var.rds_instance_class
  multi_az            = var.rds_multi_az
  deletion_protection = var.rds_deletion_protection
  tags                = local.common_tags
}

module "secrets" {
  source       = "../../modules/secrets"
  name_prefix  = local.name_prefix
  kms_key_arn  = module.kms.key_arn
  database_url = module.rds.database_url
  tags         = local.common_tags
}

module "eks" {
  count               = var.compute_platform == "eks" ? 1 : 0
  source              = "../../modules/eks"
  name_prefix         = local.name_prefix
  vpc_id              = module.vpc.vpc_id
  private_subnet_ids  = module.vpc.private_subnet_ids
  node_instance_types = var.eks_node_instance_types
  desired_nodes       = var.eks_desired_nodes
  min_nodes           = var.eks_min_nodes
  max_nodes           = var.eks_max_nodes
  tags                = local.common_tags
}

module "iam" {
  source                = "../../modules/iam"
  name_prefix           = local.name_prefix
  oidc_provider_arn     = var.compute_platform == "eks" ? module.eks[0].oidc_provider_arn : ""
  oidc_issuer_url       = var.compute_platform == "eks" ? module.eks[0].oidc_issuer_url : ""
  kms_key_arn           = module.kms.key_arn
  secret_arn            = module.secrets.secret_arn
  scan_queue_arn        = module.sqs.scan_queue_arn
  remediation_queue_arn = module.sqs.remediation_queue_arn
  tags                  = local.common_tags
}

module "ecs_fargate" {
  count                 = var.compute_platform == "ecs_fargate" ? 1 : 0
  source                = "../../modules/ecs_fargate"
  name_prefix           = local.name_prefix
  vpc_id                = module.vpc.vpc_id
  public_subnet_ids     = module.vpc.public_subnet_ids
  private_subnet_ids    = module.vpc.private_subnet_ids
  api_image             = "${module.ecr.repository_urls["costguard-api"]}:latest"
  frontend_image        = "${module.ecr.repository_urls["costguard-frontend"]}:latest"
  secret_arn            = module.secrets.secret_arn
  kms_key_arn           = module.kms.key_arn
  scan_queue_url        = module.sqs.scan_queue_url
  remediation_queue_url = module.sqs.remediation_queue_url
  tags                  = local.common_tags
}

module "route53_acm" {
  source         = "../../modules/route53_acm"
  domain_name    = var.domain_name
  hosted_zone_id = var.hosted_zone_id
  tags           = local.common_tags
}

module "monitoring" {
  source               = "../../modules/monitoring"
  name_prefix          = local.name_prefix
  scan_dlq_name        = module.sqs.scan_dlq_name
  remediation_dlq_name = module.sqs.remediation_dlq_name
  rds_instance_id      = module.rds.db_instance_id
  tags                 = local.common_tags
}
