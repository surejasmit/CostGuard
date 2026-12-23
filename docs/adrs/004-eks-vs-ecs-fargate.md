# ADR 004: EKS with ArgoCD/Rollouts vs ECS Fargate Option

## Status
Accepted

## Context
The target production platform uses EKS + Helm + ArgoCD + Argo Rollouts + Kyverno for GitOps, canary delivery, and admission security. However, EKS carries a fixed ~$73/month control plane fee which can be significant for early-stage/dev environments.

## Decision
Support EKS as the default `compute_platform = "eks"` in Terraform (`infra/terraform/envs/{dev,prod}`), while providing a first-class `compute_platform = "ecs_fargate"` module (`infra/terraform/modules/ecs_fargate`) that runs the exact same container images on serverless Fargate tasks behind an ALB.

## Consequences
- Full GitOps + Kyverno + Canary Rollout capabilities in EKS production.
- Teams wanting minimal fixed cost in dev/sandbox can switch `compute_platform = "ecs_fargate"` to eliminate the EKS control plane cost.
