"""
Video Reader for Local Files and Directories
Handles reading frames from local video files and directories
"""
import logging
import cv2
import os
from pathlib import Path
from typing import Optional, List
import numpy as np

logger = logging.getLogger(__name__)


class VideoReader:
    """
    Reads frames from video files
    """
    
    def __init__(self, video_path: str, loop: bool = True):
        """
        Initialize video reader
        
        Args:
            video_path: Path to video file
            loop: Whether to loop video when it ends
        """
        self.video_path = video_path
        self.loop = loop
        self.cap: Optional[cv2.VideoCapture] = None
        self._open()
    
    def _open(self):
        """Open video file"""
        if self.cap:
            self.cap.release()
        
        if not os.path.exists(self.video_path):
            logger.error(f"Video file not found: {self.video_path}")
            return
        
        self.cap = cv2.VideoCapture(self.video_path)
        if not self.cap.isOpened():
            logger.error(f"Failed to open video: {self.video_path}")
            self.cap = None
    
    def read_frame(self) -> Optional[np.ndarray]:
        """
        Read next frame
        
        Returns:
            Frame as numpy array or None
        """
        if not self.cap or not self.cap.isOpened():
            return None
        
        ret, frame = self.cap.read()
        
        if not ret:
            if self.loop:
                # Restart video
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.cap.read()
                if not ret:
                    return None
            else:
                return None
        
        return frame
    
    def release(self):
        """Release video capture"""
        if self.cap:
            self.cap.release()
            self.cap = None


class DirectoryVideoReader:
    """
    Reads videos from a directory, cycling through files
    """
    
    def __init__(self, directory_path: str, loop: bool = True):
        """
        Initialize directory video reader
        
        Args:
            directory_path: Path to directory containing videos
            loop: Whether to loop through videos
        """
        self.directory_path = directory_path
        self.loop = loop
        self.video_files: List[str] = []
        self.current_index = 0
        self.current_reader: Optional[VideoReader] = None
        
        self._scan_directory()
        self._load_current_video()
    
    def _scan_directory(self):
        """Scan directory for video files"""
        video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.m4v']
        
        if not os.path.isdir(self.directory_path):
            logger.error(f"Directory not found: {self.directory_path}")
            return
        
        for ext in video_extensions:
            self.video_files.extend(Path(self.directory_path).glob(f'*{ext}'))
            self.video_files.extend(Path(self.directory_path).glob(f'*{ext.upper()}'))
        
        self.video_files = [str(f) for f in sorted(self.video_files)]
        logger.info(f"Found {len(self.video_files)} video files in {self.directory_path}")
    
    def _load_current_video(self):
        """Load current video file"""
        if not self.video_files:
            return
        
        if self.current_reader:
            self.current_reader.release()
        
        video_path = self.video_files[self.current_index]
        self.current_reader = VideoReader(video_path, loop=False)
    
    def read_frame(self) -> Optional[np.ndarray]:
        """
        Read next frame from current video
        
        Returns:
            Frame as numpy array or None
        """
        if not self.video_files:
            return None
        
        if not self.current_reader:
            self._load_current_video()
        
        frame = self.current_reader.read_frame()
        
        # If video ended, move to next
        if frame is None and self.loop:
            self.current_index = (self.current_index + 1) % len(self.video_files)
            self._load_current_video()
            frame = self.current_reader.read_frame() if self.current_reader else None
        
        return frame
    
    def release(self):
        """Release video reader"""
        if self.current_reader:
            self.current_reader.release()
            self.current_reader = None

