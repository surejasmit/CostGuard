variable "name_prefix" {
  type = string
}

variable "scan_dlq_name" {
  type = string
}

variable "remediation_dlq_name" {
  type = string
}

variable "rds_instance_id" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_sns_topic" "alerts" {
  name = "${var.name_prefix}-platform-alerts"
  tags = var.tags
}

resource "aws_cloudwatch_metric_alarm" "scan_dlq_non_empty" {
  alarm_name          = "${var.name_prefix}-scan-dlq-messages"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "Alert when scan jobs land in DLQ"
  dimensions          = { QueueName = var.scan_dlq_name }
  alarm_actions       = [aws_sns_topic.alerts.arn]
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "remediation_dlq_non_empty" {
  alarm_name          = "${var.name_prefix}-remediation-dlq-messages"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "Alert when remediation jobs land in DLQ"
  dimensions          = { QueueName = var.remediation_dlq_name }
  alarm_actions       = [aws_sns_topic.alerts.arn]
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "rds_high_cpu" {
  alarm_name          = "${var.name_prefix}-rds-cpu-high"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "CPUUtilization"
  namespace           = "AWS/RDS"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  alarm_description   = "RDS CPU above 80% for 15 minutes"
  dimensions          = { DBInstanceIdentifier = var.rds_instance_id }
  alarm_actions       = [aws_sns_topic.alerts.arn]
  tags                = var.tags
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
