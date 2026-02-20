"""
MongoDB Client for Alarm Queries and Statistics
Provides comprehensive access to alarm data from MongoDB
"""
import logging
from pymongo import MongoClient
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from bson import ObjectId

logger = logging.getLogger(__name__)


class AlarmMongoClient:
    """
    MongoDB client for querying alarms and generating statistics
    """
    
    def __init__(self, host: str = 'localhost', port: int = 27017, 
                 db_name: str = 'safety_compliance', collection: str = 'alerts'):
        """
        Initialize MongoDB client
        
        Args:
            host: MongoDB host
            port: MongoDB port
            db_name: Database name
            collection: Collection name for alarms
        """
        self.host = host
        self.port = port
        self.db_name = db_name
        self.collection_name = collection
        
        try:
            self.client = MongoClient(host, port, serverSelectionTimeoutMS=5000)
            self.db = self.client[db_name]
            self.alerts_collection = self.db[collection]
            # Test connection
            self.client.server_info()
            logger.info(f"Connected to MongoDB: {host}:{port}/{db_name}")
            self._connected = True
        except Exception as e:
            logger.warning(f"Failed to connect to MongoDB: {e}. App will work in limited mode.")
            self._connected = False
            # Create dummy client to avoid errors
            self.client = None
            self.db = None
            self.alerts_collection = None
    
    def get_alarms(self, 
                   camera_id: Optional[str] = None,
                   alert_type: Optional[str] = None,
                   severity: Optional[str] = None,
                   status: Optional[str] = None,
                   from_timestamp: Optional[datetime] = None,
                   to_timestamp: Optional[datetime] = None,
                   limit: int = 100,
                   skip: int = 0,
                   sort_by: str = 'timestamp',
                   sort_order: int = -1) -> List[Dict]:
        """
        Query alarms with filters
        
        Args:
            camera_id: Filter by camera ID
            alert_type: Filter by alert type (ppe_violation, smoke_fire, unsafe_action, etc.)
            severity: Filter by severity (critical, high, medium, low)
            status: Filter by status (pending, confirmed, false_alarm)
            from_timestamp: Start time filter
            to_timestamp: End time filter
            limit: Maximum number of results
            skip: Number of results to skip
            sort_by: Field to sort by
            sort_order: Sort order (1 for ascending, -1 for descending)
        
        Returns:
            List of alarm documents
        """
        if not self._connected or not self.alerts_collection:
            logger.warning("MongoDB not connected, returning empty list")
            return []
        
        query = {}
        
        if camera_id:
            query['camera_id'] = camera_id
        if alert_type:
            query['alert_type'] = alert_type
        if severity:
            query['severity'] = severity
        if status:
            query['status'] = status
        if from_timestamp or to_timestamp:
            query['timestamp'] = {}
            if from_timestamp:
                query['timestamp']['$gte'] = from_timestamp
            if to_timestamp:
                query['timestamp']['$lte'] = to_timestamp
        
        try:
            cursor = self.alerts_collection.find(query)
            cursor = cursor.sort(sort_by, sort_order)
            cursor = cursor.skip(skip).limit(limit)
            
            alarms = list(cursor)
            # Convert ObjectId to string for JSON serialization
            for alarm in alarms:
                if '_id' in alarm:
                    alarm['_id'] = str(alarm['_id'])
                # Convert datetime to timestamp if needed
                if 'timestamp' in alarm and isinstance(alarm['timestamp'], datetime):
                    alarm['timestamp_iso'] = alarm['timestamp'].isoformat()
                    alarm['timestamp'] = alarm['timestamp'].timestamp()
            
            return alarms
        except Exception as e:
            logger.error(f"Error querying alarms: {e}")
            return []
    
    def get_alarm_by_id(self, alarm_id: str) -> Optional[Dict]:
        """Get single alarm by ID"""
        if not self._connected or not self.alerts_collection:
            return None
        
        try:
            alarm = self.alerts_collection.find_one({'_id': ObjectId(alarm_id)})
            if alarm:
                alarm['_id'] = str(alarm['_id'])
                if 'timestamp' in alarm and isinstance(alarm['timestamp'], datetime):
                    alarm['timestamp_iso'] = alarm['timestamp'].isoformat()
                    alarm['timestamp'] = alarm['timestamp'].timestamp()
            return alarm
        except Exception as e:
            logger.error(f"Error getting alarm {alarm_id}: {e}")
            return None
    
    def get_statistics(self,
                      camera_id: Optional[str] = None,
                      from_timestamp: Optional[datetime] = None,
                      to_timestamp: Optional[datetime] = None) -> Dict:
        """
        Get aggregated statistics
        
        Args:
            camera_id: Filter by camera ID
            from_timestamp: Start time filter
            to_timestamp: End time filter
        
        Returns:
            Dictionary with statistics
        """
        if not self._connected or not self.alerts_collection:
            return {
                'total': 0,
                'by_severity': {},
                'by_type': {},
                'by_status': {},
                'by_camera': {},
                'time_series': []
            }
        
        query = {}
        if camera_id:
            query['camera_id'] = camera_id
        if from_timestamp or to_timestamp:
            query['timestamp'] = {}
            if from_timestamp:
                query['timestamp']['$gte'] = from_timestamp
            if to_timestamp:
                query['timestamp']['$lte'] = to_timestamp
        
        try:
            # Total count
            total = self.alerts_collection.count_documents(query)
            
            # By severity
            severity_pipeline = [
                {'$match': query},
                {'$group': {'_id': '$severity', 'count': {'$sum': 1}}}
            ]
            by_severity = {doc['_id']: doc['count'] for doc in 
                          self.alerts_collection.aggregate(severity_pipeline)}
            
            # By alert type
            type_pipeline = [
                {'$match': query},
                {'$group': {'_id': '$alert_type', 'count': {'$sum': 1}}}
            ]
            by_type = {doc['_id']: doc['count'] for doc in 
                      self.alerts_collection.aggregate(type_pipeline)}
            
            # By status
            status_pipeline = [
                {'$match': query},
                {'$group': {'_id': '$status', 'count': {'$sum': 1}}}
            ]
            by_status = {doc['_id']: doc['count'] for doc in 
                        self.alerts_collection.aggregate(status_pipeline)}
            
            # By camera
            camera_pipeline = [
                {'$match': query},
                {'$group': {'_id': '$camera_id', 'count': {'$sum': 1}}}
            ]
            by_camera = {doc['_id']: doc['count'] for doc in 
                        self.alerts_collection.aggregate(camera_pipeline)}
            
            # Time series (last 24 hours by hour)
            if not from_timestamp:
                from_timestamp = datetime.utcnow() - timedelta(hours=24)
            if not to_timestamp:
                to_timestamp = datetime.utcnow()
            
            time_query = query.copy()
            time_query['timestamp'] = {'$gte': from_timestamp, '$lte': to_timestamp}
            
            time_series_pipeline = [
                {'$match': time_query},
                {'$group': {
                    '_id': {
                        '$dateTrunc': {
                            'date': '$timestamp',
                            'unit': 'hour'
                        }
                    },
                    'count': {'$sum': 1}
                }},
                {'$sort': {'_id': 1}}
            ]
            
            # Fallback for older MongoDB versions
            try:
                time_series = list(self.alerts_collection.aggregate(time_series_pipeline))
            except:
                # Manual grouping by hour
                time_series = []
                current = from_timestamp.replace(minute=0, second=0, microsecond=0)
                while current <= to_timestamp:
                    hour_start = current
                    hour_end = current + timedelta(hours=1)
                    count = self.alerts_collection.count_documents({
                        **query,
                        'timestamp': {'$gte': hour_start, '$lt': hour_end}
                    })
                    time_series.append({
                        '_id': hour_start,
                        'count': count
                    })
                    current = hour_end
            
            return {
                'total': total,
                'by_severity': by_severity,
                'by_type': by_type,
                'by_status': by_status,
                'by_camera': by_camera,
                'time_series': time_series
            }
        except Exception as e:
            logger.error(f"Error getting statistics: {e}")
            return {
                'total': 0,
                'by_severity': {},
                'by_type': {},
                'by_status': {},
                'by_camera': {},
                'time_series': []
            }
    
    def get_recent_alarms(self, limit: int = 50) -> List[Dict]:
        """Get most recent alarms"""
        return self.get_alarms(limit=limit, sort_by='timestamp', sort_order=-1)
    
    def update_alarm_status(self, alarm_id: str, status: str, notes: Optional[str] = None):
        """Update alarm status"""
        if not self._connected or not self.alerts_collection:
            return False
        
        try:
            update = {'status': status, 'updated_at': datetime.utcnow()}
            if notes:
                update['notes'] = notes
            
            result = self.alerts_collection.update_one(
                {'_id': ObjectId(alarm_id)},
                {'$set': update}
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error updating alarm status: {e}")
            return False
    
    def close(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")
    
    def is_connected(self) -> bool:
        """Check if MongoDB is connected"""
        return self._connected

