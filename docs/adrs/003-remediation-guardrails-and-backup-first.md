# ADR 003: Mandatory Guardrails & Snapshot-Before-Delete Remediation

## Status
Accepted

## Context
Automated cloud cost remediation carries real operational risk if a volume, instance, or load balancer is misclassified or temporarily idle.

## Decision
Enforce defense-in-depth guardrails in both the `PolicyEngine` and individual `BaseRemediator` plugins:
1. Default mode is `NOTIFY` (not `AUTO`).
2. Medium and high risk findings require `APPROVAL` unless explicitly overridden.
3. Grace period (`grace_period_days = 7` and `min_consecutive_scans = 2`) prevents acting on transient spikes.
4. `costguard:ignore=true` tag exclusion is checked both during policy evaluation and live in AWS immediately before mutation.
5. Destructive EBS deletions always create an EBS snapshot first and persist `backup_ref` for API-driven rollback.
6. Per-run blast-radius caps bound maximum actions and USD impact.

## Consequences
- Slightly slower time-to-auto-remediate (7-day grace window), trading speed for production safety.
