import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";
import { existsSync, unlinkSync } from "node:fs";
import { join } from "node:path";

const BUNDLE_OUT = join(process.cwd(), ".tmp-activity-log-test.mjs");

async function loadHelper() {
  await build({
    entryPoints: [join(process.cwd(), "src", "lib", "activityLogFormat.ts")],
    bundle: true,
    platform: "node",
    format: "esm",
    outfile: BUNDLE_OUT,
  });
  return import(`file://${BUNDLE_OUT.replace(/\\/g, "/")}?t=${Date.now()}`);
}

test.after(() => {
  if (existsSync(BUNDLE_OUT)) unlinkSync(BUNDLE_OUT);
});

test("buildActivityLogEvents produces structured EC2/CloudWatch logfmt lines and full resource IDs", async () => {
  const { buildActivityLogEvents, formatUtcLogTimestamp } = await loadHelper();

  assert.equal(
    formatUtcLogTimestamp("2026-12-25T05:10:00Z"),
    "2026-12-25 05:10:00.000 UTC",
  );

  const accountNames = new Map([["acc-1", "prod-core-ap-south"]]);
  const scans = [
    {
      id: "scan-1",
      aws_account_id: "acc-1",
      trigger: "scheduled",
      status: "completed",
      regions_scanned: ["ap-south-1", "us-east-1"],
      findings_count: 6,
      total_monthly_savings_usd: "328.77",
      region_errors: {},
      error_message: null,
      started_at: "2026-12-25T05:09:45Z",
      completed_at: "2026-12-25T05:10:00Z",
      created_at: "2026-12-25T05:09:40Z",
    },
  ];
  const audits = [
    {
      id: "aud-1",
      actor_user_id: "u-001",
      action: "remediation.stop_ec2_instance",
      target_type: "instance",
      target_id: "i-07be41c9d2a3f6e10",
      status: "failed",
      details: { region: "us-east-1", error: "UnauthorizedOperation on ec2:StopInstances" },
      created_at: "2026-12-25T05:12:00Z",
    },
  ];

  const events = buildActivityLogEvents(scans, audits, accountNames);
  assert.equal(events.length, 2);

  // Sorted descending by timestamp -> EC2 audit error comes first
  const [ec2Event, scanEvent] = events;
  assert.equal(ec2Event.level, "ERROR");
  assert.equal(ec2Event.stream, "ec2.remediation");
  assert.equal(ec2Event.isFailure, true);
  assert.match(ec2Event.rawLogLine, /2026-12-25 05:12:00\.000 UTC ERROR \[ec2\.remediation\]/);
  assert.match(ec2Event.rawLogLine, /target=instance:i-07be41c9d2a3f6e10/);
  assert.match(ec2Event.rawLogLine, /region=us-east-1/);

  assert.equal(scanEvent.level, "INFO");
  assert.equal(scanEvent.stream, "aws.scan");
  assert.match(scanEvent.rawLogLine, /duration_s=15\.0/);
  assert.match(scanEvent.rawLogLine, /regions=ap-south-1,us-east-1/);
});
