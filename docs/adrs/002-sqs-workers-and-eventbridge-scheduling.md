# ADR 002: SQS Workers & EventBridge Scheduler for Async Execution

## Status
Accepted

## Context
Multi-region AWS scans across 9+ services can take several seconds to minutes depending on account size and API throttling. Running scans inside HTTP request handlers risks gateway timeouts and blocks API workers.

## Decision
Decouple API/scheduling from execution using two SQS queues (`costguard-scan-jobs`, `costguard-remediation-jobs`), each backed by a Dead-Letter Queue (`maxReceiveCount = 3`), consumed by stateless worker containers (`scan_worker`, `remediation_worker`). Scheduled scans use AWS EventBridge Scheduler targeting SQS in production, with a local DB due-schedule dispatcher for Docker/LocalStack dev.

## Consequences
- Smooth horizontal scaling of workers based on queue depth.
- Automatic retries and DLQ isolation for transient failures or poisoned jobs.
