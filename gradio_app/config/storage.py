"""
Configuration Storage
Handles storage of camera configurations (MongoDB or local file)
"""
import logging
import json
import os
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class ConfigStorage:
    """
    Storage backend for camera configurations
    Supports both MongoDB and local JSON file storage
    """
    
    def __init__(self, storage_type: str = 'file', 
                 file_path: Optional[str] = None,
                 mongo_client=None):
        """
        Initialize storage
        
        Args:
            storage_type: 'file' or 'mongodb'
            file_path: Path to JSON file (for file storage)
            mongo_client: MongoDB client instance (for MongoDB storage)
        """
        self.storage_type = storage_type
        
        if storage_type == 'file':
            if file_path is None:
                file_path = os.path.join(os.path.expanduser('~'), 
                                        '.safety_compliance', 'cameras.json')
            self.file_path = Path(file_path)
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            self._ensure_file_exists()
        elif storage_type == 'mongodb':
            if mongo_client is None:
                raise ValueError("MongoDB client required for MongoDB storage")
            self.mongo_client = mongo_client
            self.db = mongo_client.db
            self.collection = self.db['cameras']
        else:
            raise ValueError(f"Unknown storage type: {storage_type}")
    
    def _ensure_file_exists(self):
        """Ensure JSON file exists with empty structure"""
        if not self.file_path.exists():
            with open(self.file_path, 'w') as f:
                json.dump({'cameras': []}, f, indent=2)
    
    def get_all_cameras(self) -> List[Dict]:
        """Get all camera configurations"""
        if self.storage_type == 'file':
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                    return data.get('cameras', [])
            except Exception as e:
                logger.error(f"Error reading cameras: {e}")
                return []
        else:  # mongodb
            try:
                cameras = list(self.collection.find({}))
                for camera in cameras:
                    if '_id' in camera:
                        camera['_id'] = str(camera['_id'])
                return cameras
            except Exception as e:
                logger.error(f"Error reading cameras from MongoDB: {e}")
                return []
    
    def get_camera(self, camera_id: str) -> Optional[Dict]:
        """Get camera by ID"""
        cameras = self.get_all_cameras()
        for camera in cameras:
            if camera.get('camera_id') == camera_id:
                return camera
        return None
    
    def add_camera(self, camera_config: Dict) -> bool:
        """Add new camera configuration"""
        if 'camera_id' not in camera_config:
            # Generate camera_id if not provided
            camera_config['camera_id'] = f"camera_{datetime.utcnow().timestamp()}"
        
        camera_config['created_at'] = datetime.utcnow().isoformat()
        if 'enabled' not in camera_config:
            camera_config['enabled'] = True
        
        if self.storage_type == 'file':
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                
                # Check if camera_id already exists
                existing = [c for c in data.get('cameras', []) 
                           if c.get('camera_id') == camera_config['camera_id']]
                if existing:
                    logger.warning(f"Camera {camera_config['camera_id']} already exists")
                    return False
                
                data.setdefault('cameras', []).append(camera_config)
                
                with open(self.file_path, 'w') as f:
                    json.dump(data, f, indent=2)
                
                logger.info(f"Camera added: {camera_config['camera_id']}")
                return True
            except Exception as e:
                logger.error(f"Error adding camera: {e}")
                return False
        else:  # mongodb
            try:
                result = self.collection.insert_one(camera_config)
                logger.info(f"Camera added to MongoDB: {camera_config['camera_id']}")
                return result.inserted_id is not None
            except Exception as e:
                logger.error(f"Error adding camera to MongoDB: {e}")
                return False
    
    def update_camera(self, camera_id: str, updates: Dict) -> bool:
        """Update camera configuration"""
        updates['updated_at'] = datetime.utcnow().isoformat()
        
        if self.storage_type == 'file':
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                
                cameras = data.get('cameras', [])
                updated = False
                for i, camera in enumerate(cameras):
                    if camera.get('camera_id') == camera_id:
                        cameras[i].update(updates)
                        updated = True
                        break
                
                if not updated:
                    logger.warning(f"Camera {camera_id} not found")
                    return False
                
                data['cameras'] = cameras
                with open(self.file_path, 'w') as f:
                    json.dump(data, f, indent=2)
                
                logger.info(f"Camera updated: {camera_id}")
                return True
            except Exception as e:
                logger.error(f"Error updating camera: {e}")
                return False
        else:  # mongodb
            try:
                from bson import ObjectId
                result = self.collection.update_one(
                    {'camera_id': camera_id},
                    {'$set': updates}
                )
                return result.modified_count > 0
            except Exception as e:
                logger.error(f"Error updating camera in MongoDB: {e}")
                return False
    
    def delete_camera(self, camera_id: str) -> bool:
        """Delete camera configuration"""
        if self.storage_type == 'file':
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                
                cameras = data.get('cameras', [])
                original_count = len(cameras)
                cameras = [c for c in cameras if c.get('camera_id') != camera_id]
                
                if len(cameras) == original_count:
                    logger.warning(f"Camera {camera_id} not found")
                    return False
                
                data['cameras'] = cameras
                with open(self.file_path, 'w') as f:
                    json.dump(data, f, indent=2)
                
                logger.info(f"Camera deleted: {camera_id}")
                return True
            except Exception as e:
                logger.error(f"Error deleting camera: {e}")
                return False
        else:  # mongodb
            try:
                result = self.collection.delete_one({'camera_id': camera_id})
                return result.deleted_count > 0
            except Exception as e:
                logger.error(f"Error deleting camera from MongoDB: {e}")
                return False

