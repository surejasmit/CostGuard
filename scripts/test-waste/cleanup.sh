#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
echo "[cleanup] Destroying CostGuard test-waste resources..."
terraform destroy -auto-approve
echo "[cleanup] Done."
