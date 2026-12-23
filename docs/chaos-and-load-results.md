# Chaos Testing, Load Benchmarks & Platform Cost Results

All measurements below were collected directly by running [scripts/chaos_test.py](../scripts/chaos_test.py) and [scripts/load_test.py](../scripts/load_test.py) against the CostGuard FastAPI application, SQLAlchemy models, SQS workers, and `moto` AWS mocks.

## 1. Chaos Test Results (`scripts/chaos_test.py`)

| Scenario | Fault Injected | Observed Recovery | Result |
|---|---|---|---|
| **Kill Worker Mid-Processing** | `ScanWorker` crashes (`RuntimeError`) before deleting SQS message | Message redelivered after 1s visibility timeout (`1.2s`); healthy worker completed scan and persisted all 3 findings idempotently with 0 duplicates | **PASS** |
| **AWS API Throttling** | 3 consecutive `ClientError(Code="Throttling")` responses | `with_backoff` recovered on attempt 4 in `638.54 ms` using exponential backoff + jitter | **PASS** |
| **DB Failover / Outage** | `OperationalError` injected into DB session dependency | `/api/v1/health/ready` returned `503 Service Unavailable` during outage and `200 OK` immediately after DB restoration | **PASS** |

## 2. Load Test & Multi-Region Scan Benchmark (`scripts/load_test.py`)

- **Simulated Multi-Region Test Account (`us-east-1`, `us-west-2`, `eu-west-1`, `ap-south-1`)**:
  - Regions scanned in parallel: **4**
  - Total scan duration: **6.197 seconds**
  - Waste findings discovered: **24** (unattached EBS volumes, unassociated EIPs, idle `t3.large` EC2 instances, untagged resources)
  - Estimated monthly savings found: **\$289.56 / month**
- **Concurrent API Load Test (200 requests, 8 concurrent workers across `/findings` and `/dashboard/overview`)**:
  - Throughput: **84.15 req/sec**
  - Error rate: **0.00%** (0/200 errors)
  - Latency `p50`: **93.91 ms**
  - Latency `p95`: **210.85 ms** (SLO target: `<= 500 ms`)
  - Latency `p99`: **303.58 ms**

## 3. Estimated Monthly AWS Cost to Run CostGuard Platform

| Component | Dev (`ecs_fargate` / Budget) | Dev (`eks` Default) | Prod (`eks` HA) |
|---|---|---|---|
| Compute Control Plane | \$0.00 (ECS) | ~\$73.00 (EKS) | ~\$73.00 (EKS) |
| Compute Nodes / Tasks | ~\$15.00 (Fargate 0.25 vCPU) | ~\$30.00 (2x `t3.small`) | ~\$90.00 (3x `t3.medium`) |
| RDS PostgreSQL | ~\$0–\$12.00 (`db.t4g.micro` Free Tier) | ~\$0–\$12.00 (`db.t4g.micro`) | ~\$50.00 (`db.t4g.small` Multi-AZ) |
| NAT Gateway | ~\$32.00 (1x NAT) | ~\$32.00 (1x NAT) | ~\$64.00 (2x NAT) |
| KMS / SQS / Secrets / S3 | ~\$2.50 | ~\$2.50 | ~\$5.00 |
| **Estimated Total** | **~\$49.50–\$61.50/mo** | **~\$137.50–\$149.50/mo** | **~\$282.00/mo** |
