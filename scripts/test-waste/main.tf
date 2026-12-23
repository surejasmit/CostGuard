# Deliberately provisions cheap/free-tier wasteful AWS resources in a test account
# for CostGuard end-to-end validation. Destroy immediately after testing with ./cleanup.sh.
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

resource "random_id" "suffix" {
  byte_length = 4
}

# 1. Unattached EBS volume (~$1.60/mo)
resource "aws_ebs_volume" "unattached" {
  availability_zone = "${var.aws_region}a"
  size              = 20
  type              = "gp3"
  tags = {
    Name        = "costguard-test-unattached-vol"
    owner       = "costguard-demo"
    environment = "sandbox"
  }
}

# 2. Unassociated Elastic IP (~$3.65/mo)
resource "aws_eip" "unassociated" {
  domain = "vpc"
  tags = {
    Name = "costguard-test-idle-eip"
  }
}

# 3. EBS snapshot (~$1.00/mo)
resource "aws_ebs_snapshot" "test_snap" {
  volume_id   = aws_ebs_volume.unattached.id
  description = "CostGuard test snapshot"
  tags = {
    Name = "costguard-test-snapshot"
  }
}

# 4. S3 bucket without lifecycle rules ($0 empty)
resource "aws_s3_bucket" "no_lifecycle" {
  bucket        = "costguard-test-waste-${random_id.suffix.hex}"
  force_destroy = true
}

# 5. Free-tier eligible EC2 instance (t3.micro / t2.micro)
data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-2023*-x86_64"]
  }
}

resource "aws_instance" "idle_box" {
  ami           = data.aws_ami.al2023.id
  instance_type = "t3.micro"
  tags = {
    Name = "costguard-test-untagged-ec2"
  }
}

output "unattached_volume_id" {
  value = aws_ebs_volume.unattached.id
}

output "unassociated_eip_id" {
  value = aws_eip.unassociated.id
}

output "s3_bucket_name" {
  value = aws_s3_bucket.no_lifecycle.bucket
}

output "ec2_instance_id" {
  value = aws_instance.idle_box.id
}
