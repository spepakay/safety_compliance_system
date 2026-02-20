"""
MongoDB Client for Alert Storage
"""
import logging
from pymongo import MongoClient
from typing import Dict, List
from datetime import datetime

logger = logging.getLogger(__name__)


class MongoDBClient:
    """
    MongoDB client for storing alerts and video clips
    """
    
    def __init__(self, host: str, port: int, db_name: str):
        self.client = MongoClient(host, port)
        self.db = self.client[db_name]
        self.alerts_collection = self.db['alerts']
        self.videos_collection = self.db['videos']
        
        logger.info(f"Connected to MongoDB: {host}:{port}/{db_name}")
    
    def store_alert(self, alert: Dict) -> str:
        """Store alert in database"""
        alert['timestamp'] = datetime.utcnow()
        alert['status'] = 'pending'  # pending, confirmed, false_alarm
        
        result = self.alerts_collection.insert_one(alert)
        logger.info(f"Alert stored: {result.inserted_id}")
        return str(result.inserted_id)
    
    def store_video_clip(self, video_data: bytes, metadata: Dict) -> str:
        """Store video clip"""
        metadata['timestamp'] = datetime.utcnow()
        metadata['video_data'] = video_data
        
        result = self.videos_collection.insert_one(metadata)
        return str(result.inserted_id)
    
    def get_alerts(self, filter_dict: Dict = None) -> List[Dict]:
        """Retrieve alerts"""
        return list(self.alerts_collection.find(filter_dict or {}))
    
    def update_alert_status(self, alert_id: str, status: str, notes: str = ''):
        """Update alert status (for false alarm tagging)"""
        self.alerts_collection.update_one(
            {'_id': alert_id},
            {'$set': {'status': status, 'notes': notes, 'updated_at': datetime.utcnow()}}
        )
