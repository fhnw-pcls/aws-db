/* AWS Infrastructure for PCLS - DynamoDB + Lambda Functions */

terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "pcls"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

//================================================
// DynamoDB Tables for Chat History
//================================================

resource "aws_dynamodb_table" "chat_messages" {
  name         = "pcls-chat-messages-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "conversation_id"
  range_key    = "timestamp"

  attribute {
    name = "conversation_id"
    type = "S"
  }

  attribute {
    name = "timestamp"
    type = "N"
  }

  tags = {
    Name = "pcls-chat-messages"
  }

  lifecycle {
    ignore_changes = [tags_all]
  }
}

//================================================
// IAM Role for Lambda Functions
//================================================

resource "aws_iam_role" "lambda_role" {
  name = "pcls-lambda-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

// Basic Lambda execution policy
resource "aws_iam_role_policy_attachment" "lambda_basic_execution" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

// DynamoDB access policy for Lambda
resource "aws_iam_role_policy" "lambda_dynamodb_policy" {
  name = "pcls-lambda-dynamodb-policy"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:GetItem",
          "dynamodb:Query",
          "dynamodb:Scan",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem"
        ]
        Resource = aws_dynamodb_table.chat_messages.arn
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:Query"
        ]
        Resource = "${aws_dynamodb_table.chat_messages.arn}/index/*"
      }
    ]
  })
}

//================================================
// Outputs
//================================================

output "dynamodb_table_name" {
  value       = aws_dynamodb_table.chat_messages.name
  description = "DynamoDB table name for chat messages"
}

output "dynamodb_table_arn" {
  value       = aws_dynamodb_table.chat_messages.arn
  description = "DynamoDB table ARN"
}

output "dynamodb_stream_arn" {
  value       = aws_dynamodb_table.chat_messages.stream_arn
  description = "DynamoDB stream ARN for event-driven architecture"
}

output "lambda_role_arn" {
  value       = aws_iam_role.lambda_role.arn
  description = "IAM role ARN for Lambda functions"
}

output "lambda_execution_role_name" {
  value       = aws_iam_role.lambda_role.name
  description = "IAM role name for Lambda functions"
}

output "aws_region" {
  value       = var.aws_region
  description = "AWS region used for deployment"
}

output "environment" {
  value       = var.environment
  description = "Environment name"
}
