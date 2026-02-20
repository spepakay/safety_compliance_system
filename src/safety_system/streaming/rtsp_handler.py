"""
RTSP Stream Handler
Secure RTSP streaming with frame rate and bandwidth optimization
"""
import logging
import asyncio
import numpy as np
import cv2
from typing import Optional

logger = logging.getLogger(__name__)


class RTSPStreamHandler:
    """
    Handle RTSP streams with optimization
    """
    
    def __init__(self, stream_url: str, camera_id: str, config: dict):
        self.stream_url = stream_url
        self.camera_id = camera_id
        self.config = config
        self.cap = None
        self.frame_queue = asyncio.Queue(maxsize=30)
        self.is_connected = False
        
        self.target_fps = config.get('target_fps', 15)
        self.target_width = config.get('target_width', 1280)
        self.target_height = config.get('target_height', 720)
    
    async def connect(self):
        """Connect to RTSP stream"""
        logger.info(f"Connecting to RTSP stream: {self.stream_url}")
        self.cap = cv2.VideoCapture(self.stream_url)
        
        if not self.cap.isOpened():
            raise ConnectionError(f"Failed to connect to {self.stream_url}")
        
        self.is_connected = True
        asyncio.create_task(self._read_frames())
    
    async def _read_frames(self):
        """Read frames from stream"""
        frame_interval = 1.0 / self.target_fps
        
        while self.is_connected:
            ret, frame = self.cap.read()
            if ret:
                # Resize frame for bandwidth optimization
                frame = cv2.resize(frame, (self.target_width, self.target_height))
                await self.frame_queue.put(frame)
            
            await asyncio.sleep(frame_interval)
    
    async def get_frame(self) -> Optional[np.ndarray]:
        """Get next frame"""
        try:
            return await asyncio.wait_for(self.frame_queue.get(), timeout=1.0)
        except asyncio.TimeoutError:
            return None
    
    async def disconnect(self):
        """Disconnect from stream"""
        self.is_connected = False
        if self.cap:
            self.cap.release()
        logger.info(f"Disconnected from {self.stream_url}")
