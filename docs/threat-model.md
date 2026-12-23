# CostGuard Threat Model (STRIDE-lite)

## Scope & Trust Boundaries
1. **Customer Browser ↔ CostGuard API**: Public HTTPS boundary; JWT access/refresh tokens, RBAC (`owner`, `admin`, `viewer`).
2. **CostGuard Control Plane ↔ PostgreSQL / KMS / SQS**: Private VPC subnets, IRSA-scoped IAM permissions, TLS & KMS encryption at rest.
3. **CostGuard Workers ↔ Customer AWS Accounts**: Cross-account STS `AssumeRole` boundary across tenant trust boundaries.

## Key Risks & Mitigations

| Category | Threat | Impact | Mitigation in CostGuard |
|---|---|---|---|
| **Spoofing / Confused Deputy** | Attacker registers Victim's `CostGuardScanRole` ARN in Attacker's CostGuard org to read Victim's AWS metadata. | Unauthorized inventory/cost data disclosure across tenants. | Unique high-entropy `ExternalId` (`cg-ext-...`) generated per onboarding session, required in IAM trust policy `Condition: StringEquals: sts:ExternalId`, and never exposed after onboarding. |
| **Tampering** | Swapping KMS-encrypted `role_arn_encrypted` or `external_id_encrypted` blobs between org rows in DB. | Cross-tenant role assumption. | All KMS `Encrypt`/`Decrypt` calls pass `EncryptionContext={"org_id": ..., "account_id": ...}` so ciphertext from Org A fails KMS decryption under Org B. |
| **Repudiation** | Admin approves/triggers destructive remediation or disables guardrails without traceability. | Loss of accountability & compliance audit gaps. | Append-only `audit_logs` table records every onboarding, scan, policy change, evaluation, approval, execution, and rollback with actor, timestamp, target, and JSON details. |
| **Information Disclosure** | Leakage of short-lived STS credentials, JWTs, or Slack webhooks in logs or DB dumps. | Temporary AWS account access or webhook abuse. | Log redaction filter (`core/logging.py`), STS credentials held only in memory for 900s, KMS encryption on ARNs/ExternalIds/webhooks, SHA-256 hashed refresh tokens with family-revocation on reuse. |
| **Denial of Service** | Credential stuffing on `/auth/login`, or runaway auto-remediation deleting too many resources. | Service degradation or customer outage. | SlowAPI per-IP rate limiting, EKS HPA, SQS DLQs, and mandatory `PolicyEngine` blast-radius caps (`max_actions_per_run`, `max_savings_per_run_usd`). |
| **Elevation of Privilege / Platform Compromise** | What happens if CostGuard's API or Worker pods are compromised? | Attacker gains EKS pod IAM permissions. | 1. **Scan role is strictly read-only** (explicit `Deny` on `s3:GetObject`, `secretsmanager:GetSecretValue`, `kms:Decrypt`, `ssm:GetParameter*`).<br>2. **Remediation role is optional** and scoped with `aws:ResourceTag/costguard:ignore != true` explicit deny.<br>3. **IRSA least privilege**: pods can only assume `arn:aws:iam::*:role/CostGuard*` with `sts:ExternalId` matching `cg-ext-*`.<br>4. Non-root read-only containers enforced by Kyverno admission policies + Cosign verification. |
