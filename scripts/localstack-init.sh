#!/usr/bin/env bash
set -euo pipefail

echo "[localstack-init] Bootstrapping CostGuard local AWS resources..."

# Create KMS key and alias for encrypting customer Role ARNs and External IDs
KEY_ID=$(awslocal kms create-key --description "CostGuard local data encryption key" --query 'KeyMetadata.KeyId' --output text)
if ! awslocal kms list-aliases --query "Aliases[?AliasName=='alias/costguard-data-key']" --output text | grep -q "costguard-data-key"; then
  awslocal kms create-alias --alias-name alias/costguard-data-key --target-key-id "$KEY_ID"
fi

# Create S3 bucket for hosting the CloudFormation onboarding template
awslocal s3 mb s3://costguard-cfn-templates || true
if [ -f /opt/costguard/costguard-onboarding.yaml ]; then
  awslocal s3 cp /opt/costguard/costguard-onboarding.yaml s3://costguard-cfn-templates/costguard-onboarding.yaml
fi

# Create SQS queues + DLQs with RedrivePolicy
SCAN_DLQ_URL=$(awslocal sqs create-queue --queue-name costguard-scan-dlq --query 'QueueUrl' --output text)
SCAN_DLQ_ARN=$(awslocal sqs get-queue-attributes --queue-url "$SCAN_DLQ_URL" --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)
awslocal sqs create-queue --queue-name costguard-scan-jobs --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${SCAN_DLQ_ARN}\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}" || true

REM_DLQ_URL=$(awslocal sqs create-queue --queue-name costguard-remediation-dlq --query 'QueueUrl' --output text)
REM_DLQ_ARN=$(awslocal sqs get-queue-attributes --queue-url "$REM_DLQ_URL" --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)
awslocal sqs create-queue --queue-name costguard-remediation-jobs --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${REM_DLQ_ARN}\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}" || true

ATTR_DLQ_URL=$(awslocal sqs create-queue --queue-name costguard-attribution-dlq --query 'QueueUrl' --output text)
ATTR_DLQ_ARN=$(awslocal sqs get-queue-attributes --queue-url "$ATTR_DLQ_URL" --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)
awslocal sqs create-queue --queue-name costguard-attribution-jobs --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${ATTR_DLQ_ARN}\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}" || true

echo "[localstack-init] Bootstrap complete."
