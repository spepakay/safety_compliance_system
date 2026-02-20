"""
MongoDB Storage for Event Service
Handles event storage and retrieval from MongoDB
"""
import logging
import time
from typing import Dict, List, Optional
from datetime import datetime
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, ConnectionFailure

logger = logging.getLogger(__name__)


class MongoEventStorage:
    """
    MongoDB storage for safety compliance events
    """
    
    def __init__(self,
                 mongo_uri: str = 'mongodb://localhost:27017/',
                 db_name: str = 'safety_compliance',
                 collection_name: str = 'events'):
        """
        Initialize MongoDB storage
        
        Args:
            mongo_uri: MongoDB connection URI
            db_name: Database name
            collection_name: Collection name for events
        """
        self.mongo_uri = mongo_uri
        self.db_name = db_name
        self.collection_name = collection_name
        
        try:
            self.client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
            self.db = self.client[db_name]
            self.collection = self.db[collection_name]
            
            # Create indexes for efficient queries
            self.collection.create_index([('event_id', 1)], unique=True)
            self.collection.create_index([('camera_id', 1)])
            self.collection.create_index([('timestamp', -1)])
            self.collection.create_index([('rule_id', 1)])
            self.collection.create_index([('severity', 1)])
            self.collection.create_index([('status', 1)])
            
            # Test connection
            self.client.admin.command('ping')
            logger.info(f"Connected to MongoDB: {mongo_uri}/{db_name}/{collection_name}")
            
        except ConnectionFailure as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
        except Exception as e:
            logger.error(f"Error initializing MongoDB storage: {e}", exc_info=True)
            raise
    
    def store_event(self, event_data: Dict, kafka_metadata: Optional[Dict] = None) -> str:
        """
        Store event in MongoDB
        
        Args:
            event_data: Event data dictionary
            kafka_metadata: Optional Kafka metadata (topic, partition, offset)
            
        Returns:
            MongoDB document ID
        """
        try:
            # Prepare document
            document = {
                'event_id': event_data.get('id') or event_data.get('event_id'),
                'camera_id': event_data.get('camera_id'),
                'rule_id': event_data.get('rule_id'),
                'timestamp': event_data.get('timestamp'),
                'severity': event_data.get('severity'),
                'status': event_data.get('status', 'new'),
                'track_ids': event_data.get('track_ids', []),
                'bboxes': event_data.get('bboxes', []),
                'zone_id': event_data.get('zone_id'),
                'details': event_data.get('details', {}),
                'confidence': event_data.get('confidence', 0.0),
                'snapshot_key': event_data.get('snapshot_key'),
                'video_clip_key': event_data.get('video_clip_key'),
                'acknowledged_by': event_data.get('acknowledged_by'),
                'acknowledged_at': event_data.get('acknowledged_at'),
                'notes': event_data.get('notes'),
                'created_at': event_data.get('created_at', time.time()),
                'stored_at': datetime.utcnow(),
                'source': event_data.get('source', 'edge_device'),
                'device_type': event_data.get('device_type', 'cpu')
            }
            
            # Add Kafka metadata if provided
            if kafka_metadata:
                document['kafka_metadata'] = {
                    'topic': kafka_metadata.get('topic'),
                    'partition': kafka_metadata.get('partition'),
                    'offset': kafka_metadata.get('offset'),
                    'consumed_at': datetime.utcnow()
                }
            
            # Insert document (handle duplicates gracefully)
            try:
                result = self.collection.insert_one(document)
                logger.debug(f"Event stored in MongoDB: {document['event_id']} (MongoDB ID: {result.inserted_id})")
                return str(result.inserted_id)
            except DuplicateKeyError:
                # Event already exists (idempotency)
                logger.debug(f"Event already exists in MongoDB: {document['event_id']}")
                existing = self.collection.find_one({'event_id': document['event_id']})
                return str(existing['_id'])
                
        except Exception as e:
            logger.error(f"Failed to store event in MongoDB: {e}", exc_info=True)
            raise
    
    def get_event(self, event_id: str) -> Optional[Dict]:
        """
        Get event by ID
        
        Args:
            event_id: Event identifier
            
        Returns:
            Event document or None
        """
        try:
            document = self.collection.find_one({'event_id': event_id})
            if document:
                # Convert ObjectId to string
                document['_id'] = str(document['_id'])
            return document
        except Exception as e:
            logger.error(f"Failed to get event from MongoDB: {e}")
            return None
    
    def update_event_status(self,
                           event_id: str,
                           status: str,
                           acknowledged_by: Optional[str] = None,
                           notes: Optional[str] = None) -> bool:
        """
        Update event status
        
        Args:
            event_id: Event identifier
            status: New status
            acknowledged_by: User who acknowledged
            notes: Optional notes
            
        Returns:
            True if updated successfully
        """
        try:
            update_data = {
                'status': status,
                'updated_at': datetime.utcnow()
            }
            
            if acknowledged_by:
                update_data['acknowledged_by'] = acknowledged_by
                update_data['acknowledged_at'] = datetime.utcnow()
            
            if notes:
                update_data['notes'] = notes
            
            result = self.collection.update_one(
                {'event_id': event_id},
                {'$set': update_data}
            )
            
            return result.modified_count > 0
            
        except Exception as e:
            logger.error(f"Failed to update event status in MongoDB: {e}")
            return False
    
    def list_events(self,
                   camera_id: Optional[str] = None,
                   rule_id: Optional[str] = None,
                   severity: Optional[str] = None,
                   status: Optional[str] = None,
                   from_timestamp: Optional[float] = None,
                   to_timestamp: Optional[float] = None,
                   limit: int = 100,
                   skip: int = 0) -> List[Dict]:
        """
        List events with filtering
        
        Args:
            camera_id: Filter by camera ID
            rule_id: Filter by rule ID
            severity: Filter by severity
            status: Filter by status
            from_timestamp: Filter from timestamp
            to_timestamp: Filter to timestamp
            limit: Maximum number of results
            skip: Number of results to skip
            
        Returns:
            List of event documents
        """
        try:
            query = {}
            
            if camera_id:
                query['camera_id'] = camera_id
            if rule_id:
                query['rule_id'] = rule_id
            if severity:
                query['severity'] = severity
            if status:
                query['status'] = status
            if from_timestamp:
                query['timestamp'] = {'$gte': from_timestamp}
            if to_timestamp:
                if 'timestamp' in query:
                    query['timestamp']['$lte'] = to_timestamp
                else:
                    query['timestamp'] = {'$lte': to_timestamp}
            
            cursor = self.collection.find(query).sort('timestamp', -1).skip(skip).limit(limit)
            events = list(cursor)
            
            # Convert ObjectId to string
            for event in events:
                event['_id'] = str(event['_id'])
            
            return events
            
        except Exception as e:
            logger.error(f"Failed to list events from MongoDB: {e}")
            return []
    
    def get_stats(self,
                  camera_id: Optional[str] = None,
                  from_timestamp: Optional[float] = None,
                  to_timestamp: Optional[float] = None) -> Dict:
        """
        Get event statistics
        
        Args:
            camera_id: Filter by camera ID
            from_timestamp: Filter from timestamp
            to_timestamp: Filter to timestamp
            
        Returns:
            Statistics dictionary
        """
        try:
            query = {}
            if camera_id:
                query['camera_id'] = camera_id
            if from_timestamp:
                query['timestamp'] = {'$gte': from_timestamp}
            if to_timestamp:
                if 'timestamp' in query:
                    query['timestamp']['$lte'] = to_timestamp
                else:
                    query['timestamp'] = {'$lte': to_timestamp}
            
            total = self.collection.count_documents(query)
            
            # Aggregate by severity
            pipeline = [
                {'$match': query},
                {'$group': {'_id': '$severity', 'count': {'$sum': 1}}}
            ]
            by_severity = {doc['_id']: doc['count'] for doc in self.collection.aggregate(pipeline)}
            
            # Aggregate by status
            pipeline = [
                {'$match': query},
                {'$group': {'_id': '$status', 'count': {'$sum': 1}}}
            ]
            by_status = {doc['_id']: doc['count'] for doc in self.collection.aggregate(pipeline)}
            
            # Aggregate by rule
            pipeline = [
                {'$match': query},
                {'$group': {'_id': '$rule_id', 'count': {'$sum': 1}}}
            ]
            by_rule = {doc['_id']: doc['count'] for doc in self.collection.aggregate(pipeline)}
            
            return {
                'total_events': total,
                'by_severity': by_severity,
                'by_status': by_status,
                'by_rule': by_rule
            }
            
        except Exception as e:
            logger.error(f"Failed to get stats from MongoDB: {e}")
            return {}
    
    def close(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")

