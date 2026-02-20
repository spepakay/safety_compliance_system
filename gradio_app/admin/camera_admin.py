"""
Camera Admin Interface
Admin interface for managing cameras and streams
"""
import logging
import os
from typing import Dict, List, Optional, Tuple
from pathlib import Path

from ..config.camera_manager import CameraManager

logger = logging.getLogger(__name__)


class CameraAdmin:
    """
    Admin interface for camera management
    """
    
    def __init__(self, camera_manager: CameraManager):
        """
        Initialize camera admin
        
        Args:
            camera_manager: CameraManager instance
        """
        self.camera_manager = camera_manager
    
    def add_camera_from_form(self,
                            site_name: str,
                            camera_name: str,
                            stream_type: str,
                            stream_path: Optional[str] = None,
                            uploaded_file: Optional[str] = None,
                            enabled: bool = True) -> Tuple[bool, str]:
        """
        Add camera from admin form
        
        Args:
            site_name: Site name
            camera_name: Camera name
            stream_type: 'local_file', 'directory', 'rtsp', or 'http'
            stream_path: Path or URL (for directory, rtsp, http)
            uploaded_file: Path to uploaded file (for local_file)
            enabled: Whether camera is enabled
        
        Returns:
            (success, message)
        """
        # Determine actual stream path
        if stream_type == 'local_file':
            if uploaded_file and os.path.exists(uploaded_file):
                actual_path = uploaded_file
            elif stream_path and os.path.exists(stream_path):
                actual_path = stream_path
            else:
                return False, "Please provide a valid file path or upload a file"
        elif stream_type == 'directory':
            if not stream_path:
                return False, "Please provide a directory path"
            actual_path = stream_path
        elif stream_type in ['rtsp', 'http']:
            if not stream_path:
                return False, "Please provide a stream URL"
            actual_path = stream_path
        else:
            return False, f"Unknown stream type: {stream_type}"
        
        # Validate path based on type
        if stream_type == 'local_file':
            if not os.path.isfile(actual_path):
                return False, f"File not found: {actual_path}"
        elif stream_type == 'directory':
            if not os.path.isdir(actual_path):
                return False, f"Directory not found: {actual_path}"
        
        return self.camera_manager.add_camera(
            site_name=site_name,
            camera_name=camera_name,
            stream_type=stream_type,
            stream_path=actual_path,
            enabled=enabled
        )
    
    def get_camera_list(self) -> List[Dict]:
        """
        Get list of all cameras for display
        
        Returns:
            List of camera dictionaries
        """
        cameras = self.camera_manager.get_all_cameras()
        
        # Format for display
        formatted = []
        for cam in cameras:
            formatted.append({
                'camera_id': cam.get('camera_id', ''),
                'site_name': cam.get('site_name', ''),
                'camera_name': cam.get('camera_name', ''),
                'stream_type': cam.get('stream_type', ''),
                'stream_path': cam.get('stream_path', ''),
                'enabled': cam.get('enabled', True),
                'created_at': cam.get('created_at', '')
            })
        
        return formatted
    
    def update_camera_enabled(self, camera_id: str, enabled: bool) -> Tuple[bool, str]:
        """Update camera enabled status"""
        return self.camera_manager.toggle_camera(camera_id, enabled)
    
    def delete_camera(self, camera_id: str) -> Tuple[bool, str]:
        """Delete camera"""
        return self.camera_manager.delete_camera(camera_id)
    
    def validate_stream(self, stream_type: str, stream_path: str) -> Tuple[bool, str]:
        """
        Validate stream configuration
        
        Args:
            stream_type: Type of stream
            stream_path: Path or URL
        
        Returns:
            (is_valid, message)
        """
        if stream_type == 'local_file':
            if not os.path.isfile(stream_path):
                return False, f"File not found: {stream_path}"
            # Check if it's a video file
            video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv']
            if not any(stream_path.lower().endswith(ext) for ext in video_extensions):
                return False, "File does not appear to be a video file"
            return True, "Valid video file"
        
        elif stream_type == 'directory':
            if not os.path.isdir(stream_path):
                return False, f"Directory not found: {stream_path}"
            # Check if directory contains video files
            video_files = []
            for ext in ['.mp4', '.avi', '.mov', '.mkv']:
                video_files.extend(Path(stream_path).glob(f'*{ext}'))
            if not video_files:
                return False, "Directory does not contain video files"
            return True, f"Valid directory with {len(video_files)} video files"
        
        elif stream_type == 'rtsp':
            if not stream_path.startswith('rtsp://'):
                return False, "RTSP URL must start with 'rtsp://'"
            return True, "Valid RTSP URL format"
        
        elif stream_type == 'http':
            if not (stream_path.startswith('http://') or stream_path.startswith('https://')):
                return False, "HTTP URL must start with 'http://' or 'https://'"
            return True, "Valid HTTP URL format"
        
        else:
            return False, f"Unknown stream type: {stream_type}"

