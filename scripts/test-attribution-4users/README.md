# 4-User Cost Attribution Sandbox Scripts

Creates 4 temporary IAM users (`cg-attr-alice`, `cg-attr-bob`, `cg-attr-carol`, `cg-attr-dave`)
with a mix of tagged and untagged free-tier-friendly AWS resources so both tag-based (high
confidence) and CloudTrail `LookupEvents` (medium confidence) attribution can be verified end to end.

## Security Guarantees

- Ephemeral access keys created for launching resources are used **strictly in memory** and deleted
  immediately inside a `finally` block before `setup_4users.py` exits.
- `manifest.json` (gitignored) stores only created AWS resource IDs and IAM user names — zero
  keys or secrets.

## Usage

```bash
# 1. Provision 4 test users + sandbox resources (~$0.01-$0.05/day if torn down promptly)
python scripts/test-attribution-4users/setup_4users.py --region us-east-1

# 2. Wait 5-15 minutes for CloudTrail LookupEvents indexing on real AWS, then trigger scan/attribution:
# POST /api/v1/scans   ->  worker automatically enqueues attribution
# POST /api/v1/accounts/{account_id}/attribution/refresh

# 3. Verify via GET /api/v1/accounts/{account_id}/owners and /attribution/summary

# 4. Tear down everything cleanly when done
python scripts/test-attribution-4users/teardown_4users.py
```
