import type { Finding } from "../types/api";

export const SUPPORTED_REMEDIATION_ACTIONS = new Set([
  "delete_volume",
  "stop_instance",
  "release_eip",
  "delete_snapshot",
  "delete_load_balancer",
  "add_s3_lifecycle",
  "abort_multipart_uploads",
]);

export function formatPlainIssue(f: Finding): string {
  const ev = f.evidence || {};
  switch (f.resource_type) {
    case "ebs_volume": {
      const gb = ev.size_gb ? `${ev.size_gb} GB ` : "";
      const vtype = ev.volume_type ? `${ev.volume_type} ` : "";
      const days = ev.days_unattached ? ` (${ev.days_unattached}d)` : "";
      return `Unattached ${gb}${vtype}volume${days}`;
    }
    case "ec2_instance": {
      const itype = ev.instance_type ? `${ev.instance_type} ` : "EC2 instance ";
      const cpu = ev.avg_cpu_14d !== undefined ? `${ev.avg_cpu_14d}% CPU, 14d` : "idle 14d";
      return `Idle ${itype}(${cpu})`;
    }
    case "elastic_ip": {
      const days = ev.days_unassociated ? ` (${ev.days_unassociated}d)` : "";
      return `Unassociated Elastic IP${days}`;
    }
    case "ebs_snapshot": {
      const gb = ev.volume_size_gb ? `${ev.volume_size_gb} GB ` : "";
      const age = ev.age_days ? ` (${ev.age_days}d old)` : "";
      return `Orphaned ${gb}snapshot${age}`;
    }
    case "nat_gateway":
      return "NAT Gateway with < 1 MB traffic (14d)";
    case "load_balancer":
      return "Load balancer with 0 healthy targets";
    case "rds_instance": {
      const cls = ev.db_instance_class ? `${ev.db_instance_class} ` : "RDS instance ";
      return `Underutilized ${cls}database`;
    }
    case "s3_bucket":
      return "Missing S3 lifecycle or stale multipart uploads";
    case "ami": {
      const age = ev.age_days ? ` (${ev.age_days}d old)` : "";
      return `Unused AMI holding snapshot${age}`;
    }
    default:
      return f.reason;
  }
}

export function formatPlainSentence(f: Finding): string {
  const usd = `$${Number(f.estimated_monthly_savings_usd).toFixed(2)}/month`;
  const ev = f.evidence || {};
  switch (f.resource_type) {
    case "ebs_volume": {
      const gb = ev.size_gb ? `${ev.size_gb} GB ` : "";
      const vtype = ev.volume_type ? `${ev.volume_type} ` : "";
      const days = ev.days_unattached ? `for ${ev.days_unattached} days` : "across recent scans";
      return `This ${gb}${vtype}volume in ${f.region} has been unattached ${days} and costs ${usd}.`;
    }
    case "ec2_instance": {
      const itype = ev.instance_type ? `${ev.instance_type} ` : "EC2 ";
      const cpu = ev.avg_cpu_14d !== undefined ? `averaged ${ev.avg_cpu_14d}% CPU` : "stayed idle";
      return `This ${itype}instance in ${f.region} ${cpu} over 14 days and costs ${usd}.`;
    }
    case "elastic_ip": {
      const days = ev.days_unassociated ? `for ${ev.days_unassociated} days` : "with no attached instance";
      return `This public IPv4 address in ${f.region} has been unassociated ${days} and bills ${usd}.`;
    }
    case "ebs_snapshot": {
      const gb = ev.volume_size_gb ? `${ev.volume_size_gb} GB ` : "";
      const age = ev.age_days ? `is ${ev.age_days} days old` : "has no live source volume";
      return `This ${gb}EBS snapshot in ${f.region} ${age} and costs ${usd}.`;
    }
    case "nat_gateway":
      return `This NAT Gateway in ${f.region} passed under 1 MB over 14 days and bills ${usd}.`;
    case "load_balancer":
      return `This load balancer in ${f.region} has 0 healthy targets and costs ${usd}.`;
    case "rds_instance":
      return `This RDS database in ${f.region} shows minimal usage and costs ${usd}.`;
    case "s3_bucket":
      return `This S3 bucket in ${f.region} lacks lifecycle rules or retains incomplete multipart parts (${usd} opportunity).`;
    default:
      return `${f.reason} (estimated ${usd}).`;
  }
}

