"""
Frame Streamer
Captures frames from cameras and provides them for UI display
"""
import logging
import cv2
import threading
import time
import queue
from typing import Dict, Optional, Tuple
import numpy as np
from pathlib import Path
import os

from .video_reader import VideoReader, DirectoryVideoReader

logger = logging.getLogger(__name__)


class FrameStreamer:
    """
    Manages frame streaming from multiple cameras
    """
    
    def __init__(self, update_interval: float = 0.1, max_fps: float = 10.0):
        """
        Initialize frame streamer
        
        Args:
            update_interval: Minimum time between frame updates (seconds)
            max_fps: Maximum FPS for UI display
        """
        self.update_interval = update_interval
        self.max_fps = max_fps
        
        # Camera readers: camera_id -> reader
        self.readers: Dict[str, any] = {}
        self.latest_frames: Dict[str, np.ndarray] = {}
        self.frame_timestamps: Dict[str, float] = {}
        self.camera_status: Dict[str, str] = {}  # 'streaming', 'stopped', 'error'
        self.camera_fps: Dict[str, float] = {}
        
        # Threading
        self._lock = threading.Lock()
        self._stop_events: Dict[str, threading.Event] = {}
        self._capture_threads: Dict[str, threading.Thread] = {}
        
        # FPS tracking
        self._fps_frames: Dict[str, int] = {}
        self._fps_start_times: Dict[str, float] = {}
    
    def add_camera(self, camera_id: str, stream_type: str, stream_path: str) -> bool:
        """
        Add camera for streaming
        
        Args:
            camera_id: Camera identifier
            stream_type: 'local_file', 'directory', 'rtsp', or 'http'
            stream_path: Path or URL to stream
        
        Returns:
            True if camera was added successfully
        """
        with self._lock:
            if camera_id in self.readers:
                logger.warning(f"Camera {camera_id} already exists")
                return False
            
            try:
                if stream_type == 'local_file':
                    reader = VideoReader(stream_path, loop=True)
                    if reader.cap is None or not reader.cap.isOpened():
                        logger.error(f"Failed to open video file: {stream_path}")
                        return False
                
                elif stream_type == 'directory':
                    reader = DirectoryVideoReader(stream_path, loop=True)
                    if not reader.video_files:
                        logger.error(f"No video files found in directory: {stream_path}")
                        return False
                
                elif stream_type == 'rtsp':
                    reader = cv2.VideoCapture(stream_path)
                    if not reader.isOpened():
                        logger.error(f"Failed to open RTSP stream: {stream_path}")
                        return False
                
                elif stream_type == 'http':
                    reader = cv2.VideoCapture(stream_path)
                    if not reader.isOpened():
                        logger.error(f"Failed to open HTTP stream: {stream_path}")
                        return False
                
                else:
                    logger.error(f"Unknown stream type: {stream_type}")
                    return False
                
                self.readers[camera_id] = reader
                self.camera_status[camera_id] = 'streaming'
                self.camera_fps[camera_id] = 0.0
                self._fps_frames[camera_id] = 0
                self._fps_start_times[camera_id] = time.time()
                
                # Start capture thread
                self._stop_events[camera_id] = threading.Event()
                thread = threading.Thread(
                    target=self._capture_loop,
                    args=(camera_id,),
                    daemon=True,
                    name=f"streamer-{camera_id}"
                )
                thread.start()
                self._capture_threads[camera_id] = thread
                
                logger.info(f"Camera {camera_id} added for streaming ({stream_type})")
                return True
                
            except Exception as e:
                logger.error(f"Error adding camera {camera_id}: {e}")
                return False
    
    def remove_camera(self, camera_id: str):
        """Remove camera from streaming"""
        with self._lock:
            if camera_id not in self.readers:
                return
            
            # Stop capture thread
            if camera_id in self._stop_events:
                self._stop_events[camera_id].set()
            
            if camera_id in self._capture_threads:
                thread = self._capture_threads[camera_id]
                thread.join(timeout=2.0)
                del self._capture_threads[camera_id]
            
            # Release reader
            reader = self.readers.get(camera_id)
            if reader:
                if isinstance(reader, (VideoReader, DirectoryVideoReader)):
                    reader.release()
                elif isinstance(reader, cv2.VideoCapture):
                    reader.release()
            
            # Clean up
            self.readers.pop(camera_id, None)
            self.latest_frames.pop(camera_id, None)
            self.frame_timestamps.pop(camera_id, None)
            self.camera_status.pop(camera_id, None)
            self.camera_fps.pop(camera_id, None)
            self._fps_frames.pop(camera_id, None)
            self._fps_start_times.pop(camera_id, None)
            self._stop_events.pop(camera_id, None)
            
            logger.info(f"Camera {camera_id} removed from streaming")
    
    def _capture_loop(self, camera_id: str):
        """Capture loop for a camera"""
        reader = self.readers.get(camera_id)
        if not reader:
            return
        
        frame_time = 1.0 / self.max_fps if self.max_fps > 0 else 0
        last_frame_time = 0
        
        while not self._stop_events.get(camera_id, threading.Event()).is_set():
            try:
                current_time = time.time()
                
                # Rate limiting
                if current_time - last_frame_time < frame_time:
                    time.sleep(frame_time - (current_time - last_frame_time))
                    continue
                
                # Read frame
                if isinstance(reader, (VideoReader, DirectoryVideoReader)):
                    frame = reader.read_frame()
                else:  # cv2.VideoCapture
                    ret, frame = reader.read()
                    if not ret:
                        frame = None
                
                if frame is not None:
                    with self._lock:
                        self.latest_frames[camera_id] = frame
                        self.frame_timestamps[camera_id] = time.time()
                        self.camera_status[camera_id] = 'streaming'
                        
                        # Update FPS
                        self._fps_frames[camera_id] += 1
                        elapsed = time.time() - self._fps_start_times[camera_id]
                        if elapsed >= 1.0:
                            self.camera_fps[camera_id] = self._fps_frames[camera_id] / elapsed
                            self._fps_frames[camera_id] = 0
                            self._fps_start_times[camera_id] = time.time()
                else:
                    with self._lock:
                        self.camera_status[camera_id] = 'error'
                
                last_frame_time = time.time()
                
            except Exception as e:
                logger.error(f"Error in capture loop for {camera_id}: {e}")
                with self._lock:
                    self.camera_status[camera_id] = 'error'
                time.sleep(1.0)
    
    def get_frame(self, camera_id: str, width: Optional[int] = None, 
                  height: Optional[int] = None) -> Optional[bytes]:
        """
        Get latest frame as JPEG bytes
        
        Args:
            camera_id: Camera identifier
            width: Resize width (optional)
            height: Resize height (optional)
        
        Returns:
            JPEG bytes or None
        """
        with self._lock:
            frame = self.latest_frames.get(camera_id)
            if frame is None:
                return None
            
            # Resize if needed
            if width and height:
                frame = cv2.resize(frame, (width, height))
            elif width:
                h = int(frame.shape[0] * width / frame.shape[1])
                frame = cv2.resize(frame, (width, h))
            elif height:
                w = int(frame.shape[1] * height / frame.shape[0])
                frame = cv2.resize(frame, (w, height))
            
            # Convert BGR to RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Encode as JPEG
            import io
            from PIL import Image
            img = Image.fromarray(frame_rgb)
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=85)
            return buf.getvalue()
    
    def get_all_frames(self, width: Optional[int] = None, 
                      height: Optional[int] = None) -> Dict[str, Optional[bytes]]:
        """
        Get latest frames for all cameras
        
        Returns:
            Dictionary mapping camera_id to JPEG bytes
        """
        frames = {}
        with self._lock:
            for camera_id in self.readers.keys():
                frames[camera_id] = self.get_frame(camera_id, width, height)
        return frames
    
    def get_camera_status(self, camera_id: str) -> Dict:
        """
        Get camera status information
        
        Returns:
            Status dictionary
        """
        with self._lock:
            return {
                'status': self.camera_status.get(camera_id, 'unknown'),
                'fps': self.camera_fps.get(camera_id, 0.0),
                'has_frame': camera_id in self.latest_frames,
                'last_frame_time': self.frame_timestamps.get(camera_id, 0.0)
            }
    
    def get_all_status(self) -> Dict[str, Dict]:
        """Get status for all cameras"""
        status = {}
        with self._lock:
            for camera_id in self.readers.keys():
                status[camera_id] = self.get_camera_status(camera_id)
        return status
    
    def stop_all(self):
        """Stop all camera streams"""
        camera_ids = list(self.readers.keys())
        for camera_id in camera_ids:
            self.remove_camera(camera_id)

