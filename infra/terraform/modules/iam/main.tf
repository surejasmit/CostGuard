variable "name_prefix" {
  type = string
}

variable "namespace" {
  type    = string
  default = "costguard"
}

variable "oidc_provider_arn" {
  type    = string
  default = ""
}

variable "oidc_issuer_url" {
  type    = string
  default = ""
}

variable "kms_key_arn" {
  type = string
}

variable "secret_arn" {
  type = string
}

variable "scan_queue_arn" {
  type = string
}

variable "remediation_queue_arn" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

locals {
  enable_irsa = var.oidc_provider_arn != "" && var.oidc_issuer_url != ""
}

# IRSA Role for CostGuard API Pod
resource "aws_iam_role" "api_irsa" {
  count = local.enable_irsa ? 1 : 0
  name  = "${var.name_prefix}-api-irsa"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = var.oidc_provider_arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${var.oidc_issuer_url}:aud" = "sts.amazonaws.com"
          "${var.oidc_issuer_url}:sub" = "system:serviceaccount:${var.namespace}:costguard-api"
        }
      }
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "api_policy" {
  count = local.enable_irsa ? 1 : 0
  name  = "${var.name_prefix}-api-least-priv"
  role  = aws_iam_role.api_irsa[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "KmsDataKey"
        Effect   = "Allow"
        Action   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"]
        Resource = var.kms_key_arn
      },
      {
        Sid      = "ReadAppSecret"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.secret_arn
      },
      {
        Sid      = "EnqueueSqsJobs"
        Effect   = "Allow"
        Action   = ["sqs:SendMessage", "sqs:GetQueueAttributes"]
        Resource = [var.scan_queue_arn, var.remediation_queue_arn]
      },
      {
        Sid      = "SendSesNotifications"
        Effect   = "Allow"
        Action   = ["ses:SendEmail", "ses:SendRawEmail"]
        Resource = "*"
      },
      {
        Sid      = "ManageEventBridgeSchedules"
        Effect   = "Allow"
        Action   = ["scheduler:CreateSchedule", "scheduler:UpdateSchedule", "scheduler:DeleteSchedule", "scheduler:GetSchedule"]
        Resource = "*"
      },
      {
        Sid      = "AssumeCustomerRolesWithExternalId"
        Effect   = "Allow"
        Action   = ["sts:AssumeRole"]
        Resource = "arn:aws:iam::*:role/CostGuard*"
        Condition = {
          StringLike = { "sts:ExternalId" = "cg-ext-*" }
        }
      }
    ]
  })
}

# IRSA Role for CostGuard Worker Pods
resource "aws_iam_role" "worker_irsa" {
  count = local.enable_irsa ? 1 : 0
  name  = "${var.name_prefix}-worker-irsa"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = var.oidc_provider_arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${var.oidc_issuer_url}:aud" = "sts.amazonaws.com"
          "${var.oidc_issuer_url}:sub" = "system:serviceaccount:${var.namespace}:costguard-worker"
        }
      }
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "worker_policy" {
  count = local.enable_irsa ? 1 : 0
  name  = "${var.name_prefix}-worker-least-priv"
  role  = aws_iam_role.worker_irsa[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "KmsDecrypt"
        Effect   = "Allow"
        Action   = ["kms:Decrypt"]
        Resource = var.kms_key_arn
      },
      {
        Sid      = "ReadAppSecret"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.secret_arn
      },
      {
        Sid      = "ConsumeSqsQueues"
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility", "sqs:GetQueueAttributes", "sqs:SendMessage"]
        Resource = [var.scan_queue_arn, var.remediation_queue_arn]
      },
      {
        Sid      = "SendSesNotifications"
        Effect   = "Allow"
        Action   = ["ses:SendEmail"]
        Resource = "*"
      },
      {
        Sid      = "PriceListLookup"
        Effect   = "Allow"
        Action   = ["pricing:GetProducts"]
        Resource = "*"
      },
      {
        Sid      = "AssumeCustomerRolesWithExternalId"
        Effect   = "Allow"
        Action   = ["sts:AssumeRole"]
        Resource = "arn:aws:iam::*:role/CostGuard*"
        Condition = {
          StringLike = { "sts:ExternalId" = "cg-ext-*" }
        }
      }
    ]
  })
}

# EventBridge Scheduler Execution Role -> SQS
resource "aws_iam_role" "eventbridge_scheduler" {
  name = "${var.name_prefix}-eb-scheduler-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "eventbridge_sqs" {
  name = "${var.name_prefix}-eb-sqs"
  role = aws_iam_role.eventbridge_scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage"]
      Resource = var.scan_queue_arn
    }]
  })
}

output "api_role_arn" {
  value = local.enable_irsa ? aws_iam_role.api_irsa[0].arn : ""
}

output "worker_role_arn" {
  value = local.enable_irsa ? aws_iam_role.worker_irsa[0].arn : ""
}

output "eventbridge_role_arn" {
  value = aws_iam_role.eventbridge_scheduler.arn
}
