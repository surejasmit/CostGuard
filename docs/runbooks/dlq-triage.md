# Runbook: SQS Dead-Letter Queue (DLQ) Triage

## Trigger
CloudWatch Alarm `costguard-<env>-scan-dlq-messages` or `costguard-<env>-remediation-dlq-messages` fires (`ApproximateNumberOfMessagesVisible > 0`).

## Diagnosis
1. Inspect messages on the DLQ without deleting them:
   ```bash
   aws sqs receive-message --queue-url <DLQ_URL> --max-number-of-messages 5
   ```
2. Correlate `scan_job_id` or `remediation_job_id` against worker logs in Grafana/Loki (`{app="costguard-scan-worker"}` or `{app="costguard-remediation-worker"}`).
3. Check `/api/v1/scans/{id}` or `/api/v1/remediations/{id}` for `error_message`.

## Resolution
- **Transient AWS outage / expired role**: Fix customer role or wait for AWS recovery, then redrive messages back to the source queue using AWS SQS StartMessageMoveTask:
  ```bash
  aws sqs start-message-move-task --source-arn <DLQ_ARN> --destination-arn <SOURCE_QUEUE_ARN>
  ```
- **Poisoned / deleted DB row**: Purge the single invalid message after recording the `audit_logs` reference.
