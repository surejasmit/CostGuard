# CostGuard Architecture & Data Flow

## System Architecture

```mermaid
flowchart TB
    User["Customer FinOps / Admin"] -->|HTTPS| CF["ALB / Ingress TLS"]
    CF --> Web["React + Vite Frontend"]
    CF --> API["FastAPI Service (EKS / Fargate)"]

    API -->|SQLAlchemy / TLS| RDS["PostgreSQL 16 (RDS)"]
    API -->|Encrypt/Decrypt ARNs & ExternalId| KMS["AWS KMS CMK"]
    API -->|Enqueue Scan / Remediation| SQS_S["SQS: costguard-scan-jobs"]
    API -->|Enqueue Remediation| SQS_R["SQS: costguard-remediation-jobs"]
    EB["EventBridge Scheduler"] -->|Cron Trigger| SQS_S

    SQS_S --> SW["Scan Worker Pods"]
    SQS_R --> RW["Remediation Worker Pods"]
    SQS_S -.->|Max 3 retries| DLQ_S["SQS Scan DLQ"]
    SQS_R -.->|Max 3 retries| DLQ_R["SQS Remediation DLQ"]

    SW -->|sts:AssumeRole + ExternalId| CustScan["Customer CostGuardScanRole (Read-Only)"]
    RW -->|sts:AssumeRole + ExternalId| CustRem["Customer CostGuardRemediationRole (Scoped)"]
    SW -->|GetProducts (cached)| Price["AWS Price List API"]
    SW --> RDS
    RW --> RDS

    API -->|Alerts| Slack["Slack Webhooks"]
    API -->|Alerts| SES["AWS SES Email"]

    API -->|/metrics| Prom["Prometheus + SLO Alerts"]
    Prom --> Graf["Grafana Dashboards"]
    API -->|JSON Logs| Loki["Loki"]
```

## Scan & Remediation Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant API as FastAPI API
    participant KMS as AWS KMS
    participant DB as PostgreSQL
    participant SQS as SQS Queues
    participant SW as Scan Worker
    participant AWS as Customer AWS Account
    participant RW as Remediation Worker

    Customer->>API: POST /accounts/onboarding
    API->>KMS: Encrypt generated ExternalId
    API-->>Customer: ExternalId + CFN Launch Stack URL
    Customer->>AWS: Deploy CostGuardScanRole (+ optional RemediationRole)
    Customer->>API: POST /accounts/{id}/connect (Role ARNs)
    API->>AWS: sts:AssumeRole (ExternalId) + GetCallerIdentity
    API->>DB: Store KMS-encrypted Role ARNs + AuditLog

    Customer->>API: POST /scans (or EventBridge cron)
    API->>SQS: Enqueue ScanJob
    SQS->>SW: Poll ScanJob
    SW->>AWS: AssumeRole (900s) -> parallel regional scanners
    SW->>DB: Upsert Findings + increment consecutive_scans
    SW->>Customer: Slack / SES Scan Summary

    API->>API: PolicyEngine evaluates guardrails (mode, tags, risk, grace period, blast radius)
    alt Mode = APPROVAL or Medium/High Risk
        API->>Customer: Alert with ?approve={job_id} link
        Customer->>API: POST /remediations/{job_id}/approve
    end
    API->>SQS: Enqueue RemediationJob
    SQS->>RW: Poll RemediationJob
    RW->>AWS: Assume RemediationRole -> re-check live tags -> snapshot/backup -> act
    RW->>DB: Store backup_ref, mark Finding REMEDIATED, append AuditLog
```
