# CostGuard — AWS Waste Detection & Guarded Auto-Remediation SaaS

CostGuard connects to customer AWS accounts using least-privilege cross-account IAM roles (`ExternalId` protected, zero long-term credentials), scans all enabled regions in parallel across 9+ waste categories, estimates monthly USD savings via the AWS Price List API, and safely automates or gates remediation behind mandatory guardrails.

---

## Architecture

```mermaid
flowchart TB
    User["FinOps / Admin"] -->|HTTPS| Ingress["ALB Ingress"]
    Ingress --> Web["React + Tailwind + Recharts UI"]
    Ingress --> API["FastAPI Service"]
    API -->|TLS| DB["PostgreSQL 16 (RDS)"]
    API -->|Encrypt/Decrypt| KMS["AWS KMS CMK"]
    API --> SQS["SQS Queues + DLQs"]
    EB["EventBridge Scheduler"] --> SQS
    SQS --> SW["Scan Worker"]
    SQS --> RW["Remediation Worker"]
    SW -->|AssumeRole + ExternalId| ScanRole["Customer CostGuardScanRole (Read-Only)"]
    RW -->|AssumeRole + ExternalId| RemRole["Customer CostGuardRemediationRole (Scoped)"]
    SW -->|GetProducts| Price["AWS Price List API"]
    API -->|Alerts| Notify["Slack Webhooks + AWS SES"]
    API -->|/metrics| Obs["Prometheus + Grafana + Loki + OTel"]
```

For the full sequence data-flow diagram and STRIDE-lite threat model (including confused-deputy and platform-compromise analysis), see [docs/architecture.md](docs/architecture.md) and [docs/threat-model.md](docs/threat-model.md).

---

## Key Capabilities

- **Zero-Credential Onboarding**: One-click CloudFormation Launch Stack (`infra/cloudformation/costguard-onboarding.yaml`) creating `CostGuardScanRole` and optional `CostGuardRemediationRole` with unique KMS-encrypted `ExternalId`.
- **Modular Waste Scanners** (multi-region parallel + adaptive exponential backoff):
  1. Unattached EBS volumes
  2. Idle/underutilized EC2 instances (14d CloudWatch CPU < 5% & low network) + rightsizing suggestions
  3. Unassociated Elastic IPs
  4. Old/orphaned EBS snapshots & unused AMIs
  5. Idle ALB/NLB load balancers
  6. Underutilized RDS instances & stopped-but-billing resources (RDS + long-stopped EC2 EBS)
  7. S3 buckets missing lifecycle rules & stale incomplete multipart uploads
  8. Low-traffic NAT Gateways
  9. Untagged resources governance report
- **Guarded Remediation Engine**: `OFF / NOTIFY / APPROVAL / AUTO` modes per action, dry-run preview, mandatory pre-delete EBS snapshot/backup capture, 7-day / N-scan grace period, `costguard:ignore=true` tag & resource-ID allowlists, risk-level gating, blast-radius caps, idempotency, DLQs, API rollback, and immutable audit log.
- **Full GitOps & Security Pipeline**: Terraform (`dev` & `prod` + optional `ecs_fargate`), Helm, ArgoCD App-of-Apps, Argo Rollouts canary analysis, Kyverno admission + Cosign verification, Trivy, Checkov, gitleaks, pip-audit, npm audit.

---

## Measured Benchmark & Chaos Results

Measured via [scripts/load_test.py](scripts/load_test.py) and [scripts/chaos_test.py](scripts/chaos_test.py) (full report in [docs/chaos-and-load-results.md](docs/chaos-and-load-results.md)):

- **Multi-Region Scan (4 regions)**: `6.197s` total scan time, `24` findings discovered, **`$289.56/month`** estimated waste found in simulated test account.
- **API Load (200 concurrent requests, 8 workers)**: `84.15 RPS`, `0%` errors, `p50 = 93.91 ms`, **`p95 = 210.85 ms`** (SLO target: `<= 500 ms`).
- **Chaos Tests**: Worker kill mid-scan redelivered cleanly in `1.2s` (0 lost/duplicate findings); AWS `Throttling` recovered in 4 attempts (`638.54 ms`); DB outage returned `503` on `/health/ready` and recovered to `200`.
- **Platform Running Cost**: `~$49.50–$61.50/mo` on `ecs_fargate` dev (`db.t4g.micro`), `~$137.50–$149.50/mo` on `eks` dev, `~$282/mo` on `eks` prod HA.

---

## Quick Start (Local Docker Compose)

```bash
# Start Postgres, LocalStack (KMS/STS/IAM/S3/SQS), API, Scan Worker, Remediation Worker, Frontend
docker compose up -d --build

# Frontend UI: http://localhost:5173
# FastAPI Swagger UI: http://localhost:8000/docs
# Prometheus metrics: http://localhost:8000/metrics
```

## Documentation Index

- [Architecture & Data Flow](docs/architecture.md)
- [STRIDE-lite Threat Model](docs/threat-model.md)
- [API Reference](docs/api.md)
- [Chaos & Load Results](docs/chaos-and-load-results.md)
- ADRs: [001 Cross-Account IAM](docs/adrs/001-cross-account-iam-and-external-id.md), [002 SQS & EventBridge](docs/adrs/002-sqs-workers-and-eventbridge-scheduling.md), [003 Guardrails](docs/adrs/003-remediation-guardrails-and-backup-first.md), [004 EKS vs Fargate](docs/adrs/004-eks-vs-ecs-fargate.md)
- Runbooks: [DLQ Triage](docs/runbooks/dlq-triage.md), [AssumeRole Failures](docs/runbooks/assume-role-failures.md), [DB Failover & Rollback](docs/runbooks/db-failover-and-rollback.md)