export function formatConsequenceSummary(f: Finding): string {
  const usd = `$${Number(f.estimated_monthly_savings_usd).toFixed(2)}/mo`;
  switch (f.recommended_action) {
    case "delete_volume":
      return `Creates a backup EBS snapshot first, then deletes ${f.resource_id} to save ${usd}. You can restore the volume from the snapshot with Undo.`;
    case "stop_instance":
      return `Stops ${f.resource_id} (preserving attached EBS disks) to save ${usd} in compute charges. You can restart it anytime with Undo.`;
    case "release_eip":
      return `Releases unassociated Elastic IP ${f.resource_id} to save ${usd}.`;
    case "delete_snapshot":
      return `Permanently deletes orphaned snapshot ${f.resource_id} to save ${usd}.`;
    case "delete_load_balancer":
      return `Deletes idle gateway/load balancer ${f.resource_id} to save ${usd}.`;
    case "add_s3_lifecycle":
      return `Applies a 30-day Intelligent-Tiering lifecycle rule and aborts stale multipart uploads on ${f.resource_id} to save ${usd}.`;
    default:
      return `Advisory finding for ${f.resource_id} (${usd}). Review with the resource owner before modifying.`;
  }
}

export interface PolicyPhrase {
  title: string;
  sentencePrefix: string;
  sentenceSuffix: string;
  riskNote: string;
  isDestructive: boolean;
}

export const POLICY_PHRASES: Record<string, PolicyPhrase> = {
  delete_volume: {
    title: "Unattached EBS volumes",
    sentencePrefix: "delete unattached EBS volumes after they have been idle for",
    sentenceSuffix: "with a snapshot taken first.",
    riskNote: "Takes an EBS snapshot before deleting; recoverable via Undo.",
    isDestructive: true,
  },
  stop_instance: {
    title: "Idle EC2 instances",
    sentencePrefix: "stop EC2 instances under 5% CPU after being idle for",
    sentenceSuffix: "while keeping attached disks intact.",
    riskNote: "Stops running compute; reversible by restarting the instance.",
    isDestructive: false,
  },
  release_eip: {
    title: "Unassociated Elastic IPs",
    sentencePrefix: "release unassociated Elastic IPs after sitting idle for",
    sentenceSuffix: "",
    riskNote: "Frees the IPv4 address back to AWS; low risk if unattached.",
    isDestructive: false,
  },
  delete_snapshot: {
    title: "Orphaned EBS snapshots",
    sentencePrefix: "delete orphaned EBS snapshots after sitting unreferenced for",
    sentenceSuffix: "",
    riskNote: "Permanent deletion once executed. Keep on Notify or Approval unless retention is clear.",
    isDestructive: true,
  },
  delete_load_balancer: {
    title: "Idle load balancers & NAT gateways",
    sentencePrefix: "remove idle load balancers or NAT gateways after",
    sentenceSuffix: "with zero active traffic.",
    riskNote: "Removes routing endpoint; keep on Approval for production VPCs.",
    isDestructive: true,
  },
  add_s3_lifecycle: {
    title: "S3 lifecycle rules",
    sentencePrefix: "add Intelligent-Tiering lifecycle rules after",
    sentenceSuffix: "without affecting object reads.",
    riskNote: "Non-destructive storage class transition rule.",
    isDestructive: false,
  },
  abort_multipart_uploads: {
    title: "Stale S3 multipart uploads",
    sentencePrefix: "abort incomplete S3 multipart uploads older than",
    sentenceSuffix: "",
    riskNote: "Removes only unfinished multipart fragments; live objects are untouched.",
    isDestructive: false,
  },
};
