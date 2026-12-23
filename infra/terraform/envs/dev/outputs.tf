output "eks_cluster_name" {
  value = var.compute_platform == "eks" ? module.eks[0].cluster_name : ""
}

output "api_irsa_role_arn" {
  value = module.iam.api_role_arn
}

output "worker_irsa_role_arn" {
  value = module.iam.worker_role_arn
}

output "ecr_repositories" {
  value = module.ecr.repository_urls
}

output "cfn_template_url" {
  value = module.s3_cfn.template_url
}

output "scan_queue_url" {
  value = module.sqs.scan_queue_url
}

output "remediation_queue_url" {
  value = module.sqs.remediation_queue_url
}

output "secrets_manager_arn" {
  value = module.secrets.secret_arn
}
