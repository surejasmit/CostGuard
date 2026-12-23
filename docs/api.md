# CostGuard API Reference (`/api/v1`)

Interactive OpenAPI/Swagger UI is available in local/dev mode at `GET /docs`.

| Group | Endpoint | Role | Description |
|---|---|---|---|
| **Health** | `GET /health/live`, `GET /health/ready` | Public | Liveness & DB readiness probes |
| **Auth** | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | Public / Auth | Argon2 + rotating JWT access/refresh tokens |
| **Users** | `GET /users`, `POST /users`, `PATCH /users/{id}/role` | Owner / Admin | Org user & RBAC management |
| **Accounts** | `POST /accounts/onboarding`, `POST /accounts/{id}/connect`, `POST /accounts/{id}/verify`, `GET /accounts`, `DELETE /accounts/{id}` | Admin+ / Viewer+ | Encrypted Role ARN + External ID onboarding & STS verification |
| **Scans** | `POST /scans`, `GET /scans`, `GET /scans/{id}` | Admin+ / Viewer+ | Manual/async SQS scans & scan history |
| **Findings** | `GET /findings`, `GET /findings/summary`, `GET /findings/{id}`, `PATCH /findings/{id}/status`, `PATCH /findings/bulk-status` | Viewer+ / Admin+ | Filterable findings, breakdowns, ignore/reopen, bulk status |
| **Dashboard** | `GET /dashboard/overview` | Viewer+ | KPIs, realized savings, trends, breakdowns |
| **Cost Attribution** | `GET /accounts/{id}/owners`, `GET /accounts/{id}/owners/{owner}/resources`, `GET /accounts/{id}/attribution/summary`, `GET/PUT /accounts/{id}/attribution/settings`, `GET/POST/PUT/DELETE /accounts/{id}/owner-mappings`, `POST /accounts/{id}/attribution/refresh`, `POST /accounts/{id}/attribution/send-digest` | Viewer+ / Admin+ | Per-owner cost & waste, CloudTrail/Athena/Cost Explorer reconciliation, digests (see [cost-attribution.md](cost-attribution.md)) |
| **Schedules** | `POST /schedules`, `GET /schedules`, `PATCH /schedules/{id}`, `DELETE /schedules/{id}` | Admin+ / Viewer+ | Daily/weekly EventBridge + SQS schedules |
| **Policies** | `GET /policies`, `PUT /policies/{action_type}` | Viewer+ / Admin+ | `OFF/NOTIFY/APPROVAL/AUTO` + guardrails |
| **Remediations** | `POST /remediations/dry-run`, `POST /remediations/evaluate`, `POST /remediations/findings/{id}/request`, `POST /remediations/{id}/approve`, `POST /remediations/{id}/reject`, `POST /remediations/{id}/rollback`, `GET /remediations` | Admin+ / Viewer+ | Guarded execution, approvals, and rollback |
| **Notifications** | `GET /notifications`, `POST /notifications`, `PATCH /notifications/{id}`, `POST /notifications/{id}/test`, `DELETE /notifications/{id}` | Admin+ / Viewer+ | Slack webhooks + AWS SES email channels |
| **Audit Logs** | `GET /audit-logs` | Viewer+ | Immutable audit trail |
| **Metrics** | `GET /metrics` | Internal | Prometheus exposition format |
