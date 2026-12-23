# Runbook: RDS Failover & Remediation Rollback

## Part A: RDS Failover / Connectivity Loss
1. `/api/v1/health/ready` returns `503 Service Unavailable` when Postgres cannot execute `SELECT 1`.
2. Kubernetes readiness probe automatically removes unhealthy API pods from ALB target rotation while liveness (`/api/v1/health/live`) stays healthy.
3. In Multi-AZ prod RDS, failover typically completes in 30–60s; SQLAlchemy `pool_pre_ping=True` automatically recycles stale connections once the new primary endpoint resolves.
4. Confirm recovery: `GET /api/v1/health/ready` returns `200 {"status":"ready"}`.

## Part B: Rolling Back an Unintended Remediation
1. Locate the `remediation_job_id` from UI **Findings & Approvals** or `GET /api/v1/remediations`.
2. Trigger rollback:
   ```bash
   curl -X POST https://<host>/api/v1/remediations/<job_id>/rollback \
     -H "Authorization: Bearer <token>"
   ```
3. Supported rollbacks:
   - `delete_volume`: creates a new EBS volume from `backup_ref.snapshot_id` in the original AZ/volume type.
   - `stop_instance`: calls `ec2:StartInstances`.
   - `add_s3_lifecycle`: restores `backup_ref.previous_rules` or deletes the added lifecycle configuration.
