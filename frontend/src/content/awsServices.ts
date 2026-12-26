export type AwsServiceCategoryKey =
  | "compute"
  | "containers"
  | "storage"
  | "database"
  | "networking"
  | "security"
  | "management"
  | "cost"
  | "integration"
  | "analytics"
  | "ai"
  | "devtools"
  | "migration"
  | "business";

export type AwsIconKind =
  | "ec2"
  | "lambda"
  | "container"
  | "s3"
  | "ebs"
  | "rds"
  | "db-nosql"
  | "vpc"
  | "cdn"
  | "iam"
  | "kms"
  | "shield"
  | "cloudwatch"
  | "cloudtrail"
  | "cloudformation"
  | "cost-explorer"
  | "sqs"
  | "eventbridge"
  | "analytics"
  | "ai"
  | "devtools"
  | "migration"
  | "iot";

export interface AwsServiceItem {
  readonly name: string;
  readonly category: AwsServiceCategoryKey;
  readonly icon: AwsIconKind;
}

export interface AwsServiceCategoryGroup {
  readonly category: string;
  readonly key: AwsServiceCategoryKey;
  readonly services: readonly { readonly name: string; readonly icon: AwsIconKind }[];
}

/**
 * Current AWS product catalog subset displayed in the landing background stream.
 * Verified against AWS's current products list:
 * - Removed: Snowball (End-of-Sale Nov 2025; retiring Dec 31, 2026)
 * - Added: S3 Tables (Storage), Data Transfer Terminal (Migration)
 */
