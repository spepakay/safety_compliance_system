"""
Alert Manager
Handles alert generation and sending to MongoDB with video clips
"""
import logging
import numpy as np
import cv2
from typing import List, Dict
import tempfile

logger = logging.getLogger(__name__)


class AlertManager:
    """
    Manage alert generation and storage
    """
    
    def __init__(self, db_client, config: Dict):
        self.db_client = db_client
        self.config = config
        self.alert_buffer = []
    
    async def send_alerts(self, alerts: List[Dict], video_frames: List[np.ndarray], camera_id: str):
        """
        Send alerts with video clips to database
        
        Args:
            alerts: List of alert dictionaries
            video_frames: Frames to create video clip
            camera_id: Camera identifier
        """
        if not alerts:
            return
        
        # Create video clip
        video_clip = self._create_video_clip(video_frames)
        
        # Store video
        video_id = self.db_client.store_video_clip(
            video_data=video_clip,
            metadata={
                'camera_id': camera_id,
                'alert_count': len(alerts),
                'frame_count': len(video_frames)
            }
        )
        
        # Store each alert
        for alert in alerts:
            alert['video_id'] = video_id
            alert['camera_id'] = camera_id
            self.db_client.store_alert(alert)
        
        logger.info(f"Sent {len(alerts)} alerts for camera {camera_id}")
    
    def _create_video_clip(self, frames: List[np.ndarray]) -> bytes:
        """Create video clip from frames"""
        if not frames:
            return b''
        
        h, w = frames[0].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp:
            out = cv2.VideoWriter(tmp.name, fourcc, 10.0, (w, h))
            
            for frame in frames:
                out.write(frame)
            
            out.release()
            
            with open(tmp.name, 'rb') as f:
                return f.read()
