# CostGuard Platform Terraform

## 1. Remote State Bootstrap (one-time)
```bash
cd infra/terraform/bootstrap
terraform init
terraform apply -var="state_bucket_name=<unique-costguard-tfstate-bucket>"
```

## 2. Deploy `dev` or `prod`
Copy `backend.hcl.example` -> `backend.hcl`, update the bucket name, then:
```bash
cd infra/terraform/envs/dev
terraform init -backend-config=backend.hcl
terraform plan
terraform apply
```

## 3. EKS vs ECS Fargate (Budget-Conscious Option)
- Default: `compute_platform = "eks"` (EKS control plane ~$73/mo + worker nodes + RDS).
- Lower-cost alternative: pass `-var="compute_platform=ecs_fargate"` to skip the EKS control plane & managed node group (~$73+/mo savings) and deploy containers onto ECS Fargate behind an ALB.
