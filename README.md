# AWS Infrastructure for PCLS (Azure → AWS Migration)

## 📊 Overview

Complete Infrastructure-as-Code (IaC) setup for migrating PCLS chatbots from Azure Functions to AWS Lambda, with data migration from Azure Cosmos DB to AWS DynamoDB.

### 🎯 Use Cases

- **Part 02.1:** Compute-only migration (Functions → Lambda)
- **Part 02.2:** Full migration with chat history persistence

### 📍 Region

- **Primary:** `eu-central-1` (Frankfurt, Germany)
- Optimized for Switzerland compliance

---

## 🚀 Quick Start

### Prerequisites

```bash
# 1. Install Terraform
brew install terraform  # or https://www.terraform.io/downloads

# 2. Install AWS CLI
brew install awscli  # or https://aws.amazon.com/cli/

# 3. Configure AWS credentials
aws configure

# 4. Install Python dependencies
pip3 install -r requirements.txt
```

### Deploy Infrastructure

```bash
# 1. Initialize Terraform
terraform init

# 2. Review plan
terraform plan -var-file=terraform.tfvars

# 3. Deploy
terraform apply -var-file=terraform.tfvars

# 4. Get outputs
terraform output -json > outputs.json
```

---

## 📁 File Structure

```
aws-iac/
├── main.tf                    # Main Terraform configuration
├── variables.tf               # Variable definitions
├── terraform.tfvars           # Terraform variables (production)
├── migrate_data.py            # Data migration script (Cosmos DB → DynamoDB)
├── MIGRATION_RUNBOOK.md       # Complete migration guide
├── requirements.txt           # Python dependencies
└── scripts/
    ├── test-cosmos-connection.sh
    ├── test-dynamodb-connection.sh
    └── verify-migration.py
```

---

## 🔧 Configuration

### Environment Variables

Create a `.env` file:

```bash
# Azure Cosmos DB
COSMOS_ENDPOINT=https://cosmos-kb647lryzttcy.documents.azure.com:443/
COSMOS_KEY=your-primary-key
COSMOS_DATABASE=chatdb
COSMOS_CONTAINER=messages

# AWS
AWS_REGION=eu-central-1
DYNAMODB_TABLE=pcls-chat-messages-prod
```

Load environment:

```bash
source .env
```

---

## 📚 Resources Created

### DynamoDB

- **Table Name:** `pcls-chat-messages-prod`
- **Billing Mode:** PAY_PER_REQUEST (flexible pricing)
- **Partition Key:** `conversation_id`
- **Sort Key:** `timestamp`
- **Indexes:**
  - GSI: `source_chatbot_timestamp_index`
- **Backup:** Point-in-Time Recovery enabled
- **Streams:** Enabled for event-driven architecture

### IAM

- **Lambda Execution Role:** `pcls-lambda-role-prod`
- **Policies:**
  - Basic Lambda execution
  - DynamoDB read/write access

### CloudWatch

- **Log Group:** `/aws/lambda/pcls-prod`
- **Retention:** 14 days

### SSM Parameter Store

- `/pcls/prod/dynamodb_table_name`
- `/pcls/prod/dynamodb_region`

---

## 🔄 Data Migration

### Full Migration (Part 02.2)

Export all chat messages from Cosmos DB and import to DynamoDB:

```bash
python3 migrate_data.py \
  --cosmos-endpoint "$COSMOS_ENDPOINT" \
  --cosmos-key "$COSMOS_KEY" \
  --dynamodb-table pcls-chat-messages-prod \
  --aws-region eu-central-1 \
  --migration-type full
```

### Incremental Sync

Sync only new/modified messages (useful for live systems):

```bash
python3 migrate_data.py \
  --cosmos-endpoint "$COSMOS_ENDPOINT" \
  --cosmos-key "$COSMOS_KEY" \
  --dynamodb-table pcls-chat-messages-prod \
  --aws-region eu-central-1 \
  --migration-type incremental \
  --since-hours 1
```

### Data Format

**From Cosmos DB:**

```json
{
  "id": "main-conversation-1763563451930",
  "conversation_id": "main-conversation",
  "timestamp": 1763563451930,
  "source_chatbot": "eliza",
  "target_chatbot": "roberta",
  "message": "...",
  "_etag": "...",
  "_ts": 1763563453
}
```

**To DynamoDB:**

```json
{
  "conversation_id": "main-conversation",
  "timestamp": 1763563451930,
  "id": "main-conversation-1763563451930",
  "source_chatbot": "eliza",
  "target_chatbot": "roberta",
  "message": "...",
  "cosmos_etag": "...",
  "cosmos_ts": 1763563453,
  "imported_at": 1763563500000
}
```

---

## ✅ Verification

### Check Migration Status

```bash
# Count items in DynamoDB
aws dynamodb scan \
  --table-name pcls-chat-messages-prod \
  --select COUNT \
  --region eu-central-1

# Query specific conversation
aws dynamodb query \
  --table-name pcls-chat-messages-prod \
  --key-condition-expression "conversation_id = :cid" \
  --expression-attribute-values '{":cid":{"S":"main-conversation"}}' \
  --region eu-central-1
```

### Run Verification Script

```bash
python3 scripts/verify-migration.py
```

---

## 🗑️ Cleanup

### Destroy All Resources

```bash
terraform destroy -var-file=terraform.tfvars
```

### Selective Cleanup

```bash
# Destroy only DynamoDB table
terraform destroy -target=aws_dynamodb_table.chat_messages

# Destroy only IAM roles
terraform destroy -target=aws_iam_role.lambda_role
```

---

## 📊 Cost Estimation

### DynamoDB (PAY_PER_REQUEST)

- **Write:** $1.25 per 1 million writes
- **Read:** $0.25 per 1 million reads
- **Storage:** $0.25 per GB/month

For 245 messages (~500KB):

- **Storage cost:** ~$0.00013/month
- **No minimum charges** (pay only for what you use)

### Lambda

- **Free tier:** 1 million requests/month
- **Duration:** $0.0000166667 per GB-second

---

## 🔒 Security Best Practices

- ✅ IAM roles with least privilege
- ✅ DynamoDB encryption at rest
- ✅ Point-in-time recovery enabled
- ✅ VPC endpoints available
- ✅ CloudTrail logging available

---

## 📖 Further Reading

- [MIGRATION_RUNBOOK.md](./MIGRATION_RUNBOOK.md) - Complete step-by-step guide
- [Terraform AWS Provider](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [DynamoDB Best Practices](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/best-practices.html)
- [AWS Lambda Best Practices](https://docs.aws.amazon.com/lambda/latest/dg/best-practices.html)

---

## 🆘 Support

For issues or questions:

1. Check [MIGRATION_RUNBOOK.md](./MIGRATION_RUNBOOK.md) Troubleshooting section
2. Review AWS CloudWatch Logs
3. Run verification scripts

---

**Version:** 1.0  
**Last Updated:** 2025-11-19  
**Target AWS Region:** eu-central-1 (Frankfurt)
