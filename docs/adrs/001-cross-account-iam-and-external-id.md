# ADR 001: Cross-Account IAM Roles with ExternalId vs Access Keys

## Status
Accepted

## Context
CostGuard needs to inspect and optionally remediate resources across customers' AWS accounts. Storing IAM user access keys creates long-lived credential risk and fails enterprise security reviews.

## Decision
Use cross-account IAM Roles provisioned via a customer-deployed CloudFormation template (`infra/cloudformation/costguard-onboarding.yaml`) with:
- Separate `CostGuardScanRole` (read-only) and optional `CostGuardRemediationRole` (scoped write).
- A unique per-account `ExternalId` (`cg-ext-*`) enforced in the IAM trust policy to mitigate confused-deputy attacks.
- Short-lived `sts:AssumeRole` sessions (900s) held strictly in memory.

## Consequences
- Zero long-term AWS customer credentials stored in CostGuard.
- Customers retain full control to revoke access anytime by deleting the CloudFormation stack.
