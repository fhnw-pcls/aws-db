#!/usr/bin/env python3
"""
Data Migration Script: Azure Cosmos DB → AWS DynamoDB

Part 02.2 Implementation:
- Exports chat history from Azure Cosmos DB
- Transforms data format if necessary
- Imports into AWS DynamoDB
- Handles incremental/differential syncing

Prerequisites:
- Azure CLI authenticated
- AWS CLI authenticated
- Python 3.9+
- Required packages: azure-cosmos, boto3
"""

import json
import sys
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Any
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

try:
    from azure.cosmos import CosmosClient
    import boto3
except ImportError:
    logger.error("Required packages not installed. Run: pip install azure-cosmos boto3")
    sys.exit(1)


class CosmosDBExporter:
    """Export data from Azure Cosmos DB"""
    
    def __init__(self, endpoint: str, key: str, database: str, container: str):
        """Initialize Cosmos DB client"""
        self.client = CosmosClient(endpoint, key)
        self.database = self.client.get_database_client(database)
        self.container = self.database.get_container_client(container)
        logger.info(f"Connected to Cosmos DB: {database}/{container}")
    
    def get_all_messages(self) -> List[Dict[str, Any]]:
        """Get all messages from Cosmos DB"""
        logger.info("Fetching all messages from Cosmos DB...")
        
        query = "SELECT * FROM c ORDER BY c.timestamp DESC"
        messages = list(self.container.query_items(query=query, enable_cross_partition_query=True))
        
        logger.info(f"Retrieved {len(messages)} messages from Cosmos DB")
        return messages
    
    def get_messages_since(self, since_timestamp: int) -> List[Dict[str, Any]]:
        """Get messages modified after a specific timestamp (incremental sync)"""
        logger.info(f"Fetching messages since timestamp {since_timestamp}...")
        
        query = f"SELECT * FROM c WHERE c.timestamp > {since_timestamp} ORDER BY c.timestamp DESC"
        messages = list(self.container.query_items(query=query, enable_cross_partition_query=True))
        
        logger.info(f"Retrieved {len(messages)} new/updated messages since {since_timestamp}")
        return messages
    
    def close(self):
        """Close the connection"""
        self.client.close()


