variable "bucket_name" {
  type = string
}

variable "cfn_template_path" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_s3_bucket" "cfn" {
  bucket = var.bucket_name
  tags   = var.tags
}

resource "aws_s3_bucket_versioning" "cfn" {
  bucket = aws_s3_bucket.cfn.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "cfn" {
  bucket = aws_s3_bucket.cfn.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Onboarding template is public-read so AWS Console Launch Stack URL can fetch it directly
resource "aws_s3_bucket_public_access_block" "cfn" {
  bucket                  = aws_s3_bucket.cfn.id
  block_public_acls       = true
  block_public_policy     = false
  ignore_public_acls      = true
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "public_template" {
  bucket = aws_s3_bucket.cfn.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowPublicReadOnboardingTemplate"
        Effect    = "Allow"
        Principal = "*"
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.cfn.arn}/costguard-onboarding.yaml"
      }
    ]
  })
  depends_on = [aws_s3_bucket_public_access_block.cfn]
}

resource "aws_s3_object" "onboarding_template" {
  bucket       = aws_s3_bucket.cfn.id
  key          = "costguard-onboarding.yaml"
  source       = var.cfn_template_path
  etag         = filemd5(var.cfn_template_path)
  content_type = "application/x-yaml"
}

output "template_url" {
  value = "https://${aws_s3_bucket.cfn.bucket_regional_domain_name}/costguard-onboarding.yaml"
}
