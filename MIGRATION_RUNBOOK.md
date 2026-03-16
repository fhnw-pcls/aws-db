# PCLS Migration Runbook

## Azure Container Apps → AWS Lambda

## Part 02.1 (Compute Only) + Part 02.2 (With Data Migration)

---

## 📋 TABLE OF CONTENTS

1. [Prerequisites & Setup](#prerequisites--setup)
2. [Part 02.1: Compute Migration (Functions Only)](#part-021-compute-migration)
3. [Part 02.2: Full Migration with Data](#part-022-full-migration-with-data)
4. [Verification & Testing](#verification--testing)
5. [Rollback Plan](#rollback-plan)
6. [Troubleshooting](#troubleshooting)

---

## Prerequisites & Setup

### Required Tooling

```bash
# AWS CLI
aws --version  # Must be >= 2.0

# Terraform
terraform version  # Must be >= 1.0

# Python
python3 --version  # Must be >= 3.9

# Azure CLI (for data export from Cosmos DB)
az --version  # Must be >= 2.40

# Additional Python packages
pip install azure-cosmos boto3
```

### Pre-Requisites

#### 1. Azure Resources (Current Environment)

- ✅ Azure Cosmos DB with chat messages

  - Database: `chatdb`
  - Container: `messages`
  - Partition Key: `/conversation_id`

- ✅ Azure Functions deployed

  - `func-eliza-*`
  - `func-roberta-*`
  - `func-connecting-worlds-*`

- ✅ AI Foundry Account with model deployment
  - Endpoint: Known
  - Model: `gpt-4.1-nano`

#### 2. AWS Setup

```bash
# 1. AWS Account with appropriate permissions
aws sts get-caller-identity  # Verify authentication

# 2. Configure AWS credentials
aws configure

# 3. Set default region
export AWS_REGION=eu-central-1

# 4. Verify AWS access
aws dynamodb list-tables --region eu-central-1
```

#### 3. Azure Cosmos DB Credentials

```bash
# Get Cosmos DB endpoint and key
COSMOS_ENDPOINT=$(az cosmosdb show \
  --resource-group pcls \
  --name cosmos-kb647lryzttcy \
  --query documentEndpoint -o tsv)

COSMOS_KEY=$(az cosmosdb keys list \
  --resource-group pcls \
  --name cosmos-kb647lryzttcy \
  --query primaryMasterKey -o tsv)

echo "Cosmos Endpoint: $COSMOS_ENDPOINT"
echo "Cosmos Key: $COSMOS_KEY"
```

---

## Part 02.1: Compute Migration (Functions Only)

### Step 1: Deploy AWS Infrastructure

```bash
cd aws-iac

# 1. Initialize Terraform
terraform init

# 2. Plan the deployment
terraform plan -var="environment=prod" -out=tfplan

# 3. Apply the plan
terraform apply tfplan

# 4. Get outputs
terraform output

# Store for later use
terraform output -json > aws-outputs.json
```

**What gets created:**

- ✅ DynamoDB table: `pcls-chat-messages-prod`
- ✅ IAM roles for Lambda
- ✅ CloudWatch Log groups
- ✅ SSM parameters for environment variables

### Step 2: Prepare Azure Functions for AWS

#### Update connecting-worlds Configuration

```yaml
# bots/connecting-worlds/src/main/resources/application.yaml

# Option A: Keep Azure Cosmos DB (no changes needed)
cosmosdb:
  enabled: true
  endpoint: ${COSMOSDB_ENDPOINT:}
  key: ${COSMOSDB_KEY:}
  database: ${COSMOSDB_DATABASE:chatdb}
  container: ${COSMOSDB_CONTAINER:messages}
# Option B: Switch to AWS DynamoDB (Alternative)
# This would require code changes - not recommended for Part 02.1
```

For Part 02.1 (compute-only migration), the bots keep using Azure Cosmos DB.

### Step 3: Create Lambda Wrapper Functions

Create Lambda functions that call the same business logic:

```bash
# Create directory structure
mkdir -p aws-lambda/{eliza,roberta,connecting-worlds}

# Copy the business logic from Azure Functions
# (This step is manual or automated via CI/CD)
```

**Lambda Function Template (Python):**

```python
import json
import urllib.request
from os import environ

def lambda_handler(event, context):
    """Lambda wrapper for chatbot functions"""

    # Get message from event
    message = event.get('queryStringParameters', {}).get('message', '')

    if not message:
        return {
            'statusCode': 400,
            'body': json.dumps({'error': 'No message provided'})
        }

    # Call the chatbot service
    # (This would be the actual bot logic or call to Azure Functions)
    response = call_chatbot(message)

    return {
        'statusCode': 200,
        'body': response
    }
```

### Step 4: Update DNS/API Endpoints

If using API Gateway:

```bash
# Create API Gateway (manual or via Terraform)
aws apigateway create-rest-api \
  --name pcls-api \
  --region eu-central-1

# Update application.yaml to point to new endpoints
# (This would be done in the connecting-worlds configuration)
```

**Update bots' configuration:**

```yaml
# bots/connecting-worlds/src/main/resources/application.yaml
app:
  chatbots:
    - name: eliza
      url: https://api.aws.example.com/eliza?message=
    - name: roberta
      url: https://api.aws.example.com/roberta?message=
```

---

## Part 02.2: Full Migration with Data

### Step 1: Export Data from Azure Cosmos DB

```bash
# Set environment variables
export COSMOS_ENDPOINT="https://cosmos-kb647lryzttcy.documents.azure.com:443/"
export COSMOS_KEY="your-primary-key"
export DYNAMODB_TABLE="pcls-chat-messages-prod"

# Verify connectivity
python3 -c "
from azure.cosmos import CosmosClient
client = CosmosClient(endpoint='$COSMOS_ENDPOINT', credential='$COSMOS_KEY')
print('✅ Connected to Cosmos DB')
"
```

### Step 2: Run Full Migration

```bash
python3 migrate_data.py \
  --cosmos-endpoint "$COSMOS_ENDPOINT" \
  --cosmos-key "$COSMOS_KEY" \
  --cosmos-database chatdb \
  --cosmos-container messages \
  --dynamodb-table pcls-chat-messages-prod \
  --aws-region eu-central-1 \
  --migration-type full
```

**Expected Output:**

```
2025-11-19 10:30:00 - root - INFO - Connected to Cosmos DB: chatdb/messages
2025-11-19 10:30:01 - root - INFO - Connected to DynamoDB table: pcls-chat-messages-prod in eu-central-1
2025-11-19 10:30:01 - root - INFO - Fetching all messages from Cosmos DB...
2025-11-19 10:30:05 - root - INFO - Retrieved 245 messages from Cosmos DB
2025-11-19 10:30:05 - root - INFO - Starting batch import of 245 messages...
2025-11-19 10:30:15 - root - INFO - Import completed: 245 success, 0 failed
2025-11-19 10:30:16 - root - INFO - Verification: 245 items in DynamoDB table
================================================================================
MIGRATION COMPLETED SUCCESSFULLY
================================================================================
```

### Step 3: Verify Data Integrity

```bash
# Check message count in DynamoDB
aws dynamodb scan \
  --table-name pcls-chat-messages-prod \
  --select COUNT \
  --region eu-central-1

# Query specific conversation
aws dynamodb query \
  --table-name pcls-chat-messages-prod \
  --key-condition-expression "conversation_id = :cid" \
  --expression-attribute-values '{":cid":{"S":"main-conversation"}}' \
  --region eu-central-1 \
  --max-items 5
```

### Step 4: Enable Continuous Sync (Incremental)

For live systems, run periodic incremental syncs:

```bash
# Setup Lambda for periodic sync
# (Run every 5 minutes during migration window)

aws events put-rule \
  --name pcls-incremental-sync \
  --schedule-expression "rate(5 minutes)" \
  --region eu-central-1

# Or run manual incremental sync
python3 migrate_data.py \
  --cosmos-endpoint "$COSMOS_ENDPOINT" \
  --cosmos-key "$COSMOS_KEY" \
  --dynamodb-table pcls-chat-messages-prod \
  --aws-region eu-central-1 \
  --migration-type incremental \
  --since-hours 1
```

### Step 5: Update AWS Lambda to Use DynamoDB

Update the Lambda functions to read from DynamoDB instead of Cosmos DB:

```python
# aws-lambda/connecting-worlds/handler.py

import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource('dynamodb', region_name='eu-central-1')
table = dynamodb.Table('pcls-chat-messages-prod')

def get_chat_history(conversation_id='main-conversation'):
    """Get chat history from DynamoDB"""

    response = table.query(
        KeyConditionExpression=Key('conversation_id').eq(conversation_id)
    )

    return response.get('Items', [])

def save_message(conversation_id, timestamp, source, target, message):
    """Save message to DynamoDB"""

    table.put_item(Item={
        'conversation_id': conversation_id,
        'timestamp': timestamp,
        'id': f"{conversation_id}-{timestamp}",
        'source_chatbot': source,
        'target_chatbot': target,
        'message': message,
        'imported_at': int(datetime.now().timestamp() * 1000)
    })
```

---

## Verification & Testing

### Pre-Migration Testing

```bash
# 1. Verify Cosmos DB connectivity
./scripts/test-cosmos-connection.sh

# 2. Verify AWS DynamoDB connectivity
./scripts/test-dynamodb-connection.sh

# 3. Test data export (small sample)
python3 migrate_data.py \
  --cosmos-endpoint "$COSMOS_ENDPOINT" \
  --cosmos-key "$COSMOS_KEY" \
  --dynamodb-table pcls-chat-messages-test \
  --aws-region eu-central-1 \
  --migration-type full \
  --dry-run
```

### Post-Migration Testing

```bash
# 1. Verify all messages migrated
COSMOS_COUNT=$(az cosmosdb database list-metrics \
  --resource-group pcls \
  --name cosmos-kb647lryzttcy \
  --database-id chatdb \
  --filter "Requests")

DYNAMODB_COUNT=$(aws dynamodb scan \
  --table-name pcls-chat-messages-prod \
  --select COUNT \
  --query 'Count' \
  --output text)

echo "Cosmos DB count: $COSMOS_COUNT"
echo "DynamoDB count: $DYNAMODB_COUNT"

# 2. Verify data integrity (sample check)
python3 scripts/verify-migration.py

# 3. Test chat functionality
curl -X POST https://api.aws.example.com/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Test message"}'

# 4. Verify chat history is retrieved from AWS
curl https://api.aws.example.com/history
```

---

## Rollback Plan

### If Something Goes Wrong

#### Option 1: Keep Azure as Primary (Recommended for Part 02.1)

```bash
# Update API endpoints back to Azure
# No data loss - Cosmos DB still has all data

# Revert connecting-worlds configuration
git checkout -- bots/connecting-worlds/src/main/resources/application.yaml

# Redeploy Azure Functions
cd azure-iac
terraform apply -var="redeploy=true"
```

#### Option 2: Restore from DynamoDB Backup

```bash
# DynamoDB has Point-in-Time Recovery enabled
# Restore from a backup

aws dynamodb restore-table-from-backup \
  --target-table-name pcls-chat-messages-prod-restored \
  --backup-arn arn:aws:dynamodb:eu-central-1:*:table/pcls-chat-messages-prod/backup/* \
  --region eu-central-1
```

#### Option 3: Restore Cosmos DB from Backup

```bash
# Restore from Azure backup
az cosmosdb restore \
  --resource-group pcls \
  --account-name cosmos-kb647lryzttcy \
  --restore-timestamp "2025-11-19T10:00:00Z" \
  --restore-source cosmos-kb647lryzttcy-backup
```

---

## Troubleshooting

### Issue: Data Not Migrating

```bash
# 1. Check Cosmos DB connectivity
python3 -c "
from azure.cosmos import CosmosClient
client = CosmosClient('$COSMOS_ENDPOINT', '$COSMOS_KEY')
db = client.get_database_client('chatdb')
print('✅ Connected')
"

# 2. Check AWS credentials
aws sts get-caller-identity

# 3. Enable debug logging
LOGLEVEL=DEBUG python3 migrate_data.py ...
```

### Issue: Rate Limiting on DynamoDB

```bash
# If getting provisioned throughput exceeded errors:

# Option 1: Use on-demand billing (already set)
# Option 2: Increase provisioned throughput (manual scaling)
aws dynamodb update-table \
  --table-name pcls-chat-messages-prod \
  --billing-mode PROVISIONED \
  --provisioned-throughput ReadCapacityUnits=100,WriteCapacityUnits=100

# Option 3: Reduce batch size
python3 migrate_data.py ... --batch-size 5
```

### Issue: Incremental Sync Missing Messages

```bash
# Check if messages are being created during sync window
az cosmosdb query \
  --resource-group pcls \
  --name cosmos-kb647lryzttcy \
  --database-id chatdb \
  --collection-id messages \
  --query-text "SELECT * FROM c WHERE c._ts > @timestamp" \
  --query-parameters "@timestamp=$(date +%s)"
```

---

## Timeline & Risks

### Recommended Timeline

| Phase                             | Duration  | Risk   |
| --------------------------------- | --------- | ------ |
| Preparation & Testing (Part 02.1) | 1-2 days  | Low    |
| Data Migration (Part 02.2)        | 2-4 hours | Medium |
| Verification & Cutover            | 1-2 hours | High   |
| Monitoring & Cleanup              | 2-3 days  | Low    |

### Risk Assessment

| Component            | Risk   | Mitigation                                  |
| -------------------- | ------ | ------------------------------------------- |
| Data Loss            | Medium | Cosmos DB backups enabled, incremental sync |
| Service Interruption | High   | Blue-green deployment, rapid rollback       |
| Rate Limiting        | Medium | On-demand DynamoDB pricing                  |
| API Routing          | Medium | DNS failover pre-configured                 |

---

## Automation Scripts

### `scripts/test-cosmos-connection.sh`

```bash
#!/bin/bash
az cosmosdb collection list \
  --resource-group pcls \
  --database-name chatdb \
  --name cosmos-kb647lryzttcy

echo "✅ Cosmos DB connection successful"
```

### `scripts/test-dynamodb-connection.sh`

```bash
#!/bin/bash
aws dynamodb list-tables --region eu-central-1

aws dynamodb describe-table \
  --table-name pcls-chat-messages-prod \
  --region eu-central-1

echo "✅ DynamoDB connection successful"
```

---

## Success Criteria

Migration is complete when:

- ✅ All 245+ messages migrated to DynamoDB
- ✅ Chat history accessible from AWS Lambda
- ✅ Zero message loss verified
- ✅ < 100ms latency for chat queries
- ✅ Incremental sync running automatically
- ✅ Azure Functions safely decommissioned (post Phase 2)

---

**Document Version:** 1.0  
**Last Updated:** 2025-11-19  
**Owner:** Infrastructure Team
