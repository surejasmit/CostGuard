variable "name_prefix" {
  type = string
}

variable "kms_key_id" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_sqs_queue" "scan_dlq" {
  name                      = "${var.name_prefix}-scan-dlq"
  kms_master_key_id         = var.kms_key_id
  message_retention_seconds = 1209600
  tags                      = var.tags
}

resource "aws_sqs_queue" "scan_jobs" {
  name                       = "${var.name_prefix}-scan-jobs"
  kms_master_key_id          = var.kms_key_id
  visibility_timeout_seconds = 300
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.scan_dlq.arn
    maxReceiveCount     = 3
  })
  tags = var.tags
}

resource "aws_sqs_queue" "remediation_dlq" {
  name                      = "${var.name_prefix}-remediation-dlq"
  kms_master_key_id         = var.kms_key_id
  message_retention_seconds = 1209600
  tags                      = var.tags
}

resource "aws_sqs_queue" "remediation_jobs" {
  name                       = "${var.name_prefix}-remediation-jobs"
  kms_master_key_id          = var.kms_key_id
  visibility_timeout_seconds = 300
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.remediation_dlq.arn
    maxReceiveCount     = 3
  })
  tags = var.tags
}

resource "aws_sqs_queue" "attribution_dlq" {
  name                      = "${var.name_prefix}-attribution-dlq"
  kms_master_key_id         = var.kms_key_id
  message_retention_seconds = 1209600
  tags                      = var.tags
}

resource "aws_sqs_queue" "attribution_jobs" {
  name                       = "${var.name_prefix}-attribution-jobs"
  kms_master_key_id          = var.kms_key_id
  visibility_timeout_seconds = 600
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.attribution_dlq.arn
    maxReceiveCount     = 3
  })
  tags = var.tags
}

output "scan_queue_url" {
  value = aws_sqs_queue.scan_jobs.url
}

output "scan_queue_arn" {
  value = aws_sqs_queue.scan_jobs.arn
}

output "scan_dlq_name" {
  value = aws_sqs_queue.scan_dlq.name
}

output "remediation_queue_url" {
  value = aws_sqs_queue.remediation_jobs.url
}

output "remediation_queue_arn" {
  value = aws_sqs_queue.remediation_jobs.arn
}

output "remediation_dlq_name" {
  value = aws_sqs_queue.remediation_dlq.name
}

output "attribution_queue_url" {
  value = aws_sqs_queue.attribution_jobs.url
}

output "attribution_queue_arn" {
  value = aws_sqs_queue.attribution_jobs.arn
}

output "attribution_dlq_name" {
  value = aws_sqs_queue.attribution_dlq.name
}
