export interface AwsServiceCategory {
  readonly category: string;
  readonly services: readonly string[];
}

/**
 * Current AWS product catalog subset displayed in the landing background stream.
 * Verified against AWS's current products list:
 * - Removed: Snowball (End-of-Sale Nov 2025; retiring Dec 31, 2026)
 * - Added: S3 Tables (Storage), Data Transfer Terminal (Migration)
 */
export const AWS_SERVICE_CATEGORIES: readonly AwsServiceCategory[] = [
  {
    category: "Compute",
    services: [
      "EC2",
      "Lambda",
      "Lightsail",
      "Batch",
      "Elastic Beanstalk",
      "EC2 Auto Scaling",
      "Outposts",
      "App Runner",
      "Serverless Application Repository",
    ],
  },
  {
    category: "Containers",
    services: ["ECS", "EKS", "Fargate", "ECR", "ROSA"],
  },
  {
    category: "Storage",
    services: [
      "S3",
      "S3 Tables",
      "S3 Glacier",
      "EBS",
      "EFS",
      "FSx",
      "Storage Gateway",
      "AWS Backup",
      "Elastic Disaster Recovery",
    ],
  },
  {
    category: "Database",
    services: [
      "RDS",
      "Aurora",
      "Aurora DSQL",
      "DynamoDB",
      "ElastiCache",
      "MemoryDB",
      "Neptune",
      "DocumentDB",
      "Keyspaces",
      "Timestream",
    ],
  },
  {
    category: "Networking",
    services: [
      "VPC",
      "CloudFront",
      "Route 53",
      "API Gateway",
      "ELB",
      "Direct Connect",
      "Global Accelerator",
      "Transit Gateway",
      "PrivateLink",
      "Cloud Map",
      "VPC Lattice",
      "Site-to-Site VPN",
      "Client VPN",
    ],
  },
  {
    category: "Security",
    services: [
      "IAM",
      "IAM Identity Center",
      "Cognito",
      "KMS",
      "Secrets Manager",
      "ACM",
      "WAF",
      "Shield",
      "GuardDuty",
      "Inspector",
      "Macie",
      "Security Hub",
      "Detective",
      "Firewall Manager",
      "Network Firewall",
      "CloudHSM",
      "Directory Service",
      "RAM",
      "Verified Permissions",
      "Security Lake",
      "Artifact",
      "Audit Manager",
    ],
  },
  {
    category: "Management",
    services: [
      "CloudWatch",
      "CloudTrail",
      "CloudFormation",
      "Config",
      "Systems Manager",
      "Organizations",
      "Control Tower",
      "Trusted Advisor",
      "Service Catalog",
      "Compute Optimizer",
      "Health Dashboard",
      "Auto Scaling",
      "License Manager",
      "Well-Architected Tool",
      "Managed Grafana",
      "Managed Prometheus",
      "X-Ray",
    ],
  },
  {
    category: "Cost",
    services: [
      "Cost Explorer",
      "Budgets",
      "Cost and Usage Report",
      "Savings Plans",
      "Billing Conductor",
    ],
  },
  {
    category: "Integration",
    services: [
      "SQS",
      "SNS",
      "EventBridge",
      "Step Functions",
      "AppSync",
      "Amazon MQ",
      "AppFlow",
      "SWF",
      "MWAA",
    ],
  },
  {
    category: "Analytics",
    services: [
      "Athena",
      "EMR",
      "Redshift",
      "Kinesis",
      "Data Firehose",
      "Glue",
      "Lake Formation",
      "MSK",
      "OpenSearch Service",
      "QuickSight",
      "DataZone",
      "Clean Rooms",
      "Data Exchange",
      "Managed Service for Apache Flink",
    ],
  },
  {
    category: "AI/ML",
    services: [
      "Bedrock",
      "SageMaker",
      "Amazon Q",
      "Rekognition",
      "Textract",
      "Comprehend",
      "Translate",
      "Transcribe",
      "Polly",
      "Lex",
      "Kendra",
      "Personalize",
    ],
  },
  {
    category: "Developer Tools",
    services: [
      "CodeCommit",
      "CodeBuild",
      "CodeDeploy",
      "CodePipeline",
      "CodeArtifact",
      "CloudShell",
      "CDK",
      "Fault Injection Service",
    ],
  },
  {
    category: "Migration",
    services: [
      "DMS",
      "DataSync",
      "Transfer Family",
      "Application Migration Service",
      "Migration Hub",
      "Data Transfer Terminal",
    ],
  },
  {
    category: "Web, IoT and Business",
    services: [
      "Amplify",
      "SES",
      "Connect",
      "End User Messaging",
      "IoT Core",
      "IoT Greengrass",
      "Device Farm",
      "WorkSpaces",
      "AppStream 2.0",
      "MediaConvert",
      "MediaLive",
      "Interactive Video Service",
    ],
  },
];

/**
 * Interleave services across categories so every lane receives a balanced
 * mix of short and long names from all 14 AWS product groups.
 */
function buildInterleavedServices(): readonly string[] {
  const maxLen = Math.max(...AWS_SERVICE_CATEGORIES.map((c) => c.services.length));
  const result: string[] = [];
  for (let i = 0; i < maxLen; i += 1) {
    for (const group of AWS_SERVICE_CATEGORIES) {
      const name = group.services[i];
      if (name) result.push(name);
    }
  }
  return result;
}

export const AWS_SERVICES: readonly string[] = buildInterleavedServices();
