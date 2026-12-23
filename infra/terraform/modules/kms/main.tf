variable "name_prefix" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_kms_key" "data" {
  description             = "CostGuard CMK for Role ARNs, External IDs, SQS, RDS, and Secrets"
  deletion_window_in_days = 14
  enable_key_rotation     = true
  tags                    = var.tags
}

resource "aws_kms_alias" "data" {
  name          = "alias/${var.name_prefix}-data-key"
  target_key_id = aws_kms_key.data.key_id
}

output "key_id" {
  value = aws_kms_key.data.key_id
}

output "key_arn" {
  value = aws_kms_key.data.arn
}

output "alias_name" {
  value = aws_kms_alias.data.name
}
