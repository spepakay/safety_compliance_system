"""
FPS Processing and Performance Tracking Module
Tracks frames per second and processing times at multiple levels:
- Per camera FPS
- Per module FPS (detection, tracking, rule evaluation, etc.)
- Overall system FPS
- Processing time breakdown per frame
"""
import logging
import time
import threading
from typing import Dict, Optional, List, Any
from collections import deque, defaultdict
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class ProcessingStage(str, Enum):
    """Processing stages for performance tracking"""
    FRAME_CAPTURE = 'frame_capture'
    OBJECT_DETECTION = 'object_detection'
    TRACKING = 'tracking'
    PPE_DETECTION = 'ppe_detection'
    VEHICLE_DETECTION = 'vehicle_detection'
    SMOKE_FIRE_DETECTION = 'smoke_fire_detection'
    RULE_EVALUATION = 'rule_evaluation'
    EVENT_CREATION = 'event_creation'
    FRAME_BUFFER = 'frame_buffer'
    ACTION_RECOGNITION = "action_recognition"
    TOTAL = 'total'


@dataclass
class FrameProcessingMetrics:
    """Metrics for a single frame processing"""
    frame_id: int
    camera_id: str
    timestamp: float
    stage_times: Dict[str, float] = field(default_factory=dict)
    total_time: float = 0.0
    stage_fps: Dict[str, float] = field(default_factory=dict)
    overall_fps: float = 0.0


@dataclass
class ModuleStats:
    """Statistics for a processing module"""
    module_name: str
    total_frames: int = 0
    total_time: float = 0.0
    average_time: float = 0.0
    min_time: float = float('inf')
    max_time: float = 0.0
    current_fps: float = 0.0
    average_fps: float = 0.0
    recent_times: deque = field(default_factory=lambda: deque(maxlen=30))  # Last 30 frames
    
    def update(self, processing_time: float):
        """Update statistics with new processing time"""
        self.total_frames += 1
        self.total_time += processing_time
        self.average_time = self.total_time / self.total_frames
        self.min_time = min(self.min_time, processing_time)
        self.max_time = max(self.max_time, processing_time)
        
        self.recent_times.append(processing_time)
        if len(self.recent_times) > 1:
            recent_avg = sum(self.recent_times) / len(self.recent_times)
            self.current_fps = 1.0 / recent_avg if recent_avg > 0 else 0.0
            self.average_fps = 1.0 / self.average_time if self.average_time > 0 else 0.0


