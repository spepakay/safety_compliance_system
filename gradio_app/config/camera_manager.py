"""
Camera Configuration Manager
Manages camera configurations with validation
"""
import logging
import os
from typing import Dict, List, Optional
from pathlib import Path

from .storage import ConfigStorage

logger = logging.getLogger(__name__)


class CameraManager:
    """
    Manages camera configurations
    """
    
    def __init__(self, storage: ConfigStorage):
        """
        Initialize camera manager
        
        Args:
            storage: ConfigStorage instance
        """
        self.storage = storage
    
    def get_all_cameras(self) -> List[Dict]:
        """Get all cameras"""
        return self.storage.get_all_cameras()
    
    def get_camera(self, camera_id: str) -> Optional[Dict]:
        """Get camera by ID"""
        return self.storage.get_camera(camera_id)
    
    def add_camera(self, site_name: str, camera_name: str, 
                   stream_type: str, stream_path: str,
                   enabled: bool = True) -> tuple[bool, str]:
        """
        Add new camera
        
        Args:
            site_name: Site name
            camera_name: Camera name
            stream_type: 'local_file', 'directory', 'rtsp', or 'http'
            stream_path: Path or URL to stream
            enabled: Whether camera is enabled
        
        Returns:
            (success, message)
        """
        # Validate stream path
        if stream_type in ['local_file', 'directory']:
            if not self._validate_local_path(stream_path, stream_type == 'directory'):
                return False, f"Invalid local path: {stream_path}"
        
        # Generate camera_id
        camera_id = f"{site_name}_{camera_name}".lower().replace(' ', '_')
        # Ensure uniqueness
        existing = self.storage.get_camera(camera_id)
        if existing:
            import time
            camera_id = f"{camera_id}_{int(time.time())}"
        
        camera_config = {
            'camera_id': camera_id,
            'site_name': site_name,
            'camera_name': camera_name,
            'stream_type': stream_type,
            'stream_path': stream_path,
            'enabled': enabled
        }
        
        if self.storage.add_camera(camera_config):
            return True, f"Camera {camera_id} added successfully"
        else:
            return False, f"Failed to add camera {camera_id}"
    
    def update_camera(self, camera_id: str, **updates) -> tuple[bool, str]:
        """Update camera configuration"""
        # Validate stream path if provided
        if 'stream_path' in updates and 'stream_type' in updates:
            stream_type = updates['stream_type']
            stream_path = updates['stream_path']
            if stream_type in ['local_file', 'directory']:
                if not self._validate_local_path(stream_path, stream_type == 'directory'):
                    return False, f"Invalid local path: {stream_path}"
        
        if self.storage.update_camera(camera_id, updates):
            return True, f"Camera {camera_id} updated successfully"
        else:
            return False, f"Failed to update camera {camera_id}"
    
    def delete_camera(self, camera_id: str) -> tuple[bool, str]:
        """Delete camera"""
        if self.storage.delete_camera(camera_id):
            return True, f"Camera {camera_id} deleted successfully"
        else:
            return False, f"Failed to delete camera {camera_id}"
    
    def toggle_camera(self, camera_id: str, enabled: bool) -> tuple[bool, str]:
        """Enable/disable camera"""
        return self.update_camera(camera_id, enabled=enabled)
    
    def _validate_local_path(self, path: str, is_directory: bool = False) -> bool:
        """Validate local file or directory path"""
        try:
            path_obj = Path(path)
            if is_directory:
                return path_obj.is_dir()
            else:
                return path_obj.is_file()
        except Exception as e:
            logger.error(f"Error validating path {path}: {e}")
            return False
    
    def get_cameras_for_pipeline(self) -> List[Dict]:
        """Get enabled cameras formatted for pipeline"""
        cameras = self.get_all_cameras()
        enabled = [c for c in cameras if c.get('enabled', True)]
        
        # Format for pipeline consumption
        # Note: Edge pipeline uses 'rtsp_url' for all stream types
        formatted = []
        for cam in enabled:
            formatted.append({
                'camera_id': cam['camera_id'],
                'name': cam.get('camera_name', cam['camera_id']),
                'location': cam.get('site_name', ''),
                'stream_type': cam.get('stream_type', 'rtsp'),  # Keep for reference
                'stream_path': cam.get('stream_path', ''),  # Will be mapped to rtsp_url
                'enabled': True
            })
        
        return formatted