export const AWS_SERVICE_CATEGORIES: readonly AwsServiceCategoryGroup[] = [
  {
    category: "Compute",
    key: "compute",
    services: [
      { name: "EC2", icon: "ec2" },
      { name: "Lambda", icon: "lambda" },
      { name: "Lightsail", icon: "ec2" },
      { name: "Batch", icon: "ec2" },
      { name: "Elastic Beanstalk", icon: "ec2" },
      { name: "EC2 Auto Scaling", icon: "ec2" },
      { name: "Outposts", icon: "ec2" },
      { name: "App Runner", icon: "container" },
      { name: "Serverless Application Repository", icon: "lambda" },
    ],
  },
  {
    category: "Containers",
    key: "containers",
    services: [
      { name: "ECS", icon: "container" },
      { name: "EKS", icon: "container" },
      { name: "Fargate", icon: "container" },
      { name: "ECR", icon: "container" },
      { name: "ROSA", icon: "container" },
    ],
  },
  {
    category: "Storage",
    key: "storage",
    services: [
      { name: "S3", icon: "s3" },
      { name: "S3 Tables", icon: "s3" },
      { name: "S3 Glacier", icon: "s3" },
      { name: "EBS", icon: "ebs" },
      { name: "EFS", icon: "ebs" },
      { name: "FSx", icon: "ebs" },
      { name: "Storage Gateway", icon: "ebs" },
      { name: "AWS Backup", icon: "ebs" },
      { name: "Elastic Disaster Recovery", icon: "ebs" },
    ],
  },
  {
    category: "Database",
    key: "database",
    services: [
      { name: "RDS", icon: "rds" },
      { name: "Aurora", icon: "rds" },
      { name: "Aurora DSQL", icon: "rds" },
      { name: "DynamoDB", icon: "db-nosql" },
      { name: "ElastiCache", icon: "db-nosql" },
      { name: "MemoryDB", icon: "db-nosql" },
      { name: "Neptune", icon: "db-nosql" },
      { name: "DocumentDB", icon: "db-nosql" },
      { name: "Keyspaces", icon: "db-nosql" },
      { name: "Timestream", icon: "db-nosql" },
    ],
  },
  {
    category: "Networking",
    key: "networking",
    services: [
      { name: "VPC", icon: "vpc" },
      { name: "CloudFront", icon: "cdn" },
      { name: "Route 53", icon: "cdn" },
      { name: "API Gateway", icon: "cdn" },
      { name: "ELB", icon: "vpc" },
      { name: "Direct Connect", icon: "vpc" },
      { name: "Global Accelerator", icon: "cdn" },
      { name: "Transit Gateway", icon: "vpc" },
      { name: "PrivateLink", icon: "vpc" },
      { name: "Cloud Map", icon: "cdn" },
      { name: "VPC Lattice", icon: "vpc" },
      { name: "Site-to-Site VPN", icon: "vpc" },
      { name: "Client VPN", icon: "vpc" },
    ],
  },
  {
    category: "Security",
    key: "security",
    services: [
      { name: "IAM", icon: "iam" },
      { name: "IAM Identity Center", icon: "iam" },
      { name: "Cognito", icon: "iam" },
      { name: "KMS", icon: "kms" },
      { name: "Secrets Manager", icon: "kms" },
      { name: "ACM", icon: "kms" },
      { name: "WAF", icon: "shield" },
      { name: "Shield", icon: "shield" },
      { name: "GuardDuty", icon: "shield" },
      { name: "Inspector", icon: "shield" },
      { name: "Macie", icon: "shield" },
      { name: "Security Hub", icon: "shield" },
      { name: "Detective", icon: "shield" },
      { name: "Firewall Manager", icon: "shield" },
      { name: "Network Firewall", icon: "shield" },
      { name: "CloudHSM", icon: "kms" },
      { name: "Directory Service", icon: "iam" },
      { name: "RAM", icon: "shield" },
      { name: "Verified Permissions", icon: "iam" },
      { name: "Security Lake", icon: "shield" },
      { name: "Artifact", icon: "shield" },
      { name: "Audit Manager", icon: "cloudtrail" },
    ],
  },
  {
    category: "Management",
    key: "management",
    services: [
      { name: "CloudWatch", icon: "cloudwatch" },
      { name: "CloudTrail", icon: "cloudtrail" },
      { name: "CloudFormation", icon: "cloudformation" },
      { name: "Config", icon: "cloudtrail" },
      { name: "Systems Manager", icon: "cloudformation" },
      { name: "Organizations", icon: "cloudformation" },
      { name: "Control Tower", icon: "cloudformation" },
      { name: "Trusted Advisor", icon: "cloudwatch" },
      { name: "Service Catalog", icon: "cloudformation" },
      { name: "Compute Optimizer", icon: "cloudwatch" },
      { name: "Health Dashboard", icon: "cloudwatch" },
      { name: "Auto Scaling", icon: "cloudwatch" },
      { name: "License Manager", icon: "cloudformation" },
      { name: "Well-Architected Tool", icon: "cloudwatch" },
      { name: "Managed Grafana", icon: "cloudwatch" },
      { name: "Managed Prometheus", icon: "cloudwatch" },
      { name: "X-Ray", icon: "cloudwatch" },
    ],
  },
  {
    category: "Cost",
    key: "cost",
    services: [
      { name: "Cost Explorer", icon: "cost-explorer" },
      { name: "Budgets", icon: "cost-explorer" },
      { name: "Cost and Usage Report", icon: "cost-explorer" },
      { name: "Savings Plans", icon: "cost-explorer" },
      { name: "Billing Conductor", icon: "cost-explorer" },
    ],
  },
  {
    category: "Integration",
    key: "integration",
    services: [
      { name: "SQS", icon: "sqs" },
      { name: "SNS", icon: "sqs" },
      { name: "EventBridge", icon: "eventbridge" },
      { name: "Step Functions", icon: "eventbridge" },
      { name: "AppSync", icon: "eventbridge" },
      { name: "Amazon MQ", icon: "sqs" },
      { name: "AppFlow", icon: "eventbridge" },
      { name: "SWF", icon: "eventbridge" },
      { name: "MWAA", icon: "eventbridge" },
    ],
  },
  {
    category: "Analytics",
    key: "analytics",
    services: [
      { name: "Athena", icon: "analytics" },
      { name: "EMR", icon: "analytics" },
      { name: "Redshift", icon: "analytics" },
      { name: "Kinesis", icon: "analytics" },
      { name: "Data Firehose", icon: "analytics" },
      { name: "Glue", icon: "analytics" },
      { name: "Lake Formation", icon: "analytics" },
      { name: "MSK", icon: "analytics" },
      { name: "OpenSearch Service", icon: "analytics" },
      { name: "QuickSight", icon: "analytics" },
      { name: "DataZone", icon: "analytics" },
      { name: "Clean Rooms", icon: "analytics" },
      { name: "Data Exchange", icon: "analytics" },
      { name: "Managed Service for Apache Flink", icon: "analytics" },
    ],
  },
  {
    category: "AI/ML",
    key: "ai",
    services: [
      { name: "Bedrock", icon: "ai" },
      { name: "SageMaker", icon: "ai" },
      { name: "Amazon Q", icon: "ai" },
      { name: "Rekognition", icon: "ai" },
      { name: "Textract", icon: "ai" },
      { name: "Comprehend", icon: "ai" },
      { name: "Translate", icon: "ai" },
      { name: "Transcribe", icon: "ai" },
      { name: "Polly", icon: "ai" },
      { name: "Lex", icon: "ai" },
      { name: "Kendra", icon: "ai" },
      { name: "Personalize", icon: "ai" },
    ],
  },
  {
    category: "Developer Tools",
    key: "devtools",
    services: [
      { name: "CodeCommit", icon: "devtools" },
      { name: "CodeBuild", icon: "devtools" },
      { name: "CodeDeploy", icon: "devtools" },
      { name: "CodePipeline", icon: "devtools" },
      { name: "CodeArtifact", icon: "devtools" },
      { name: "CloudShell", icon: "devtools" },
      { name: "CDK", icon: "devtools" },
      { name: "Fault Injection Service", icon: "devtools" },
    ],
  },
  {
    category: "Migration",
    key: "migration",
    services: [
      { name: "DMS", icon: "migration" },
      { name: "DataSync", icon: "migration" },
      { name: "Transfer Family", icon: "migration" },
      { name: "Application Migration Service", icon: "migration" },
      { name: "Migration Hub", icon: "migration" },
      { name: "Data Transfer Terminal", icon: "migration" },
    ],
  },
  {
    category: "Web, IoT and Business",
    key: "business",
    services: [
      { name: "Amplify", icon: "iot" },
      { name: "SES", icon: "iot" },
      { name: "Connect", icon: "iot" },
      { name: "End User Messaging", icon: "iot" },
      { name: "IoT Core", icon: "iot" },
      { name: "IoT Greengrass", icon: "iot" },
      { name: "Device Farm", icon: "iot" },
      { name: "WorkSpaces", icon: "iot" },
      { name: "AppStream 2.0", icon: "iot" },
      { name: "MediaConvert", icon: "iot" },
      { name: "MediaLive", icon: "iot" },
      { name: "Interactive Video Service", icon: "iot" },
    ],
  },
];

