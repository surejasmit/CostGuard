#!/usr/bin/env bash
set -euo pipefail

API_URL="${COSTGUARD_API_URL:-http://localhost:8000/api/v1}"
EMAIL="${DEMO_EMAIL:-demo-owner@costguard.local}"
PASS="${DEMO_PASSWORD:-DemoStrongPass123!}"

echo "1. Registering demo org..."
TOKEN=$(curl -sS -X POST "${API_URL}/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"${EMAIL}\",\"password\":\"${PASS}\",\"full_name\":\"Demo Lead\",\"organization_name\":\"Demo FinOps\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

echo "2. Initiating AWS account onboarding..."
ONBOARD=$(curl -sS -X POST "${API_URL}/accounts/onboarding" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"name":"Demo Sandbox","enable_remediation":true}')
echo "$ONBOARD" | python3 -m json.tool

echo "3. Check dashboard overview..."
curl -sS "${API_URL}/dashboard/overview" \
  -H "Authorization: Bearer ${TOKEN}" | python3 -m json.tool

echo "Demo bootstrap complete. Open http://localhost:5173 to inspect the UI."
