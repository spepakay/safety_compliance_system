"""
Frame Batch Queue Module
Collects frames from multiple cameras and batches them for GPU processing
Optimizes GPU utilization by processing multiple frames simultaneously
"""
import logging
import threading
import time
from collections import defaultdict
from queue import Queue, Empty
from typing import Dict, List, Optional, Tuple
import numpy as np
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class BatchedFrame:
    """A frame with metadata for batch processing"""
    camera_id: str
    frame: np.ndarray
    timestamp: float
    frame_id: int = 0
    metadata: Dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class FrameBatchQueue:
    """
    Collects frames from multiple cameras and creates batches for GPU processing.
    
    Features:
    - Timeout-based batching (collects frames for max_wait_time or until batch_size reached)
    - Per-camera frame queues to prevent blocking
    - Thread-safe operations
    - Configurable batch size and timeout
    """
    
    def __init__(self,
                 batch_size: int = 16,
                 max_wait_time: float = 0.1,  # 100ms default
                 max_queue_size: int = 10):
        """
        Initialize frame batch queue
        
        Args:
            batch_size: Target number of frames per batch
            max_wait_time: Maximum time (seconds) to wait for batch to fill
            max_queue_size: Maximum frames per camera queue
        """
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.max_queue_size = max_queue_size
        
        # Per-camera frame queues
        self._camera_queues: Dict[str, Queue] = defaultdict(lambda: Queue(maxsize=max_queue_size))
        self._lock = threading.Lock()
        
        # Statistics
        self._total_frames_added = 0
        self._total_frames_batched = 0
        self._total_batches_created = 0
        self._frames_dropped = 0
        self._frame_id_counter = 0
        
        logger.info(f"FrameBatchQueue initialized: batch_size={batch_size}, "
                   f"max_wait_time={max_wait_time}s, max_queue_size={max_queue_size}")
    
    def add_frame(self, camera_id: str, frame: np.ndarray, timestamp: float, metadata: Optional[Dict] = None):
        """
        Add a frame from a camera to the batch queue
        
        Args:
            camera_id: Camera identifier
            frame: Frame data (numpy array)
            timestamp: Frame timestamp
            metadata: Optional frame metadata
        """
        self._frame_id_counter += 1
        frame_id = self._frame_id_counter
        
        batched_frame = BatchedFrame(
            camera_id=camera_id,
            frame=frame.copy(),  # Copy to avoid reference issues
            timestamp=timestamp,
            frame_id=frame_id,
            metadata=metadata or {}
        )
        
        queue = self._camera_queues[camera_id]
        
        try:
            queue.put_nowait(batched_frame)
            self._total_frames_added += 1
        except:
            # Queue full - drop oldest frame
            try:
                queue.get_nowait()  # Remove oldest
                queue.put_nowait(batched_frame)  # Add new
                self._frames_dropped += 1
            except:
                # Still can't add - drop frame
                self._frames_dropped += 1
                logger.warning(f"Frame dropped from camera {camera_id} (queue full)")
    
    def get_batch(self, timeout: Optional[float] = None) -> Optional[List[BatchedFrame]]:
        """
        Get a batch of frames from multiple cameras
        
        Collects frames until:
        - Batch size is reached, OR
        - Timeout expires
        
        Args:
            timeout: Override default max_wait_time (None = use max_wait_time)
            
        Returns:
            List of BatchedFrame objects, or None if no frames available
        """
        if timeout is None:
            timeout = self.max_wait_time
        
        batch = []
        start_time = time.time()
        
        # Collect frames from all cameras
        while len(batch) < self.batch_size:
            elapsed = time.time() - start_time
            if elapsed >= timeout:
                # Timeout reached - return partial batch if we have frames
                break
            
            # Try to get a frame from each camera
            frames_collected_this_iteration = False
            
            for camera_id, queue in list(self._camera_queues.items()):
                try:
                    batched_frame = queue.get_nowait()
                    batch.append(batched_frame)
                    frames_collected_this_iteration = True
                    
                    if len(batch) >= self.batch_size:
                        break
                except Empty:
                    continue
            
            # If no frames collected this iteration, wait a bit
            if not frames_collected_this_iteration:
                time.sleep(0.001)  # 1ms sleep to prevent CPU spinning
        
        if batch:
            self._total_batches_created += 1
            self._total_frames_batched += len(batch)
            logger.debug(f"Batch created: {len(batch)} frames from {len(set(bf.camera_id for bf in batch))} cameras")
            return batch
        
        return None
    
    def get_batch_blocking(self, timeout: float = 1.0) -> Optional[List[BatchedFrame]]:
        """
        Get a batch, blocking until at least one frame is available
        
        Args:
            timeout: Maximum time to wait for at least one frame
            
        Returns:
            List of BatchedFrame objects, or None if timeout
        """
        start_time = time.time()
        
        # Wait for at least one frame
        while True:
            elapsed = time.time() - start_time
            if elapsed >= timeout:
                return None
            
            # Check if any camera has frames
            for queue in self._camera_queues.values():
                if not queue.empty():
                    # At least one frame available, collect batch
                    return self.get_batch(timeout=self.max_wait_time)
            
            time.sleep(0.01)  # 10ms sleep
    
    def clear_camera_queue(self, camera_id: str):
        """Clear all frames from a specific camera's queue"""
        if camera_id in self._camera_queues:
            queue = self._camera_queues[camera_id]
            dropped = 0
            try:
                while True:
                    queue.get_nowait()
                    dropped += 1
            except Empty:
                pass
            
            if dropped > 0:
                logger.info(f"Cleared {dropped} frames from camera {camera_id} queue")
    
    def get_queue_size(self, camera_id: Optional[str] = None) -> int:
        """
        Get queue size for a camera or total across all cameras
        
        Args:
            camera_id: Specific camera ID, or None for total
            
        Returns:
            Queue size
        """
        if camera_id:
            return self._camera_queues.get(camera_id, Queue()).qsize()
        else:
            return sum(q.qsize() for q in self._camera_queues.values())
    
    def get_stats(self) -> Dict:
        """Get batch queue statistics"""
        return {
            'batch_size': self.batch_size,
            'max_wait_time': self.max_wait_time,
            'total_frames_added': self._total_frames_added,
            'total_frames_batched': self._total_frames_batched,
            'total_batches_created': self._total_batches_created,
            'frames_dropped': self._frames_dropped,
            'current_queue_size': self.get_queue_size(),
            'average_batch_size': (
                self._total_frames_batched / self._total_batches_created
                if self._total_batches_created > 0 else 0
            ),
            'cameras_with_queues': len(self._camera_queues),
            'drop_rate': (
                self._frames_dropped / self._total_frames_added
                if self._total_frames_added > 0 else 0
            )
        }
    
    def reset_stats(self):
        """Reset statistics counters"""
        self._total_frames_added = 0
        self._total_frames_batched = 0
        self._total_batches_created = 0
        self._frames_dropped = 0