class FPSTracker:
    """
    Comprehensive FPS and performance tracker
    Tracks processing times at multiple levels with configurable windows
    """
    
    def __init__(self, 
                 window_size: int = 30,
                 report_interval: float = 5.0):
        """
        Initialize FPS tracker
        
        Args:
            window_size: Number of recent frames to consider for FPS calculation
            report_interval: Interval in seconds for logging statistics
        """
        self.window_size = window_size
        self.report_interval = report_interval

        # Add a dedicated throughput counter
        self._throughput_start_time = time.time()
        self._throughput_frame_count = 0 
        
        # Per-camera tracking
        self._camera_stats: Dict[str, ModuleStats] = {}
        
        # Per-module tracking (across all cameras)
        self._module_stats: Dict[str, ModuleStats] = {}
        
        # Per-camera per-module tracking
        self._camera_module_stats: Dict[tuple, ModuleStats] = {}
        
        # Overall system stats
        self._system_stats = ModuleStats(module_name='system')
        
        # Frame processing history
        self._recent_frames: deque = deque(maxlen=window_size)
        
        # Thread safety
        self._lock = threading.Lock()
        
        # Timing context managers
        self._active_timers: Dict[str, float] = {}
        
        # Last report time
        self._last_report_time = time.time()
        
        logger.info(f"FPSTracker initialized (window_size={window_size}, report_interval={report_interval}s)")
    
    def start_frame(self, camera_id: str, frame_id: Optional[int] = None) -> str:
        """
        Start timing for a new frame
        
        Args:
            camera_id: Camera identifier
            frame_id: Optional frame identifier
            
        Returns:
            Frame token for tracking
        """
        import threading
        thread_name = threading.current_thread().name
        logger.debug(f"[FPS_TRACKER] Thread {thread_name}: Waiting for lock to start_frame(frame_id={frame_id})...")
        lock_start = time.time()
        
        with self._lock:
            lock_time = time.time() - lock_start
            if lock_time > 0.01:
                logger.warning(f"[FPS_TRACKER] Thread {thread_name}: Lock acquisition took {lock_time*1000:.2f}ms for start_frame(frame_id={frame_id})")
            
            logger.debug(f"[FPS_TRACKER] Thread {thread_name}: Lock acquired, creating frame_token for frame_id={frame_id}...")
            frame_token = f"{camera_id}_{frame_id}_{time.time()}"
            self._active_timers[frame_token] = time.time()
            
            # Initialize camera stats if needed
            if camera_id not in self._camera_stats:
                self._camera_stats[camera_id] = ModuleStats(module_name=f"camera_{camera_id}")
            
            logger.debug(f"[FPS_TRACKER] Thread {thread_name}: start_frame() completed, returning frame_token for frame_id={frame_id}")
            return frame_token
    
    def start_stage(self, frame_token: str, stage: ProcessingStage):
        """
        Start timing for a processing stage
        
        Args:
            frame_token: Frame token from start_frame()
            stage: Processing stage
        """
        stage_key = f"{frame_token}_{stage.value}"
        with self._lock:
            self._throughput_frame_count += 1
            self._active_timers[stage_key] = time.time()
    
    def end_stage(self, 
                  frame_token: str, 
                  stage: ProcessingStage,
                  camera_id: Optional[str] = None):
        """
        End timing for a processing stage
        
        Args:
            frame_token: Frame token from start_frame()
            stage: Processing stage
            camera_id: Camera identifier (optional, extracted from token if not provided)
        """
        stage_key = f"{frame_token}_{stage.value}"
        
        with self._lock:
            if stage_key not in self._active_timers:
                logger.warning(f"Stage timer not found: {stage_key}")
                return
            
            start_time = self._active_timers.pop(stage_key)
            processing_time = time.time() - start_time
            
            # Update module stats
            if stage.value not in self._module_stats:
                self._module_stats[stage.value] = ModuleStats(module_name=stage.value)
            self._module_stats[stage.value].update(processing_time)
            
            # Update camera-specific module stats
            if camera_id:
                key = (camera_id, stage.value)
                if key not in self._camera_module_stats:
                    self._camera_module_stats[key] = ModuleStats(
                        module_name=f"{camera_id}_{stage.value}"
                    )
                self._camera_module_stats[key].update(processing_time)
    
    def end_frame(self, frame_token: str, camera_id: str, frame_id: Optional[int] = None):
        """
        End timing for a frame and calculate metrics
        
        Args:
            frame_token: Frame token from start_frame()
            camera_id: Camera identifier
            frame_id: Optional frame identifier
        """
        import threading
        thread_name = threading.current_thread().name
        logger.debug(f"[FPS_TRACKER] Thread {thread_name}: Waiting for lock to end_frame(frame_id={frame_id})...")
        lock_start = time.time()
        
        with self._lock:
            lock_time = time.time() - lock_start
            if lock_time > 0.01:
                logger.warning(f"[FPS_TRACKER] Thread {thread_name}: Lock acquisition took {lock_time*1000:.2f}ms for end_frame(frame_id={frame_id})")
            
            logger.debug(f"[FPS_TRACKER] Thread {thread_name}: Lock acquired, ending frame {frame_id}...")
            if frame_token not in self._active_timers:
                logger.warning(f"Frame timer not found: {frame_token}")
                return
            
            start_time = self._active_timers.pop(frame_token)
            total_time = time.time() - start_time
            
            # Create metrics
            metrics = FrameProcessingMetrics(
                frame_id=frame_id or len(self._recent_frames),
                camera_id=camera_id,
                timestamp=time.time(),
                total_time=total_time,
                overall_fps=1.0 / total_time if total_time > 0 else 0.0
            )
            
            # Extract stage times from remaining timers (if any)
            for key, start in list(self._active_timers.items()):
                if key.startswith(frame_token):
                    stage_name = key.replace(f"{frame_token}_", "")
                    stage_time = time.time() - start
                    metrics.stage_times[stage_name] = stage_time
                    metrics.stage_fps[stage_name] = 1.0 / stage_time if stage_time > 0 else 0.0
            
            # Update stats
            self._camera_stats[camera_id].update(total_time)
            self._system_stats.update(total_time)
            
            # Add to recent frames
            self._recent_frames.append(metrics)
            
            # Check if we need to log stats (but do it outside the lock to avoid blocking)
            current_time = time.time()
            should_log = current_time - self._last_report_time >= self.report_interval
            if should_log:
                self._last_report_time = current_time
        
        # Log stats outside the lock to avoid blocking other threads
        if should_log:
            logger.debug(f"[FPS_TRACKER] Thread {thread_name}: Logging stats outside lock...")
            self._log_stats()
            logger.debug(f"[FPS_TRACKER] Thread {thread_name}: end_frame() completed for frame_id={frame_id}")
    
    def record_module_time(self,
                          module_name: str,
                          processing_time: float,
                          camera_id: Optional[str] = None):
        """
        Record processing time for a module directly
        
        Args:
            module_name: Name of the module
            processing_time: Processing time in seconds
            camera_id: Optional camera identifier
        """
        with self._lock:
            # Update module stats
            if module_name not in self._module_stats:
                self._module_stats[module_name] = ModuleStats(module_name=module_name)
            self._module_stats[module_name].update(processing_time)
            
            # Update camera-specific stats
            if camera_id:
                key = (camera_id, module_name)
                if key not in self._camera_module_stats:
                    self._camera_module_stats[key] = ModuleStats(
                        module_name=f"{camera_id}_{module_name}"
                    )
                self._camera_module_stats[key].update(processing_time)
    
    def get_camera_fps(self, camera_id: str) -> float:
        """Get current FPS for a camera"""
        with self._lock:
            if camera_id in self._camera_stats:
                return self._camera_stats[camera_id].current_fps
            return 0.0
    
    def get_module_fps(self, module_name: str) -> float:
        """Get current FPS for a module"""
        with self._lock:
            if module_name in self._module_stats:
                return self._module_stats[module_name].current_fps
            return 0.0
    
    def get_system_fps(self) -> float:
        """Get overall system FPS"""
        with self._lock:
            elapsed_time = time.time() - self._throughput_start_time
            if elapsed_time > self.report_interval:
                # Calculate true throughput
                true_fps = self._throughput_frame_count / elapsed_time
                # Reset for the next interval window
                self._throughput_start_time = time.time()
                self._throughput_frame_count = 0
                self._system_stats.current_fps = true_fps

                return true_fps
            return self._system_stats.current_fps
    
    def get_camera_stats(self, camera_id: str) -> Optional[Dict]:
        """Get detailed statistics for a camera"""
        with self._lock:
            if camera_id not in self._camera_stats:
                return None
            
            stats = self._camera_stats[camera_id]
            return {
                'camera_id': camera_id,
                'total_frames': stats.total_frames,
                'average_time_ms': stats.average_time * 1000,
                'min_time_ms': stats.min_time * 1000,
                'max_time_ms': stats.max_time * 1000,
                'current_fps': stats.current_fps,
                'average_fps': stats.average_fps
            }
    
    def get_module_stats(self, module_name: str) -> Optional[Dict]:
        """Get detailed statistics for a module"""
        with self._lock:
            if module_name not in self._module_stats:
                return None
            
            stats = self._module_stats[module_name]
            return {
                'module_name': module_name,
                'total_frames': stats.total_frames,
                'average_time_ms': stats.average_time * 1000,
                'min_time_ms': stats.min_time * 1000,
                'max_time_ms': stats.max_time * 1000,
                'current_fps': stats.current_fps,
                'average_fps': stats.average_fps
            }
    
    def get_all_stats(self) -> Dict[str, Any]:
        """Get comprehensive statistics"""
        with self._lock:
            # Calculate system-wide averages
            total_camera_fps = sum(s.current_fps for s in self._camera_stats.values())
            active_cameras = len([s for s in self._camera_stats.values() if s.total_frames > 0])
            
            return {
                'system': {
                    'total_frames': self._system_stats.total_frames,
                    'average_time_ms': self._system_stats.average_time * 1000,
                    'min_time_ms': self._system_stats.min_time * 1000,
                    'max_time_ms': self._system_stats.max_time * 1000,
                    'current_fps': self._system_stats.current_fps,
                    'average_fps': self._system_stats.average_fps,
                    'total_camera_fps': total_camera_fps,
                    'active_cameras': active_cameras
                },
                'cameras': {
                    camera_id: {
                        'total_frames': stats.total_frames,
                        'average_time_ms': stats.average_time * 1000,
                        'current_fps': stats.current_fps,
                        'average_fps': stats.average_fps
                    }
                    for camera_id, stats in self._camera_stats.items()
                },
                'modules': {
                    module_name: {
                        'total_frames': stats.total_frames,
                        'average_time_ms': stats.average_time * 1000,
                        'current_fps': stats.current_fps,
                        'average_fps': stats.average_fps
                    }
                    for module_name, stats in self._module_stats.items()
                },
                'recent_frames_count': len(self._recent_frames)
            }
    
    def get_performance_report(self) -> str:
        """Get formatted performance report"""
        stats = self.get_all_stats()
        
        report_lines = [
            "=" * 60,
            "PERFORMANCE REPORT",
            "=" * 60,
            f"System FPS: {stats['system']['current_fps']:.2f} (avg: {stats['system']['average_fps']:.2f})",
            f"System Avg Time: {stats['system']['average_time_ms']:.2f} ms/frame",
            f"Total Frames Processed: {stats['system']['total_frames']}",
            f"Active Cameras: {stats['system']['active_cameras']}",
            "",
            "Per-Camera Performance:",
            "-" * 60
        ]
        
        for camera_id, cam_stats in stats['cameras'].items():
            report_lines.append(
                f"  {camera_id}: "
                f"FPS={cam_stats['current_fps']:.2f} "
                f"(avg={cam_stats['average_fps']:.2f}), "
                f"Time={cam_stats['average_time_ms']:.2f}ms, "
                f"Frames={cam_stats['total_frames']}"
            )
        
        report_lines.extend([
            "",
            "Per-Module Performance:",
            "-" * 60
        ])
        
        for module_name, mod_stats in stats['modules'].items():
            report_lines.append(
                f"  {module_name}: "
                f"FPS={mod_stats['current_fps']:.2f} "
                f"(avg={mod_stats['average_fps']:.2f}), "
                f"Time={mod_stats['average_time_ms']:.2f}ms, "
                f"Frames={mod_stats['total_frames']}"
            )
        
        report_lines.append("=" * 60)
        
        return "\n".join(report_lines)
    
    def _log_stats(self):
        """Log statistics periodically"""
        logger.info(self.get_performance_report())
    
    def reset(self):
        """Reset all statistics"""
        with self._lock:
            self._camera_stats.clear()
            self._module_stats.clear()
            self._camera_module_stats.clear()
            self._system_stats = ModuleStats(module_name='system')
            self._recent_frames.clear()
            self._active_timers.clear()
            logger.info("FPS tracker statistics reset")
    
    def get_recent_metrics(self, limit: int = 10) -> List[FrameProcessingMetrics]:
        """Get recent frame processing metrics"""
        with self._lock:
            return list(self._recent_frames)[-limit:]


class PerformanceContext:
    """
    Context manager for timing code blocks
    Usage:
        with PerformanceContext(tracker, camera_id, ProcessingStage.OBJECT_DETECTION):
            # code to time
    """
    
    def __init__(self,
                 tracker: FPSTracker,
                 camera_id: str,
                 stage: ProcessingStage,
                 frame_token: Optional[str] = None):
        self.tracker = tracker
        self.camera_id = camera_id
        self.stage = stage
        self.frame_token = frame_token
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        if self.frame_token:
            self.tracker.start_stage(self.frame_token, self.stage)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        elapsed = time.time() - self.start_time
        if self.frame_token:
            self.tracker.end_stage(self.frame_token, self.stage, self.camera_id)
        else:
            self.tracker.record_module_time(
                self.stage.value,
                elapsed,
                self.camera_id
            )
        return False