class DynamoDBImporter:
    """Import data to AWS DynamoDB"""
    
    def __init__(self, table_name: str, region: str = 'eu-central-1'):
        """Initialize DynamoDB client"""
        self.dynamodb = boto3.resource('dynamodb', region_name=region)
        self.table = self.dynamodb.Table(table_name)
        self.table_name = table_name
        logger.info(f"Connected to DynamoDB table: {table_name} in {region}")
    
    def transform_message(self, cosmos_message: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform Cosmos DB message format to DynamoDB format
        
        Cosmos DB format:
        {
            "id": "main-conversation-1763563451930",
            "conversation_id": "main-conversation",
            "timestamp": 1763563451930,
            "source_chatbot": "eliza",
            "target_chatbot": "roberta",
            "message": "...",
            "_rid": "...",
            "_self": "...",
            "_etag": "...",
            "_attachments": "...",
            "_ts": 1763563453
        }
        
        DynamoDB format:
        {
            "conversation_id": "main-conversation",
            "timestamp": 1763563451930,
            "id": "main-conversation-1763563451930",
            "source_chatbot": "eliza",
            "target_chatbot": "roberta",
            "message": "...",
            "cosmos_etag": "...",
            "cosmos_ts": 1763563453,
            "imported_at": <current_timestamp>
        }
        """
        
        dynamodb_message = {
            "conversation_id": cosmos_message.get("conversation_id", "main-conversation"),
            "timestamp": int(cosmos_message.get("timestamp", 0)),
            "id": cosmos_message.get("id", ""),
            "source_chatbot": cosmos_message.get("source_chatbot", ""),
            "target_chatbot": cosmos_message.get("target_chatbot", ""),
            "message": cosmos_message.get("message", ""),
            "cosmos_etag": cosmos_message.get("_etag", ""),
            "cosmos_ts": int(cosmos_message.get("_ts", 0)),
            "imported_at": int(datetime.now().timestamp() * 1000)
        }
        
        return dynamodb_message
    
    def import_messages(self, messages: List[Dict[str, Any]], batch_size: int = 25) -> Dict[str, int]:
        """
        Import messages to DynamoDB with batch writing
        
        Args:
            messages: List of messages from Cosmos DB
            batch_size: Batch write size (max 25 for DynamoDB)
        
        Returns:
            Statistics dict with success/failure counts
        """
        stats = {
            "total": len(messages),
            "success": 0,
            "failed": 0,
            "errors": []
        }
        
        logger.info(f"Starting batch import of {len(messages)} messages...")
        
        with self.table.batch_writer(batch_size=batch_size) as batch:
            for i, cosmos_message in enumerate(messages):
                try:
                    dynamodb_message = self.transform_message(cosmos_message)
                    batch.put_item(Item=dynamodb_message)
                    stats["success"] += 1
                    
                    if (i + 1) % 100 == 0:
                        logger.info(f"Processed {i + 1}/{len(messages)} messages...")
                    
                except Exception as e:
                    stats["failed"] += 1
                    error_msg = f"Message ID {cosmos_message.get('id')}: {str(e)}"
                    stats["errors"].append(error_msg)
                    logger.error(f"Failed to import message: {error_msg}")
        
        logger.info(f"Import completed: {stats['success']} success, {stats['failed']} failed")
        return stats
    
    def verify_import(self) -> Dict[str, Any]:
        """Verify import by scanning DynamoDB table"""
        logger.info("Verifying import...")
        
        response = self.table.scan()
        item_count = response.get('Count', 0)
        
        verification = {
            "table_name": self.table_name,
            "item_count": item_count,
            "scan_count": response.get('ScannedCount', 0),
            "timestamp": datetime.now().isoformat()
        }
        
        logger.info(f"Verification: {item_count} items in DynamoDB table")
        return verification


class MigrationOrchestrator:
    """Orchestrate the full migration process"""
    
    def __init__(
        self,
        cosmos_endpoint: str,
        cosmos_key: str,
        cosmos_database: str,
        cosmos_container: str,
        dynamodb_table: str,
        aws_region: str = 'eu-central-1'
    ):
        """Initialize migration components"""
        self.exporter = CosmosDBExporter(cosmos_endpoint, cosmos_key, cosmos_database, cosmos_container)
        self.importer = DynamoDBImporter(dynamodb_table, aws_region)
    
    def full_migration(self) -> Dict[str, Any]:
        """Execute full data migration from Cosmos DB to DynamoDB"""
        logger.info("=" * 80)
        logger.info("STARTING FULL MIGRATION: Azure Cosmos DB → AWS DynamoDB")
        logger.info("=" * 80)
        
        start_time = datetime.now()
        
        try:
            # Export from Cosmos DB
            messages = self.exporter.get_all_messages()
            
            # Import to DynamoDB
            import_stats = self.importer.import_messages(messages)
            
            # Verify
            verification = self.importer.verify_import()
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            result = {
                "status": "success",
                "migration_type": "full",
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "duration_seconds": duration,
                "messages_exported": len(messages),
                "import_stats": import_stats,
                "verification": verification
            }
            
            logger.info("=" * 80)
            logger.info("MIGRATION COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            logger.info(json.dumps(result, indent=2))
            
            return result
            
        except Exception as e:
            logger.error(f"Migration failed: {str(e)}", exc_info=True)
            return {
                "status": "failed",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
        finally:
            self.exporter.close()
    
    def incremental_sync(self, since_hours: int = 1) -> Dict[str, Any]:
        """Execute incremental sync (Part 02.2: sync only diff)"""
        logger.info("=" * 80)
        logger.info(f"STARTING INCREMENTAL SYNC: Last {since_hours} hour(s)")
        logger.info("=" * 80)
        
        start_time = datetime.now()
        since_timestamp = int((datetime.now() - timedelta(hours=since_hours)).timestamp() * 1000)
        
        try:
            # Export new/modified messages
            messages = self.exporter.get_messages_since(since_timestamp)
            
            if not messages:
                logger.info("No new messages to sync")
                return {
                    "status": "success",
                    "migration_type": "incremental",
                    "messages_synced": 0,
                    "timestamp": datetime.now().isoformat()
                }
            
            # Import to DynamoDB
            import_stats = self.importer.import_messages(messages)
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            result = {
                "status": "success",
                "migration_type": "incremental",
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "duration_seconds": duration,
                "messages_synced": len(messages),
                "import_stats": import_stats,
                "since_hours": since_hours
            }
            
            logger.info("=" * 80)
            logger.info("INCREMENTAL SYNC COMPLETED")
            logger.info("=" * 80)
            logger.info(json.dumps(result, indent=2))
            
            return result
            
        except Exception as e:
            logger.error(f"Incremental sync failed: {str(e)}", exc_info=True)
            return {
                "status": "failed",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
        finally:
            self.exporter.close()


def main():
    parser = argparse.ArgumentParser(
        description='Migrate chat data from Azure Cosmos DB to AWS DynamoDB'
    )
    
    # Cosmos DB arguments
    parser.add_argument(
        '--cosmos-endpoint',
        required=True,
        help='Azure Cosmos DB endpoint'
    )
    parser.add_argument(
        '--cosmos-key',
        required=True,
        help='Azure Cosmos DB primary key'
    )
    parser.add_argument(
        '--cosmos-database',
        default='chatdb',
        help='Cosmos DB database name (default: chatdb)'
    )
    parser.add_argument(
        '--cosmos-container',
        default='messages',
        help='Cosmos DB container name (default: messages)'
    )
    
    # DynamoDB arguments
    parser.add_argument(
        '--dynamodb-table',
        required=True,
        help='AWS DynamoDB table name'
    )
    parser.add_argument(
        '--aws-region',
        default='eu-central-1',
        help='AWS region (default: eu-central-1)'
    )
    
    # Migration type
    parser.add_argument(
        '--migration-type',
        choices=['full', 'incremental'],
        default='full',
        help='Migration type: full or incremental (default: full)'
    )
    parser.add_argument(
        '--since-hours',
        type=int,
        default=1,
        help='For incremental sync: hours to look back (default: 1)'
    )
    
    args = parser.parse_args()
    
    # Create orchestrator
    orchestrator = MigrationOrchestrator(
        cosmos_endpoint=args.cosmos_endpoint,
        cosmos_key=args.cosmos_key,
        cosmos_database=args.cosmos_database,
        cosmos_container=args.cosmos_container,
        dynamodb_table=args.dynamodb_table,
        aws_region=args.aws_region
    )
    
    # Execute migration
    if args.migration_type == 'full':
        result = orchestrator.full_migration()
    else:
        result = orchestrator.incremental_sync(since_hours=args.since_hours)
    
    # Return exit code
    sys.exit(0 if result['status'] == 'success' else 1)


if __name__ == '__main__':
    main()