/** 64x64 viewBox paths — official AWS vector silhouettes from public/aws-icons + category glyphs. */
export const AWS_ICON_PATHS: Record<AwsIconKind, string> = {
  ec2: "M22,41 L41,41 L41,23 L22,23 L22,41 Z M43,23 L46,23 L46,25 L43,25 L43,27 L46,27 L46,29 L43,29 L43,31 L46,31 L46,33 L43,33 L43,36 L46,36 L46,38 L43,38 L43,40 L46,40 L46,42 L42.863,42 C42.608,42.587 42.023,43 41.344,43 L41,43 L41,46 L39,46 L39,43 L37,43 L37,46 L35,46 L35,43 L33,43 L33,46 L31,46 L31,43 L29,43 L29,46 L27,46 L27,43 L24,43 L24,46 L22,46 L22,43 L21.656,43 C20.977,43 20.392,42.587 20.137,42 L18,42 L18,40 L20,40 L20,38 L18,38 L18,36 L20,36 L20,33 L18,33 L18,31 L20,31 L20,29 L18,29 L18,27 L20,27 L20,25 L18,25 L18,23 L20,23 L20,22.656 C20,21.743 20.743,21 21.656,21 L22,21 L22,18 L24,18 L24,21 L27,21 L27,18 L29,18 L29,21 L31,21 L31,18 L33,18 L33,21 L35,21 L35,18 L37,18 L37,21 L39,21 L39,18 L41,18 L41,21 L41.344,21 C42.257,21 43,21.743 43,22.656 L43,23 Z M32,52 L12,52 L12,32 L16,32 L16,30 L11.843,30 C10.826,30 10,30.827 10,31.843 L10,52.157 C10,53.173 10.826,54 11.843,54 L32.157,54 C33.174,54 34,53.173 34,52.157 L34,48 L32,48 L32,52 Z M54,11.843 L54,32.157 C54,33.173 53.174,34 52.157,34 L48,34 L48,32 L52,32 L52,12 L32,12 L32,16 L30,16 L30,11.843 C30,10.827 30.826,10 31.843,10 L52.157,10 C53.174,10 54,10.827 54,11.843 Z",
  lambda: "M16 50 L27 50 L32 37 L38 50 L49 50 L36 20 C35 17 32 14 28 14 L21 14 L21 19 L27 19 C28.5 19 29.8 20 30.5 21.8 L32 25.5 L16 50 Z M24.2 45 L33.5 30.5 L39.5 45 L35.5 45 L31.5 36.5 L27.5 45 Z",
  container: "M32 10 L52 21.5 L52 42.5 L32 54 L12 42.5 L12 21.5 Z M32 15.5 L17.5 23.8 L32 32 L46.5 23.8 Z M16 28 L16 40.2 L30 48.2 L30 36 Z M34 36 L34 48.2 L48 40.2 L48 28 Z",
  s3: "M47.76 33.95 L47.99 32.13 C50.17 33.39 50.84 34.12 51.04 34.42 C50.71 34.49 49.83 34.51 47.76 33.95 Z M30.5 21 C20.13 21 13.38 18.49 13 16.7 L13 16.51 C13.35 15.39 19.14 12 30.5 12 C41.84 12 47.63 15.38 48 16.51 L48 16.62 C47.72 18.45 40.96 21 30.5 21 Z M45.82 33.36 C41.05 31.8 34.91 28.98 32.59 27.89 C32.54 26.79 31.63 25.91 30.51 25.91 C29.36 25.91 28.42 26.85 28.42 28 C28.42 29.15 29.36 30.09 30.51 30.09 C30.97 30.09 31.39 29.94 31.73 29.69 C34.13 30.82 40.62 33.8 45.56 35.38 L43.84 48.72 C43.58 50.35 38.92 52 30.5 52 C22.07 52 17.41 50.35 17.16 48.75 L13.44 19.81 C16.95 21.92 23.75 23 30.5 23 C37.25 23 44.05 21.92 47.57 19.82 Z M50 16.5 C50 13.43 41.66 10 30.5 10 C19.34 10 11 13.43 11 16.5 L11 17.04 L15.17 49.03 C15.88 53.52 26.12 54 30.5 54 C34.87 54 45.11 53.52 45.82 49.01 L47.5 35.95 C48.78 36.28 49.81 36.46 50.62 36.46 C51.61 36.46 52.27 36.2 52.7 35.7 C53.05 35.28 53.19 34.76 53.09 34.22 C52.86 33 51.4 31.71 48.37 30.04 L48.27 29.99 L50 17.04 Z",
  ebs: "M52,46 L54,46 L54,54 L46,54 L46,52 L50.796,52 L45.247,45.659 L46.753,44.341 L52,50.338 Z M19.753,45.659 L14.204,52 L19,52 L19,54 L11,54 L11,46 L13,46 L13,50.338 L18.247,44.341 Z M54,10 L54,18 L52,18 L52,13.662 L46.753,19.659 L45.247,18.341 L50.796,12 L46,12 L46,10 Z M14.204,12 L19.753,18.341 L18.247,19.659 L13,13.662 L13,18 L11,18 L11,10 L19,10 L19,12 Z M32.5,24 C26.493,24 24,22.697 24,22 C24,21.227 26.308,20 32.5,20 C38.363,20 41,21.169 41,22 C41,22.697 38.507,24 32.5,24 Z M32.586,43 C26.664,43 24,41.831 24,41 L24,24.622 C26.406,25.82 30.387,26 32.5,26 C34.613,26 38.594,25.82 41,24.622 L41,41 C41,41.831 38.39,43 32.586,43 Z M32.5,18 C27.71,18 22,18.694 22,22 L22,41 C22,44.306 27.757,45 32.586,45 C36.476,45 43,44.48 43,41 L43,22 C43,18.52 36.422,18 32.5,18 Z",
  rds: "M54,11 L54,19 L52,19 L52,13.414 L45.707,19.707 L44.293,18.293 L50.586,12 L45.125,12 L45.125,10 L53,10 C53.553,10 54,10.448 54,11 Z M12,18.875 L10,18.875 L10,11 C10,10.448 10.447,10 11,10 L19,10 L19,12 L13.414,12 L19.707,18.293 L18.293,19.707 L12,13.414 Z M19.707,45.707 L13.414,52 L18.875,52 L18.875,54 L11,54 C10.447,54 10,53.552 10,53 L10,45 L12,45 L12,50.586 L18.293,44.293 Z M52,45.125 L54,45.125 L54,53 C54,53.552 53.553,54 53,54 L45,54 L45,52 L50.586,52 L44.293,45.707 L45.707,44.293 L52,50.586 Z M32.022,31.402 C26.999,31.402 24.126,30.059 24,29.483 L24,26.257 C26.159,27.266 29.609,27.593 32,27.593 C34.391,27.593 37.841,27.266 40,26.257 L40,29.483 C39.894,30.057 37.051,31.402 32.022,31.402 Z M32.022,37.13 C26.999,37.13 24.126,35.786 24,35.21 L24,31.956 C25.953,32.937 29.055,33.402 32.022,33.402 C34.973,33.402 38.055,32.938 40,31.96 L40,35.21 C39.894,35.785 37.052,37.13 32.022,37.13 Z M32,42.268 C26.95,42.268 24.104,40.917 24,40.346 L24,37.683 C25.953,38.665 29.055,39.13 32.022,39.13 C34.973,39.13 38.055,38.666 40,37.687 L40,40.342 C39.896,40.917 37.05,42.268 32,42.268 Z M32,22.193 C36.971,22.193 39.642,23.37 39.982,23.894 C39.642,24.417 36.971,25.593 32,25.593 C26.909,25.593 24.233,24.361 24,23.949 L24,23.93 C24.233,23.426 26.909,22.193 32,22.193 Z M32,20.193 C28.286,20.193 22,20.973 22,23.894 L22,40.346 C22,43.041 27.184,44.268 32,44.268 C36.816,44.268 42,43.041 42,40.346 L42,23.894 C42,20.973 35.714,20.193 32,20.193 Z",
  "db-nosql": "M32 12 C21 12 14 15.2 14 19.5 L14 44.5 C14 48.8 21 52 32 52 C43 52 50 48.8 50 44.5 L50 19.5 C50 15.2 43 12 32 12 Z M32 16 C40.5 16 46 18.2 46 19.5 C46 20.8 40.5 23 32 23 C23.5 23 18 20.8 18 19.5 C18 18.2 23.5 16 32 16 Z M18 24.5 C21.8 26.2 26.8 27 32 27 C37.2 27 42.2 26.2 46 24.5 L46 31.5 C46 32.8 40.5 35 32 35 C23.5 35 18 32.8 18 31.5 Z M18 36.5 C21.8 38.2 26.8 39 32 39 C37.2 39 42.2 38.2 46 36.5 L46 44.5 C46 45.8 40.5 48 32 48 C23.5 48 18 45.8 18 44.5 Z",
  vpc: "M46 30 C45.2 24.2 40.3 19.8 34.3 19.8 C29.8 19.8 25.9 22.3 24 26 C23 25.6 21.9 25.4 20.8 25.4 C15.9 25.4 12 29.3 12 34.2 C12 39 15.8 43 20.6 43 L45.5 43 C49.6 43 53 39.6 53 35.5 C53 31.8 50 28.7 46 30 Z M32 11 L32 17 M15 17 L20 22 M49 17 L44 22 M27 34 L37 34 M32 29 L32 39",
  cdn: "M32 12 C21 12 12 21 12 32 C12 43 21 52 32 52 C43 52 52 43 52 32 C52 21 43 12 32 12 Z M32 16 C36.5 16 40.5 22.8 41.4 30 L22.6 30 C23.5 22.8 27.5 16 32 16 Z M22.6 34 L41.4 34 C40.5 41.2 36.5 48 32 48 C27.5 48 23.5 41.2 22.6 34 Z M16.4 30 C17.1 24.2 20.4 19.3 25.2 17.2 C22.9 20.6 21.4 25.1 20.9 30 Z M16.4 34 L20.9 34 C21.4 38.9 22.9 43.4 25.2 46.8 C20.4 44.7 17.1 39.8 16.4 34 Z M38.8 46.8 C41.1 43.4 42.6 38.9 43.1 34 L47.6 34 C46.9 39.8 43.6 44.7 38.8 46.8 Z M43.1 30 C42.6 25.1 41.1 20.6 38.8 17.2 C43.6 19.3 46.9 24.2 47.6 30 Z",
  iam: "M12,47 L52,47 L52,18 L12,18 Z M54,17 L54,48 C54,48.55 53.55,49 53,49 L11,49 C10.45,49 10,48.55 10,48 L10,17 C10,16.45 10.45,16 11,16 L53,16 C53.55,16 54,16.45 54,17 Z M35,39 L47,39 L47,37 L35,37 Z M45,35 L49,35 L49,33 L45,33 Z M35,35 L41,35 L41,33 L35,33 Z M16,43 L30,43 L30,33 L16,33 Z M18,31 L28,31 L28,26 C28,24.2 25.6,23 23,23 C20.4,23 18,24.2 18,26 Z M14,44 L14,32 C14,31.45 14.45,31 15,31 L16,31 L16,26 C16,22.9 19.9,21 23,21 C26.1,21 30,22.9 30,26 L30,31 L31,31 C31.55,31 32,31.45 32,32 L32,44 C32,44.55 31.55,45 31,45 L15,45 C14.45,45 14,44.55 14,44 Z M47,30 L49,30 L49,28 L47,28 Z M35,30 L44,30 L44,28 L35,28 Z",
  kms: "M42.84,42 L48.84,42 L48.84,40 L42.84,40 Z M34.84,42 L40.84,42 L40.84,40 L34.84,40 Z M26.84,42 L32.84,42 L32.84,40 L26.84,40 Z M53.84,26 L53.84,46 C53.84,46.55 53.39,47 52.84,47 L26.84,47 L26.84,45 L51.84,45 L51.84,27 L32.84,27 L32.84,25 L52.84,25 C53.39,25 53.84,25.45 53.84,26 Z M20.9,23.89 C19.81,23.89 18.92,23 18.92,21.91 C18.92,20.82 19.81,19.93 20.9,19.93 C21.99,19.93 22.88,20.82 22.88,21.91 C22.88,23 21.99,23.89 20.9,23.89 Z M23.53,30.05 C23.12,30.18 22.84,30.56 22.84,31 L22.84,49.58 L20.9,51.48 L18.84,48.67 L18.84,46.04 L16.38,43.49 L18.49,41.69 L18.84,39.23 L16.38,36.68 L18.49,34.89 L18.84,31 C18.84,30.56 18.56,30.17 18.14,30.04 C13.76,28.66 11.26,24.39 12.18,19.9 C12.86,16.66 15.35,14.05 18.54,13.27 C23.75,12 29.56,15.6 29.56,21.78 C29.56,25.56 27.14,28.88 23.53,30.05 Z M31.56,21.78 C31.56,14.8 25.1,9.6 18.07,11.33 C14.13,12.29 11.05,15.5 10.23,19.5 C9.16,24.68 11.98,29.79 16.84,31.7 L16.84,33.66 L14.19,35.92 C13.74,36.3 13.74,37.05 14.19,37.44 L16.84,39.69 L16.84,40.47 L14.19,42.72 C13.74,43.1 13.74,43.86 14.19,44.25 L16.84,46.5 L16.84,49 L19.97,53.59 C20.4,54.1 21.1,54.1 21.48,53.71 L24.54,50.71 C24.73,50.52 24.84,50.27 24.84,50 L24.84,31.7 C28.89,30.08 31.56,26.18 31.56,21.78 Z",
  shield: "M32 10 L14 17.5 L14 31.5 C14 42.8 21.7 52.3 32 55 C42.3 52.3 50 42.8 50 31.5 L50 17.5 Z M32 14.8 L45.5 20.4 L45.5 31.5 C45.5 40.3 39.7 48.1 32 50.5 C24.3 48.1 18.5 40.3 18.5 31.5 L18.5 20.4 Z M29.5 38.5 L22.5 31.5 L25.7 28.3 L29.5 32.1 L38.5 23.1 L41.7 26.3 Z",
  cloudwatch: "M42.18,39.38 C42.18,37.13 40.35,35.3 38.09,35.3 C35.83,35.3 34,37.13 34,39.38 C34,41.63 35.83,43.47 38.09,43.47 C40.35,43.47 42.18,41.63 42.18,39.38 Z M52.08,48.13 C53.23,49.17 53.32,50.94 52.29,52.08 C51.2 53.28 49.35,53.28 48.33,52.29 L43.17,47.64 C41.69,48.55 39.95,49.09 38.09,49.09 C32.73,49.09 28.36,44.73 28.36,39.38 C28.36,34.03 32.73,29.68 38.09,29.68 C43.45,29.68 47.82,34.03 47.82,39.38 C47.82,40.84 47.48,42.23 46.9,43.48 Z M17.7,23.54 C17.7,24.72 17.52,25.5 16.96,25.82 C15.08,26.31 12,27.77 12,32.16 C12,35.48 13.84,37.31 15.38,38.27 C16.05,38.69 16.64,38.91 17.14,38.91 L26.13,38.91 L26.13,40.91 L17.13,40.91 C14.5,40.88 10,38.6 10,32.16 C10,26.89 13.53,24.86 15.71,24.12 C15.7,19.3 18.67,14.62 22.62,12.98 C27.23,11.05 32.12,12.01 35.69,15.53 C36.73,16.57 37.6,17.81 38.29,19.24 C42.4,16.5 46.59,19.97 47.12,23.89 C50.58,24.72 54,27.28 54,32.22 C54,35.11 52.86,37.46 50.71,39.01 L49.54,37.39 C51.17,36.21 52,34.47 52,32.22 C52,27.24 47.81,26 46.01,25.7 C45.4,25.58 45.1,25.05 45.19,24.57 C44.93,21.53 43.14,20.17 41.46,20.17 C40.4,20.17 39.41,20.69 38.73,21.59 C38.25,22.15 37.3,22 36.99,21.33 C34.5,14.5 28.93,12.51 23.39,14.82 C20.2,16.15 17.7,19.98 17.7,23.54 Z",
  cloudtrail: "M20,41.97 L23,41.97 L23,39.96 L20,39.96 Z M22,37.95 L28,37.95 L28,35.93 L22,35.93 Z M46.96,30.06 C46.4,24.5 42,24 39.35,26.14 C36,19 30.5,17.8 25.62,19.91 C22.26,21.31 19.39,25.41 19.04,29.14 C17.19,29.79 15.01,31.24 14.07,33.54 L15.93,34.3 C16.65,32.51 18.62,31.29 20.25,30.87 C20.69,30.76 21,30.36 21,29.9 C21,26.82 23.57,22.95 26.39,21.77 C29.79,20.34 32.62,20.91 35.3,23.57 C36.36,24.62 37.54,26.76 38.06,28.22 C38.3,28.9 39.4,29.1 39.8,28.49 C41.6,26.1 45,27.2 45,30.9 C45,31.39 45.35,31.81 45.84,31.89 C49.93,32.58 52,34.62 52,37.95 C52,43.78 46.61,43.98 46,43.99 L29,43.99 L29,46 L46,46 C48.77,46 54,44.32 54,37.95 C54,33.84 51.51,31.07 46.96,30.06 Z M22,46 L26,46 L26,43.99 L22,43.99 Z M25,41.97 L36,41.97 L36,39.96 L25,39.96 Z M11,41.97 L18,41.97 L18,39.96 L11,39.96 Z M13,37.95 L19,37.95 L19,35.93 L13,35.93 Z M14,46 L20,46 L20,43.99 L14,43.99 Z M10,46 L12,46 L12,43.99 L10,43.99 Z",
  cloudformation: "M42.01,32.79 L46.01,32.79 L46.01,30.77 L42.01,30.77 Z M23,42.9 L27,42.9 L27,40.88 L23,40.88 Z M15,42.9 L20,42.9 L20,40.88 L15,40.88 Z M15,37.84 L24,37.84 L24,35.82 L15,35.82 Z M15,28.74 L22,28.74 L22,26.72 L15,26.72 Z M15,32.79 L40.01,32.79 L40.01,30.77 L15,30.77 Z M30.01,49.98 L12,49.98 L12,23.69 L30.01,23.69 L30.01,28.74 L32.01,28.74 L32.01,22.68 C32.01,22.12 31.56,21.67 31.01,21.67 L11,21.67 C10.45,21.67 10,22.12 10,22.68 L10,50.99 C10,51.55 10.45,52 11,52 L31.01,52 C31.56,52 32.01,51.55 32.01,50.99 L32.01,35.82 L30.01,35.82 Z M54,30.77 C54,36.36 49.43,37.84 47.01,37.84 L35.01,37.84 L35.01,35.82 L47.01,35.82 C47.52,35.82 52,35.64 52,30.77 C52,26.71 49.2,24.92 47.84,24.68 C47.33,24.6 46.97,24.13 47.01,23.6 C47.02,21.8 44.3,19.4 41.4,21.26 C40.7,22 39.8,21.7 39.65,20.99 C37.2,15.4 31.7,14.5 29.34,15.54 C27.69,16.13 25.71,18.14 24.93,20.04 L23.08,19.25 C24.09,16.82 26.5,14.41 28.67,13.63 C33.56,11.89 36.62,14.05 38.95,16.4 C39.75,17.2 40.41,17.98 40.94,18.97 C43.5,17.2 48.2,18.8 48.98,22.9 C51.18,23.68 54,26.19 54,30.77 Z",
  "cost-explorer": "M40.31,43.93 C38.4,43.93 36.85,42.38 36.85,40.47 C36.85,38.55 38.4,37 40.31,37 C42.22,37 43.78,38.55 43.78,40.47 C43.78,42.38 42.22,43.93 40.31,43.93 Z M53.13,48.4 L48.45,44.18 C48.97,43.05 49.27,41.79 49.27,40.47 C49.27,35.53 45.25,31.51 40.31,31.51 C35.37,31.51 31.36,35.53 31.36,40.47 C31.36,45.4 35.37,49.42 40.31,49.42 C42,49.42 43.58,48.94 44.94,48.12 L49.59,52.32 C50.8,53.4 52.4,53.1 53.32,52.13 C54.3,51.05 54.21,49.37 53.13,48.4 Z M16,33.85 C16.88,33.6 17.65,33.05 18.19,32.33 L22.49,35.19 C22.19,35.74 22,36.36 22,37 C22,38.79 23.32,40.37 25,40.85 L25,51 L16,51 Z M27,40.85 C28.68,40.37 30,38.79 30,37 C30,36.22 29.75,35.48 29.33,34.85 L35.7,25.75 L36,25.85 L36,29 L38,29 L38,25.85 C39.68,25.37 41,23.79 41,22 L44.35,19.56 C44.84,20.66 45.83,21.52 47,21.85 L47,31 L49,31 L49,21.85 C50.68,21.37 52,19.79 52,18 C52,16.21 50.68,14.63 49,14.16 L49,12 L47,12 L47,14.16 C45.51,14.57 44.32,15.86 44.07,17.39 L40.22,19.7 C39.67,18.96 38.89,18.4 38,18.16 L38,12 L36,12 L36,18.16 C34.32,18.63 33,20.21 33,22 L27.83,33.5 L27,33.16 L27,12 L25,12 L25,33.16 L23.83,33.69 L18.95,30.43 C19.5,28.1 17.7,26.6 16,26.16 L16,12 L14,12 L14,26.16 C12.32,26.63 11,28.21 11,30 C11,31.79 12.32,33.37 14,33.85 L14,53 L42,53 L42,51 L27,51 Z",
  sqs: "M23.85,35.51 L25.85,32.56 C26.07,32.23 26.07,31.8 25.85,31.47 L23.85,28.49 L22.18,29.58 L23.14,31.01 L20.02,31.01 L20.02,32.99 L23.15,32.99 L22.18,34.41 Z M41.84,35.51 L43.84,32.55 C44.07,32.22 44.07,31.78 43.84,31.45 L41.84,28.49 L40.18,29.59 L41.14,31.01 L38.01,31.01 L38.01,32.99 L41.14,32.99 L40.18,34.42 Z M28.49,32 C28.49,33.49 28.26,34.9 27.83,36.15 C30.4,35.3 33.6,35.3 36.2,36.15 C35.77,34.9 35.54,33.49 35.54,32 C35.54,30.52 35.77,29.11 36.2,27.85 C33.58,28.72 30.45,28.72 27.83,27.85 C28.26,29.11 28.49,30.52 28.49,32 Z M43.43,43.34 C37.1,49.59 26.8,49.59 20.48,43.34 C18.84,41.72 17.82,40.06 16.96,37.6 L15.07,38.25 C16.04,41.01 17.2,42.89 19.06,44.73 C26.2,51.75 37.7,51.75 44.84,44.73 C46.83,42.77 48.06,40.83 48.96,38.25 L47.06,37.61 C46.28,39.89 45.19,41.6 43.43,43.34 Z M16.96,26.4 L15.07,25.75 C16.03,23.02 17.23,21.08 19.07,19.27 C26.17,12.24 37.73,12.24 44.84,19.27 C46.78,21.18 48.05,23.18 48.95,25.75 L47.07,26.4 C46.26,24.1 45.17,22.38 43.43,20.66 C37.1,14.41 26.81,14.41 20.48,20.66 C18.85,22.28 17.83,23.94 16.96,26.4 Z",
  eventbridge: "M36.54,39 L28.4,39 L24.33,32 L28.4,25 L36.54,25 L40.62,32 Z M43.26,44.36 L41.72,44.64 L38.62,39.44 L42.65,32.5 C42.83,32.19 42.83,31.81 42.65,31.5 L38,23.5 C37.82,23.19 37.49,23 37.13,23 L28.8,23 L26.02,18.35 C28,16.5 27.6,12.5 24.8,10.6 C21.5,8.6 17.89,11.5 17.89,14.82 C17.89,17.48 20.07,19.64 22.75,19.64 L24.29,19.36 L26.85,23.66 L22.29,31.5 C22.11,31.81 22.11,32.19 22.29,32.5 L26.95,40.5 C27.13,40.81 27.46,41 27.82,41 L37.2,40.99 L39.98,45.65 C38,47.5 38.41,51.84 41.2,53.4 C44.5,55.2 48.12,52.5 48.12,49.18 C48.12,46.53 45.94,44.36 43.26,44.36 Z",
  analytics: "M12 48 L52 48 L52 52 L12 52 Z M15 32 L23 32 L23 45 L15 45 Z M28 22 L36 22 L36 45 L28 45 Z M41 13 L49 13 L49 45 L41 45 Z",
  ai: "M32 10 L36.5 24.5 L51 29 L36.5 33.5 L32 48 L27.5 33.5 L13 29 L27.5 24.5 Z M47 11 L49 17 L55 19 L49 21 L47 27 L45 21 L39 19 L45 17 Z M17 39 L18.5 43.5 L23 45 L18.5 46.5 L17 51 L15.5 46.5 L11 45 L15.5 43.5 Z",
  devtools: "M24 20 L11 32 L24 44 L27.5 40.5 L18.2 32 L27.5 23.5 Z M40 20 L36.5 23.5 L45.8 32 L36.5 40.5 L40 44 L53 32 Z M35 16 L27 48 L31.2 48 L39.2 16 Z",
  migration: "M14 23 L41 23 L35 17 L38.5 13.5 L50.5 25.5 L38.5 37.5 L35 34 L41 28 L14 28 Z M50 41 L23 41 L29 47 L25.5 50.5 L13.5 38.5 L25.5 26.5 L29 30 L23 36 L50 36 Z",
  iot: "M32 34 C29.2 34 27 36.2 27 39 C27 41.8 29.2 44 32 44 C34.8 44 37 41.8 37 39 C37 36.2 34.8 34 32 34 Z M20.5 29.5 C26.8 23.2 37.2 23.2 43.5 29.5 L40 33 C35.6 28.6 28.4 28.6 24 33 Z M13.5 22.5 C23.7 12.3 40.3 12.3 50.5 22.5 L47 26 C38.7 17.7 25.3 17.7 17 26 Z M32 47 L32 53",
};

/**
 * Interleave services across categories so every lane receives a balanced
 * mix of short and long names and logos from all 14 AWS product groups.
 */
function buildInterleavedServices(): readonly AwsServiceItem[] {
  const maxLen = Math.max(...AWS_SERVICE_CATEGORIES.map((c) => c.services.length));
  const result: AwsServiceItem[] = [];
  for (let i = 0; i < maxLen; i += 1) {
    for (const group of AWS_SERVICE_CATEGORIES) {
      const entry = group.services[i];
      if (entry) {
        result.push({
          name: entry.name,
          category: group.key,
          icon: entry.icon,
        });
      }
    }
  }
  return result;
}

export const AWS_SERVICES: readonly AwsServiceItem[] = buildInterleavedServices();
